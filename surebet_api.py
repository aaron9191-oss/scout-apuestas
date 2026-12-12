"""
surebet_api.py
--------------
Conector con la API OFICIAL de SureBet.com (https://es.surebet.com/wiki/api_documentation).

Qué hace:
  1. Descarga las valuebets vigentes (JSON, con el token en la cabecera Authorization; nunca en el código).
     SureBet calcula la probabilidad "justa" comparando las cuotas de las casas elegidas (campo similar_size).
  2. Las guarda en data/valuebets_surebet.json con la cuota y la probabilidad de la PRIMERA vez que se vieron
     y de la ÚLTIMA vez (la última antes de empezar el partido = cierre aproximado).
  3. Calcula el CLV de cada una: cuota a la que apareció × probabilidad justa de cierre − 1.
     Si el promedio sale positivo con muestra suficiente, las valuebets de SureBet baten al cierre del mercado.
  4. Enlaza con los partidos del scout (por nombre de equipos y hora) para mostrar "SureBet también ve valor aquí".

Token: variable SUREBET_API_TOKEN (secreto de GitHub). Si no existe se usa el token de PRUEBA que SureBet
publica en su propia página (valuebets con sobrevaloración de 0 % a 5 %, datos con 1 min de retraso).
Reglas de la API respetadas: máximo 2 peticiones por segundo y, en modo prueba, una ronda por minuto o menos.
Un fallo aquí nunca detiene el análisis.
"""
import json
import math
import os
import re
import time
import unicodedata
from datetime import datetime, timezone

import requests

from config import BASE_DIR
from storage_and_logger import cargar_json

URL = "https://api.apostasseguras.com/request"
RUTA = os.path.join(BASE_DIR, "data", "valuebets_surebet.json")
TOKEN_PRUEBA = "57cd1f13-fd58-4556-a5b9-05f2bcc2eab5"  # publicado por SureBet en https://es.surebet.com/site/xml
UA = "ScoutApuestas/1.0 (+https://github.com/aaron9191-oss/scout-apuestas)"
MUESTRA_MINIMA = 100  # CLV con menos cierres que esto es ruido

DEFECTO = {
    "activo": True,
    "token_env": "SUREBET_API_TOKEN",
    # Pinnacle/Betcris/AsianOdds/Betfair son las casas "sharp": mejoran la probabilidad justa de referencia.
    "casas": ["pinnaclesports", "bet365", "betano", "betsson", "1xbet", "apuestatotal", "betwarrior", "22bet", "bwin", "betfair"],
    "deportes": ["Football"],
    "min_group_size": 3,          # cuántas cuotas se usan como mínimo para estimar la probabilidad justa
    "limite": 100,
    "max_paginas": 10,
    "segundos_entre_llamadas": 0.8,
    "max_registros": 5000,        # historial máximo guardado
    "dias_conservar_cerrados": 30,
    "enlazar_max_por_partido": 6,
}

VARIEDAD = {"goal": "Goles", "corner": "Córners", "card (booking)": "Tarjetas", "shot": "Remates", "shot on target": "Remates a puerta",
            "penalty": "Penales", "foul": "Faltas", "qualify": "Clasifica", "offside": "Fuera de juego", "throw-in": "Saques de banda"}
BASE = {"overall": "", "home": "local", "away": "visita", "both": "ambos"}
TIPO = {"win1": "Gana local", "win2": "Gana visita", "draw": "Empate", "win1RetX": "Local (empate no apuesta)",
        "win2RetX": "Visita (empate no apuesta)", "winOnly1": "Pasa local", "winOnly2": "Pasa visita",
        "yes": "Sí", "no": "No", "win1X": "Local o empate (1X)", "winX2": "Empate o visita (X2)", "win12": "Local o visita (12)"}
PRINCIPALES = {"win1", "win2", "draw", "over", "under", "win1RetX", "win2RetX", "win1X", "winX2", "win12", "ah1", "ah2"}


def _periodo(p):
    if p in (None, "", "regularTime"):
        return ""
    return {"period1": "1.er tiempo", "period2": "2.º tiempo"}.get(p, f"minutos {p.replace('To', '–').replace('Min', '')}" if "To" in p else p)


