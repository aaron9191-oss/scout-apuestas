# -*- coding: utf-8 -*-
"""
predicciones.py
---------------
Libro de predicciones: guarda lo que el programa pensaba de CADA partido con cuotas (mercado, contexto, reglas activas, veredicto) y,
cuando el partido termina, lo que pasó de verdad. De ahí sale todo el aprendizaje (aprendizaje.py) y el historial de aciertos y errores.

  * pendientes: partidos futuros (se actualizan hasta que empieza el partido, así queda la última lectura antes del inicio).
  * resueltas:  anillo compacto con probabilidades y resultado (sirve para calibrar y para medir si el contexto aporta).
  * agregado:   contadores por regla de contexto, por segmento (liga, rango de cuota, hora…), rendimiento de las apuestas y disciplina por equipo.
  * apuestas:   lista de las apuestas del veredicto (con valor esperado >= 0) ya resueltas, con su post-mortem.

Se resuelve con el resultado final de ESPN a los 90'. Un fallo aquí nunca detiene el análisis.
"""
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from config import BASE_DIR
from scraper import parse_fecha
from storage_and_logger import cargar_json, guardar_json_atomico
from value_calculator import ajustar_por_contexto

RUTA = os.path.join(BASE_DIR, "data", "predicciones.json")
ESPN_SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/summary"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
ANULADOS = {"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED", "STATUS_ABANDONED", "STATUS_SUSPENDED"}
R3 = ("local", "empate", "visitante")
MAX_RESUELTAS = 3000
MAX_APUESTAS = 400
MAX_MK = 700
FAM_NOM = {"ou25": "Más/menos 2,5 goles", "btts": "Ambos anotan", "corners": "Córners", "tarjetas": "Tarjetas", "faltas": "Faltas", "tiros": "Tiros", "tiros_puerta": "Tiros a puerta"}


def _ahora():
    return datetime.now(timezone.utc)


def logloss(p, i):
    return -math.log(max(1e-6, p[i]))


def rango_cuota(c):
    return "menos de 1,80" if c < 1.8 else ("1,80 a 2,50" if c < 2.5 else ("2,50 a 4,00" if c < 4.0 else "más de 4,00"))


def franja_hora(h):
    return "madrugada/mañana (hasta 12 h)" if h < 12 else ("tarde (12 a 18 h)" if h < 18 else "noche (desde 18 h)")


def claves_segmento(led):
    """Segmentos en los que se mide el rendimiento de una apuesta (todos en palabras que se entienden)."""
    i = {"local": "gana el local (1)", "empate": "empate (X)", "visitante": "gana la visita (2)"}[led["k"]]
    return [f"Liga: {led['lg']}", f"Cuota: {rango_cuota(led['ck'])}", f"Apuesta: {i}", f"Hora (Lima): {franja_hora(led['hr'])}",
            f"Día: {'fin de semana' if led['dw'] >= 5 else 'entre semana'}", f"Tensión: {led['tnx']}"]


def _vacio():
    return {"pendientes": {}, "resueltas": [], "apuestas": [], "pend_mk": {}, "mk_res": [],
            "agregado": {"reglas": {}, "segmentos": {}, "disc": {}, "disc_liga": {}, "apuestas": {"n": 0, "g": 0, "u": 0.0, "u2": 0.0},
                         "mercado_vs_contexto": {"n": 0, "ll_m": 0.0, "ll_c": 0.0, "ll_f": 0.0}}}


