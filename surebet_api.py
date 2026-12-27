"""
surebet_api.py
--------------
Conector con la API OFICIAL de SureBet.com (https://es.surebet.com/wiki/api_documentation).

Qué hace:
  1. Descarga las valuebets vigentes (JSON, token en la cabecera Authorization; nunca en el código) en VARIAS
     pasadas, cada una con un grupo distinto de casas como referencia para la probabilidad justa:
        · "peru"   = casas de Perú + casas "sharp" (Pinnacle, Betcris, AsianOdds, Betfair…): lo más útil para apostar en Perú.
        · "mundo"  = las casas grandes de Europa/LatAm.
        · "amplia" = 40 casas: referencia más ajustada, menos falsos positivos.
     Una valuebet que aparece en 2 o 3 pasadas está "confirmada" por referencias distintas (señal de calidad).
  2. Guarda cada una en data/valuebets_surebet.json con la cuota/probabilidad de la PRIMERA vez que se vio y de la ÚLTIMA
     (la última antes de empezar = cierre aproximado) y calcula el CLV (¿se movió el mercado hacia ella?).
  3. Exporta los datos compactos que usa el explorador de la página (filtros por casa, deporte, mercado…).
  4. Enlaza con los partidos del scout (por nombre de equipos y hora).

Token: variable SUREBET_API_TOKEN (secreto de GitHub). Sin ella se usa el token de PRUEBA que SureBet publica en su propia
página (valuebets con sobrevaloración de 0 % a 5 %, 1 min de retraso). Se respeta el máximo de 2 peticiones por segundo.
Un fallo aquí nunca detiene el análisis.
"""
import json
import math
import os
import re
import time
import unicodedata
from datetime import datetime

import requests
from urllib.parse import quote, urlencode

from contexto_valuebets import veredicto

from config import BASE_DIR
from storage_and_logger import cargar_json

URL = "https://api.apostasseguras.com/request"
RUTA = os.path.join(BASE_DIR, "data", "valuebets_surebet.json")
TOKEN_PRUEBA = "57cd1f13-fd58-4556-a5b9-05f2bcc2eab5"  # publicado por SureBet en https://es.surebet.com/site/xml
UA = "ScoutApuestas/2.0 (+https://github.com/aaron9191-oss/scout-apuestas)"
MUESTRA_MINIMA = 100  # CLV con menos cierres que esto es ruido

SHARPS = ["pinnaclesports", "betcris", "asianodds88", "betinasia", "sbobet", "bookmaker", "betfair"]
PERU = ["apuestatotal", "bet4", "betwarrior", "rushbet_pe", "jokerbet", "totogaming", "retabet_pe"]  # casas del usuario (Totogaming = clon de Betara)
GRANDES = ["pinnaclesports", "bet365", "betano", "betsson", "1xbet", "apuestatotal", "betwarrior", "22bet", "bwin", "betfair",
           "codere", "caliente", "melbet"]
AMPLIA = list(dict.fromkeys(SHARPS + PERU + GRANDES + [
    "betfair_es", "betanopt", "betsson_es", "rushbet_co", "bet777_es", "betway", "888sport", "betclic", "betvictor", "betfred",
    "marathonbet", "10bet", "bet105", "betonline", "bovada_us", "boylesports", "cloudbet", "unibet_fr", "unibet_au", "marathonbet_it"]))
EXTRA = ["teapuesto", "stake_pe", "1win", "betsafe", "rivalo"]  # casas adicionales (pasada propia)

DEPORTES = {"Football": "Fútbol", "Basketball": "Baloncesto", "Tennis": "Tenis", "Hockey": "Hockey", "Volleyball": "Voleibol",
            "Handball": "Balonmano", "TableTennis": "Tenis de mesa", "AmericanFootball": "Fútbol americano"}

