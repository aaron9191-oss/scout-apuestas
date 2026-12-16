# -*- coding: utf-8 -*-
"""
comportamiento.py
-----------------
Cómo se comportan árbitros, equipos, entrenadores y jugadores en el partido (tarjetas, faltas, mano dura o permisiva).

Fuentes y límites (honestos):
  * Árbitros: perfiles históricos (tarjetas y faltas por partido) de football-data.co.uk para 8 ligas europeas. NINGUNA fuente gratuita publica
    qué árbitro pitará cada partido (ESPN no lo trae). Si algún día aparece el dato (ESPN o data/arbitros_designados.json), se usa; si no, se muestra
    el promedio de la liga y se dice que el árbitro no está designado.
  * Equipos: tarjetas y faltas por partido (football-data para las 8 ligas; para todas las ligas, lo que el propio programa va midiendo en los
    resúmenes de los partidos que ya se jugaron: ver predicciones.py).
  * Entrenadores: nombre y fecha de inicio desde Wikidata (puede estar desactualizado); la reacción del equipo viene de sus resultados recientes.
  * Jugadores (Premier League): amarillas y rojas de la temporada desde Fantasy Premier League; marca a quienes están a una amarilla de sanción.
Todo lo que se muestra lleva su fuente. Nada se inventa; lo que falta se dice.
"""
import csv
import io
import json
import math
import os
import re
import time
from datetime import datetime, timezone

import requests

from config import BASE_DIR
from scraper import similitud
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "comportamiento.json")
RUTA_ENT = os.path.join(BASE_DIR, "data", "entrenadores.json")
RUTA_MANUAL = os.path.join(BASE_DIR, "data", "arbitros_designados.json")
UA = "scout-apuestas/1.0 (https://github.com/aaron9191-oss/scout-apuestas; proyecto personal sin fines de lucro) python-requests"
FD = "https://www.football-data.co.uk/mmz4281/{t}/{d}.csv"
DIVS = {"eng.1": "E0", "eng.2": "E1", "esp.1": "SP1", "ger.1": "D1", "ita.1": "I1", "fra.1": "F1", "ned.1": "N1", "por.1": "P1"}
NOMBRE_DIV = {"E0": "Premier League", "E1": "Championship", "SP1": "LaLiga", "D1": "Bundesliga", "I1": "Serie A", "F1": "Ligue 1", "N1": "Eredivisie", "P1": "Liga Portugal"}
TEMPORADAS = ["2425", "2526", "2627"]
MIN_ARBITRO = 8
_cache = {}


# ============================================================== construcción semanal (perfiles históricos)
def _descargar(t, d):
    try:
        r = requests.get(FD.format(t=t, d=d), headers={"User-Agent": UA}, timeout=(8, 30))
        if r.status_code != 200 or len(r.content) < 500:
            return []
        txt = r.content.decode("utf-8-sig", errors="replace")
        return list(csv.DictReader(io.StringIO(txt)))
    except requests.RequestException:
        return []


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _fecha(s):
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt)
        except (TypeError, ValueError):
            pass
    return None