def etiqueta(tipo):
    """Texto legible del mercado a partir del objeto 'type' de la API."""
    t = tipo.get("type", "")
    if t in ("over", "under"):
        nom = ("Más de " if t == "over" else "Menos de ") + str(tipo.get("condition", ""))
    elif t in ("ah1", "ah2"):
        nom = ("Hándicap local " if t == "ah1" else "Hándicap visita ") + str(tipo.get("condition", ""))
    elif t in ("eh1", "eh2"):
        nom = ("Hándicap europeo local " if t == "eh1" else "Hándicap europeo visita ") + str(tipo.get("condition", ""))
    else:
        nom = TIPO.get(t, t)
        if tipo.get("condition") not in (None, ""):
            nom += f" ({tipo['condition']})"
    partes = [VARIEDAD.get(tipo.get("variety"), tipo.get("variety", "")), BASE.get(tipo.get("base"), tipo.get("base", "")), nom, _periodo(tipo.get("period"))]
    if tipo.get("no"):
        partes.append("(no ocurre)")
    if tipo.get("back") is False:
        partes.append("(lay)")
    return " · ".join(p for p in partes if p)


def es_principal(tipo):
    return (tipo.get("variety") == "goal" and tipo.get("period") in (None, "regularTime") and tipo.get("base") in (None, "overall")
            and tipo.get("game", "regular") == "regular" and tipo.get("type") in PRINCIPALES and tipo.get("back", True) is not False)


def efectiva(cuota, comision):
    """Cuota neta tras la comisión de la casa (exchanges como Betfair cobran un % sobre la ganancia)."""
    return 1 + (cuota - 1) * (1 - (comision or 0))


def _clave(r):
    t = r.get("type", {})
    return "|".join(str(x) for x in (r.get("event_id"), r.get("bk"), t.get("game"), t.get("base"), t.get("variety"), t.get("period"),
                                        t.get("type"), t.get("condition"), t.get("no"), t.get("back")))


