"""
noticias_global.py
------------------
Noticias de TODO el mundo, en varios idiomas, sin claves de API:

  * Google News RSS (ediciones en inglés, español, portugués, italiano, alemán y francés,
    más la edición local de la liga).
  * GDELT (respaldo opcional; si no responde se ignora).

Para cada partido busca titulares recientes de cada equipo y los deja en
m["contexto"]["noticias"]. Si hay una clave de Gemini (opcional) se usa para leer los
titulares de verdad (cualquier idioma) y resumirlos en español; si no, el motor de contexto
usa su lectura por palabras clave. Un fallo aquí NUNCA detiene el análisis.
"""
import hashlib
import json
import os
import random
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests

from config import BASE_DIR
from scraper import normalizar, parse_fecha

CACHE_NOTICIAS = os.path.join(BASE_DIR, "data", "cache_noticias.json")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# (hl, gl, ceid)
ED_EN = ("en-US", "US", "US:en")
ED_ES = ("es-419", "MX", "MX:es-419")
ED_PT = ("pt-BR", "BR", "BR:pt-419")
ED_IT = ("it", "IT", "IT:it")
ED_DE = ("de", "DE", "DE:de")
ED_FR = ("fr", "FR", "FR:fr")
ED_UK = ("en-GB", "GB", "GB:en")
ED_ESP = ("es", "ES", "ES:es")
ED_PE = ("es-419", "PE", "PE:es-419")
ED_AR = ("es-419", "AR", "AR:es-419")

EDICIONES_LIGA = {
    "eng.1": [ED_UK, ED_EN, ED_ES],
    "esp.1": [ED_ESP, ED_EN, ED_ES],
    "ita.1": [ED_IT, ED_EN, ED_ES],
    "ger.1": [ED_DE, ED_EN, ED_ES],
    "fra.1": [ED_FR, ED_EN, ED_ES],
    "per.1": [ED_PE, ED_ES, ED_EN],
    "arg.1": [ED_AR, ED_ES, ED_EN],
    "bra.1": [ED_PT, ED_ES, ED_EN],
    "mex.1": [ED_ES, ED_EN, ED_PT],
}
EDICIONES_DEFECTO = [ED_EN, ED_ES, ED_PT]
TERMINOS_FUTBOL = "(football OR fútbol OR futebol OR calcio OR Fußball OR soccer)"


class CacheNoticias:
    """Caché en disco (TTL en minutos) para no repetir consultas entre corridas cercanas."""

    def __init__(self, ttl_min):
        self.ttl = ttl_min * 60
        self.datos = {}
        try:
            with open(CACHE_NOTICIAS, "r", encoding="utf-8") as fh:
                self.datos = json.load(fh)
        except (OSError, ValueError):
            self.datos = {}
        self.sucio = False

    def get(self, clave):
        reg = self.datos.get(clave)
        if reg and time.time() - reg.get("ts", 0) < self.ttl:
            return reg.get("items")
        return None

    def put(self, clave, items):
        self.datos[clave] = {"ts": time.time(), "items": items}
        self.sucio = True

    def guardar(self):
        if not self.sucio:
            return
        limite = time.time() - 6 * 3600
        self.datos = {k: v for k, v in self.datos.items() if v.get("ts", 0) > limite}
        try:
            os.makedirs(os.path.dirname(CACHE_NOTICIAS), exist_ok=True)
            with open(CACHE_NOTICIAS, "w", encoding="utf-8") as fh:
                json.dump(self.datos, fh, ensure_ascii=False)
        except OSError:
            pass