def construir(log=None):
    """Descarga los CSV y arma data/comportamiento.json: árbitros, equipos, ligas y una prueba honesta de si el árbitro mejora la predicción de tarjetas."""
    ligas, arbitros, equipos, filas_prueba = {}, {}, {}, []
    for d in DIVS.values():
        filas = []
        for t in TEMPORADAS:
            for r in _descargar(t, d):
                fh, fa = _f(r.get("HF")), _f(r.get("AF"))
                yh, ya, rh, ra = _f(r.get("HY")), _f(r.get("AY")), _f(r.get("HR")), _f(r.get("AR"))
                gh, ga = _f(r.get("FTHG")), _f(r.get("FTAG"))
                dt = _fecha(r.get("Date"))
                if None in (fh, fa, yh, ya, rh, ra, gh, ga) or not dt or not r.get("HomeTeam"):
                    continue
                filas.append({"dt": dt, "h": r["HomeTeam"], "a": r["AwayTeam"], "ref": (r.get("Referee") or "").strip(), "yh": yh, "ya": ya, "rh": rh, "ra": ra,
                              "fh": fh, "fa": fa, "gh": gh, "ga": ga})
            time.sleep(0.2)
        if not filas:
            continue
        filas.sort(key=lambda x: x["dt"])
        n = len(filas)
        ligas[d] = {"n": n, "yc": round(sum(x["yh"] + x["ya"] for x in filas) / n, 3), "rc": round(sum(x["rh"] + x["ra"] for x in filas) / n, 4),
                    "f": round(sum(x["fh"] + x["fa"] for x in filas) / n, 2), "g": round(sum(x["gh"] + x["ga"] for x in filas) / n, 2),
                    "hw": round(sum(1 for x in filas if x["gh"] > x["ga"]) / n * 100, 1), "nombre": NOMBRE_DIV[d]}
        for x in filas:
            for eq, y, rr, f, fs in ((x["h"], x["yh"], x["rh"], x["fh"], x["fa"]), (x["a"], x["ya"], x["ra"], x["fa"], x["fh"])):
                e = equipos.setdefault(f"{d}|{eq}", {"n": 0, "yc": 0.0, "rc": 0.0, "f": 0.0, "fs": 0.0})
                e["n"] += 1; e["yc"] += y; e["rc"] += rr; e["f"] += f; e["fs"] += fs
            if x["ref"]:
                a = arbitros.setdefault(f"{d}|{x['ref']}", {"n": 0, "yc": 0.0, "rc": 0.0, "f": 0.0, "hw": 0, "g": 0.0})
                a["n"] += 1; a["yc"] += x["yh"] + x["ya"]; a["rc"] += x["rh"] + x["ra"]; a["f"] += x["fh"] + x["fa"]; a["hw"] += int(x["gh"] > x["ga"]); a["g"] += x["gh"] + x["ga"]
        filas_prueba.append((d, filas))
    out = {"generado": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "temporadas": TEMPORADAS, "ligas": ligas,
           "equipos": {k: {"n": v["n"], "yc": round(v["yc"] / v["n"], 3), "rc": round(v["rc"] / v["n"], 4), "f": round(v["f"] / v["n"], 2), "fs": round(v["fs"] / v["n"], 2)}
                       for k, v in equipos.items() if v["n"] >= 5},
           "arbitros": {k: {"n": v["n"], "yc": round(v["yc"] / v["n"], 3), "rc": round(v["rc"] / v["n"], 4), "f": round(v["f"] / v["n"], 2),
                            "hw": round(100 * v["hw"] / v["n"], 1), "g": round(v["g"] / v["n"], 2)} for k, v in arbitros.items() if v["n"] >= MIN_ARBITRO},
           "prueba": _prueba_tarjetas(filas_prueba)}
    if ligas:
        guardar_json_atomico(RUTA, out)
    if log:
        log.info("Comportamiento: %d ligas, %d equipos, %d árbitros", len(ligas), len(out["equipos"]), len(out["arbitros"]))
    return out