NOMBRES = {
    "pinnaclesports": "Pinnacle", "betfair": "Betfair Exchange", "betfair_es": "Betfair (ES)", "bet365": "bet365", "betano": "Betano",
    "betanopt": "Betano (PT)", "betsson": "Betsson", "betsson_es": "Betsson (ES)", "1xbet": "1xBet", "22bet": "22Bet", "bwin": "bwin",
    "apuestatotal": "Apuesta Total (PE)", "betwarrior": "BetWarrior (PE)", "bet4": "Bet4 (PE)", "rushbet_pe": "Rushbet (PE)",
    "rushbet_co": "Rushbet (CO)", "caliente": "Caliente (MX)", "codere": "Codere", "melbet": "MelBet", "sbobet": "SBOBet",
    "asianodds88": "AsianOdds", "betcris": "Betcris", "betinasia": "BetInAsia", "bookmaker": "BookMaker", "betway": "Betway",
    "888sport": "888sport", "betclic": "Betclic", "betvictor": "BetVictor", "betfred": "Betfred", "marathonbet": "Marathonbet",
    "10bet": "10Bet", "bet105": "Bet105", "betonline": "BetOnline", "bovada_us": "Bovada (US)", "boylesports": "BoyleSports",
    "cloudbet": "Cloudbet", "unibet_fr": "Unibet (FR)", "unibet_au": "Unibet (AU)", "marathonbet_it": "Marathonbet (IT)",
    "bet777_es": "Bet777 (ES)", "jokerbet": "Jokerbet", "teapuesto": "TeApuesto", "coolbet": "Coolbet", "stake_pe": "Stake (PE)",
    "1win": "1win", "retabet_pe": "Retabet (PE)", "betsafe": "Betsafe", "rivalo": "Rivalo", "totogaming": "Betara (vía Totogaming)",
}

DEFECTO = {
    "activo": True,
    "token_env": "SUREBET_API_TOKEN",
    "deportes": list(DEPORTES),
    "pasadas": [
        {"nombre": "peru", "casas": SHARPS + PERU + ["betano", "betsson", "bet365", "1xbet", "22bet", "codere", "caliente", "melbet"], "min_group_size": 2},
        # pasada de casas "sharp" sola: el token de prueba de SureBet no admite las casas de Perú ni las grandes (HTTP 403), pero sí a Pinnacle,
        # Betfair, SBOBet y BetInAsia. Con ella siguen llegando las cuotas de Pinnacle aunque las otras pasadas se rechacen.
        {"nombre": "sharps", "casas": SHARPS, "min_group_size": 2},
        {"nombre": "mundo", "casas": GRANDES, "min_group_size": 3},
        {"nombre": "amplia", "casas": AMPLIA, "min_group_size": 3},
        # pasada propia para TUS casas: en las pasadas grandes la API devuelve un tope de resultados y las casas blandas (p. ej. Jokerbet)
        # quedan fuera. No cuenta como una referencia más (no infla el consenso): solo asegura que sus valuebets aparezcan.
        {"nombre": "tus_casas", "casas": PERU, "min_group_size": 2, "cuenta": False},
        {"nombre": "extra_casas", "casas": EXTRA, "min_group_size": 2, "cuenta": False},
    ],
    "limite": 100,
    "max_paginas": 25,
    "segundos_entre_llamadas": 0.8,
    "max_registros": 9000,        # historial máximo guardado
    "dias_conservar_cerrados": 30,
    "enlazar_max_por_partido": 6,
    "max_web": 4000,              # máximo de valuebets que se envían al explorador
}

