"""
cuotas_pinnacle.py
------------------
Cuotas de Pinnacle de TODOS los mercados disponibles de cada partido, por una vía con licencia: la API de pago/gratuita de
The Odds API (https://the-odds-api.com). Se activa solo si existe el secreto de GitHub ODDS_API_KEY; sin él no hace nada
y el resto del programa funciona igual (usa el 1X2 de football-data y las cuotas de SureBet).

Qué trae (según lo que Pinnacle publique para ese partido en esa API):
    · 1X2, más/menos de goles (línea principal y alternas), hándicap asiático, ambos anotan, apuesta sin empate,
    · más/menos de córners y de tarjetas (mercados alternos).
Un mercado que la API no entregue simplemente no aparece: nunca se inventa una cuota.

Cuidado con los créditos: cada petición gasta créditos del plan (mercados × regiones). Por eso:
    · se consulta solo cada «intervalo_min» minutos y solo las ligas que tienen partidos próximos (la lista de deportes no gasta créditos),
    · los mercados extra (por partido) solo se piden para partidos cercanos y si quedan más créditos que «reserva_extra»,
    · se guarda en data/pinnacle_cuotas.json lo último leído y los créditos restantes que informa la API.
Un fallo aquí nunca detiene el análisis.
"""
import os
import re
import time
import unicodedata
from datetime import datetime, timezone

import requests

from config import BASE_DIR
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "pinnacle_cuotas.json")
BASE = "https://api.the-odds-api.com/v4"
UA = "ScoutApuestas/2.0 (+https://github.com/aaron9191-oss/scout-apuestas)"

# liga del programa (código ESPN) -> clave de deporte de The Odds API. Solo se usan las que la API declare activas hoy.
DEPORTES = {
    "eng.1": "soccer_epl", "eng.2": "soccer_efl_champ", "esp.1": "soccer_spain_la_liga", "esp.2": "soccer_spain_segunda_division",
    "ger.1": "soccer_germany_bundesliga", "ita.1": "soccer_italy_serie_a", "fra.1": "soccer_france_ligue_one",
    "ned.1": "soccer_netherlands_eredivisie", "por.1": "soccer_portugal_primeira_liga",
    "uefa.champions": "soccer_uefa_champs_league", "uefa.europa": "soccer_uefa_europa_league",
    "mex.1": "soccer_mexico_ligamx", "arg.1": "soccer_argentina_primera_division", "bra.1": "soccer_brazil_campeonato",
    "usa.1": "soccer_usa_mls",
}
PRINCIPALES = "h2h,totals,spreads"
EXTRAS = ["btts", "draw_no_bet", "alternate_totals", "alternate_spreads", "alternate_totals_corners", "alternate_totals_cards"]

DEFECTO = {
    "activo": True,
    "token_env": "ODDS_API_KEY",
    "casa": "pinnacle",
    "region": "eu",
    "intervalo_min": 240,          # no volver a consultar antes de este tiempo (cuida los créditos)
    "horas_extra": 36,             # mercados extra (btts, alternos, córners, tarjetas) solo para partidos que empiezan dentro de este plazo
    "max_eventos_extra": 24,
    "reserva_extra": 1500,         # no pedir extras si quedan menos créditos que esto
    "reserva_minima": 25,          # con menos créditos que esto no se consulta nada
    "pausa_s": 0.4,
}

_RUIDO = {"fc", "cf", "afc", "sc", "ac", "as", "cd", "sd", "ud", "club", "de", "del", "la", "el", "the", "fk", "sk", "if", "bk", "ssc", "us", "rc", "real"}


def _toks(nombre):
    s = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode().lower()
    return {t for t in re.findall(r"[a-z0-9]+", s) if t not in _RUIDO and len(t) > 1}


def _sim(a, b):
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / min(len(a), len(b)) if inter else 0.0