def _prueba_tarjetas(grupos):
    """Walk-forward: ¿predecir las amarillas con el promedio de la liga, con los dos equipos, o con equipos + árbitro? Error medio absoluto (MAE)."""
    err = {"liga": [], "equipos": [], "equipos_arbitro": []}
    for d, filas in grupos:
        L = {"n": 0, "y": 0.0}
        E, A = {}, {}
        for x in filas:
            tot = x["yh"] + x["ya"]
            if L["n"] >= 150:
                base = L["y"] / L["n"]
                def fac(e, n0=8):
                    if not e or e["n"] < 3:
                        return 1.0
                    r = (e["y"] / e["n"]) / (base / 2)
                    w = e["n"] / (e["n"] + n0)
                    return 1 + (r - 1) * w
                eh, ea = E.get(x["h"]), E.get(x["a"])
                pe = base * (fac(eh) + fac(ea)) / 2
                ar = A.get(x["ref"]) if x["ref"] else None
                fa_ = 1.0
                if ar and ar["n"] >= 8:
                    r = (ar["y"] / ar["n"]) / base
                    fa_ = 1 + (r - 1) * ar["n"] / (ar["n"] + 12)
                err["liga"].append(abs(tot - base))
                err["equipos"].append(abs(tot - pe))
                err["equipos_arbitro"].append(abs(tot - pe * fa_))
            L["n"] += 1; L["y"] += tot
            for eq, y in ((x["h"], x["yh"] + 0.0), (x["a"], x["ya"] + 0.0)):
                e = E.setdefault(eq, {"n": 0, "y": 0.0}); e["n"] += 1; e["y"] += y
            if x["ref"]:
                a = A.setdefault(x["ref"], {"n": 0, "y": 0.0}); a["n"] += 1; a["y"] += tot
    if not err["liga"]:
        return None
    m = {k: round(sum(v) / len(v), 4) for k, v in err.items()}
    # ¿cuánto se parecen o se diferencian los árbitros de verdad? (varianza entre árbitros menos la que daría el puro azar)
    reales = []
    for d, filas in grupos:
        tot = [x["yh"] + x["ya"] for x in filas]
        mu = sum(tot) / len(tot)
        sig2 = sum((t - mu) ** 2 for t in tot) / (len(tot) - 1)
        por = {}
        for x in filas:
            if x["ref"]:
                por.setdefault(x["ref"], []).append(x["yh"] + x["ya"])
        medias = [(sum(v) / len(v), len(v)) for v in por.values() if len(v) >= 20]
        if len(medias) >= 6:
            mm = sum(a for a, _ in medias) / len(medias)
            var_obs = sum((a - mm) ** 2 for a, _ in medias) / (len(medias) - 1)
            var_azar = sum(sig2 / n for _, n in medias) / len(medias)
            reales.append(math.sqrt(max(0.0, var_obs - var_azar)))
    sd_real = round(sum(reales) / len(reales), 2) if reales else None
    return {"n": len(err["liga"]), "mae": m, "sd_real_arbitros": sd_real, "mejora_equipos_pct": round(100 * (m["liga"] - m["equipos"]) / m["liga"], 2),
            "mejora_arbitro_pct": round(100 * (m["equipos"] - m["equipos_arbitro"]) / m["equipos"], 2)}


def cargar():
    try:
        mt = os.path.getmtime(RUTA)
    except OSError:
        return None
    if _cache.get("mt") != mt:
        _cache["d"] = cargar_json(RUTA, por_defecto=None)
        _cache["mt"] = mt
    return _cache.get("d")


# ============================================================== perfil de un partido
def _mejor(nombre, tabla, div, umbral=0.8):
    best, bs = None, 0.0
    for k, v in tabla.items():
        d, eq = k.split("|", 1)
        if d != div:
            continue
        s = similitud(nombre, eq)
        if s > bs:
            best, bs = v, s
    return best if bs >= umbral else None


def _tasa(e):
    return {"n": e["n"], "yc": e["yc"], "rc": e["rc"], "f": e["f"], "fs": e.get("fs")}


def _live(nombre, live):
    e = (live or {}).get(nombre)
    if e and e["n"] >= 3:
        n = e["n"]
        return {"n": n, "yc": e["yc"] / n, "rc": e["rc"] / n, "f": e["f"] / n, "fs": e["fs"] / n}
    return None


def _manual(m):
    d = cargar_json(RUTA_MANUAL, por_defecto={}) or {}
    return d.get(f"{m['local']['nombre']} vs {m['visitante']['nombre']}".lower()) or d.get(str(m.get("id")))


