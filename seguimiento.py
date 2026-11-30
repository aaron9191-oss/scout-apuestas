"""
seguimiento.py
--------------
Seguimiento de rendimiento de las selecciones (lo que separa una herramienta seria de una corazonada):

  * Cada selección se registra UNA vez, con la cuota y el EV del momento en que apareció (la "alerta").
  * Antes del partido se sigue actualizando la última cuota vista -> CLV (closing line value): si la cuota
    a la que se alertó es mayor que la última cuota vista, el mercado se movió a favor de la selección.
    Es el indicador más fiable de que hay valor real, mucho antes de tener muestra de aciertos.
  * Tras el partido se consulta el resultado en ESPN (90 minutos) y se calcula ganancia con stake plano
    de 1 unidad: ganada = cuota - 1, perdida = -1, anulada = 0.
  * Estadísticas: aciertos, ROI, CLV, por liga, por resultado (1/X/2) y por contexto activado.

Todo se guarda en data/seguimiento.json. Un fallo aquí nunca detiene el análisis.
"""
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from config import BASE_DIR
from scraper import parse_fecha
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "seguimiento.json")
ESPN_SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/summary"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
ANULADOS = {"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED", "STATUS_ABANDONED", "STATUS_SUSPENDED"}
MUESTRA_MINIMA = 30  # por debajo de esto, cualquier ROI es ruido


def _ahora():
    return datetime.now(timezone.utc)