VARIEDAD = {"goal": "Goles", "corner": "Córners", "card (booking)": "Tarjetas", "shot": "Remates", "shot on target": "Remates a puerta",
            "penalty": "Penales", "foul": "Faltas", "qualify": "Clasifica", "offside": "Fuera de juego", "throw-in": "Saques de banda",
            "point": "Puntos", "set": "Sets", "game": "Juegos", "rebound": "Rebotes", "assist": "Asistencias", "three point": "Triples",
            "goal assist": "Goles+asist.", "assist rebound": "Asist.+rebotes", "point assist": "Puntos+asist.", "face off": "Face-offs",
            "scored free throw": "Tiros libres", "period": "Periodos",
            "card (second_yellow_is_yellow_and_red_card)": "Tarjetas (2.ª amarilla = roja)", "card (red)": "Tarjetas rojas", "card (yellow)": "Tarjetas amarillas",
            "card": "Tarjetas", "steal": "Robos", "block": "Tapones", "turnover": "Pérdidas", "save": "Paradas", "ace": "Aces", "double fault": "Dobles faltas"}
BASE = {"overall": "", "home": "local", "away": "visita", "both": "ambos"}
TIPO = {"win1": "Gana local", "win2": "Gana visita", "draw": "Empate", "win1RetX": "Local (empate no apuesta)",
        "win2RetX": "Visita (empate no apuesta)", "winOnly1": "Gana local", "winOnly2": "Gana visita",
        "yes": "Sí", "no": "No", "win1X": "Local o empate (1X)", "winX2": "Empate o visita (X2)", "win12": "Local o visita (12)",
        "_1x": "Local o empate (1X)", "_x2": "Empate o visita (X2)", "_12": "Local o visita (12)", "ehx": "Hándicap europeo empate"}
PRINCIPALES = {"win1", "win2", "draw", "over", "under", "win1RetX", "win2RetX", "win1X", "winX2", "win12", "ah1", "ah2",
               "winOnly1", "winOnly2", "_1x", "_x2", "_12"}
PERIODOS = {"period1": "1.er periodo", "period2": "2.º periodo", "period3": "3.er periodo", "period4": "4.º periodo", "half1": "1.ª mitad",
            "half2": "2.ª mitad", "overtime": "incl. prórroga", "shootout": "tanda/shootout", "set1": "1.er set", "set2": "2.º set",
            "HalfWithMost": "mitad con más"}


def _periodo(p):
    if p in (None, "", "regularTime"):
        return ""
    if p in PERIODOS:
        return PERIODOS[p]
    return f"minutos {p.replace('To', '–').replace('Min', '')}" if "To" in p else p


def _vari(v):
    """Nombre de la variedad; si no está traducida, se limpia el texto técnico."""
    if v in VARIEDAD:
        return VARIEDAD[v]
    if (v or "").startswith("card"):
        return "Tarjetas (variante)"
    return (v or "").replace("_", " ").replace("(", "").replace(")", "").strip().capitalize()


def etiqueta(tipo):
    """Texto legible del mercado a partir del objeto 'type' de la API."""
    t = tipo.get("type", "")
    cond = tipo.get("condition")
    if t in ("over", "under"):
        nom = ("Más de " if t == "over" else "Menos de ") + str(cond if cond is not None else "")
    elif t in ("ah1", "ah2"):
        nom = ("Hándicap local " if t == "ah1" else "Hándicap visita ") + str(cond if cond is not None else "")
    elif t in ("eh1", "eh2"):
        nom = ("Hándicap europeo local " if t == "eh1" else "Hándicap europeo visita ") + str(cond if cond is not None else "")
    else:
        nom = TIPO.get(t, t)
        if cond not in (None, ""):
            nom += f" ({cond})"
    var = tipo.get("variety", "")
    partes = [_vari(var), BASE.get(tipo.get("base"), tipo.get("base", "")), nom, _periodo(tipo.get("period"))]
    g = tipo.get("game", "regular")
    if g not in (None, "", "regular"):
        partes.append(g.replace("regularTime", "").strip())
    if tipo.get("no"):
        partes.append("(no ocurre)")
    return " · ".join(p for p in partes if p)