def perfil(m, disc_live=None, disc_liga_live=None, entrenadores=None, jugadores=None):
    """Perfil de conducta del partido. Devuelve None si no hay nada que mostrar."""
    cmp = cargar() or {}
    lc = m.get("liga_codigo")
    div = DIVS.get(lc)
    base = (cmp.get("ligas") or {}).get(div) if div else None
    fuente_base = "football-data (2 últimas temporadas)" if base else None
    if not base and disc_liga_live and disc_liga_live.get(lc, {}).get("n", 0) >= 20:
        L = disc_liga_live[lc]
        base = {"yc": L["yc"] / L["n"], "rc": L["rc"] / L["n"], "f": L["f"] / L["n"], "n": L["n"], "g": L["g"] / L["n"]}
        fuente_base = "partidos ya medidos por el programa"
    out = {"base": base, "fuente_base": fuente_base, "arbitro": None}
    h, a = m["local"]["nombre"], m["visitante"]["nombre"]
    eqs = {}
    for lado, nom in (("h", h), ("a", a)):
        e = None
        if div and cmp.get("equipos"):
            e = _mejor(nom, cmp["equipos"], div)
            if e:
                e = dict(e)
                e["fuente"] = "football-data"
        if not e:
            e = _live(nom, disc_live)
            if e:
                e["fuente"] = "partidos medidos por el programa"
        eqs[lado] = e
    out["h"], out["a"] = eqs["h"], eqs["a"]
    # árbitro designado (solo si alguna fuente lo trae)
    nom_arb = ((m.get("contexto") or {}).get("arbitro")) or (m.get("arbitro")) or _manual(m)
    if isinstance(nom_arb, dict):
        nom_arb = nom_arb.get("nombre")
    arb = None
    if nom_arb:
        ref = None
        if div and cmp.get("arbitros"):
            ref = max(((similitud(nom_arb, k.split("|", 1)[1]), v) for k, v in cmp["arbitros"].items() if k.startswith(div + "|")), key=lambda t: t[0], default=(0, None))
            ref = ref[1] if ref[0] >= 0.8 else None
        arb = {"nombre": str(nom_arb), "perfil": ref}
    out["arbitro"] = arb
    # tarjetas y faltas esperadas
    if base and base.get("yc"):
        def fac(e, clave, n0=8):
            if not e:
                return 1.0
            r = e[clave] / (base[clave] / 2) if base.get(clave) else 1.0
            return 1 + (r - 1) * e["n"] / (e["n"] + n0)
        fa = 1.0
        fy = (fac(out["h"], "yc") + fac(out["a"], "yc")) / 2
        ff = (fac(out["h"], "f") + fac(out["a"], "f")) / 2
        fr = 1.0
        if arb and arb.get("perfil"):
            p = arb["perfil"]
            w = p["n"] / (p["n"] + 12)
            fa = 1 + (p["yc"] / base["yc"] - 1) * w
            fr = 1 + (p["f"] / base["f"] - 1) * w
        out["esperado"] = {"yc": round(base["yc"] * fy * fa, 2), "f": round(base["f"] * ff * fr, 1), "rc": round(base["rc"], 3),
                           "con_arbitro": bool(arb and arb.get("perfil"))}
    out["prueba"] = (cmp.get("prueba") if cmp else None)
    # entrenadores
    ent = {}
    for lado, nom in (("h", h), ("a", a)):
        e = (entrenadores or {}).get(nom)
        if e and e.get("coach"):
            ent[lado] = e
    out["entrenadores"] = ent
    out["jugadores"] = (jugadores or {}).get(m.get("liga_codigo")) and {
        "h": (jugadores[m["liga_codigo"]] or {}).get(h), "a": (jugadores[m["liga_codigo"]] or {}).get(a)} or None
    return out


# ============================================================== entrenadores (Wikidata)
WD = "https://www.wikidata.org/w/api.php"


def _wd(params):
    r = requests.get(WD, params={**params, "format": "json"}, headers={"User-Agent": UA}, timeout=(6, 15))
    r.raise_for_status()
    return r.json()


def _consultar_entrenador(nombre):
    res = _wd({"action": "wbsearchentities", "search": nombre, "language": "en", "type": "item", "limit": 7})
    qid = None
    for it in res.get("search", []):
        d = (it.get("description") or "").lower()
        if any(w in d for w in ("football club", "soccer club", "association football")):
            qid = it["id"]
            break
    if not qid:
        return None
    claims = _wd({"action": "wbgetclaims", "entity": qid, "property": "P286"}).get("claims", {}).get("P286", [])
    vigentes = [c for c in claims if "P582" not in c.get("qualifiers", {}) and c.get("mainsnak", {}).get("datavalue")]
    if not vigentes:
        return None

    def inicio(c):
        q = c.get("qualifiers", {}).get("P580")
        try:
            return q[0]["datavalue"]["value"]["time"]
        except (TypeError, IndexError, KeyError):
            return ""
    c = max(vigentes, key=inicio)
    cq = c["mainsnak"]["datavalue"]["value"]["id"]
    lab = _wd({"action": "wbgetentities", "ids": cq, "props": "labels", "languages": "es|en"})["entities"][cq].get("labels", {})
    etiqueta = (lab.get("es") or lab.get("en") or {}).get("value")
    t = inicio(c)
    mt = re.match(r"\+?(\d{4})-(\d{2})-(\d{2})", t or "")
    desde = None
    if mt:
        y, mo, d = mt.groups()
        desde = f"{y}-{mo if mo != '00' else '07'}-{d if d != '00' else '01'}"
    return {"coach": etiqueta, "desde": desde, "wd": qid}