class Predicciones:
    def __init__(self, cfg, log, ruta=RUTA):
        self.cfg = cfg.get("seguimiento", {})
        self.log = log
        self.ruta = ruta
        d = cargar_json(ruta, por_defecto=None)
        self.d = d if isinstance(d, dict) and "pendientes" in d else _vacio()
        base = _vacio()
        for k, v in base["agregado"].items():
            self.d["agregado"].setdefault(k, v)
        for k_, v_ in (("pend_mk", {}), ("mk_res", [])):
            self.d.setdefault(k_, v_)
        self.d["agregado"].setdefault("mk", {})
        self.resueltas_ahora = []

    # ------------------------------------------------------------------ registro
    def registrar(self, analisis):
        """`analisis`: registros de analisis_partido.construir_analisis (solo los que traen `led`, o sea con cuotas)."""
        ahora = _ahora()
        for r in analisis:
            led = r.get("led")
            if not led or not str(led["id"]).startswith("espn:"):
                continue
            ko = parse_fecha(led["ko"])
            if not ko or ahora >= ko:
                continue  # ya empezó: se conserva la última lectura previa
            previo = self.d["pendientes"].get(led["id"])
            led = dict(led)
            led["visto"] = (previo or {}).get("visto") or ahora.strftime("%Y-%m-%dT%H:%M:%SZ")
            led["act"] = ahora.strftime("%Y-%m-%dT%H:%M:%SZ")
            self.d["pendientes"][led["id"]] = led

    def registrar_mk(self, analisis):
        """Guarda, para cada partido de ESPN que aún no empezó, lo que el modelo pensaba de cada mercado (ambos anotan, goles, córners, tarjetas, faltas, tiros)."""
        ahora = _ahora()
        for r in analisis:
            sg = (r.get("mk") or {}).get("sg")
            if not sg or not str(r.get("id", "")).startswith("espn:") or not r.get("lc"):
                continue
            ko = parse_fecha(r.get("ko"))
            if not ko or ahora >= ko:
                continue
            picks = []
            for i, x in enumerate(sg):
                pr = x.get("precio") or {}
                picks.append({"f": x["f"], "ld": x.get("lado"), "L": x.get("L"), "nom": x["nom"], "p": x["p"], "pb": x["pb"], "pr": x.get("pr"), "top": 1 if i == 0 else 0,
                              "o": pr.get("o"), "ev": pr.get("ev")})
            self.d["pend_mk"][r["id"]] = {"id": r["id"], "ko": r["ko"], "lc": r["lc"], "h": r["local"], "a": r["visitante"], "lg": r.get("liga"), "picks": picks,
                                          "ctx": [c["n"] for c in (r.get("ctx") or [])[:3]], "act": ahora.strftime("%Y-%m-%dT%H:%M:%SZ")}

    # ------------------------------------------------------------------ resultados
    @staticmethod
    def _stats(equipo):
        s = {x["name"]: x.get("displayValue") for x in equipo.get("statistics", [])}
        f = lambda k: int(float(s.get(k) or 0))  # noqa: E731
        return {"yc": f("yellowCards"), "rc": f("redCards"), "f": f("foulsCommitted"), "co": f("wonCorners"), "pen": f("penaltyKickShots"),
                "sh": f("totalShots"), "sot": f("shotsOnTarget")}

    def _consultar(self, p):
        ev = p["id"].split(":")[-1]
        r = requests.get(ESPN_SUMMARY.format(lg=p["lc"]), params={"event": ev}, headers={"User-Agent": UA}, timeout=(6, 15))
        r.raise_for_status()
        j = r.json()
        comp = j["header"]["competitions"][0]
        tipo = comp["status"]["type"]
        goles = {c["homeAway"]: int(c.get("score") or 0) for c in comp["competitors"]}
        st = {}
        for t in (j.get("boxscore") or {}).get("teams", []):
            st[t.get("homeAway")] = self._stats(t)
        return tipo.get("name", ""), bool(tipo.get("completed")), goles.get("home"), goles.get("away"), st

    def resolver(self):
        ahora = _ahora()
        consultas, tope = 0, int(self.cfg.get("max_resolver_por_corrida", 40)) + 60
        todos = {}
        for pid, p in self.d["pendientes"].items():
            todos[pid] = p
        for pid, p in self.d["pend_mk"].items():
            todos.setdefault(pid, p)
        for pid, p in sorted(todos.items(), key=lambda kv: kv[1]["ko"]):
            ko = parse_fecha(p["ko"])
            if not ko:
                continue
            if ahora > ko + timedelta(days=12):
                self.d["pendientes"].pop(pid, None)  # nunca se pudo resolver: se descarta
                self.d["pend_mk"].pop(pid, None)
                continue
            if ahora < ko + timedelta(minutes=150):
                continue
            if consultas >= tope:
                break
            consultas += 1
            try:
                nombre, completo, gl, gv, st = self._consultar(dict(p, lc=p.get("lc")))
            except (requests.RequestException, KeyError, IndexError, ValueError, TypeError) as exc:
                self.log.warning("Predicciones: no se pudo consultar %s (%s)", pid, str(exc)[:100])
                continue
            if nombre in ANULADOS:
                self.d["pendientes"].pop(pid, None)
                self.d["pend_mk"].pop(pid, None)
            elif completo and nombre == "STATUS_FULL_TIME" and gl is not None and gv is not None:
                if pid in self.d["pendientes"]:
                    self._cerrar(self.d["pendientes"][pid], gl, gv, st)
                    self.d["pendientes"].pop(pid, None)
                if pid in self.d["pend_mk"]:
                    try:
                        self._cerrar_mk(self.d["pend_mk"][pid], gl, gv, st)
                    except Exception as exc:  # noqa: BLE001
                        self.log.warning("Predicciones: mercados de %s no se pudieron cerrar (%s)", pid, str(exc)[:100])
                    self.d["pend_mk"].pop(pid, None)
            elif completo:
                self.d["pendientes"].pop(pid, None)  # prórroga/penales: el 1X2 se paga a los 90', no sirve para medir
                self.d["pend_mk"].pop(pid, None)
            time.sleep(0.25)
        return self.resueltas_ahora

    @staticmethod
    def _valor_mk(f, gl, gv, st):
        """Cifra real del mercado f (None si el resumen no la trae)."""
        h, a = st.get("home") or {}, st.get("away") or {}
        if f in ("ou25",):
            return gl + gv
        if f == "btts":
            return 1 if (gl > 0 and gv > 0) else 0
        if not h or not a:
            return None
        if f == "corners":
            return h["co"] + a["co"] if (h["co"] + a["co"]) > 0 else None
        if f == "tarjetas":
            return h["yc"] + h["rc"] + a["yc"] + a["rc"]
        if f == "faltas":
            return h["f"] + a["f"] if (h["f"] + a["f"]) > 0 else None
        if f == "tiros":
            return h["sh"] + a["sh"] if (h["sh"] + a["sh"]) > 0 else None
        if f == "tiros_puerta":
            return h["sot"] + a["sot"] if (h["sot"] + a["sot"]) > 0 else None
        return None

    def _cerrar_mk(self, pm, gl, gv, st):
        ag = self.d["agregado"].setdefault("mk", {})
        out = []
        for k in pm["picks"]:
            v = self._valor_mk(k["f"], gl, gv, st)
            if v is None:
                continue
            if k["f"] == "btts":
                hit = (v == 1) if k["ld"] == "si" else (v == 0)
            else:
                hit = (v > k["L"]) if k["ld"] == "mas" else (v < k["L"])
            a = ag.setdefault(k["f"], {"n": 0, "h": 0, "sp": 0.0, "sb": 0.0, "br": 0.0, "brb": 0.0, "nt": 0, "ht": 0, "np": 0, "u": 0.0})
            a["n"] += 1; a["h"] += int(hit); a["sp"] += k["p"]; a["sb"] += k["pb"]
            a["br"] += (k["p"] - hit) ** 2; a["brb"] += (k["pb"] - hit) ** 2
            if k.get("top"):
                a["nt"] += 1; a["ht"] += int(hit)
            u = None
            if k.get("o"):
                u = round(k["o"] - 1, 3) if hit else -1.0
                a["np"] += 1; a["u"] += u
            out.append({"f": k["f"], "nom": k["nom"], "p": k["p"], "pb": k["pb"], "v": v, "hit": int(hit), "top": k.get("top", 0), "o": k.get("o"), "u": u})
        if out:
            self.d["mk_res"].append({"ko": pm["ko"], "h": pm["h"], "a": pm["a"], "lg": pm.get("lg"), "sc": f"{gl}-{gv}", "k": out, "ctx": pm.get("ctx", [])})
            self.d["mk_res"] = self.d["mk_res"][-MAX_MK:]

    # ------------------------------------------------------------------ cierre: aprendizaje y agregados
    def _cerrar(self, p, gl, gv, st):
        ag = self.d["agregado"]
        o = 0 if gl > gv else (1 if gl == gv else 2)
        pb, pc, pf = p["pb"], p["pc"], p["pf"]
        ll_m, ll_c, ll_f = logloss(pb, o), logloss(pc, o), logloss(pf, o)
        mv = ag["mercado_vs_contexto"]
        mv["n"] += 1
        mv["ll_m"] += ll_m
        mv["ll_c"] += ll_c
        mv["ll_f"] += ll_f
        # aporte de cada regla: ¿mejoró o empeoró la predicción frente a no usarla? (+ = ayudó)
        for cod, lado, dl, de, dv in p.get("rl", []):
            sc = [p["sc"][0] - dl, p["sc"][1] - de, p["sc"][2] - dv]
            sin, _ = ajustar_por_contexto(dict(zip(R3, pb)), dict(zip(R3, sc)), p["comp"], {"beta_contexto": p["beta"], "max_ajuste_pp": p["tope"]})
            delta = logloss([sin[k] for k in R3], o) - ll_c
            a = ag["reglas"].setdefault(cod, {"n": 0, "s": 0.0, "s2": 0.0})
            a["n"] += 1
            a["s"] += delta
            a["s2"] += delta * delta
        # disciplina por equipo y por liga (todas las ligas, sale del resumen del partido)
        d_row = None
        if st.get("home") and st.get("away"):
            h, a = st["home"], st["away"]
            d_row = [h["yc"], a["yc"], h["rc"], a["rc"], h["f"], a["f"], h["co"], a["co"], h["pen"], a["pen"]]
            for eq, propio, rival in ((p["h"], h, a), (p["a"], a, h)):
                e = ag["disc"].setdefault(eq, {"n": 0, "yc": 0, "rc": 0, "f": 0, "fs": 0, "pen": 0, "co": 0})
                e["n"] += 1
                e["yc"] += propio["yc"]; e["rc"] += propio["rc"]; e["f"] += propio["f"]; e["fs"] += rival["f"]; e["pen"] += propio["pen"]; e["co"] += propio["co"]
            L = ag["disc_liga"].setdefault(p["lc"], {"n": 0, "yc": 0, "rc": 0, "f": 0, "pen": 0, "g": 0})
            L["n"] += 1
            L["yc"] += h["yc"] + a["yc"]; L["rc"] += h["rc"] + a["rc"]; L["f"] += h["f"] + a["f"]; L["pen"] += h["pen"] + a["pen"]; L["g"] += gl + gv
        ent = {"id": p["id"], "ko": p["ko"], "lc": p["lc"], "h": p["h"], "a": p["a"], "sc": f"{gl}-{gv}", "o": o, "pb": pb, "pc": pc, "pf": pf, "v": p["v"], "d": d_row}
        self.d["resueltas"].append(ent)
        self.d["resueltas"] = self.d["resueltas"][-MAX_RESUELTAS:]
        # apuesta del veredicto (valor esperado >= 0): rendimiento, segmentos y post-mortem
        if p["v"] in ("seleccion", "valor_fino"):
            k = R3.index(p["k"])
            gano = (o == k)
            u = round(p["ck"] - 1, 3) if gano else -1.0
            tot = ag["apuestas"]
            tot["n"] += 1; tot["g"] += int(gano); tot["u"] += u; tot["u2"] += u * u
            for clave in claves_segmento(p):
                s = ag["segmentos"].setdefault(clave, {"n": 0, "g": 0, "u": 0.0, "u2": 0.0})
                s["n"] += 1; s["g"] += int(gano); s["u"] += u; s["u2"] += u * u
            reg = {"ko": p["ko"], "liga": p["lg"], "h": p["h"], "a": p["a"], "k": p["k"], "ck": p["ck"], "ev": p["ev"], "p": round(p["pf"][k], 3),
                   "pm": round(pb[k], 3), "sc": f"{gl}-{gv}", "estado": "ganada" if gano else "perdida", "u": u, "v": p["v"],
                   "ctx": p.get("top", []), "o": o}
            self.d["apuestas"].append(reg)
            self.d["apuestas"] = self.d["apuestas"][-MAX_APUESTAS:]
        self.resueltas_ahora.append(ent)

    def guardar(self):
        try:
            os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
            self.d["actualizado"] = _ahora().strftime("%Y-%m-%dT%H:%M:%SZ")
            tmp = f"{self.ruta}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.d, fh, ensure_ascii=False, separators=(",", ":"), default=str)
            os.replace(tmp, self.ruta)
        except OSError as exc:
            self.log.error("No se pudo guardar el libro de predicciones: %s", exc)
