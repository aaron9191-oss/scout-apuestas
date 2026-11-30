"""
storage_and_logger.py
---------------------
- Logger central: escribe errores y eventos en logs/errores.log (rotativo) y en consola.
- Historial persistente de alertas en data/historial_partidos.json y .csv,
  sin duplicar alertas idénticas consecutivas (misma selección, misma cuota,
  mismos contextos).
- Utilidades de guardado atómico de JSON y exportación de reportes.
"""
import csv
import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_FILE = os.path.join(LOG_DIR, "errores.log")
HIST_JSON = os.path.join(DATA_DIR, "historial_partidos.json")
HIST_CSV = os.path.join(DATA_DIR, "historial_partidos.csv")

_lock_logger = threading.Lock()
_consola_handler = None


def asegurar_directorios():
    for ruta in (LOG_DIR, DATA_DIR, os.path.join(DATA_DIR, "cache_http")):
        os.makedirs(ruta, exist_ok=True)


def get_logger(nombre=None):
    """Devuelve el logger 'scout' (o un hijo) ya configurado."""
    global _consola_handler
    raiz = logging.getLogger("scout")
    with _lock_logger:
        if not raiz.handlers:
            asegurar_directorios()
            raiz.setLevel(logging.DEBUG)
            fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                                    "%Y-%m-%d %H:%M:%S")
            archivo = RotatingFileHandler(LOG_FILE, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
            archivo.setLevel(logging.INFO)
            archivo.setFormatter(fmt)
            _consola_handler = logging.StreamHandler()
            _consola_handler.setLevel(logging.WARNING)
            _consola_handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
            raiz.addHandler(archivo)
            raiz.addHandler(_consola_handler)
            raiz.propagate = False
    return raiz.getChild(nombre) if nombre else raiz


def nivel_consola(verbose=False):
    get_logger()
    if _consola_handler is not None:
        _consola_handler.setLevel(logging.INFO if verbose else logging.WARNING)


def ahora_utc():
    return datetime.now(timezone.utc)


def guardar_json_atomico(ruta, datos):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    tmp = f"{ruta}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, ruta)


def cargar_json(ruta, por_defecto=None):
    if not os.path.exists(ruta):
        return por_defecto
    try:
        with open(ruta, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        log = get_logger("storage")
        respaldo = f"{ruta}.corrupto-{ahora_utc().strftime('%Y%m%d%H%M%S')}"
        try:
            os.replace(ruta, respaldo)
            log.error("Archivo JSON dañado %s (%s). Copia movida a %s", ruta, exc, respaldo)
        except OSError:
            log.error("Archivo JSON dañado %s (%s)", ruta, exc)
        return por_defecto


CSV_CAMPOS = [
    "registrado_en", "alerta_id", "partido_id", "liga", "fecha_hora_local", "local", "visitante",
    "mercado_sugerido", "cuota_seleccion", "prob_justa_pct", "prob_ajustada_pct", "edge_pp", "ev_pct",
    "context_score_seleccion", "contextos", "fuente_cuotas", "modo_datos", "firma",
]


def fila_plana(ficha, registrado_en=""):
    sel = ficha.get("seleccion")
    probs = (ficha.get("probabilidades") or {}).get(sel, {})
    return {
        "registrado_en": registrado_en,
        "alerta_id": ficha.get("alerta_id"),
        "partido_id": ficha.get("partido_id"),
        "liga": ficha.get("liga"),
        "fecha_hora_local": ficha.get("fecha_hora_local"),
        "local": ficha.get("local"),
        "visitante": ficha.get("visitante"),
        "mercado_sugerido": ficha.get("mercado_sugerido"),
        "cuota_seleccion": ficha.get("cuota_seleccion"),
        "prob_justa_pct": probs.get("justa"),
        "prob_ajustada_pct": probs.get("ajustada"),
        "edge_pp": ficha.get("edge_pp"),
        "ev_pct": ficha.get("ev_pct"),
        "context_score_seleccion": ficha.get("context_score_seleccion"),
        "contextos": " | ".join(c["nombre"] + f" ({c['equipo']})" for c in ficha.get("contextos_activados", [])),
        "fuente_cuotas": ficha.get("fuente_cuotas"),
        "modo_datos": ficha.get("modo_datos"),
        "firma": ficha.get("firma", ""),
    }


class HistoryStore:
    """Historial persistente de alertas (JSON + CSV) con control de duplicados."""

    def __init__(self, ruta_json=HIST_JSON, ruta_csv=HIST_CSV, max_registros=20000, compacto=False):
        asegurar_directorios()
        self.ruta_json = ruta_json
        self.ruta_csv = ruta_csv
        self.max_registros = max_registros
        self.compacto = compacto  # historial liviano (para guardarlo en git en la versión web)
        self.log = get_logger("storage")
        self._lock = threading.Lock()

    @staticmethod
    def firma(ficha):
        base = {
            "sel": ficha.get("seleccion"),
            "cuota": round(float(ficha.get("cuota_seleccion") or 0), 2),
            "ctx": sorted(f"{c['codigo']}:{c['equipo']}" for c in ficha.get("contextos_activados", [])),
            "ev": round(float(ficha.get("ev_pct") or 0), 1),
        }
        return hashlib.md5(json.dumps(base, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def registrar(self, fichas):
        """Guarda las fichas nuevas o con cambios. Devuelve (nuevas, repetidas)."""
        nuevas, repetidas = [], []
        with self._lock:
            historial = cargar_json(self.ruta_json, por_defecto=[]) or []
            if not isinstance(historial, list):
                historial = []
            ultima_firma = {}
            for reg in historial:
                ultima_firma[reg.get("alerta_id")] = reg.get("firma")
            marca = ahora_utc().isoformat(timespec="seconds")
            for ficha in fichas:
                ficha["firma"] = self.firma(ficha)
                if ultima_firma.get(ficha["alerta_id"]) == ficha["firma"]:
                    repetidas.append(ficha)
                    continue
                registro = dict(ficha)
                if self.compacto:
                    registro.pop("datos_disponibles", None)
                    registro.pop("noticias", None)
                    registro["contextos_activados"] = [
                        {k: c.get(k) for k in ("codigo", "nombre", "equipo", "impacto_seleccion", "a_favor")}
                        for c in registro.get("contextos_activados", [])]
                registro["registrado_en"] = marca
                historial.append(registro)
                nuevas.append(ficha)
            if nuevas:
                historial = historial[-self.max_registros:]
                try:
                    guardar_json_atomico(self.ruta_json, historial)
                    self._anexar_csv(nuevas, marca)
                except OSError as exc:
                    self.log.error("No se pudo escribir el historial: %s", exc)
        self.log.info("Historial: %d alertas nuevas/cambiadas, %d repetidas sin cambios", len(nuevas), len(repetidas))
        return nuevas, repetidas

    def _anexar_csv(self, fichas, marca):
        existe = os.path.exists(self.ruta_csv) and os.path.getsize(self.ruta_csv) > 0
        with open(self.ruta_csv, "a", newline="", encoding="utf-8-sig") as fh:
            escritor = csv.DictWriter(fh, fieldnames=CSV_CAMPOS)
            if not existe:
                escritor.writeheader()
            for ficha in fichas:
                escritor.writerow(fila_plana(ficha, marca))


def exportar_reporte(fichas, meta, ruta_csv, ruta_json):
    """Exporta el reporte de la corrida actual (se sobrescribe en cada corrida)."""
    guardar_json_atomico(ruta_json, {**meta, "seleccionados": fichas})
    with open(ruta_csv, "w", newline="", encoding="utf-8-sig") as fh:
        campos = [c for c in CSV_CAMPOS if c != "registrado_en"] + ["por_que"]
        escritor = csv.DictWriter(fh, fieldnames=campos, extrasaction="ignore")
        escritor.writeheader()
        for ficha in fichas:
            fila = fila_plana(ficha)
            fila["por_que"] = ficha.get("por_que", "").replace("\n", " ")
            escritor.writerow(fila)
