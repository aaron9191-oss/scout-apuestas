"""
scraper.py
----------
Extracción de datos desde fuentes públicas abiertas (sin API keys):

  * ESPN (site.api.espn.com): partidos próximos, resultados recientes de liga,
    copas e internacionales, tabla de posiciones, historial directo (H2H),
    noticias de la liga y cuotas referenciales 1X2 (proveedor que publique ESPN).
  * football-data.co.uk: cuotas 1X2 de partidos próximos (ligas europeas),
    resultados de la temporada y tabla calculada (respaldo).
  * Open-Meteo (api.open-meteo.com): pronóstico de temperatura, humedad y lluvia
    en la ciudad del partido.

Incluye headers realistas, timeouts, reintentos con backoff, caché en disco,
fallback entre fuentes y un modo de respaldo automático (última extracción
guardada o, si no existe, datos DEMO claramente marcados) cuando no hay red o
todas las fuentes fallan. Cada fuente que responde o falla queda registrada en
el SourceTracker y en logs/errores.log.
"""
import csv
import difflib
import hashlib
import io
import json
import math
import os
import random
import re
import threading
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

from config import CIUDADES, COMPETICIONES_IMPORTANTES, NOMBRES_COMPETICIONES
from storage_and_logger import DATA_DIR, cargar_json, get_logger, guardar_json_atomico

ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
ESPN_STANDINGS = "https://site.api.espn.com/apis/v2/sports/soccer"
FD_FIXTURES = "https://www.football-data.co.uk/fixtures.csv"
FD_TEMPORADA = "https://www.football-data.co.uk/mmz4281/{temporada}/{div}.csv"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"

CACHE_DIR = os.path.join(DATA_DIR, "cache_http")
CACHE_EXTRACCION = os.path.join(DATA_DIR, "cache_ultima_extraccion.json")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
]

# ===========================================================================
# Utilidades de texto, fechas, cuotas y geografía
# ===========================================================================
STOP_TOKENS = {"fc", "cf", "afc", "sc", "ac", "as", "ssc", "ss", "rc", "cd", "ud", "sd", "club", "de", "the",
               "calcio", "fk", "sv", "1", "cfc", "bc", "ca", "se", "ec", "esporte", "futbol", "football", "y"}
ALIAS = {
    "man united": "manchester united", "man utd": "manchester united", "man city": "manchester city",
    "nottm forest": "nottingham forest", "wolves": "wolverhampton wanderers", "spurs": "tottenham hotspur",
    "tottenham": "tottenham hotspur", "newcastle": "newcastle united", "west ham": "west ham united",
    "brighton": "brighton hove albion", "leeds": "leeds united", "sheffield utd": "sheffield united",
    "ath madrid": "atletico madrid", "ath bilbao": "athletic", "athletic bilbao": "athletic", "betis": "real betis",
    "sociedad": "real sociedad", "celta": "celta vigo", "espanol": "espanyol", "vallecano": "rayo vallecano",
    "inter": "internazionale", "inter milan": "internazionale", "mgladbach": "borussia monchengladbach",
    "ein frankfurt": "eintracht frankfurt", "koln": "cologne", "paris sg": "paris saint germain",
    "psg": "paris saint germain", "st etienne": "saint etienne", "bayern munchen": "bayern munich",
    "hellas verona": "verona", "leverkusen": "bayer leverkusen", "dortmund": "borussia dortmund",
}


def normalizar(texto):
    if not texto:
        return ""
    t = unicodedata.normalize("NFKD", str(texto))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = t.replace("&", " ").replace("'", "").replace("’", "")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def clave_equipo(nombre):
    n = normalizar(nombre)
    if n in ALIAS:
        return ALIAS[n]
    k = " ".join(t for t in n.split() if t not in STOP_TOKENS) or n
    return ALIAS.get(k, k)