def es_principal(tipo):
    if tipo.get("back", True) is False or tipo.get("game", "regular") not in (None, "", "regular"):
        return False
    if tipo.get("base") not in (None, "overall") or tipo.get("type") not in PRINCIPALES:
        return False
    var, per = tipo.get("variety"), tipo.get("period")
    if var in ("goal", "point"):
        return per in (None, "regularTime", "overtime")
    if var in ("set", "game"):
        return per in (None, "regularTime")
    return False


def efectiva(cuota, comision):
    """Cuota neta tras la comisión de la casa (exchanges como Betfair cobran un % sobre la ganancia)."""
    return 1 + (cuota - 1) * (1 - (comision or 0))


def nombre_casa(c):
    if c in NOMBRES:
        return NOMBRES[c]
    m = re.match(r"^(.*?)(?:_([a-z]{2}))?$", c)
    base = (m.group(1) if m else c).replace("_", " ").title()
    return f"{base} ({m.group(2).upper()})" if m and m.group(2) else base


def puntos_calidad(e):
    """Puntuación 0–9 de FIABILIDAD de la señal (no de rentabilidad). Criterios explicados en la pestaña Metodología."""
    g = e.get("grupo", 0)
    p = 3 if g >= 100 else 2 if g >= 50 else 1 if g >= 20 else 0
    p += {3: 2, 2: 1}.get(min(e.get("consenso", 1), 3), 0)
    p += 2 if e.get("principal") else 0
    p += 1 if e["cuota_ult"] <= 6 else 0
    p += 1 if e["prob_ult"] >= 0.15 else 0
    return p


# Reescrituras de enlace a los dominios que usa el usuario (verificadas donde se indica):
#  - Jokerbet: la fuente lee jokerbet.es; el usuario juega en jokerbet.pe (misma ruta /apuestas-deportivas.html).
#  - Betara es un clon de Totogaming: la ruta /sport/event-details/... de sport.totogaming.am abre el mismo partido en betara.com/es/sport/...
#    (verificado abriendo un evento real). Gana Express es otro clon, pero la fuente no lo trae.
#  - Pinnacle: la fuente da pinnacle888.com/en/standard/...; el usuario usa www.pinnacle.com (/en/<deporte>/<liga>/<partido>/<id>/).
#    No se pudo abrir pinnacle.com desde el entorno de pruebas: el formato es el público de Pinnacle; si falla se puede cambiar el dominio en la página.
#  - pinnacle.pe NO se usa: redirige por una cadena de afiliados a un sitio no verificado.
HOST_USUARIO = {"jokerbet": {"www.jokerbet.es": "www.jokerbet.pe", "jokerbet.es": "www.jokerbet.pe"}}
NOTAS_CASA = {"jokerbet": "La fuente lee las cuotas de jokerbet.es (España). En jokerbet.pe pueden diferir: confirma la cuota antes de apostar.",
              "totogaming": "Betara y Totogaming comparten plataforma y partidos; la fuente lee las cuotas de Totogaming. En betara.com pueden diferir: confirma la cuota antes de apostar.",
              "pinnaclesports": "El enlace abre pinnacle.com. Si usas otro dominio de Pinnacle, cámbialo en «Dominio de mis casas»."}


def _reescribir(bk, url):
    if bk == "pinnaclesports":
        m = re.match(r"^https://(?:www\.)?pinnacle888\.com/(?:en|es)/(?:standard/)?(.+?)/?$", url)
        if m:
            return "https://www.pinnacle.com/en/" + m.group(1) + "/"
    elif bk == "totogaming":
        if url.startswith("https://sport.totogaming.am/sport/"):
            return "https://betara.com/es/sport/" + url[len("https://sport.totogaming.am/sport/"):]
    return url


_TRACK = re.compile(r"^(btag|bt|affcode|aff\w*|utm_\w+|pid|bid|ref\w*|tag|partner|clickid|cid|wm|sub\d*|campaign\w*)$", re.I)
_TRACK_FRAG = re.compile(r"[?&](?:a|aff\w*|btag|utm_\w+)=[^#&]*", re.I)