def _ms(iso):
    try:
        return int(datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def parsear(ev, casa="pinnacle"):
    """Convierte un evento de la API en un dict compacto con las cuotas de la casa pedida (o None si no hay)."""
    bk = next((b for b in ev.get("bookmakers") or [] if b.get("key") == casa), None)
    if not bk:
        return None
    home, away = ev.get("home_team"), ev.get("away_team")
    out = {"h2h": None, "totales": {}, "ah": {}, "btts": None, "dnb": None, "corners": {}, "tarjetas": {}, "act": 0}
    for mk in bk.get("markets") or []:
        k, outs = mk.get("key"), mk.get("outcomes") or []
        out["act"] = max(out["act"], _ms(mk.get("last_update")) or 0)
        try:
            if k == "h2h":
                d = {o["name"]: float(o["price"]) for o in outs}
                if home in d and away in d and "Draw" in d:
                    out["h2h"] = {"local": d[home], "empate": d["Draw"], "visitante": d[away]}
            elif k == "draw_no_bet":
                d = {o["name"]: float(o["price"]) for o in outs}
                if home in d and away in d:
                    out["dnb"] = {"local": d[home], "visitante": d[away]}
            elif k == "btts":
                d = {o["name"].lower(): float(o["price"]) for o in outs}
                if "yes" in d and "no" in d:
                    out["btts"] = {"si": d["yes"], "no": d["no"]}
            elif k in ("totals", "alternate_totals", "alternate_totals_corners", "alternate_totals_cards", "totals_corners", "totals_cards"):
                dst = out["corners"] if "corners" in k else (out["tarjetas"] if "cards" in k else out["totales"])
                for o in outs:
                    L = o.get("point")
                    if L is None:
                        continue
                    lado = {"over": "mas", "under": "menos"}.get(str(o.get("name")).lower())
                    if lado:
                        dst.setdefault(f"{float(L):g}", {})[lado] = float(o["price"])
            elif k in ("spreads", "alternate_spreads"):
                for o in outs:
                    if o.get("point") is None:
                        continue
                    if o.get("name") == home:
                        out["ah"].setdefault(f"{float(o['point']):g}", {})["loc"] = float(o["price"])
                    elif o.get("name") == away:
                        out["ah"].setdefault(f"{-float(o['point']):g}", {})["vis"] = float(o["price"])
        except (KeyError, TypeError, ValueError):
            continue
    # solo se conservan las líneas con los dos lados
    for g, par in (("totales", ("mas", "menos")), ("corners", ("mas", "menos")), ("tarjetas", ("mas", "menos")), ("ah", ("loc", "vis"))):
        out[g] = {L: v for L, v in out[g].items() if all(x in v for x in par)}
    return out if (out["h2h"] or out["totales"] or out["ah"] or out["btts"] or out["corners"] or out["tarjetas"] or out["dnb"]) else None


class Pinnacle:
    def __init__(self, cfg, log):
        self.c = {**DEFECTO, **(cfg.get("pinnacle_cuotas") or {})}
        self.log = log
        self.key = os.environ.get(self.c["token_env"], "").strip()
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "application/json"})
        self.d = cargar_json(RUTA, None) or {}
        self.d.setdefault("eventos", {})
        self.d.setdefault("no_sop", [])
        self.llamadas = 0
        self.apagado = ""

    @property
    def activo(self):
        return bool(self.c.get("activo", True)) and bool(self.key)

    # ------------------------------------------------------------------ HTTP
    def _get(self, ruta, params=None):
        q = dict(params or {})
        q["apiKey"] = self.key
        for intento in range(2):
            try:
                r = self.s.get(BASE + ruta, params=q, timeout=40)
            except requests.RequestException as exc:
                self.log.warning("The Odds API %s: %s", ruta, exc)
                return None, 0
            rest = r.headers.get("x-requests-remaining")
            if rest is not None:
                try:
                    self.d["restantes"] = int(float(rest))
                    self.d["usadas"] = int(float(r.headers.get("x-requests-used", 0)))
                except ValueError:
                    pass
            self.llamadas += 1
            if r.status_code == 429 and intento == 0:
                time.sleep(2.5)
                continue
            if r.status_code in (401, 403):
                self.apagado = f"clave rechazada (HTTP {r.status_code})"
                self.log.error("The Odds API rechazó la clave (HTTP %s): revisa el secreto ODDS_API_KEY", r.status_code)
                return None, r.status_code
            if r.status_code != 200:
                self.log.warning("The Odds API %s -> HTTP %s %s", ruta, r.status_code, r.text[:160].replace("\n", " "))
                return None, r.status_code
            try:
                return r.json(), 200
            except ValueError:
                return None, 0
        return None, 429

    def _quedan(self, minimo):
        r = self.d.get("restantes")
        return r is None or r >= minimo

    # ------------------------------------------------------------------ descarga
    def refrescar(self, partidos):
        ahora = int(time.time() * 1000)
        if ahora - int(self.d.get("ts", 0)) < float(self.c["intervalo_min"]) * 60000:
            self.log.info("Pinnacle (The Odds API): lectura reciente (hace %d min), se reutiliza", (ahora - int(self.d.get("ts", 0))) // 60000)
            return False
        ligas = {}
        for m in partidos:
            lg = m.get("liga_codigo")
            if lg in DEPORTES and not str(m.get("id", "")).startswith("demo"):
                ligas.setdefault(lg, []).append(m)
        if not ligas:
            return False
        activos, st = self._get("/sports", {"all": "false"})
        claves = {x.get("key") for x in (activos or []) if isinstance(x, dict)}
        if st != 200:
            return False
        nuevos = 0
        for lg, ms in ligas.items():
            sk = DEPORTES[lg]
            if sk not in claves:
                self.log.info("Pinnacle: %s no está activa en The Odds API hoy", sk)
                continue
            if not self._quedan(int(self.c["reserva_minima"])):
                self.log.warning("Pinnacle: quedan pocos créditos (%s); se detiene la lectura", self.d.get("restantes"))
                break
            lista, st = self._get(f"/sports/{sk}/odds", {"regions": self.c["region"], "markets": PRINCIPALES, "bookmakers": self.c["casa"],
                                                          "oddsFormat": "decimal", "dateFormat": "iso"})
            if self.apagado:
                break
            for ev in lista or []:
                p = parsear(ev, self.c["casa"])
                if not p:
                    continue
                e = self.d["eventos"].setdefault(ev["id"], {})
                e.update({"sk": sk, "t": _ms(ev.get("commence_time")), "home": ev.get("home_team"), "away": ev.get("away_team"), "lg": lg})
                for g in ("h2h", "act"):
                    e[g] = p[g]
                for g in ("totales", "ah"):
                    e[g] = {**(e.get(g) or {}), **p[g]}
                nuevos += 1
            time.sleep(float(self.c["pausa_s"]))
        self.d["ts"] = ahora
        self._extras(ligas, ahora)
        self.log.info("Pinnacle (The Odds API): %d eventos con cuotas, %d peticiones, créditos restantes %s", nuevos, self.llamadas, self.d.get("restantes", "?"))
        return True

    def _extras(self, ligas, ahora):
        """Mercados por partido (ambos anotan, líneas alternas, córners, tarjetas) para los partidos más cercanos."""
        if self.apagado or not self._quedan(int(self.c["reserva_extra"])):
            if not self.apagado:
                self.log.info("Pinnacle: créditos restantes (%s) por debajo de la reserva; solo se leen los mercados principales", self.d.get("restantes"))
            return
        lim = ahora + float(self.c["horas_extra"]) * 3600000
        cand = sorted((e["t"], i) for i, e in self.d["eventos"].items() if e.get("t") and ahora - 3600000 < e["t"] <= lim and e.get("lg") in ligas)
        for _, i in cand[: int(self.c["max_eventos_extra"])]:
            e = self.d["eventos"][i]
            if not self._quedan(int(self.c["reserva_extra"])) or self.apagado:
                break
            mk = [x for x in EXTRAS if x not in self.d["no_sop"]]
            ev, st = self._get(f"/sports/{e['sk']}/events/{i}/odds", {"regions": self.c["region"], "markets": ",".join(mk), "bookmakers": self.c["casa"],
                                                                      "oddsFormat": "decimal", "dateFormat": "iso"})
            if st == 422 and len(mk) > 1:       # algún mercado no existe para este deporte: se prueba uno por uno y se recuerda cuáles no sirven
                ev = None
                for x in mk:
                    r, s2 = self._get(f"/sports/{e['sk']}/events/{i}/odds", {"regions": self.c["region"], "markets": x, "bookmakers": self.c["casa"],
                                                                             "oddsFormat": "decimal", "dateFormat": "iso"})
                    if s2 == 422:
                        self.d["no_sop"].append(x)
                    elif r:
                        p = parsear(r, self.c["casa"])
                        if p:
                            self._fusionar(e, p)
                    time.sleep(float(self.c["pausa_s"]))
                continue
            if ev:
                p = parsear(ev, self.c["casa"])
                if p:
                    self._fusionar(e, p)
            time.sleep(float(self.c["pausa_s"]))

    @staticmethod
    def _fusionar(e, p):
        for g in ("totales", "ah", "corners", "tarjetas"):
            if p[g]:
                e[g] = {**(e.get(g) or {}), **p[g]}
        for g in ("btts", "dnb"):
            if p[g]:
                e[g] = p[g]
        if p["h2h"] and not e.get("h2h"):
            e["h2h"] = p["h2h"]
        e["act"] = max(e.get("act") or 0, p["act"] or 0)

    # ------------------------------------------------------------------ enlace con los partidos del scout
    def enlazar(self, partidos):
        ahora = int(time.time() * 1000)
        vivos = {i: e for i, e in self.d["eventos"].items() if (e.get("t") or 0) > ahora - 6 * 3600000}
        idx = [(_toks(e["home"]), _toks(e["away"]), e) for e in vivos.values()]
        n = 0
        for m in partidos:
            ini = _ms(m.get("kickoff_utc"))
            tl, tv = _toks(m["local"]["nombre"]), _toks(m["visitante"]["nombre"])
            mejor = None
            for a, b, e in idx:
                if _sim(tl, a) >= 0.5 and _sim(tv, b) >= 0.5 and (ini is None or e.get("t") is None or abs(e["t"] - ini) <= 3 * 3600000):
                    mejor = e
                    break
            if not mejor:
                continue
            pin = {k: mejor.get(k) for k in ("h2h", "totales", "ah", "btts", "dnb", "corners", "tarjetas")}
            pin["act"] = mejor.get("act")
            pin["fuente"] = "Pinnacle"
            m["pin_mk"] = pin
            n += 1
            h = pin.get("h2h")
            if h and not m.get("pinnacle_1x2"):
                m["pinnacle_1x2"] = dict(h)
            t = (pin.get("totales") or {}).get("2.5")
            if t:    # la línea principal de goles con la cuota de Pinnacle sustituye al promedio de casas
                fx = dict(m.get("fd_mkt") or {})
                fx["total"] = {"linea": 2.5, "mas": t["mas"], "menos": t["menos"], "mas_max": t["mas"], "menos_max": t["menos"], "fuente": "Pinnacle"}
                m["fd_mkt"] = fx
        return n

    def guardar(self):
        ahora = int(time.time() * 1000)
        self.d["eventos"] = {i: e for i, e in self.d["eventos"].items() if (e.get("t") or 0) > ahora - 24 * 3600000}
        self.d["no_sop"] = sorted(set(self.d["no_sop"]))
        guardar_json_atomico(RUTA, self.d)


def enriquecer(cfg, log, partidos):
    """Punto de entrada: lee (si toca) y deja m['pin_mk'] en cada partido que Pinnacle publique. Devuelve un resumen o None."""
    try:
        p = Pinnacle(cfg, log)
        if not p.key:
            log.info("Pinnacle (The Odds API): sin secreto ODDS_API_KEY; se usan el 1X2 de football-data y las cuotas de SureBet")
            return None
        if not p.activo:
            return None
        p.refrescar(partidos)
        n = p.enlazar(partidos)
        p.guardar()
        return {"enlazados": n, "restantes": p.d.get("restantes"), "apagado": p.apagado or None}
    except Exception:  # noqa: BLE001
        log.exception("Pinnacle (The Odds API) falló; el análisis sigue sin esas cuotas")
        return None
