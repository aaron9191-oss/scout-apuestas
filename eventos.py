# -*- coding: utf-8 -*-
"""
eventos.py — eventos EXTERNOS de cada club que duran más que una semana de titulares:
protestas o acoso de hinchas, presión de la directiva, cambio de técnico, crisis.

El lector de noticias normal solo mira ~10 días y se llena de «previas» del propio partido; un episodio como las protestas del Carrington
(hinchas encerrando al plantel) queda fuera a las dos semanas, aunque su efecto emocional dure semanas. Aquí se hacen búsquedas dirigidas
(Google News RSS, sin claves) con ventana de 35 días y se guarda lo encontrado en data/eventos_equipo.json (se renueva cada ~20 h por club).
Las notas entran al motor de contexto como titulares «de evento» (ver context_engine). Un fallo aquí NUNCA detiene el análisis.
"""
import os
import random
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests

from config import BASE_DIR
from scraper import normalizar, similitud
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "eventos_equipo.json")
UA = "scout-apuestas/1.0 (https://github.com/aaron9191-oss/scout-apuestas; proyecto personal) python-requests"
VENTANA_DIAS = 35
CONSULTAS = {
    "presion_externa": ('(fans OR supporters OR hinchas OR aficionados) (protest OR protesters OR confront OR confronted OR abuse OR harassed OR threatened '
                        'OR "training ground" OR protesta OR increpan OR acoso OR amenazas OR agresion)'),
    "tecnico_nuevo": '(appointed OR sacked OR "new manager" OR "new head coach" OR "parts ways" OR nuevo entrenador OR destituido OR cesado)',
}
# Un titular cuenta como evento solo si, además de nombrar al club, trae alguna de estas palabras (normalizadas, sin tildes)
CLAVES_OK = {
    "presion_externa": (" protest", "fans confront", "confronted players", "confronted by fans", "death threats", "harass the", "harassed players", "harassing players", "ultimatum", "angry fans", "fans trapped", "fan anger", "mutiny", "unrest",
                        "block team coach", "protesta", "increpa", "acoso", "amenazas", "agreden", "boicot", "boycott"),
    "tecnico_nuevo": ("appoint", "sacked", "new manager", "new head coach", "parts ways", "fired", "named manager", "nuevo entrenador",
                      "nuevo tecnico", "destituid", "cesad", "takes charge", "first win", "first game in charge", "debut"),
}


def _rss(q, sesion):
    url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-GB&gl=GB&ceid=GB:en"
    for intento in range(3):
        try:
            r = sesion.get(url, timeout=(6, 15))
            if r.status_code in (429, 503):
                time.sleep(3 + 4 * intento + random.random() * 2)
                continue
            r.raise_for_status()
            raiz = ET.fromstring(r.content)
            break
        except (requests.RequestException, ET.ParseError):
            time.sleep(1.5)
    else:
        return None
    out = []
    for it in raiz.iter("item"):
        t = (it.findtext("title") or "").strip()
        fe = it.find("source")
        fuente = (fe.text or "").strip() if fe is not None else ""
        if fuente and t.endswith(" - " + fuente):
            t = t[: -(len(fuente) + 3)].strip()
        try:
            f = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (TypeError, ValueError):
            f = None
        if t:
            out.append({"titular": t, "fuente": fuente or "Google News", "url": (it.findtext("link") or "").strip(), "fecha": f})
    return out


def _buscar(equipo, sesion):
    hallados = []
    for tipo, cons in CONSULTAS.items():
        res = _rss(f'"{equipo}" {cons} when:{VENTANA_DIAS}d', sesion)
        if res is None:
            return None  # límite o caída: se reintenta en otra corrida
        n = normalizar(equipo)
        for a in res[:15]:
            t = normalizar(a["titular"])
            if n.split()[-1] not in t and n not in t:
                continue
            if any(x in t for x in ("recalls", "recalled", "remembers", "years ago", "throwback", " women", "femenino", "feminas", " u21", " u23", " u19", " after man united protests", "after manchester united protests")):
                continue   # recuerdos y notas sobre OTRO club
            if any(k in (" " + t) for k in CLAVES_OK[tipo]):
                hallados.append({**a, "tipo": tipo})
        time.sleep(0.8)
    # sin repetidos, más recientes primero, máximo 4 por club
    vistos, out = set(), []
    for a in sorted(hallados, key=lambda x: x.get("fecha") or "", reverse=True):
        k = normalizar(a["titular"])[:60]
        if k not in vistos:
            vistos.add(k)
            out.append(a)
    return out[:4]


def actualizar(equipos, log=None, tope=60, vigencia_horas=20):
    """Renueva (como mucho `tope` clubes por corrida) y devuelve {equipo: [eventos]}."""
    datos = cargar_json(RUTA, por_defecto={}) or {}
    ahora = datetime.now(timezone.utc)
    sesion = requests.Session()
    sesion.headers.update({"User-Agent": UA, "Accept-Language": "en,es;q=0.8"})
    consultas = 0
    for eq in equipos:
        e = datos.get(eq)
        if e:
            try:
                if ahora - datetime.fromisoformat(e["consultado"]) < timedelta(hours=vigencia_horas):
                    continue
            except (KeyError, ValueError):
                pass
        if consultas >= tope:
            break
        consultas += 1
        try:
            items = _buscar(eq, sesion)
        except Exception as exc:  # noqa: BLE001
            if log:
                log.warning("Eventos de %s: %s", eq, str(exc)[:80])
            continue
        if items is None:
            if log:
                log.warning("Google News pide esperar: se sigue en la próxima corrida")
            break
        datos[eq] = {"consultado": ahora.isoformat(), "items": items}
    # limpia lo que ya salió de la ventana
    corte = (ahora - timedelta(days=VENTANA_DIAS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for eq, e in datos.items():
        e["items"] = [a for a in e.get("items", []) if (a.get("fecha") or "9") >= corte]
    try:
        guardar_json_atomico(RUTA, datos)
    except OSError:
        pass
    if log:
        log.info("Eventos externos: %d clubes consultados, %d con eventos", consultas, sum(1 for e in datos.values() if e.get("items")))
    return {eq: e.get("items", []) for eq, e in datos.items()}


def para_partido(eventos, nombre):
    """Titulares-evento de un club, con el formato de los artículos del motor de contexto."""
    mejor, bs = [], 0.0
    for eq, items in (eventos or {}).items():
        s = similitud(nombre, eq)
        if s > bs and items:
            mejor, bs = items, s
    if bs < 0.85:
        return []
    return [{"titular": a["titular"], "fecha": a.get("fecha"), "fuente": a.get("fuente"), "url": a.get("url"), "para": nombre, "evento": True,
             "idioma": "en", "tipo_evento": a.get("tipo")} for a in mejor]