def similitud(a, b):
    ka, kb = clave_equipo(a), clave_equipo(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    corto, largo = sorted((ka, kb), key=len)
    if len(corto) >= 4 and re.search(r"\b" + re.escape(corto) + r"\b", largo):
        return 0.9
    return difflib.SequenceMatcher(None, ka, kb).ratio()


def parse_fecha(valor):
    """Convierte ISO-8601 (con o sin segundos, con 'Z') a datetime UTC consciente."""
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    s = str(valor).strip().replace("Z", "+00:00")
    m = re.match(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?!:)(.*)$", s)
    if m:
        s = f"{m.group(1)}T{m.group(2)}:00{m.group(3)}"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds") if dt else None


def a_float(valor):
    if valor is None:
        return None
    if isinstance(valor, dict):
        valor = valor.get("value", valor.get("displayValue"))
    try:
        return float(str(valor).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def americana_a_decimal(valor):
    if valor is None:
        return None
    s = str(valor).strip().upper()
    if s in ("EVEN", "EV", "PK"):
        return 2.0
    try:
        ml = float(s.replace("+", ""))
    except ValueError:
        return None
    if ml == 0:
        return None
    return round(1 + ml / 100.0 if ml > 0 else 1 + 100.0 / abs(ml), 3)


def cuotas_validas(h, d, a):
    if not all(isinstance(x, (int, float)) and 1.01 <= x <= 80 for x in (h, d, a)):
        return False
    suma = 1 / h + 1 / d + 1 / a
    return 0.97 <= suma <= 1.30


def _odds_desde_obj(obj):
    if not isinstance(obj, dict):
        return None
    proveedor = (obj.get("provider") or {}).get("name") or "ESPN"
    ml = obj.get("moneyline") if isinstance(obj.get("moneyline"), dict) else {}

    def de_moneyline(lado):
        bloque = ml.get(lado) or {}
        for k in ("close", "current", "open"):
            v = (bloque.get(k) or {}).get("odds")
            if v is not None:
                return americana_a_decimal(v)
        return None

    h, a, d = de_moneyline("home"), de_moneyline("away"), de_moneyline("draw")
    if h is None:
        h = americana_a_decimal((obj.get("homeTeamOdds") or {}).get("moneyLine"))
    if a is None:
        a = americana_a_decimal((obj.get("awayTeamOdds") or {}).get("moneyLine"))
    if d is None:
        d = americana_a_decimal((obj.get("drawOdds") or {}).get("moneyLine"))
    if cuotas_validas(h, d, a):
        return {"local": h, "empate": d, "visitante": a, "fuente": f"ESPN ({proveedor})"}
    return None


def parse_odds_espn(lista):
    if isinstance(lista, dict):
        lista = [lista]
    for obj in lista or []:
        res = _odds_desde_obj(obj)
        if res:
            return res
    return None


def _dec_de(bloque):
    """Cuota decimal de un bloque ESPN {'close': {'odds': '-135'}, 'open': ...}."""
    for k in ("close", "current", "open"):
        v = ((bloque or {}).get(k) or {}).get("odds")
        if v is not None:
            d = americana_a_decimal(v)
            if d:
                return d
    return None


def _linea_de(bloque):
    for k in ("close", "current", "open"):
        ln = ((bloque or {}).get(k) or {}).get("line")
        if ln is not None:
            try:
                return float(str(ln).lower().replace("o", "").replace("u", "").replace("+", ""))
            except ValueError:
                continue
    return None


def parse_mercados_espn(lista):
    """Otros mercados del mismo partido que publica ESPN: total de goles (más/menos) y hándicap.
    Devuelve {'total': {linea, mas, menos}, 'handicap': {linea_local, local, visitante}} (lo que exista)."""
    if isinstance(lista, dict):
        lista = [lista]
    for obj in lista or []:
        if not isinstance(obj, dict):
            continue
        out = {}
        tot = obj.get("total") if isinstance(obj.get("total"), dict) else {}
        mas, menos = _dec_de(tot.get("over")), _dec_de(tot.get("under"))
        linea = _linea_de(tot.get("over")) or obj.get("overUnder")
        try:
            linea = float(linea) if linea is not None else None
        except (TypeError, ValueError):
            linea = None
        if mas and menos and linea and 1.05 <= mas <= 6 and 1.05 <= menos <= 6 and 0.95 <= 1 / mas + 1 / menos <= 1.2:
            out["total"] = {"linea": linea, "mas": mas, "menos": menos}
        ps = obj.get("pointSpread") if isinstance(obj.get("pointSpread"), dict) else {}
        hl, hv = _linea_de(ps.get("home")), _dec_de(ps.get("home"))
        av = _dec_de(ps.get("away"))
        if hl is not None and hv and av and 1.05 <= hv <= 6 and 1.05 <= av <= 6 and 0.95 <= 1 / hv + 1 / av <= 1.2:
            out["handicap"] = {"linea_local": hl, "local": hv, "visitante": av}
        if out:
            out["fuente"] = f"ESPN ({(obj.get('provider') or {}).get('name') or 'ESPN'})"
            return out
    return None


_ciudades_norm = {}


def ciudad_info(nombre):
    """Devuelve (lat, lon, alt) de una ciudad conocida o None."""
    if not nombre:
        return None
    if len(_ciudades_norm) != len(CIUDADES):
        _ciudades_norm.clear()
        for k, v in CIUDADES.items():
            _ciudades_norm[normalizar(k)] = v
    n = normalizar(nombre)
    if n in _ciudades_norm:
        return _ciudades_norm[n]
    primera = normalizar(str(nombre).split(",")[0])
    if primera in _ciudades_norm:
        return _ciudades_norm[primera]
    for clave in sorted(_ciudades_norm, key=len, reverse=True):
        if len(clave) >= 4 and re.search(r"\b" + re.escape(clave) + r"\b", n):
            return _ciudades_norm[clave]
    return None


def distancia_km(c1, c2):
    lat1, lon1 = math.radians(c1[0]), math.radians(c1[1])
    lat2, lon2 = math.radians(c2[0]), math.radians(c2[1])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


# ===========================================================================
# Traza de fuentes
# ===========================================================================
class SourceTracker:
    """Registra qué fuentes respondieron, fallaron o se sirvieron desde caché."""

    def __init__(self):
        self._lock = threading.Lock()
        self.datos = {}

    def _reg(self, fuente):
        return self.datos.setdefault(fuente, {"fuente": fuente, "ok": 0, "cache": 0, "fallos": 0, "ultimo_error": None})

    def ok(self, fuente):
        with self._lock:
            self._reg(fuente)["ok"] += 1

    def cache(self, fuente):
        with self._lock:
            self._reg(fuente)["cache"] += 1

    def fallo(self, fuente, error):
        with self._lock:
            r = self._reg(fuente)
            r["fallos"] += 1
            r["ultimo_error"] = str(error)[:200]

    def alguna_respuesta(self):
        with self._lock:
            return any(r["ok"] or r["cache"] for r in self.datos.values())

    def resumen(self):
        with self._lock:
            return sorted((dict(r) for r in self.datos.values()), key=lambda r: r["fuente"])


# ===========================================================================
# Cliente HTTP con reintentos, caché y headers realistas
# ===========================================================================
class HttpClient:
    def __init__(self, cfg_red, tracker, logger):
        self.cfg = cfg_red
        self.tracker = tracker
        self.log = logger
        self.session = requests.Session()
        # No se obedece 'Retry-After' (un servidor limitado puede pedir esperas de minutos u horas y colgar la corrida)
        opciones = dict(total=int(cfg_red.get("reintentos", 3)), connect=int(cfg_red.get("reintentos", 3)),
                        read=2, backoff_factor=float(cfg_red.get("backoff", 1.2)),
                        status_forcelist=(429, 500, 502, 503, 504), allowed_methods=frozenset(["GET", "HEAD"]),
                        respect_retry_after_header=False, raise_on_status=False)
        try:
            reintentos = Retry(backoff_max=10, **opciones)   # urllib3 >= 2.0: tope de espera entre reintentos
        except TypeError:
            reintentos = Retry(**opciones)
        adaptador = HTTPAdapter(max_retries=reintentos, pool_connections=10, pool_maxsize=10)
        self.session.mount("https://", adaptador)
        self.session.mount("http://", adaptador)
        self.timeout = (float(cfg_red.get("timeout_conexion", 6)), float(cfg_red.get("timeout_lectura", 15)))
        os.makedirs(CACHE_DIR, exist_ok=True)

    @staticmethod
    def _headers(tipo):
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "application/json, text/plain, */*" if tipo == "json" else "text/csv,text/plain,*/*;q=0.8",
            "Accept-Language": "es-PE,es;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }

    @staticmethod
    def _ruta_cache(url, params):
        base = url + "?" + json.dumps(params or {}, sort_keys=True)
        return os.path.join(CACHE_DIR, hashlib.md5(base.encode("utf-8")).hexdigest() + ".json")

    @staticmethod
    def _leer_cache(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as fh:
                return json.load(fh).get("contenido")
        except (OSError, ValueError):
            return None

    def get(self, url, fuente, params=None, tipo="json", ttl_min=0):
        ruta = self._ruta_cache(url, params)
        edad = time.time() - os.path.getmtime(ruta) if os.path.exists(ruta) else None
        if ttl_min and edad is not None and edad < ttl_min * 60:
            contenido = self._leer_cache(ruta)
            if contenido is not None:
                self.tracker.cache(fuente)
                return contenido
        time.sleep(random.uniform(float(self.cfg.get("pausa_min", 0.15)), float(self.cfg.get("pausa_max", 0.5))))
        inicio = time.time()
        try:
            resp = self.session.get(url, params=params, headers=self._headers(tipo), timeout=self.timeout)
            if resp.status_code >= 400:
                raise requests.HTTPError(f"HTTP {resp.status_code}")
            contenido = resp.json() if tipo == "json" else resp.content.decode("utf-8-sig", errors="replace")
        except (requests.RequestException, ValueError) as exc:
            self.tracker.fallo(fuente, exc)
            self.log.warning("Fuente '%s' falló (%s): %s", fuente, url, str(exc)[:180])
            max_h = float(self.cfg.get("cache_vencida_max_horas", 48))
            if edad is not None and edad < max_h * 3600:
                contenido = self._leer_cache(ruta)
                if contenido is not None:
                    self.tracker.cache(f"{fuente} (caché vencida)")
                    self.log.info("Usando caché vencida (%.1f h) para %s", edad / 3600, url)
                    return contenido
            return None
        try:
            tmp = f"{ruta}.{threading.get_ident()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"url": url, "params": params, "contenido": contenido}, fh)
            os.replace(tmp, ruta)
        except OSError as exc:
            self.log.debug("No se pudo escribir caché: %s", exc)
        self.tracker.ok(fuente)
        self.log.debug("OK %s (%.2fs)", url, time.time() - inicio)
        return contenido

    def hay_conexion(self):
        for url in ("https://site.api.espn.com/", "https://www.football-data.co.uk/", "https://api.open-meteo.com/"):
            try:
                requests.head(url, timeout=5, headers={"User-Agent": USER_AGENTS[0]}, allow_redirects=False)
                return True
            except requests.RequestException:
                continue
        return False


# ===========================================================================
# Scraper principal
# ===========================================================================
class Scraper:
    def __init__(self, cfg, tracker=None, logger=None):
        self.cfg = cfg
        self.tracker = tracker or SourceTracker()
        self.log = logger or get_logger("scraper")
        self.http = HttpClient(cfg["red"], self.tracker, self.log)
        self.ttl = cfg["red"].get("cache_ttl_min", {})
        self.ahora = datetime.now(timezone.utc)
        self._lock = threading.Lock()
        self._mem = {}
        self._locks = {}

    # ---------------------------------------------------------------- memo
    def _memo(self, clave, fn):
        with self._lock:
            if clave in self._mem:
                return self._mem[clave]
            candado = self._locks.setdefault(clave, threading.Lock())
        with candado:
            with self._lock:
                if clave in self._mem:
                    return self._mem[clave]
            valor = fn()
            with self._lock:
                self._mem[clave] = valor
            return valor

    # ------------------------------------------------------------ pública
    def obtener_partidos(self, ligas=None, dias=None, forzar_respaldo=False):
        """Devuelve (lista_de_partidos, modo) con modo en
        'en_vivo' | 'respaldo_cache' | 'respaldo_demo' | 'sin_datos'."""
        self.ahora = datetime.now(timezone.utc)
        ligas = ligas or self.cfg.get("ligas_activas", [])
        dias = float(dias or self.cfg.get("ventana_dias", 3))
        if forzar_respaldo:
            return self._respaldo("modo --offline solicitado")
        if not self.http.hay_conexion():
            return self._respaldo("sin conexión a internet")

        desde = self.ahora + timedelta(minutes=float(self.cfg.get("minutos_minimos_antes_inicio", 20)))
        hasta = self.ahora + timedelta(days=dias)
        partidos = []
        for lg in ligas:
            try:
                encontrados = self._partidos_liga(lg, desde, hasta)
                self.log.info("Liga %s: %d partidos próximos en la ventana", lg, len(encontrados))
                partidos.extend(encontrados)
            except Exception:  # noqa: BLE001
                self.log.exception("Error obteniendo partidos de la liga %s", lg)

        if not partidos:
            if self.tracker.alguna_respuesta():
                self.log.info("Las fuentes respondieron pero no hay partidos en la ventana de %.1f días", dias)
                return [], "en_vivo"
            return self._respaldo("todas las fuentes de partidos fallaron")

        unicos = {}
        for p in partidos:
            unicos.setdefault(p["id"], p)
        partidos = sorted(unicos.values(), key=lambda p: p["kickoff_utc"])
        partidos = partidos[: int(self.cfg.get("max_partidos_por_corrida", 80))]

        with ThreadPoolExecutor(max_workers=max(1, int(self.cfg.get("hilos", 4)))) as ejecutor:
            futuros = {ejecutor.submit(self._enriquecer, p): p for p in partidos}
            for fut in as_completed(futuros):
                p = futuros[fut]
                try:
                    fut.result()
                except Exception:  # noqa: BLE001
                    self.log.exception("Error enriqueciendo %s vs %s", p["local"]["nombre"], p["visitante"]["nombre"])
                    p.setdefault("contexto", {})
        try:
            guardar_json_atomico(CACHE_EXTRACCION, {"guardado_utc": iso(self.ahora), "partidos": partidos})
        except OSError as exc:
            self.log.error("No se pudo guardar la caché de extracción: %s", exc)
        return partidos, "en_vivo"

    # --------------------------------------------------------- partidos
    def _info_liga(self, lg):
        return self.cfg.get("ligas", {}).get(lg, {})

    def _meses(self, dias_atras=40, dias_adelante=None):
        dias_adelante = dias_adelante if dias_adelante is not None else float(self.cfg.get("ventana_dias", 3)) + 10
        d = (self.ahora - timedelta(days=dias_atras)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        fin = self.ahora + timedelta(days=dias_adelante)
        meses = []
        while d <= fin:
            meses.append(d.strftime("%Y%m"))
            d = (d + timedelta(days=32)).replace(day=1)
        return meses

    def _partidos_liga(self, lg, desde, hasta):
        info = self._info_liga(lg)
        eventos = self._espn_eventos_comp(lg)
        partidos = []
        if eventos is not None:
            for ev in eventos:
                if ev["estado"] != "pre":
                    continue
                k = parse_fecha(ev["fecha"])
                if not k or not (desde <= k <= hasta):
                    continue
                if "tbd" in normalizar(ev["local"]["nombre"]).split() or "tbd" in normalizar(ev["visitante"]["nombre"]).split():
                    continue
                partidos.append(self._evento_a_partido(ev, lg, info))
            return partidos
        if info.get("football_data"):
            self.log.warning("ESPN no respondió para %s; usando football-data.co.uk como fuente de partidos", lg)
            return self._fd_partidos(lg, info, desde, hasta)
        return partidos

    def _evento_a_partido(self, ev, lg, info):
        return {
            "id": f"espn:{lg}:{ev['event_id']}", "event_id": ev["event_id"], "fuente_partido": "ESPN",
            "liga_codigo": lg, "liga_nombre": info.get("nombre", lg), "es_copa": bool(info.get("copa")),
            "kickoff_utc": ev["fecha"], "local": ev["local"], "visitante": ev["visitante"],
            "estadio": ev["estadio"], "neutral": ev.get("neutral", False),
            "cuotas": parse_odds_espn(ev.get("odds_raw")), "mercados": parse_mercados_espn(ev.get("odds_raw")),
            "contexto": {}, "origen": "en_vivo",
        }

    # -------------------------------------------------------------- ESPN
    def _espn_eventos_comp(self, slug):
        return self._memo(("comp", slug), lambda: self._espn_eventos_comp_calc(slug))

    def _espn_eventos_comp_calc(self, slug):
        eventos, alguno_ok = {}, False
        mes_actual = self.ahora.strftime("%Y%m")
        for ym in self._meses():
            ttl = self.ttl.get("scoreboard", 20) if ym >= mes_actual else self.ttl.get("schedule", 240)
            data = self.http.get(f"{ESPN_SITE}/{slug}/scoreboard", "ESPN scoreboard",
                                 params={"dates": ym, "limit": 500}, ttl_min=ttl)
            if data is None:
                continue
            alguno_ok = True
            for ev in data.get("events") or []:
                parsed = self._parse_evento_espn(ev, slug)
                if parsed:
                    eventos[parsed["event_id"]] = parsed
        return list(eventos.values()) if alguno_ok else None

    def _parse_evento_espn(self, ev, slug):
        try:
            comp = (ev.get("competitions") or [{}])[0]
            tipo = ((comp.get("status") or ev.get("status") or {}).get("type")) or {}
            competidores = comp.get("competitors") or []
            casa = next((c for c in competidores if c.get("homeAway") == "home"), None)
            fuera = next((c for c in competidores if c.get("homeAway") == "away"), None)
            if not casa or not fuera:
                return None

            def equipo(c):
                t = c.get("team") or {}
                return {"id": str(t.get("id") or c.get("id") or ""), "nombre": t.get("displayName") or t.get("name") or "?",
                        "abrev": t.get("abbreviation")}

            estadio = comp.get("venue") or {}
            direccion = estadio.get("address") or {}
            nombre_estado = tipo.get("name") or ""
            detalle = (tipo.get("detail") or "") + " " + (tipo.get("shortDetail") or "")
            completado = bool(tipo.get("completed"))
            prorroga = completado and (any(x in nombre_estado for x in ("AET", "PEN", "EXTRA"))
                                       or "AET" in detalle or "Pens" in detalle)
            return {
                "event_id": str(ev.get("id")), "competicion": slug,
                "nombre_competicion": NOMBRES_COMPETICIONES.get(slug) or self._info_liga(slug).get("nombre") or slug,
                "fecha": iso(parse_fecha(ev.get("date"))), "estado": tipo.get("state"), "completado": completado,
                "prorroga": prorroga, "local": equipo(casa), "visitante": equipo(fuera),
                "goles_local": a_float(casa.get("score")), "goles_visitante": a_float(fuera.get("score")),
                "estadio": {"nombre": estadio.get("fullName"), "ciudad": direccion.get("city"),
                            "pais": direccion.get("country"),
                            "cesped_natural": estadio.get("grass") if "grass" in estadio else None},
                "odds_raw": comp.get("odds"), "neutral": bool(comp.get("neutralSite")),
            }
        except Exception as exc:  # noqa: BLE001
            self.log.debug("Evento ESPN no interpretable (%s): %s", slug, exc)
            return None

    def _espn_schedule(self, lg, team_id):
        def calc():
            data = self.http.get(f"{ESPN_SITE}/{lg}/teams/{team_id}/schedule", "ESPN team schedule",
                                 ttl_min=self.ttl.get("schedule", 240))
            if not data:
                return None
            return [e for e in (self._parse_evento_espn(ev, lg) for ev in data.get("events") or []) if e]
        return self._memo(("sched", lg, team_id), calc)

    def _espn_summary(self, lg, event_id):
        return self._memo(("summary", lg, event_id), lambda: self.http.get(
            f"{ESPN_SITE}/{lg}/summary", "ESPN summary", params={"event": event_id},
            ttl_min=self.ttl.get("summary", 45)))

    def _noticias(self, lg):
        def calc():
            data = self.http.get(f"{ESPN_SITE}/{lg}/news", "ESPN news", params={"limit": 60},
                                 ttl_min=self.ttl.get("news", 60))
            salida = []
            for art in (data or {}).get("articles") or []:
                salida.append({"titular": art.get("headline") or "", "descripcion": art.get("description") or "",
                               "fecha": art.get("published") or art.get("lastModified")})
            return salida
        return self._memo(("news", lg), calc)

    # ------------------------------------------------------------- tabla
    def _tabla(self, lg):
        return self._memo(("tabla", lg), lambda: self._tabla_calc(lg))

    def _tabla_calc(self, lg):
        info = self._info_liga(lg)
        tabla = {"por_id": {}, "por_nombre": {}, "fuente": None}
        data = self.http.get(f"{ESPN_STANDINGS}/{lg}/standings", "ESPN standings",
                             ttl_min=self.ttl.get("standings", 180))
        grupos = []

        def recorrer(nodo):
            st = nodo.get("standings") or {}
            if st.get("entries"):
                grupos.append((nodo.get("name") or "", st["entries"]))
            for hijo in nodo.get("children") or []:
                recorrer(hijo)

        if isinstance(data, dict):
            recorrer(data)
        for nombre_grupo, entradas in grupos:
            filas = []
            for en in entradas:
                t = en.get("team") or {}
                stats = {s.get("name"): s.get("value") for s in en.get("stats") or [] if isinstance(s, dict)}
                filas.append({"id": str(t.get("id")), "nombre": t.get("displayName") or t.get("name") or "?",
                              "puntos": a_float(stats.get("points")) or 0.0,
                              "jugados": a_float(stats.get("gamesPlayed")) or 0.0,
                              "rank": a_float(stats.get("rank")),
                              "nota": ((en.get("note") or {}).get("description") or ""),
                              "dg": a_float(stats.get("pointDifferential")) or 0.0})
            filas.sort(key=lambda f: (f["rank"] if f["rank"] else 999, -f["puntos"], -f["dg"]))
            self._registrar_tabla(tabla, self._metricas_tabla(filas, info, nombre_grupo))
            tabla["fuente"] = "ESPN"
        if not tabla["por_id"] and info.get("football_data"):
            filas = self._fd_tabla(info["football_data"])
            if filas:
                self._registrar_tabla(tabla, self._metricas_tabla(filas, info, "football-data"))
                tabla["fuente"] = "football-data.co.uk (calculada)"
        return tabla

    @staticmethod
    def _registrar_tabla(tabla, metricas):
        for m in metricas:
            previo = tabla["por_id"].get(m["id"])
            if previo is None or m["jugados"] > previo["jugados"]:
                tabla["por_id"][m["id"]] = m
                tabla["por_nombre"][clave_equipo(m["nombre"])] = m

    @staticmethod
    def _metricas_tabla(filas, info, grupo):
        n = len(filas)
        if n < 4:
            return []
        pts = [f["puntos"] for f in filas]
        releg = ("releg", "descenso", "descend")
        clasif = ("champions", "libertadores", "sudamericana", "europa", "conference", "promot", "clasific",
                  "playoff", "play-off", "liguilla", "knockout", "round of", "octavos", "advance", "final")
        n_desc = sum(1 for f in filas if any(k in f["nota"].lower() for k in releg)) or int(info.get("descenso") or 0)
        n_clas = 0
        for f in filas:
            nota = f["nota"].lower()
            if any(k in nota for k in clasif) and not any(k in nota for k in releg):
                n_clas += 1
            else:
                break
        n_clas = min(n_clas or int(info.get("clasificacion") or 0), n - 1)
        base_total = int(info.get("partidos_totales") or 2 * (n - 1))
        total = base_total
        max_jugados = max(f["jugados"] for f in filas)
        while total < max_jugados:
            total += base_total
        salida = []
        for i, f in enumerate(filas):
            salida.append({
                "id": f["id"], "nombre": f["nombre"], "posicion": i + 1, "puntos": f["puntos"],
                "jugados": f["jugados"], "total_equipos": n, "nota": f["nota"], "grupo": grupo,
                "n_descenso": n_desc, "n_clasificacion": n_clas, "partidos_totales": total,
                "pts_lider": pts[0], "pts_segundo": pts[1],
                "pts_linea_clasif": pts[n_clas - 1] if n_clas else None,
                "pts_fuera_clasif": pts[n_clas] if n_clas and n_clas < n else None,
                "pts_ultimo_salvado": pts[n - n_desc - 1] if n_desc else None,
                "pts_primero_descenso": pts[n - n_desc] if n_desc else None, "dg": f["dg"],
            })
        return salida

    @staticmethod
    def _buscar_tabla(tabla, team_id, nombre):
        if not tabla:
            return None
        if team_id and team_id in tabla["por_id"]:
            return tabla["por_id"][team_id]
        clave = clave_equipo(nombre)
        if clave in tabla["por_nombre"]:
            return tabla["por_nombre"][clave]
        mejor, valor = None, 0.0
        for k, fila in tabla["por_nombre"].items():
            s = similitud(k, nombre)
            if s > valor:
                mejor, valor = fila, s
        return mejor if valor >= 0.85 else None

    # ------------------------------------------------------- enriquecer
    def _enriquecer(self, p):
        lg = p["liga_codigo"]
        info = self._info_liga(lg)
        kick = parse_fecha(p["kickoff_utc"])
        tabla = self._tabla(lg)
        resumen = None
        if p.get("fuente_partido") == "ESPN" and p.get("event_id"):
            resumen = self._espn_summary(lg, p["event_id"])
        local = self._datos_equipo(lg, info, p["local"], kick, tabla, resumen, p.get("event_id"))
        visita = self._datos_equipo(lg, info, p["visitante"], kick, tabla, resumen, p.get("event_id"))

        if not p.get("cuotas") and resumen:
            p["cuotas"] = parse_odds_espn(resumen.get("pickcenter")) or parse_odds_espn(resumen.get("odds"))
        if not p.get("cuotas") and info.get("football_data"):
            p["cuotas"] = self._cuotas_fd(p, info["football_data"], kick)
        # segunda opinión del mercado (Pinnacle / Betfair / promedio) para el mismo partido, si football-data ya lo publicó
        if info.get("football_data") and p.get("cuotas") and not str((p["cuotas"] or {}).get("fuente", "")).startswith("football-data"):
            try:
                p["cuotas_ref"] = self._cuotas_fd(p, info["football_data"], kick)
            except Exception:  # noqa: BLE001
                p["cuotas_ref"] = None

        if info.get("football_data"):
            try:
                fila = self._fd_fila(p, info["football_data"], kick)
                p["fd_mkt"] = self._fd_mkt(fila) if fila else None
                import cuotas_promedio      # aquí para no crear un ciclo con mercados.py
                p["prom"] = cuotas_promedio.de_fila(fila)
                if fila:
                    pin = None
                    for pref in ("PS",):   # «PP» es Paddy Power, no Pinnacle
                        h_, d_, a_ = a_float(fila.get(pref + "H")), a_float(fila.get(pref + "D")), a_float(fila.get(pref + "A"))
                        if cuotas_validas(h_, d_, a_):
                            pin = {"local": h_, "empate": d_, "visitante": a_, "fuente": "Pinnacle (football-data)"}
                            break
                    p["pinnacle_1x2"] = pin
            except Exception:  # noqa: BLE001
                p["fd_mkt"] = None
        h2h = self._h2h(resumen, local, visita, info)
        noticias = self._noticias(lg) if p.get("fuente_partido") == "ESPN" else []
        ciudad = (p.get("estadio") or {}).get("ciudad") or local.get("ciudad_base")
        clima = self._clima(ciudad, kick)
        try:
            alineacion = self._alineacion(resumen, local, visita)
        except Exception:  # noqa: BLE001
            alineacion = None
        p["contexto"] = {"local": local, "visitante": visita, "h2h": h2h, "noticias": noticias,
                         "clima": clima, "ciudad_partido": ciudad, "fuente_tabla": tabla.get("fuente"), "alineacion": alineacion}

    @staticmethod
    def _once(roster):
        ini = [a for a in (roster.get("roster") or []) if a.get("starter")]
        if len(ini) != 11:
            return None
        return [(str((a.get("athlete") or {}).get("id")), (a.get("athlete") or {}).get("shortName") or (a.get("athlete") or {}).get("displayName") or "?") for a in ini]

    def _alineacion(self, resumen, local, visita):
        """Once inicial y formación si ya están confirmados (ESPN), y cuántos titulares cambian respecto al partido anterior del club."""
        if not resumen:
            return None
        out = {}
        for r in resumen.get("rosters") or []:
            once = self._once(r)
            if once:
                out["local" if r.get("homeAway") == "home" else "visitante"] = {"formacion": r.get("formation"), "ids": [i for i, _ in once],
                                                                              "nombres": [n for _, n in once], "cambios": None, "previo": None}
        for lado, datos in out.items():
            eq = local if lado == "local" else visita
            for rec in eq.get("recientes") or []:
                slug = str(rec.get("competicion") or "")
                if re.match(r"^[a-z0-9]+\.[a-z0-9.]+$", slug):
                    ant = self._espn_summary(slug, rec.get("event_id"))
                    for r in (ant or {}).get("rosters") or []:
                        if str((r.get("team") or {}).get("id")) == str(eq.get("id")):
                            once = self._once(r)
                            if once:
                                previo = {i for i, _ in once}
                                datos["cambios"] = len(set(datos["ids"]) - previo)
                                datos["previo"] = rec.get("fecha")
                    break
        return out or None

    def _datos_equipo(self, lg, info, eq, kick, tabla, resumen, event_id_actual):
        tid, nombre = eq.get("id") or "", eq.get("nombre") or "?"
        recientes, proximos = {}, {}
        if tid:
            for ev in self._espn_schedule(lg, tid) or []:
                self._agregar_evento(recientes, proximos, ev, tid, kick, event_id_actual)
            for slug in [lg] + list(info.get("extras") or []):
                for ev in self._espn_eventos_comp(slug) or []:
                    if tid in (ev["local"]["id"], ev["visitante"]["id"]):
                        self._agregar_evento(recientes, proximos, ev, tid, kick, event_id_actual)
            if resumen:
                self._agregar_ultimos5(recientes, resumen, tid, kick)
        if len(recientes) < 3 and info.get("football_data"):
            for r in self._fd_recientes(info["football_data"], nombre, kick):
                recientes.setdefault(r["event_id"], r)

        rec = sorted(recientes.values(), key=lambda r: r["fecha"], reverse=True)[:40]
        prox = sorted(proximos.values(), key=lambda r: r["fecha"])[:10]
        for r in rec + prox:
            fila = self._buscar_tabla(tabla, r.get("rival_id"), r.get("rival"))
            r["rival_posicion"] = fila["posicion"] if fila else None
        ciudades = Counter(r["ciudad"] for r in rec if r.get("condicion") == "L" and r.get("ciudad"))
        return {"id": tid, "nombre": nombre, "recientes": rec, "proximos": prox,
                "tabla": self._buscar_tabla(tabla, tid, nombre),
                "ciudad_base": ciudades.most_common(1)[0][0] if ciudades else None}

    @staticmethod
    def _agregar_evento(recientes, proximos, ev, tid, kick, event_id_actual):
        if ev["event_id"] == event_id_actual:
            return
        es_local = ev["local"]["id"] == tid
        rival = ev["visitante"] if es_local else ev["local"]
        fecha = parse_fecha(ev["fecha"])
        if not fecha:
            return
        if ev["completado"] and fecha < kick:
            gl, gv = ev.get("goles_local"), ev.get("goles_visitante")
            if gl is None or gv is None:
                return
            gf, gc = (gl, gv) if es_local else (gv, gl)
            recientes[ev["event_id"]] = {
                "event_id": ev["event_id"], "fecha": ev["fecha"], "rival": rival["nombre"], "rival_id": rival["id"],
                "condicion": "L" if es_local else "V", "gf": int(gf), "gc": int(gc),
                "resultado": "G" if gf > gc else ("E" if gf == gc else "P"),
                "competicion": ev["competicion"], "nombre_competicion": ev["nombre_competicion"],
                "prorroga": bool(ev.get("prorroga")), "ciudad": (ev.get("estadio") or {}).get("ciudad"),
            }
        elif not ev["completado"] and ev.get("estado") == "pre" and fecha > kick:
            nombre_rival = rival["nombre"] if "tbd" not in normalizar(rival["nombre"]).split() else "Por definir"
            proximos[ev["event_id"]] = {
                "event_id": ev["event_id"], "fecha": ev["fecha"], "rival": nombre_rival, "rival_id": rival["id"],
                "condicion": "L" if es_local else "V", "competicion": ev["competicion"],
                "nombre_competicion": ev["nombre_competicion"],
                "importante": ev["competicion"] in COMPETICIONES_IMPORTANTES,
            }

    @staticmethod
    def _agregar_ultimos5(recientes, resumen, tid, kick):
        for grupo in resumen.get("lastFiveGames") or []:
            if str((grupo.get("team") or {}).get("id")) != tid:
                continue
            for e in grupo.get("events") or []:
                eid = str(e.get("id"))
                fecha = parse_fecha(e.get("gameDate"))
                if eid in recientes or not fecha or fecha >= kick:
                    continue
                hs, aw = a_float(e.get("homeTeamScore")), a_float(e.get("awayTeamScore"))
                if hs is None or aw is None:
                    continue
                es_local = str(e.get("homeTeamId")) == tid
                gf, gc = (hs, aw) if es_local else (aw, hs)
                rival = e.get("opponent") or {}
                penales = (a_float(e.get("homeShootoutScore")) or 0) + (a_float(e.get("awayShootoutScore")) or 0)
                recientes[eid] = {
                    "event_id": eid, "fecha": iso(fecha), "rival": rival.get("displayName") or "?",
                    "rival_id": str(rival.get("id") or ""), "condicion": "L" if es_local else "V",
                    "gf": int(gf), "gc": int(gc), "resultado": "G" if gf > gc else ("E" if gf == gc else "P"),
                    "competicion": "otra", "nombre_competicion": e.get("competitionName") or "",
                    "prorroga": penales > 0, "ciudad": None,
                }

    def _h2h(self, resumen, local, visita, info):
        lista = {}
        if resumen:
            for serie in resumen.get("seasonseries") or []:
                for e in serie.get("events") or []:
                    estado = e.get("statusType") or {}
                    if not estado.get("completed"):
                        continue
                    cs = e.get("competitors") or []
                    casa = next((c for c in cs if c.get("homeAway") == "home"), None)
                    fuera = next((c for c in cs if c.get("homeAway") == "away"), None)
                    if not casa or not fuera:
                        continue
                    gl, gv = a_float(casa.get("score")), a_float(fuera.get("score"))
                    if gl is None or gv is None:
                        continue
                    lista[str(e.get("id"))] = {
                        "fecha": iso(parse_fecha(e.get("date"))),
                        "local": (casa.get("team") or {}).get("displayName"), "local_id": str((casa.get("team") or {}).get("id")),
                        "visitante": (fuera.get("team") or {}).get("displayName"),
                        "visitante_id": str((fuera.get("team") or {}).get("id")),
                        "goles_local": int(gl), "goles_visitante": int(gv),
                        "competicion": "", "prorroga": False,
                    }
        for r in local.get("recientes") or []:
            mismo = (r.get("rival_id") and r["rival_id"] == visita.get("id")) or \
                    (not visita.get("id") and similitud(r.get("rival"), visita["nombre"]) >= 0.85)
            if mismo and r["event_id"] not in lista:
                es_l = r["condicion"] == "L"
                lista[r["event_id"]] = {
                    "fecha": r["fecha"], "local": local["nombre"] if es_l else visita["nombre"],
                    "local_id": local.get("id") if es_l else visita.get("id"),
                    "visitante": visita["nombre"] if es_l else local["nombre"],
                    "visitante_id": visita.get("id") if es_l else local.get("id"),
                    "goles_local": r["gf"] if es_l else r["gc"], "goles_visitante": r["gc"] if es_l else r["gf"],
                    "competicion": r.get("nombre_competicion", ""), "prorroga": r.get("prorroga", False),
                }
        if len(lista) < 4 and info.get("football_data"):
            for row in self._fd_resultados(info["football_data"]):
                h, a = row.get("HomeTeam"), row.get("AwayTeam")
                if not h or not a:
                    continue
                directo = similitud(h, local["nombre"]) >= 0.85 and similitud(a, visita["nombre"]) >= 0.85
                inverso = similitud(h, visita["nombre"]) >= 0.85 and similitud(a, local["nombre"]) >= 0.85
                gl, gv, fecha = a_float(row.get("FTHG")), a_float(row.get("FTAG")), self._fd_fecha(row)
                if (directo or inverso) and gl is not None and gv is not None and fecha:
                    clave = f"fd:{fecha.date()}:{h}"
                    if not any(abs((parse_fecha(x["fecha"]) - fecha).days) <= 1 for x in lista.values() if x.get("fecha")):
                        lista[clave] = {
                            "fecha": iso(fecha), "local": local["nombre"] if directo else visita["nombre"],
                            "local_id": local.get("id") if directo else visita.get("id"),
                            "visitante": visita["nombre"] if directo else local["nombre"],
                            "visitante_id": visita.get("id") if directo else local.get("id"),
                            "goles_local": int(gl), "goles_visitante": int(gv), "competicion": "Liga", "prorroga": False,
                        }
        return sorted((x for x in lista.values() if x.get("fecha")), key=lambda x: x["fecha"], reverse=True)[:10]

    # ------------------------------------------------------------- clima
    def _clima(self, ciudad, kick):
        coords = ciudad_info(ciudad)
        if not coords or not kick or kick - self.ahora > timedelta(days=15):
            return None
        clave = ("clima", normalizar(ciudad), kick.strftime("%Y%m%d%H"))

        def calc():
            params = {"latitude": coords[0], "longitude": coords[1], "timezone": "UTC",
                      "hourly": "temperature_2m,relative_humidity_2m,precipitation",
                      "start_date": (kick - timedelta(hours=3)).strftime("%Y-%m-%d"),
                      "end_date": (kick + timedelta(hours=3)).strftime("%Y-%m-%d")}
            data = self.http.get(OPEN_METEO, "Open-Meteo (clima)", params=params, ttl_min=self.ttl.get("clima", 120))
            horas = ((data or {}).get("hourly") or {})
            tiempos = horas.get("time") or []
            if not tiempos:
                return None
            fechas = [parse_fecha(t + "Z" if not t.endswith("Z") else t) for t in tiempos]
            idx = min(range(len(fechas)), key=lambda i: abs((fechas[i] - kick).total_seconds()) if fechas[i] else 1e12)
            temps, hums, lluv = horas.get("temperature_2m") or [], horas.get("relative_humidity_2m") or [], horas.get("precipitation") or []
            ventana = range(max(0, idx - 1), min(len(lluv), idx + 3))
            return {"ciudad": ciudad, "temperatura": temps[idx] if idx < len(temps) else None,
                    "humedad": hums[idx] if idx < len(hums) else None,
                    "lluvia_mm": round(sum((lluv[i] or 0) for i in ventana), 1) if lluv else None,
                    "altitud": coords[2]}
        return self._memo(clave, calc)

    # ----------------------------------------------------- football-data
    def _temporadas_fd(self):
        a = self.ahora.year % 100
        actual = f"{a:02d}{(a + 1) % 100:02d}" if self.ahora.month >= 7 else f"{(a - 1) % 100:02d}{a:02d}"
        ini = int(actual[:2])
        previa = f"{(ini - 1) % 100:02d}{ini:02d}"
        return actual, previa

    def _fd_csv(self, url, fuente):
        texto = self.http.get(url, fuente, tipo="text", ttl_min=self.ttl.get("football_data", 360))
        if not texto or "," not in texto[:200]:
            return None
        try:
            return list(csv.DictReader(io.StringIO(texto)))
        except csv.Error as exc:
            self.tracker.fallo(fuente, exc)
            return None

    def _fd_fixtures(self):
        return self._memo(("fd_fix",), lambda: self._fd_csv(FD_FIXTURES, "football-data fixtures") or [])

    def _fd_resultados(self, div):
        def calc():
            filas = []
            for temporada in self._temporadas_fd():
                datos = self._fd_csv(FD_TEMPORADA.format(temporada=temporada, div=div), "football-data resultados")
                for row in datos or []:
                    row["_temporada"] = temporada
                    filas.append(row)
            return filas
        return self._memo(("fd_res", div), calc)

    @staticmethod
    def _fd_fecha(row):
        fecha, hora = (row.get("Date") or "").strip(), (row.get("Time") or "15:00").strip() or "15:00"
        try:
            tz = ZoneInfo("Europe/London") if ZoneInfo else timezone.utc
        except Exception:  # noqa: BLE001  (sin base de zonas horarias: instala tzdata)
            tz = timezone.utc
        for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%y %H:%M"):
            try:
                dt = datetime.strptime(f"{fecha} {hora}", fmt)
            except ValueError:
                continue
            return dt.replace(tzinfo=tz).astimezone(timezone.utc)
        return None

    @staticmethod
    def _fd_cuotas(row):
        for prefijo, nombre in (("PS", "Pinnacle"), ("BFE", "Betfair Exchange"), ("Avg", "promedio de mercado"), ("B365", "Bet365")):
            h, d, a = a_float(row.get(prefijo + "H")), a_float(row.get(prefijo + "D")), a_float(row.get(prefijo + "A"))
            if cuotas_validas(h, d, a):
                return {"local": h, "empate": d, "visitante": a, "fuente": f"football-data.co.uk ({nombre})"}
        return None

    def _fd_partidos(self, lg, info, desde, hasta):
        div, partidos = info["football_data"], []
        for row in self._fd_fixtures():
            if (row.get("Div") or "").strip() != div:
                continue
            k = self._fd_fecha(row)
            if not k or not (desde <= k <= hasta):
                continue
            h, a = row.get("HomeTeam", "?"), row.get("AwayTeam", "?")
            partidos.append({
                "id": f"fd:{div}:{k.strftime('%Y%m%d')}:{clave_equipo(h)}-{clave_equipo(a)}".replace(" ", "_"),
                "event_id": None, "fuente_partido": "football-data", "liga_codigo": lg,
                "liga_nombre": info.get("nombre", lg), "es_copa": False, "kickoff_utc": iso(k),
                "local": {"id": "", "nombre": h}, "visitante": {"id": "", "nombre": a},
                "estadio": {"nombre": None, "ciudad": None, "pais": None, "cesped_natural": None},
                "neutral": False, "cuotas": self._fd_cuotas(row), "contexto": {}, "origen": "en_vivo",
            })
        return partidos

    @staticmethod
    def _fd_mkt(row):
        """Más/menos 2,5 y hándicap asiático del mismo partido (Pinnacle si lo publica; si no, promedio de casas y mejor cuota)."""
        out = {}
        for pa, pb, pm_, pn_, nombre in (("P>2.5", "P<2.5", "Max>2.5", "Max<2.5", "Pinnacle"), ("Avg>2.5", "Avg<2.5", "Max>2.5", "Max<2.5", "promedio de casas")):
            mas, menos = a_float(row.get(pa)), a_float(row.get(pb))
            if mas and menos and 1.05 <= mas <= 6 and 1.05 <= menos <= 6:
                out["total"] = {"linea": 2.5, "mas": mas, "menos": menos, "mas_max": a_float(row.get(pm_)) or mas, "menos_max": a_float(row.get(pn_)) or menos,
                                "fuente": f"football-data ({nombre})"}
                break
        ln = a_float(row.get("AHh"))
        for pa, pb, nombre in (("PAHH", "PAHA", "Pinnacle"), ("AvgAHH", "AvgAHA", "promedio de casas")):
            h, v = a_float(row.get(pa)), a_float(row.get(pb))
            if ln is not None and h and v and 1.05 <= h <= 6 and 1.05 <= v <= 6:
                out["handicap"] = {"linea_local": ln, "local": h, "visitante": v, "fuente": f"football-data ({nombre})"}
                break
        return out or None

    def _fd_fila(self, p, div, kick):
        for row in self._fd_fixtures():
            if (row.get("Div") or "").strip() != div:
                continue
            k = self._fd_fecha(row)
            if not k or abs((k - kick).total_seconds()) > 36 * 3600:
                continue
            if similitud(row.get("HomeTeam"), p["local"]["nombre"]) >= 0.75 and \
                    similitud(row.get("AwayTeam"), p["visitante"]["nombre"]) >= 0.75:
                return row
        return None

    def _cuotas_fd(self, p, div, kick):
        for row in self._fd_fixtures():
            if (row.get("Div") or "").strip() != div:
                continue
            k = self._fd_fecha(row)
            if not k or abs((k - kick).total_seconds()) > 36 * 3600:
                continue
            if similitud(row.get("HomeTeam"), p["local"]["nombre"]) >= 0.75 and \
                    similitud(row.get("AwayTeam"), p["visitante"]["nombre"]) >= 0.75:
                return self._fd_cuotas(row)
        return None

    def _fd_nombre(self, div, nombre):
        equipos = {r.get("HomeTeam") for r in self._fd_resultados(div) if r.get("HomeTeam")}
        mejor = max(equipos, key=lambda e: similitud(e, nombre), default=None)
        return mejor if mejor and similitud(mejor, nombre) >= 0.8 else None

    def _fd_recientes(self, div, nombre, kick):
        fd_nombre = self._fd_nombre(div, nombre)
        if not fd_nombre:
            return []
        salida = []
        for row in self._fd_resultados(div):
            h, a = row.get("HomeTeam"), row.get("AwayTeam")
            if fd_nombre not in (h, a):
                continue
            fecha, gl, gv = self._fd_fecha(row), a_float(row.get("FTHG")), a_float(row.get("FTAG"))
            if not fecha or fecha >= kick or gl is None or gv is None:
                continue
            es_l = h == fd_nombre
            gf, gc = (gl, gv) if es_l else (gv, gl)
            salida.append({
                "event_id": f"fd:{fecha.strftime('%Y%m%d')}:{h}-{a}", "fecha": iso(fecha), "rival": a if es_l else h,
                "rival_id": "", "condicion": "L" if es_l else "V", "gf": int(gf), "gc": int(gc),
                "resultado": "G" if gf > gc else ("E" if gf == gc else "P"), "competicion": f"fd:{div}",
                "nombre_competicion": "Liga (football-data)", "prorroga": False, "ciudad": None,
            })
        return sorted(salida, key=lambda r: r["fecha"], reverse=True)[:30]

    def _fd_tabla(self, div):
        actual = self._temporadas_fd()[0]
        tabla = {}
        for row in self._fd_resultados(div):
            if row.get("_temporada") != actual:
                continue
            gl, gv = a_float(row.get("FTHG")), a_float(row.get("FTAG"))
            h, a = row.get("HomeTeam"), row.get("AwayTeam")
            if gl is None or gv is None or not h or not a:
                continue
            for eq, gf, gc in ((h, gl, gv), (a, gv, gl)):
                t = tabla.setdefault(eq, {"id": f"fd:{eq}", "nombre": eq, "puntos": 0.0, "jugados": 0.0,
                                          "rank": None, "nota": "", "dg": 0.0, "gf": 0.0})
                t["jugados"] += 1
                t["dg"] += gf - gc
                t["gf"] += gf
                t["puntos"] += 3 if gf > gc else (1 if gf == gc else 0)
        return sorted(tabla.values(), key=lambda t: (-t["puntos"], -t["dg"], -t["gf"]))

    # ------------------------------------------------------------ respaldo
    def _respaldo(self, motivo):
        self.log.warning("Activando modo de respaldo: %s", motivo)
        cache = cargar_json(CACHE_EXTRACCION)
        margen = timedelta(minutes=float(self.cfg.get("minutos_minimos_antes_inicio", 20)))
        if isinstance(cache, dict):
            guardado = parse_fecha(cache.get("guardado_utc"))
            horas = float(self.cfg.get("respaldo", {}).get("usar_cache_horas", 24))
            if guardado and self.ahora - guardado <= timedelta(hours=horas):
                futuros = [p for p in cache.get("partidos") or []
                           if parse_fecha(p.get("kickoff_utc")) and parse_fecha(p["kickoff_utc"]) > self.ahora + margen]
                if futuros:
                    for p in futuros:
                        p["origen"] = "cache"
                    self.tracker.ok("Caché local (última extracción)")
                    self.log.warning("Usando %d partidos de la última extracción guardada (%s)",
                                     len(futuros), cache.get("guardado_utc"))
                    return futuros, "respaldo_cache"
        if self.cfg.get("respaldo", {}).get("usar_demo_si_falla_todo", True):
            self.tracker.ok("Datos DEMO internos")
            self.log.warning("Sin datos reales disponibles: se usan datos DEMO (ficticios)")
            return generar_datos_demo(self.ahora), "respaldo_demo"
        return [], "sin_datos"


# ===========================================================================
# Datos DEMO (solo para probar el programa sin red). Cuotas y resultados ficticios.
# ===========================================================================
def generar_datos_demo(ahora=None):
    ahora = ahora or datetime.now(timezone.utc)

    def f(dias=0.0, horas=0.0):
        return iso(ahora + timedelta(days=dias, hours=horas))

    def recientes(prefijo, lista):
        salida = []
        for i, item in enumerate(lista):
            d, rival, cond, gf, gc, comp = item[:6]
            prorroga = item[6] if len(item) > 6 else False
            rpos = item[7] if len(item) > 7 else None
            ciudad = item[8] if len(item) > 8 else None
            salida.append({"event_id": f"demo-{prefijo}-{i}", "fecha": f(-d), "rival": rival, "rival_id": "",
                           "condicion": cond, "gf": gf, "gc": gc,
                           "resultado": "G" if gf > gc else ("E" if gf == gc else "P"),
                           "competicion": comp, "nombre_competicion": NOMBRES_COMPETICIONES.get(comp, "Liga"),
                           "prorroga": prorroga, "ciudad": ciudad, "rival_posicion": rpos})
        return salida

    def proximo(prefijo, dias, rival, comp, cond="L", rpos=None):
        return [{"event_id": f"demo-{prefijo}-p", "fecha": f(dias), "rival": rival, "rival_id": "", "condicion": cond,
                 "competicion": comp, "nombre_competicion": NOMBRES_COMPETICIONES.get(comp, "Liga"),
                 "importante": comp in COMPETICIONES_IMPORTANTES, "rival_posicion": rpos}]

    def tabla(pos, pts, jug, n, total, n_desc, n_clas, lider, segundo, linea, fuera, salvado, desc):
        return {"posicion": pos, "puntos": pts, "jugados": jug, "total_equipos": n, "nota": "", "grupo": "demo",
                "n_descenso": n_desc, "n_clasificacion": n_clas, "partidos_totales": total, "pts_lider": lider,
                "pts_segundo": segundo, "pts_linea_clasif": linea, "pts_fuera_clasif": fuera,
                "pts_ultimo_salvado": salvado, "pts_primero_descenso": desc, "dg": 0}

    def partido(pid, lg, nombre_liga, horas, local, visita, estadio, cuotas, h2h=None, clima=None, ciudad=None):
        return {"id": f"demo:{pid}", "event_id": None, "fuente_partido": "DEMO", "liga_codigo": lg,
                "liga_nombre": nombre_liga, "es_copa": False, "kickoff_utc": f(horas=horas),
                "local": {"id": "", "nombre": local["nombre"]}, "visitante": {"id": "", "nombre": visita["nombre"]},
                "estadio": estadio, "neutral": False,
                "cuotas": {**cuotas, "fuente": "DEMO (cuotas ficticias)"},
                "contexto": {"local": local, "visitante": visita, "h2h": h2h or [], "noticias": [],
                             "clima": clima, "ciudad_partido": ciudad, "fuente_tabla": "DEMO"},
                "origen": "demo"}

    t_peru = dict(n=18, total=17, n_desc=0, n_clas=4, lider=21, segundo=19, linea=16, fuera=15, salvado=None, desc=None)
    cienciano = {"id": "", "nombre": "Cienciano", "ciudad_base": "Cusco",
                 "recientes": recientes("cie", [(7, "Sport Boys", "L", 2, 0, "per.1", False, 15, "Cusco"),
                                                (14, "Melgar", "V", 1, 1, "per.1", False, 5, "Arequipa"),
                                                (21, "ADT", "L", 3, 1, "per.1", False, 9, "Cusco"),
                                                (28, "Cusco FC", "V", 0, 1, "per.1", False, 6, "Cusco"),
                                                (35, "Atlético Grau", "L", 2, 1, "per.1", False, 12, "Cusco"),
                                                (42, "Sporting Cristal", "L", 1, 0, "per.1", False, 2, "Cusco")]),
                 "proximos": [], "tabla": tabla(8, 14, 9, **t_peru)}
    alianza = {"id": "", "nombre": "Alianza Lima", "ciudad_base": "Lima",
               "recientes": recientes("ali", [(2, "Nacional", "V", 1, 1, "conmebol.sudamericana", True, None, "Montevideo"),
                                              (7, "UTC", "L", 2, 0, "per.1", False, 11, "Lima"),
                                              (14, "Sporting Cristal", "V", 0, 2, "per.1", False, 2, "Lima"),
                                              (21, "Deportivo Garcilaso", "L", 1, 0, "per.1", False, 10, "Lima"),
                                              (28, "Melgar", "V", 1, 2, "per.1", False, 5, "Arequipa"),
                                              (35, "Comerciantes Unidos", "L", 3, 0, "per.1", False, 16, "Lima")]),
               "proximos": [], "tabla": tabla(3, 18, 9, **t_peru)}

    t_esp = dict(n=20, total=38, n_desc=3, n_clas=4, lider=34, segundo=31, linea=24, fuera=22, salvado=13, desc=12)
    valencia = {"id": "", "nombre": "Valencia", "ciudad_base": "Valencia",
                "recientes": recientes("val", [(7, "Girona", "V", 0, 2, "esp.1", False, 10), (14, "Sevilla", "L", 1, 2, "esp.1", False, 8),
                                               (21, "Osasuna", "V", 0, 1, "esp.1", False, 9), (28, "Getafe", "L", 2, 1, "esp.1", False, 14),
                                               (35, "Alavés", "V", 2, 2, "esp.1", False, 13), (42, "Celta Vigo", "L", 3, 1, "esp.1", False, 11)]),
                "proximos": [], "tabla": tabla(17, 13, 14, **t_esp)}
    betis = {"id": "", "nombre": "Real Betis", "ciudad_base": "Sevilla",
             "recientes": recientes("bet", [(2, "Legia Varsovia", "V", 2, 1, "uefa.europa.conf", False, None, "Warsaw"),
                                            (7, "Villarreal", "L", 1, 1, "esp.1", False, 4), (14, "Mallorca", "V", 2, 0, "esp.1", False, 15),
                                            (17, "Copenhague", "L", 1, 0, "uefa.europa.conf"), (21, "Atlético Madrid", "L", 0, 1, "esp.1", False, 3),
                                            (28, "Leganés", "V", 2, 2, "esp.1", False, 18)]),
             "proximos": proximo("bet", 4.2, "Fiorentina", "uefa.europa.conf"), "tabla": tabla(6, 22, 14, **t_esp)}

    t_ger = dict(n=18, total=34, n_desc=2, n_clas=4, lider=32, segundo=27, linea=22, fuera=20, salvado=10, desc=8)
    bayern = {"id": "", "nombre": "Bayern Munich", "ciudad_base": "Munich",
              "recientes": recientes("bay", [(4, "PSV", "L", 3, 1, "uefa.champions"), (7, "Stuttgart", "V", 2, 2, "ger.1", False, 6),
                                             (14, "Freiburg", "L", 4, 0, "ger.1", False, 9), (18, "Benfica", "V", 2, 0, "uefa.champions"),
                                             (21, "Leipzig", "V", 3, 2, "ger.1", False, 3), (28, "Bochum", "L", 5, 0, "ger.1", False, 17),
                                             (32, "Celtic", "L", 2, 0, "uefa.champions"), (35, "Hoffenheim", "V", 1, 1, "ger.1", False, 12),
                                             (42, "Werder Bremen", "L", 3, 0, "ger.1", False, 10)]),
              "proximos": proximo("bay", 3.1, "Real Madrid", "uefa.champions", "V"), "tabla": tabla(1, 32, 12, **t_ger)}
    mainz = {"id": "", "nombre": "Mainz", "ciudad_base": "Mainz",
             "recientes": recientes("mai", [(7, "Augsburg", "L", 1, 0, "ger.1", False, 13), (14, "Wolfsburg", "V", 1, 2, "ger.1", False, 11),
                                            (21, "Heidenheim", "L", 2, 2, "ger.1", False, 15), (28, "Union Berlin", "V", 0, 1, "ger.1", False, 12),
                                            (35, "Köln", "L", 1, 1, "ger.1", False, 14)]),
             "proximos": [], "tabla": tabla(17, 8, 12, **t_ger)}

    t_ita = dict(n=20, total=38, n_desc=3, n_clas=4, lider=30, segundo=29, linea=24, fuera=22, salvado=11, desc=9)
    juventus = {"id": "", "nombre": "Juventus", "ciudad_base": "Turin",
                "recientes": recientes("juv", [(7, "Lazio", "V", 0, 0, "ita.1", False, 7), (14, "Bologna", "L", 1, 1, "ita.1", False, 9),
                                               (21, "Genoa", "V", 1, 1, "ita.1", False, 15), (28, "Parma", "L", 1, 0, "ita.1", False, 14),
                                               (35, "Udinese", "V", 0, 0, "ita.1", False, 11), (42, "Como", "L", 2, 1, "ita.1", False, 10)]),
                "proximos": [], "tabla": tabla(5, 22, 13, **t_ita)}
    torino = {"id": "", "nombre": "Torino", "ciudad_base": "Turin",
              "recientes": recientes("tor", [(7, "Cagliari", "L", 1, 1, "ita.1", False, 16), (14, "Roma", "V", 0, 0, "ita.1", False, 6),
                                             (21, "Lecce", "L", 1, 1, "ita.1", False, 17), (28, "Verona", "V", 1, 0, "ita.1", False, 18),
                                             (35, "Monza", "L", 0, 0, "ita.1", False, 19), (42, "Empoli", "V", 0, 1, "ita.1", False, 13)]),
              "proximos": [], "tabla": tabla(11, 16, 13, **t_ita)}
    h2h_juv = [{"fecha": f(-200), "local": "Torino", "local_id": "", "visitante": "Juventus", "visitante_id": "",
                "goles_local": 1, "goles_visitante": 1, "competicion": "Serie A", "prorroga": False},
               {"fecha": f(-380), "local": "Juventus", "local_id": "", "visitante": "Torino", "visitante_id": "",
                "goles_local": 0, "goles_visitante": 0, "competicion": "Serie A", "prorroga": False},
               {"fecha": f(-560), "local": "Torino", "local_id": "", "visitante": "Juventus", "visitante_id": "",
                "goles_local": 0, "goles_visitante": 0, "competicion": "Serie A", "prorroga": False},
               {"fecha": f(-740), "local": "Juventus", "local_id": "", "visitante": "Torino", "visitante_id": "",
                "goles_local": 2, "goles_visitante": 0, "competicion": "Serie A", "prorroga": False}]

    t_fra = dict(n=18, total=34, n_desc=2, n_clas=4, lider=30, segundo=27, linea=21, fuera=20, salvado=10, desc=8)
    lens = {"id": "", "nombre": "Lens", "ciudad_base": "Lens",
            "recientes": recientes("len", [(7, "Rennes", "V", 1, 0, "fra.1"), (14, "Toulouse", "L", 2, 1, "fra.1"),
                                           (21, "Brest", "V", 0, 1, "fra.1"), (28, "Nice", "L", 1, 1, "fra.1"), (35, "Auxerre", "V", 2, 0, "fra.1")]),
            "proximos": [], "tabla": tabla(6, 20, 13, **t_fra)}
    nantes = {"id": "", "nombre": "Nantes", "ciudad_base": "Nantes",
              "recientes": recientes("nan", [(7, "Lyon", "L", 1, 2, "fra.1"), (14, "Angers", "V", 1, 0, "fra.1"),
                                             (21, "Metz", "L", 1, 1, "fra.1"), (28, "Monaco", "V", 0, 2, "fra.1"), (35, "Le Havre", "L", 2, 1, "fra.1")]),
              "proximos": [], "tabla": tabla(12, 15, 13, **t_fra)}

    return [
        partido("per-cie-ali", "per.1", "Liga 1 (Perú) [DEMO]", 26, cienciano, alianza,
                {"nombre": "Estadio Inca Garcilaso de la Vega", "ciudad": "Cusco", "pais": "Peru", "cesped_natural": True},
                {"local": 2.30, "empate": 3.20, "visitante": 3.10},
                clima={"ciudad": "Cusco", "temperatura": 15, "humedad": 55, "lluvia_mm": 0.0, "altitud": 3399}, ciudad="Cusco"),
        partido("esp-val-bet", "esp.1", "LaLiga (España) [DEMO]", 30, valencia, betis,
                {"nombre": "Mestalla", "ciudad": "Valencia", "pais": "Spain", "cesped_natural": True},
                {"local": 2.55, "empate": 3.30, "visitante": 2.80}, ciudad="Valencia"),
        partido("ger-bay-mai", "ger.1", "Bundesliga (Alemania) [DEMO]", 50, bayern, mainz,
                {"nombre": "Allianz Arena", "ciudad": "Munich", "pais": "Germany", "cesped_natural": True},
                {"local": 1.28, "empate": 6.25, "visitante": 9.50}, ciudad="Munich"),
        partido("ita-juv-tor", "ita.1", "Serie A (Italia) [DEMO]", 44, juventus, torino,
                {"nombre": "Allianz Stadium", "ciudad": "Turin", "pais": "Italy", "cesped_natural": True},
                {"local": 1.90, "empate": 3.30, "visitante": 4.50}, h2h=h2h_juv, ciudad="Turin"),
        partido("fra-len-nan", "fra.1", "Ligue 1 (Francia) [DEMO]", 28, lens, nantes,
                {"nombre": "Stade Bollaert-Delelis", "ciudad": "Lens", "pais": "France", "cesped_natural": True},
                {"local": 1.75, "empate": 3.60, "visitante": 4.80}, ciudad="Lens"),
    ]