def enlace_evento(r):
    """URL directa al evento en la casa, a partir de preferred_nav de la API. Se quitan los parámetros de afiliado/seguimiento
    y solo se aceptan http/https. Devuelve "" si no hay enlace utilizable."""
    try:
        nav = r.get("preferred_nav") or {}
        enl = (nav.get("links") or [None])[0]["link"]
        if str(enl.get("method", "GET")).upper() != "GET":
            return ""
        url, params = str(enl.get("url") or ""), [p for p in (enl.get("params") or []) if isinstance(p, (list, tuple)) and len(p) == 2]
    except (AttributeError, IndexError, KeyError, TypeError):
        return ""
    for k, v in params:  # redirector de afiliados: nos quedamos con la página de destino
        if str(k).lower() == "redirecturl" and str(v).startswith(("http://", "https://")):
            url, params = str(v), []
            break
    if not url.startswith(("https://", "http://")):
        return ""
    base, sep, frag = url.partition("#")
    if str(r.get("bk")) == "pinnaclesports":
        frag = ""                                   # el "#all?a=…" de Pinnacle888 lleva código de afiliado
        url = base
    url = _reescribir(str(r.get("bk")), url)
    for viejo, nuevo in (HOST_USUARIO.get(str(r.get("bk")), {})).items():
        if url.startswith("https://" + viejo + "/"):
            url = "https://" + nuevo + url[len("https://" + viejo):]
            break
    base, sep, frag = url.partition("#")
    frag = _TRACK_FRAG.sub("", frag).split("#")[0] if "?" in frag else frag
    util = [(k, v) for k, v in params if not _TRACK.match(str(k))]
    if util:
        base += ("&" if "?" in base else "?") + urlencode(util, quote_via=quote)
    return base + (sep + frag if frag else "")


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
        self.datos = cargar_json(RUTA, None) or {"version": 2, "apuestas": {}, "ultima": {}}
        self._ctx_lista, self._ctx_web, self._ctx_total = [], [], 0
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {self.token}", "User-Agent": UA, "Accept": "application/json"})

    @property
    def activo(self):
        return bool(self.c.get("activo", True))

    # ------------------------------------------------------------------ descarga
    def _pasada(self, pas):
        params = {"product": "valuebets", "source": "|".join(pas["casas"]), "sport": "|".join(self.c["deportes"]),
                  "limit": int(self.c["limite"]), "min_group_size": int(pas.get("min_group_size", 3)), "oddsFormat": "eu"}
        registros, cursor = [], None
        for _ in range(int(self.c["max_paginas"])):
            q = dict(params)
            if cursor:
                q["cursor"] = cursor
            d = None
            for intento in range(3):
                try:
                    r = self.s.get(URL, params=q, timeout=45)
                    if r.status_code == 429:
                        time.sleep(2.5 * (intento + 1))
                        continue
                    if r.status_code in (401, 403):
                        self.log.error("SureBet API rechazó la pasada '%s' (HTTP %s): token, casa o deporte no válidos", pas["nombre"], r.status_code)
                        return registros, False
                    r.raise_for_status()
                    d = r.json()
                    break
                except (requests.RequestException, ValueError) as exc:
                    self.log.warning("SureBet API (%s) intento %d: %s", pas["nombre"], intento + 1, exc)
                    time.sleep(1.5)
            if not d:
                return registros, bool(registros)
            lote = d.get("records") or []
            registros += lote
            if not d.get("can_forward") or not lote:
                break
            u = lote[-1]
            cursor = f"{u.get('sort_by')}:{u.get('id')}"
            time.sleep(float(self.c["segundos_entre_llamadas"]))
        return registros, True

    def descargar(self):
        """Devuelve {nombre_pasada: [registros]} solo de las pasadas que respondieron bien."""
        out = {}
        for pas in self.c["pasadas"]:
            regs, ok = self._pasada(pas)
            if ok and regs:
                out[pas["nombre"]] = regs
            self.log.info("SureBet pasada '%s': %d valuebets%s", pas["nombre"], len(regs), "" if ok else " (incompleta)")
            time.sleep(float(self.c["segundos_entre_llamadas"]))
        return out

    # ------------------------------------------------------------------ historial y CLV
    def registrar(self, por_pasada):
        ahora = int(time.time() * 1000)
        ap = self.datos["apuestas"]
        fusion = {}
        for nombre, regs in por_pasada.items():
            for r in regs:
                try:
                    odds, p, ov, inicio = float(r["value"]), float(r["probability"]), float(r["overvalue"]), int(r["time"])
                except (KeyError, TypeError, ValueError):
                    continue
                if p <= 0 or ov <= 0 or odds <= 1 or inicio < ahora:  # 0 = aún no calculado
                    continue
                if (r.get("type") or {}).get("back") is False:  # apuestas "lay" (en contra): otra fórmula de pago, se excluyen
                    continue
                k = _clave(r)
                cur = fusion.get(k)
                if cur is None:
                    fusion[k] = [r, {nombre}]
                else:
                    cur[1].add(nombre)
                    if int(r.get("similar_size") or 0) > int(cur[0].get("similar_size") or 0):
                        cur[0] = r
        nuevas = 0
        for k, (r, pasadas) in fusion.items():
            odds, p, inicio = float(r["value"]), float(r["probability"]), int(r["time"])
            com = float(r.get("commission") or 0)
            e = ap.get(k)
            if e is None:
                tipo = r.get("type", {})
                e = ap[k] = {
                    "local": (r.get("teams") or ["", ""])[0], "visita": (r.get("teams") or ["", ""])[-1], "torneo": r.get("tournament", ""),
                    "casa": r.get("bk"), "deporte": r.get("sport_id"), "inicio_ms": inicio, "mercado": etiqueta(tipo),
                    "variedad": _vari(tipo.get("variety", "")), "principal": es_principal(tipo), "com": com,
                    "visto_ms": ahora, "cuota_alerta": odds, "prob_alerta": p, "ev_alerta_pct": round((p * efectiva(odds, com) - 1) * 100, 2),
                    "n_obs": 0, "grupo": 0}
                if e["deporte"] == "AmericanFootball":
                    e["mercado"], e["variedad"] = e["mercado"].replace("Goles", "Puntos"), e["variedad"].replace("Goles", "Puntos")
                nuevas += 1
            tp = r.get("type") or {}
            e.update({"tc": tp.get("type"), "cd": tp.get("condition"), "bs": tp.get("base"), "pe": tp.get("period"), "gm": tp.get("game"),
                      "vr": tp.get("variety")})
            e.update({"ult_ms": ahora, "cuota_ult": odds, "prob_ult": p, "grupo": int(r.get("similar_size") or 0),
                      "consenso": max(1, len(pasadas - self._sin_cuenta())), "pasadas": sorted(pasadas)})
            e["n_obs"] += 1
            lk = enlace_evento(r)
            if lk:
                e["lk"] = lk
        self.datos["ultima"] = {"ms": ahora, "leidas": sum(len(v) for v in por_pasada.values()), "validas": len(fusion), "nuevas": nuevas,
                                "pasadas": len(set(por_pasada) - self._sin_cuenta()), "pasadas_config": len(self.c["pasadas"]) - len(self._sin_cuenta()), "modo_prueba": self.modo_prueba}
        self._podar(ahora)
        return nuevas

    def _sin_cuenta(self):
        return {p["nombre"] for p in self.c["pasadas"] if p.get("cuenta") is False}

    def _podar(self, ahora):
        ap = self.datos["apuestas"]
        for e in ap.values():  # el enlace solo sirve antes del partido: no se arrastra en el historial
            if e["inicio_ms"] < ahora:
                e.pop("lk", None)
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
        fiables = [e for e in cerrados if e["inicio_ms"] - e.get("ult_ms", 0) <= 100 * 60000 and e["ult_ms"] > e["visto_ms"]]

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
              "confirmadas": resumen([e for e in fiables if e.get("consenso", 1) >= 2]),
              "por_casa": {}, "muestra_minima": MUESTRA_MINIMA, "ultima": self.datos.get("ultima", {}),
              "modo_prueba": self.modo_prueba}
        st["por_contexto"] = {}
        for cod, nom in (("F", "Contexto a favor"), ("N", "Contexto neutro"), ("C", "Contexto en contra"), ("-", "Sin datos de contexto")):
            r = resumen([e for e in fiables if (e.get("cv") or "-") == cod])
            if r["n"]:
                st["por_contexto"][nom] = r
        for c in sorted({e["casa"] for e in fiables}):
            r = resumen([e for e in fiables if e["casa"] == c])
            if r["n"] >= 5:
                st["por_casa"][nombre_casa(c)] = r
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
        """Valuebets vistas en la ÚLTIMA lectura y que aún no empezaron."""
        ahora = int(time.time() * 1000)
        ref = (self.datos.get("ultima") or {}).get("ms", 0) - 1000
        lista = [e for e in self.datos["apuestas"].values() if e["inicio_ms"] > ahora and e.get("ult_ms", 0) >= ref
                 and (e["principal"] or not solo_principales)]
        lista.sort(key=lambda e: (not e["principal"], -(e["prob_ult"] * efectiva(e["cuota_ult"], e.get("com")))))
        return lista[:maximo]

    def para_web(self):
        """Datos compactos para el explorador de la página (se incrustan en el HTML y se guardan en docs/valuebets.json)."""
        vig = self.vigentes(maximo=int(self.c["max_web"]) * 3)
        regs = []
        for e in vig:
            regs.append({"i": e["inicio_ms"], "d": e.get("deporte") or "", "t": e["torneo"], "h": e["local"], "a": e["visita"], "b": e["casa"],
                         "m": e["mercado"], "v": e.get("variedad", ""), "p": 1 if e["principal"] else 0, "o": e["cuota_ult"],
                         "q": round(e["prob_ult"], 4), "c": round(e.get("com") or 0, 4), "g": e["grupo"], "k": e.get("consenso", 1),
                         "s": puntos_calidad(e), "n": e["n_obs"], "f": e["visto_ms"], "o0": e["cuota_alerta"], "q0": round(e["prob_alerta"], 4), "u": e.get("ult_ms", 0)}
                    | ({"w": e["lk"]} if e.get("lk") else {})
                    | ({"cv": e["cv"], "cm": e.get("cm", 0), "cn": e.get("cn", ""), "cx": e["cx"]} if e.get("cv") else {}))
        regs.sort(key=lambda r: -(r["s"] * 10 + (r["q"] * efectiva(r["o"], r["c"]) - 1) * 100))
        regs = regs[: int(self.c["max_web"])]
        # solo viajan los contextos que alguna valuebet usa; se reindexan
        usados = sorted({r["cx"] for r in regs if r.get("cx") is not None and r["cx"] >= 0})
        mapa = {old: i for i, old in enumerate(usados)}
        self._ctx_web = [self._ctx_lista[i] for i in usados]
        for r in regs:
            if r.get("cx") is not None and r["cx"] >= 0:
                r["cx"] = mapa[r["cx"]]
        casas = {r["b"] for r in regs}
        ult = self.datos.get("ultima") or {}
        return {"gen": ult.get("ms", 0), "prueba": self.modo_prueba, "pasadas": ult.get("pasadas", 0), "pasadas_config": ult.get("pasadas_config", 3),
                "casas": {c: {"n": nombre_casa(c), "s": 1 if c in SHARPS else 0, "pe": 1 if c in PERU else 0} | ({"nt": NOTAS_CASA[c]} if c in NOTAS_CASA else {})
                  for c in sorted(casas)},
                "deportes": {d: DEPORTES.get(d, d) for d in sorted({r["d"] for r in regs})}, "r": regs,
                "ctx": self._ctx_web, "ctx_total": getattr(self, "_ctx_total", 0)}

    # ------------------------------------------------------------------ contexto del partido
    def aplicar_contexto(self, ctxs):
        """Compara cada valuebet de fútbol vigente con el contexto del partido (si existe) y guarda el veredicto F/C/N/-."""
        self._ctx_lista = list(ctxs or [])
        self._ctx_total = len(self._ctx_lista)
        ind = [(_toks(c["h"]), _toks(c["a"]), c.get("ko"), i) for i, c in enumerate(self._ctx_lista)]
        n = 0
        for e in self.vigentes(maximo=100000):
            if e.get("deporte") != "Football":
                continue
            tl, tv = _toks(e["local"]), _toks(e["visita"])
            hit = None
            for a, b, ko, i in ind:
                if _sim(tl, a) >= 0.5 and _sim(tv, b) >= 0.5 and (ko is None or abs(e["inicio_ms"] - ko) <= 4 * 3600000):
                    hit = i
                    break
            if hit is None:
                e["cv"], e["cm"], e["cn"], e["cx"] = "-", 0, "Sin datos de contexto de este partido (liga fuera de las que se analizan).", -1
            else:
                cod, mag, nota = veredicto(e, self._ctx_lista[hit])
                e["cv"], e["cm"], e["cn"], e["cx"] = cod, mag, nota, hit
                n += 1
        return n

    def guardar(self):
        os.makedirs(os.path.dirname(RUTA), exist_ok=True)
        tmp = f"{RUTA}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.datos, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, RUTA)

    # ------------------------------------------------------------------ enlace con el scout
    def enlazar(self, fichas):
        """Añade f['surebet'] con las valuebets vigentes del mismo partido (por nombre de equipos y hora)."""
        vig = [e for e in self.vigentes(maximo=5000) if e.get("deporte") == "Football"]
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
            hallados.sort(key=lambda e: (not e["principal"], -puntos_calidad(e), -(e["prob_ult"] * efectiva(e["cuota_ult"], e.get("com")))))
            f["surebet"] = [{"casa": nombre_casa(e["casa"]), "mercado": e["mercado"], "cuota": e["cuota_ult"], "prob_pct": round(e["prob_ult"] * 100, 1),
                             "ev_pct": round((e["prob_ult"] * efectiva(e["cuota_ult"], e.get("com")) - 1) * 100, 1), "grupo": e["grupo"],
                             "principal": e["principal"]} for e in hallados[: int(self.c["enlazar_max_por_partido"])]]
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


def actualizar(cfg, log, fichas=(), ctx_partidos=()):
    """Punto de entrada: descarga, registra, enlaza y guarda. Devuelve (estadisticas, datos_web) o (None, None)."""
    sb = SureBet(cfg, log)
    if not sb.activo:
        return None, None
    por_pasada = sb.descargar()
    if por_pasada:
        nuevas = sb.registrar(por_pasada)
        log.info("SureBet: %d pasadas, %d valuebets únicas, %d nuevas en el historial", len(por_pasada), sb.datos["ultima"]["validas"], nuevas)
    else:
        log.warning("SureBet: sin datos en esta corrida (se muestran las últimas lecturas guardadas)")
    enlazadas = sb.enlazar(list(fichas)) if fichas else 0
    con_ctx = sb.aplicar_contexto(ctx_partidos)
    log.info("SureBet: %d valuebets de fútbol con contexto (de %d partidos analizados)", con_ctx, len(ctx_partidos or []))
    sb.guardar()
    st = sb.estadisticas()
    st["enlazadas"] = enlazadas
    st["con_contexto"] = con_ctx
    return st, sb.para_web()