class NoticiasGlobal:
    def __init__(self, cfg, tracker, log):
        self.cfg = cfg.get("noticias_global", {})
        self.dias = int(cfg["umbrales"].get("dias_noticias", 10))
        self.tracker = tracker
        self.log = log
        self.sesion = requests.Session()
        self.sesion.headers.update({"User-Agent": UA, "Accept-Language": "en,es;q=0.8"})
        self.cache = CacheNoticias(float(self.cfg.get("cache_minutos", 90)))
        self.gdelt_ok = bool(self.cfg.get("usar_gdelt", True))
        self.gdelt_llamadas = 0
        self.gdelt_ultima = 0.0
        self.por_equipo = {}

    # ------------------------------------------------------------------ Google News
    def _google(self, nombre, edicion):
        hl, gl, ceid = edicion
        clave = f"gn|{normalizar(nombre)}|{ceid}"
        cacheado = self.cache.get(clave)
        if cacheado is not None:
            self.tracker.cache("Google News RSS")
            return cacheado
        q = f'"{nombre}" {TERMINOS_FUTBOL} when:{max(1, self.dias)}d'
        url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl={hl}&gl={gl}&ceid={ceid}"
        raiz = None
        ultimo_error = ""
        for intento in range(3):  # Google limita ráfagas (429/503): se espera y se reintenta
            try:
                r = self.sesion.get(url, timeout=(6, 15))
                if r.status_code in (429, 503):
                    ultimo_error = f"HTTP {r.status_code}"
                    time.sleep(3 + 4 * intento + random.random() * 2)
                    continue
                r.raise_for_status()
                raiz = ET.fromstring(r.content)
                break
            except (requests.RequestException, ET.ParseError) as exc:
                ultimo_error = str(exc)[:120]
                time.sleep(1.5)
        if raiz is None:
            self.tracker.fallo("Google News RSS", ultimo_error)
            return []
        items = []
        for it in raiz.iter("item"):
            titulo = (it.findtext("title") or "").strip()
            fuente_el = it.find("source")
            fuente = (fuente_el.text or "").strip() if fuente_el is not None else ""
            if fuente and titulo.endswith(" - " + fuente):
                titulo = titulo[: -(len(fuente) + 3)].strip()
            try:
                fecha = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
                fecha = fecha.strftime("%Y-%m-%dT%H:%M:%SZ")
            except (TypeError, ValueError):
                fecha = None
            if titulo:
                items.append({"titular": titulo, "fuente": fuente or "Google News", "url": (it.findtext("link") or "").strip(),
                              "fecha": fecha, "idioma": hl.split("-")[0], "origen": "Google News"})
        items = items[:15]
        self.cache.put(clave, items)
        self.tracker.ok("Google News RSS")
        return items

    # ------------------------------------------------------------------ GDELT (respaldo)
    def _gdelt(self, nombre):
        if not self.gdelt_ok or self.gdelt_llamadas >= int(self.cfg.get("max_gdelt", 12)):
            return []
        clave = f"gd|{normalizar(nombre)}"
        cacheado = self.cache.get(clave)
        if cacheado is not None:
            self.tracker.cache("GDELT")
            return cacheado
        espera = 5.5 - (time.time() - self.gdelt_ultima)  # GDELT pide ~1 consulta cada 5 s
        if espera > 0:
            time.sleep(espera)
        self.gdelt_llamadas += 1
        self.gdelt_ultima = time.time()
        params = {"query": f'"{nombre}" (football OR soccer OR fútbol OR futebol OR calcio)', "mode": "artlist",
                  "format": "json", "timespan": f"{max(1, self.dias)}d", "maxrecords": 12, "sort": "datedesc"}
        try:
            r = self.sesion.get("https://api.gdeltproject.org/api/v2/doc/doc", params=params, timeout=(6, 20))
            r.raise_for_status()
            arts = r.json().get("articles") or []
        except (requests.RequestException, ValueError) as exc:
            self.gdelt_ok = False  # si falla una vez, no se insiste en esta corrida
            self.tracker.fallo("GDELT", str(exc)[:120])
            return []
        items = []
        for a in arts:
            fecha = None
            m = re.match(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z", a.get("seendate") or "")
            if m:
                fecha = "{}-{}-{}T{}:{}:{}Z".format(*m.groups())
            if a.get("title"):
                items.append({"titular": a["title"].strip(), "fuente": a.get("domain") or "GDELT", "url": a.get("url") or "",
                              "fecha": fecha, "idioma": (a.get("language") or "")[:2].lower(), "origen": "GDELT"})
        self.cache.put(clave, items)
        self.tracker.ok("GDELT")
        return items

    # ------------------------------------------------------------------ por equipo
    def noticias_equipo(self, nombre, liga):
        clave = (normalizar(nombre), liga)
        if clave in self.por_equipo:
            return self.por_equipo[clave]
        ediciones = EDICIONES_LIGA.get(liga, EDICIONES_DEFECTO)[: int(self.cfg.get("ediciones_por_equipo", 3))]
        items = []
        for ed in ediciones:
            items += self._google(nombre, ed)
        if len(items) < int(self.cfg.get("minimo_antes_gdelt", 3)):
            items += self._gdelt(nombre)
        limite = datetime.now(timezone.utc) - timedelta(days=self.dias)
        vistos, salida = set(), []
        for it in sorted(items, key=lambda x: x.get("fecha") or "", reverse=True):
            f = parse_fecha(it.get("fecha"))
            if f and f < limite:
                continue
            k = re.sub(r"\W+", "", normalizar(it["titular"]))[:70]
            if k in vistos:
                continue
            vistos.add(k)
            it = dict(it, para=nombre, descripcion="")
            salida.append(it)
        salida = salida[: int(self.cfg.get("max_titulares_equipo", 12))]
        self.por_equipo[clave] = salida
        return salida

    def enriquecer(self, partidos, gemini=None):
        """Añade titulares mundiales a cada partido con cuotas. Devuelve cuántos partidos se enriquecieron."""
        candidatos = [p for p in partidos if p.get("cuotas") and p.get("contexto")]
        candidatos.sort(key=lambda p: p.get("kickoff_utc") or "")
        candidatos = candidatos[: int(self.cfg.get("max_partidos", 40))]
        # 1) Descarga en paralelo de los titulares de todos los equipos
        equipos = {}
        for p in candidatos:
            for lado in ("local", "visitante"):
                equipos[(p[lado]["nombre"], p["liga_codigo"])] = True
        with ThreadPoolExecutor(max_workers=int(self.cfg.get("hilos", 4))) as ex:
            list(ex.map(lambda k: self._seguro(k), equipos))
        # 2) Se adjuntan a cada partido (y, si hay Gemini, se leen con IA)
        for p in candidatos:
            try:
                tl = self.noticias_equipo(p["local"]["nombre"], p["liga_codigo"])
                tv = self.noticias_equipo(p["visitante"]["nombre"], p["liga_codigo"])
                if gemini is not None and gemini.disponible and (tl or tv):
                    gemini.analizar_partido(p, tl, tv)
                p["contexto"]["noticias"] = list(p["contexto"].get("noticias") or []) + tl + tv
                p["contexto"]["noticias_mundo"] = len(tl) + len(tv)
            except Exception:  # noqa: BLE001
                self.log.exception("Noticias globales: fallo con %s vs %s", p["local"]["nombre"], p["visitante"]["nombre"])
        self.cache.guardar()
        if gemini is not None:
            gemini.guardar_cache()
        return len(candidatos)

    def _seguro(self, clave):
        try:
            self.noticias_equipo(*clave)
        except Exception:  # noqa: BLE001
            self.log.exception("Noticias globales: fallo con %s", clave[0])