def actualizar_entrenadores(nombres, log=None, tope=40, vigencia_dias=21):
    """Cache en data/entrenadores.json. Consulta como mucho `tope` equipos por corrida (el resto se llena en las siguientes)."""
    datos = cargar_json(RUTA_ENT, por_defecto={}) or {}
    hoy = datetime.now(timezone.utc).date()
    consultas = 0
    for nom in nombres:
        e = datos.get(nom)
        if e:
            try:
                if (hoy - datetime.fromisoformat(e["consultado"]).date()).days < vigencia_dias:
                    continue
            except (KeyError, ValueError):
                pass
        if consultas >= tope:
            break
        consultas += 1
        try:
            r = _consultar_entrenador(nom) or {"coach": None}
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code in (429, 503):
                if log:
                    log.warning("Wikidata pide esperar (%s): se reintenta en la próxima corrida", exc.response.status_code)
                break
            continue
        except (requests.RequestException, KeyError, ValueError, TypeError) as exc:
            if log:
                log.warning("Entrenador de %s: no se pudo consultar (%s)", nom, str(exc)[:80])
            continue
        r["consultado"] = hoy.isoformat()
        datos[nom] = r
        time.sleep(1.0)
    try:
        guardar_json_atomico(RUTA_ENT, datos)
    except OSError:
        pass
    return datos


def dias_en_cargo(e):
    try:
        return (datetime.now(timezone.utc).date() - datetime.fromisoformat(e["desde"]).date()).days
    except (KeyError, TypeError, ValueError):
        return None


# ============================================================== uso en el ciclo principal
class Conducta:
    """Reúne las fuentes una vez por corrida y arma el bloque compacto `beh` de cada partido."""

    def __init__(self, disc=None, disc_liga=None, disp=None, entrenadores=None):
        self.disc, self.disc_liga, self.disp, self.ent = disc or {}, disc_liga or {}, disp, entrenadores or {}

    def de(self, m):
        try:
            p = perfil(m, self.disc, self.disc_liga, self.ent)
        except Exception:  # noqa: BLE001
            return None
        if not p:
            return None
        h, a = m["local"]["nombre"], m["visitante"]["nombre"]

        def eq(e):
            if not e:
                return None
            return {k: (round(e[k], 2) if isinstance(e.get(k), float) else e.get(k)) for k in ("n", "yc", "rc", "f", "fs", "fuente") if e.get(k) is not None}
        out = {"base": ({k: round(float(p["base"][k]), 2) for k in ("yc", "rc", "f") if p["base"].get(k) is not None} | {"fuente": p.get("fuente_base")}) if p.get("base") else None,
               "h": eq(p.get("h")), "a": eq(p.get("a")), "esp": p.get("esperado"), "arb": None, "ent": {}, "jug": {}}
        if p.get("arbitro"):
            pf = p["arbitro"].get("perfil")
            out["arb"] = {"nombre": p["arbitro"]["nombre"], "perfil": ({k: pf[k] for k in ("n", "yc", "rc", "f", "hw")} if pf else None)}
        for lado in ("h", "a"):
            e = (p.get("entrenadores") or {}).get(lado)
            if e:
                out["ent"][lado] = {"coach": e.get("coach"), "dias": dias_en_cargo(e)}
            if self.disp is not None:
                try:
                    t = self.disp.tarjetas_equipo(h if lado == "h" else a, m.get("liga_codigo"))
                except Exception:  # noqa: BLE001
                    t = None
                if t:
                    out["jug"][lado] = t
        pr = p.get("prueba") or {}
        out["prueba"] = {"n": pr.get("n"), "mej_arb": pr.get("mejora_arbitro_pct"), "mej_eq": pr.get("mejora_equipos_pct"), "sd": pr.get("sd_real_arbitros")} if pr else None
        if not (out["base"] or out["h"] or out["a"] or out["ent"] or out["jug"] or out["arb"]):
            return None
        return out