class SureBet:
    def __init__(self, cfg, log):
        self.c = {**DEFECTO, **(cfg.get("surebet") or {})}
        self.log = log
        self.token = os.environ.get(self.c["token_env"], "").strip() or TOKEN_PRUEBA
        self.modo_prueba = self.token == TOKEN_PRUEBA
        self.datos = cargar_json(RUTA, None) or {"version": 1, "apuestas": {}, "ultima": {}}
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {self.token}", "User-Agent": UA, "Accept": "application/json"})

    @property
    def activo(self):
        return bool(self.c.get("activo", True))

    # ------------------------------------------------------------------ descarga
    def descargar(self):
        params = {"product": "valuebets", "source": "|".join(self.c["casas"]), "sport": "|".join(self.c["deportes"]),
                  "limit": int(self.c["limite"]), "min_group_size": int(self.c["min_group_size"]), "oddsFormat": "eu"}
        registros, cursor = [], None
        for pagina in range(int(self.c["max_paginas"])):
            q = dict(params)
            if cursor:
                q["cursor"] = cursor
            d = None
            for intento in range(3):
                try:
                    r = self.s.get(URL, params=q, timeout=40)
                    if r.status_code == 429:
                        time.sleep(2.5 * (intento + 1))
                        continue
                    if r.status_code in (401, 403):
                        self.log.error("SureBet API rechazó el token (HTTP %s)", r.status_code)
                        return registros
                    r.raise_for_status()
                    d = r.json()
                    break
                except (requests.RequestException, ValueError) as exc:
                    self.log.warning("SureBet API intento %d: %s", intento + 1, exc)
                    time.sleep(1.5)
            if not d:
                break
            lote = d.get("records") or []
            registros += lote
            if not d.get("can_forward") or not lote:
                break
            u = lote[-1]
            cursor = f"{u.get('sort_by')}:{u.get('id')}"
            time.sleep(float(self.c["segundos_entre_llamadas"]))
        return registros

    # ------------------------------------------------------------------ historial y CLV
    def registrar(self, registros):
        ahora = int(time.time() * 1000)
        ap = self.datos["apuestas"]
        vistas = nuevas = 0
        for r in registros:
            try:
                odds, p, ov = float(r["value"]), float(r["probability"]), float(r["overvalue"])
                inicio = int(r["time"])
            except (KeyError, TypeError, ValueError):
                continue
            if p <= 0 or ov <= 0 or odds <= 1 or inicio < ahora:  # 0 = aún no calculado
                continue
            if (r.get("type") or {}).get("back") is False:  # apuestas "lay" (en contra): otra fórmula de pago, se excluyen
                continue
            com = float(r.get("commission") or 0)
            k = _clave(r)
            vistas += 1
            e = ap.get(k)
            if e is None:
                e = ap[k] = {
                    "local": (r.get("teams") or ["", ""])[0], "visita": (r.get("teams") or ["", ""])[-1], "torneo": r.get("tournament", ""),
                    "casa": r.get("bk"), "deporte": r.get("sport_id"), "inicio_ms": inicio, "mercado": etiqueta(r.get("type", {})),
                    "principal": es_principal(r.get("type", {})), "com": com,
                    "visto_ms": ahora, "cuota_alerta": odds, "prob_alerta": p, "ev_alerta_pct": round((p * efectiva(odds, com) - 1) * 100, 2),
                    "n_obs": 0, "grupo": 0}
                nuevas += 1
            e.update({"ult_ms": ahora, "cuota_ult": odds, "prob_ult": p, "grupo": max(int(r.get("similar_size") or 0), e.get("grupo", 0))})
            e["n_obs"] += 1
        self.datos["ultima"] = {"ms": ahora, "leidas": len(registros), "validas": vistas, "nuevas": nuevas, "modo_prueba": self.modo_prueba}
        self._podar(ahora)
        return nuevas

    def _podar(self, ahora):
        ap = self.datos["apuestas"]
        limite = ahora - int(self.c["dias_conservar_cerrados"]) * 86400000
        for k in [k for k, e in ap.items() if e["inicio_ms"] < limite]:
            del ap[k]
        exceso = len(ap) - int(self.c["max_registros"])
        if exceso > 0:
            for k, _ in sorted(ap.items(), key=lambda kv: kv[1]["inicio_ms"])[:exceso]:
                del ap[k]

    @staticmethod
    def clv(e):
        """CLV = cuota de la alerta × probabilidad justa vista por última vez − 1 (en %).
        Solo es fiable si la última lectura fue poco antes del inicio (cierre aproximado)."""
        return (efectiva(e["cuota_alerta"], e.get("com")) * e["prob_ult"] - 1) * 100

    def estadisticas(self):
        ahora = int(time.time() * 1000)
        cerrados, abiertos = [], []
        for e in self.datos["apuestas"].values():
            (cerrados if e["inicio_ms"] < ahora else abiertos).append(e)
        fiables = [e for e in cerrados if e["inicio_ms"] - e.get("ult_ms", 0) <= 100 * 60000 and e["n_obs"] >= 1
                   and e["ult_ms"] > e["visto_ms"]]  # al menos 2 lecturas, la última < 100 min antes del inicio

        def resumen(lista):
            n = len(lista)
            if n == 0:
                return {"n": 0}
            v = [self.clv(e) for e in lista]
            m = sum(v) / n
            sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
            se = sd / math.sqrt(n) if n > 1 else 0.0
            return {"n": n, "clv_medio_pct": round(m, 2), "ic95_pct": [round(m - 1.96 * se, 2), round(m + 1.96 * se, 2)],
                    "positivos_pct": round(100 * sum(1 for x in v if x > 0) / n, 1),
                    "ev_alerta_medio_pct": round(sum(e["ev_alerta_pct"] for e in lista) / n, 2)}

        st = {"registradas": len(self.datos["apuestas"]), "abiertas": len(abiertos), "cerradas": len(cerrados),
              "con_cierre_fiable": len(fiables), "total": resumen(fiables),
              "principales": resumen([e for e in fiables if e["principal"]]),
              "secundarias": resumen([e for e in fiables if not e["principal"]]),
              "por_casa": {}, "muestra_minima": MUESTRA_MINIMA, "ultima": self.datos.get("ultima", {}),
              "modo_prueba": self.modo_prueba}
        casas = sorted({e["casa"] for e in fiables})
        for c in casas:
            r = resumen([e for e in fiables if e["casa"] == c])
            if r["n"] >= 5:
                st["por_casa"][c] = r
        t = st["total"]
        if t["n"] < MUESTRA_MINIMA:
            st["veredicto"] = f"Muestra insuficiente ({t['n']} de {MUESTRA_MINIMA} cierres fiables): todavía no se puede juzgar a SureBet."
        elif t["ic95_pct"][0] > 0:
            st["veredicto"] = "CLV positivo y significativo: las valuebets baten al cierre del mercado (señal real de valor)."
        elif t["ic95_pct"][1] < 0:
            st["veredicto"] = "CLV negativo y significativo: el mercado se mueve en contra de estas valuebets. No pagues el plan por esto."
        else:
            st["veredicto"] = "CLV no distinguible de cero con la muestra actual: no hay evidencia de ventaja."
        return st

    def vigentes(self, solo_principales=False, maximo=60):
        ahora = int(time.time() * 1000)
        recientes = ahora - 20 * 60000
        lista = [e for e in self.datos["apuestas"].values() if e["inicio_ms"] > ahora and e.get("ult_ms", 0) >= recientes
                 and (e["principal"] or not solo_principales)]
        lista.sort(key=lambda e: (not e["principal"], -(e["prob_ult"] * efectiva(e["cuota_ult"], e.get("com")))))
        return lista[:maximo]

    def guardar(self):
        os.makedirs(os.path.dirname(RUTA), exist_ok=True)
        tmp = f"{RUTA}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.datos, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, RUTA)

    # ------------------------------------------------------------------ enlace con el scout
    def enlazar(self, fichas):
        """Añade f['surebet'] con las valuebets vigentes del mismo partido (por nombre de equipos y hora)."""
        vig = self.vigentes(maximo=2000)
        ind = [(_toks(e["local"]), _toks(e["visita"]), e) for e in vig]
        for f in fichas:
            try:
                ini = datetime.fromisoformat(str(f.get("kickoff_utc") or "").replace("Z", "+00:00"))
                ini_ms = int(ini.timestamp() * 1000) if ini.tzinfo else None
            except ValueError:
                ini_ms = None
            tl, tv = _toks(f.get("local", "")), _toks(f.get("visitante", ""))
            hallados = []
            for a, b, e in ind:
                if _sim(tl, a) >= 0.5 and _sim(tv, b) >= 0.5 and (ini_ms is None or abs(e["inicio_ms"] - ini_ms) <= 4 * 3600000):
                    hallados.append(e)
            hallados.sort(key=lambda e: (not e["principal"], -(e["prob_ult"] * efectiva(e["cuota_ult"], e.get("com")))))
            f["surebet"] = [{"casa": e["casa"], "mercado": e["mercado"], "cuota": e["cuota_ult"], "prob_pct": round(e["prob_ult"] * 100, 1),
                             "ev_pct": round((e["prob_ult"] * efectiva(e["cuota_ult"], e.get("com")) - 1) * 100, 1), "grupo": e["grupo"], "principal": e["principal"]}
                            for e in hallados[: int(self.c["enlazar_max_por_partido"])]]
        return sum(1 for f in fichas if f.get("surebet"))


_RUIDO = {"fc", "cf", "afc", "sc", "ac", "as", "cd", "sd", "ud", "club", "de", "del", "la", "el", "the", "fk", "sk", "if", "bk", "ssc", "us", "rc", "real"}


def _toks(nombre):
    s = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode().lower()
    return {t for t in re.findall(r"[a-z0-9]+", s) if t not in _RUIDO and len(t) > 1}


def _sim(a, b):
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / min(len(a), len(b)) if inter else 0.0


def actualizar(cfg, log, fichas=()):
    """Punto de entrada: descarga, registra, enlaza y guarda. Devuelve (estadisticas, vigentes) o (None, [])."""
    sb = SureBet(cfg, log)
    if not sb.activo:
        return None, []
    registros = sb.descargar()
    if registros:
        nuevas = sb.registrar(registros)
        log.info("SureBet: %d valuebets leídas, %d nuevas en el historial", len(registros), nuevas)
    else:
        log.warning("SureBet: sin datos en esta corrida")
    enlazadas = sb.enlazar(list(fichas)) if fichas else 0
    sb.guardar()
    st = sb.estadisticas()
    st["enlazadas"] = enlazadas
    return st, sb.vigentes(maximo=80)