class Seguimiento:
    def __init__(self, cfg, log, ruta=RUTA):
        self.cfg = cfg.get("seguimiento", {})
        self.log = log
        self.ruta = ruta
        datos = cargar_json(ruta, por_defecto={}) or {}
        self.alertas = datos.get("alertas", {}) if isinstance(datos, dict) else {}
        self._recien = set()  # alertas creadas en esta corrida: su cuota aún no se ha movido

    # ------------------------------------------------------------------ registro
    def registrar(self, fichas):
        """Registra las selecciones nuevas (una vez por partido+resultado). Devuelve las fichas realmente nuevas."""
        nuevas = []
        vigentes = {f["alerta_id"] for f in fichas}
        for a in self.alertas.values():
            if a["estado"] == "pendiente":
                a["vigente"] = a["alerta_id"] in vigentes
        for f in fichas:
            if f["alerta_id"] in self.alertas:
                continue
            self.alertas[f["alerta_id"]] = {
                "alerta_id": f["alerta_id"], "partido_id": f["partido_id"],
                "event_id": f["partido_id"].split(":")[-1] if str(f["partido_id"]).startswith("espn:") else None,
                "liga_codigo": f["liga_codigo"], "liga": f["liga"], "local": f["local"], "visitante": f["visitante"],
                "kickoff_utc": f["kickoff_utc"], "seleccion": f["seleccion"], "mercado": f["mercado_sugerido"],
                "cuota_alerta": f["cuota_seleccion"], "cuota_ultima": f["cuota_seleccion"], "actualizaciones": 0,
                "ev_pct": f["ev_pct"], "edge_pp": f["edge_pp"],
                "contextos": [{"codigo": c["codigo"], "nombre": c["nombre"]} for c in f.get("contextos_activados", []) if c.get("a_favor")],
                "registrado_en": _ahora().strftime("%Y-%m-%dT%H:%M:%SZ"), "vigente": True,
                "estado": "pendiente", "marcador": None, "ganancia_u": None, "resuelta_en": None,
            }
            self._recien.add(f["alerta_id"])
            nuevas.append(f)
        return nuevas

    def actualizar_cuotas(self, cuotas_actuales):
        """cuotas_actuales: {partido_id: {'local': c, 'empate': c, 'visitante': c}} de esta corrida."""
        for a in self.alertas.values():
            if a["estado"] != "pendiente" or a["alerta_id"] in self._recien:
                continue
            c = (cuotas_actuales.get(a["partido_id"]) or {}).get(a["seleccion"])
            if c and c > 1.0:
                a["cuota_ultima"] = round(float(c), 3)
                a["actualizaciones"] += 1

    # ------------------------------------------------------------------ resultados
    def _consultar(self, a):
        r = requests.get(ESPN_SUMMARY.format(lg=a["liga_codigo"]), params={"event": a["event_id"]},
                         headers={"User-Agent": UA}, timeout=(6, 15))
        r.raise_for_status()
        comp = r.json()["header"]["competitions"][0]
        tipo = comp["status"]["type"]
        goles = {c["homeAway"]: int(c.get("score") or 0) for c in comp["competitors"]}
        return tipo.get("name", ""), bool(tipo.get("completed")), goles.get("home"), goles.get("away")

    def resolver(self):
        """Resuelve las alertas cuyo partido ya terminó. Devuelve la lista de alertas resueltas en esta corrida."""
        ahora = _ahora()
        resueltas, consultas = [], 0
        tope = int(self.cfg.get("max_resolver_por_corrida", 40))
        for a in sorted(self.alertas.values(), key=lambda x: x["kickoff_utc"]):
            if a["estado"] != "pendiente":
                continue
            ko = parse_fecha(a["kickoff_utc"])
            if not ko or ahora < ko + timedelta(minutes=150):
                continue
            if not a.get("event_id"):
                if ahora > ko + timedelta(days=4):
                    self._cerrar(a, "revisar", None, 0.0)  # partido de una fuente sin resultados automáticos
                continue
            if consultas >= tope:
                break
            consultas += 1
            try:
                nombre, completo, gl, gv = self._consultar(a)
            except (requests.RequestException, KeyError, IndexError, ValueError, TypeError) as exc:
                self.log.warning("Seguimiento: no se pudo consultar %s (%s)", a["alerta_id"], str(exc)[:100])
                continue
            marcador = f"{gl}-{gv}" if gl is not None and gv is not None else None
            if nombre in ANULADOS:
                self._cerrar(a, "anulada", marcador, 0.0)
            elif completo and nombre == "STATUS_FULL_TIME" and marcador:
                real = "local" if gl > gv else ("visitante" if gv > gl else "empate")
                gano = real == a["seleccion"]
                self._cerrar(a, "ganada" if gano else "perdida", marcador, round(a["cuota_alerta"] - 1, 3) if gano else -1.0)
            elif completo:
                self._cerrar(a, "revisar", marcador, 0.0)  # prórroga/penales: el 1X2 se paga a los 90', hay que revisarlo a mano
            elif ahora > ko + timedelta(days=10):
                self._cerrar(a, "revisar", marcador, 0.0)
            else:
                continue
            resueltas.append(a)
            time.sleep(0.3)
        return resueltas

    @staticmethod
    def _cerrar(a, estado, marcador, ganancia):
        a["estado"], a["marcador"], a["ganancia_u"] = estado, marcador, ganancia
        a["resuelta_en"] = _ahora().strftime("%Y-%m-%dT%H:%M:%SZ")

    def guardar(self):
        try:
            os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
            guardar_json_atomico(self.ruta, {"actualizado": _ahora().strftime("%Y-%m-%dT%H:%M:%SZ"), "alertas": self.alertas})
        except OSError as exc:
            self.log.error("No se pudo guardar el seguimiento: %s", exc)

    # ------------------------------------------------------------------ estadísticas
    @staticmethod
    def _resumen(grupo):
        n = len(grupo)
        gan = sum(1 for a in grupo if a["estado"] == "ganada")
        ben = sum(a["ganancia_u"] for a in grupo)
        return {"n": n, "ganadas": gan, "aciertos_pct": round(100 * gan / n, 1) if n else 0.0,
                "ganancia_u": round(ben, 2), "roi_pct": round(100 * ben / n, 1) if n else 0.0,
                "ev_esperado_pct": round(sum(a["ev_pct"] for a in grupo) / n, 1) if n else 0.0,
                "cuota_media": round(sum(a["cuota_alerta"] for a in grupo) / n, 2) if n else 0.0}

    def estadisticas(self):
        todas = list(self.alertas.values())
        res = [a for a in todas if a["estado"] in ("ganada", "perdida")]
        res.sort(key=lambda a: a.get("resuelta_en") or "")
        clv = [(a["cuota_alerta"] / a["cuota_ultima"] - 1) * 100 for a in todas
               if a["actualizaciones"] >= 1 and a["cuota_ultima"] > 1]
        acumulada, total = [], 0.0
        for a in res:
            total += a["ganancia_u"]
            acumulada.append(round(total, 2))
        por_liga, por_sel, por_ctx = {}, {}, {}
        for a in res:
            por_liga.setdefault(a["liga"], []).append(a)
            por_sel.setdefault(a["seleccion"], []).append(a)
            for c in a["contextos"]:
                por_ctx.setdefault((c["codigo"], c["nombre"]), []).append(a)
        ctx_filas = sorted(({"nombre": k[1], **self._resumen(v)} for k, v in por_ctx.items()), key=lambda x: -x["n"])
        return {
            "total": self._resumen(res) if res else None,
            "resueltas": len(res), "pendientes": sum(1 for a in todas if a["estado"] == "pendiente"),
            "anuladas": sum(1 for a in todas if a["estado"] == "anulada"),
            "revisar": sum(1 for a in todas if a["estado"] == "revisar"),
            "clv": {"n": len(clv), "medio_pct": round(sum(clv) / len(clv), 2) if clv else None,
                    "positivos_pct": round(100 * sum(1 for x in clv if x > 0) / len(clv), 1) if clv else None},
            "curva": acumulada,
            "por_liga": sorted(({"nombre": k, **self._resumen(v)} for k, v in por_liga.items()), key=lambda x: -x["n"]),
            "por_seleccion": [{"nombre": {"local": "Local (1)", "empate": "Empate (X)", "visitante": "Visitante (2)"}[k], **self._resumen(v)}
                              for k, v in por_sel.items()],
            "por_contexto": ctx_filas[:15], "muestra_minima": MUESTRA_MINIMA,
        }

    def historial(self, maximo=80):
        return sorted(self.alertas.values(), key=lambda a: a["kickoff_utc"], reverse=True)[:maximo]
