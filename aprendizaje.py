# -*- coding: utf-8 -*-
"""
aprendizaje.py
--------------
El programa aprende de sus propios errores, con tres mecanismos prudentes (siempre se encogen hacia «no cambiar nada» cuando hay pocos datos):

  1. Calibración (λ): cuánto confiar en el contexto frente al precio del mercado. Se ajusta con TODOS los partidos resueltos
     (cientos por semana), no solo con las apuestas. λ nunca sube de 1: el aprendizaje solo puede quitarle peso al contexto, no inventar ventaja.
  2. Peso por regla de contexto: cada una de las 30 reglas se mide por separado (¿mejora o empeora la predicción cuando está activa?).
     Con 30+ partidos y evidencia clara, su peso baja (o sube hasta 1,5×). Nunca llega a cero: se sigue mostrando, pero casi sin influencia.
  3. Segmentos que pierden: liga, rango de cuota, tipo de apuesta, hora, día y tensión. Si un segmento tiene 25+ apuestas y su rendimiento
     es negativo con un 90 % de confianza, el veredicto pasa a «Evitar» mientras siga así.

Resultado en data/aprendizaje.json (lo leen value_calculator y context_engine; la página lo explica).
"""
import math
import os
from datetime import datetime, timezone

from config import BASE_DIR
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "aprendizaje.json")
R3 = ("local", "empate", "visitante")
N0_LAMBDA = 150          # pseudo-partidos que anclan λ en su valor previo (1.0)
MIN_REGLA = 30           # partidos mínimos para tocar el peso de una regla
MIN_SEGMENTO = 25        # apuestas mínimas para bloquear un segmento
Z90 = 1.2816
POR_DEFECTO = {"lam": 1.0, "mult": {}, "bloqueos": [], "segmentos": [], "reglas": [], "resumen": {}, "actualizado": None}
_cache = {"mt": None, "d": None}


def cargar():
    try:
        mt = os.path.getmtime(RUTA)
    except OSError:
        return dict(POR_DEFECTO)
    if _cache["mt"] != mt:
        d = cargar_json(RUTA, por_defecto=None)
        _cache["d"] = d if isinstance(d, dict) else dict(POR_DEFECTO)
        _cache["mt"] = mt
    return _cache["d"]


def lam():
    try:
        return max(0.0, min(1.0, float(cargar().get("lam", 1.0))))
    except (TypeError, ValueError):
        return 1.0


def mult(codigo):
    try:
        return float((cargar().get("mult") or {}).get(codigo, 1.0))
    except (TypeError, ValueError):
        return 1.0


def bloqueos_de(claves):
    """Motivos de bloqueo que aplican a una lista de segmentos (vacía = ninguno)."""
    mapa = {b["clave"]: b for b in cargar().get("bloqueos", [])}
    return [mapa[c] for c in claves if c in mapa]


def mezclar(pb, pc, lam_):
    """p ∝ pb^(1-λ) · pc^λ  (λ=0 mercado puro, λ=1 contexto completo)."""
    bruto = {r: (pb[r] ** (1 - lam_)) * (pc[r] ** lam_) for r in R3}
    s = sum(bruto.values())
    return {r: bruto[r] / s for r in R3}


def _ll_mezcla(res, lam_):
    t = 0.0
    for e in res:
        b = [e["pb"][i] ** (1 - lam_) * e["pc"][i] ** lam_ for i in range(3)]
        s = sum(b)
        t += -math.log(max(1e-6, b[e["o"]] / s))
    return t


def _media_se(n, s, s2):
    m = s / n
    var = max(0.0, s2 / n - m * m)
    return m, math.sqrt(var / n) if n > 1 else float("inf")


def recalcular(estado):
    """`estado` = Predicciones.d. Devuelve el dict de aprendizaje (y lo guarda)."""
    res = estado.get("resueltas", [])
    ag = estado.get("agregado", {})
    n = len(res)
    out = dict(POR_DEFECTO)
    out["mult"], out["bloqueos"], out["segmentos"], out["reglas"] = {}, [], [], []
    # --- 1) λ global
    lam_hat, lam_s, info = 1.0, 1.0, {}
    if n >= 20:
        grilla = [i / 20 for i in range(0, 21)]
        lls = {g: _ll_mezcla(res, g) for g in grilla}
        lam_hat = min(grilla, key=lambda g: lls[g])
        lam_s = 1.0 + (lam_hat - 1.0) * n / (n + N0_LAMBDA)
        # ¿el contexto aporta? diferencia media de pérdida logarítmica (mercado - contexto): + = el contexto ayuda
        dif = [(-math.log(max(1e-6, e["pb"][e["o"]]))) - (-math.log(max(1e-6, e["pc"][e["o"]]))) for e in res]
        m = sum(dif) / n
        se = math.sqrt(max(0.0, sum((x - m) ** 2 for x in dif) / max(1, n - 1)) / n)
        info = {"ll_mercado": round(lls[0.0] / n, 4), "ll_contexto": round(lls[1.0] / n, 4), "ll_aprendido": round(_ll_mezcla(res, lam_s) / n, 4),
                "dif_media": round(m, 5), "dif_se": round(se, 5), "z": round(m / se, 2) if se > 0 else 0.0}
    out["lam"] = round(lam_s, 3)
    # --- 2) peso por regla
    filas = []
    for cod, a in ag.get("reglas", {}).items():
        if a["n"] < 1:
            continue
        m, se = _media_se(a["n"], a["s"], a["s2"])
        z = m / se if se and se != float("inf") and se > 0 else 0.0
        mult_ = 1.0
        if a["n"] >= MIN_REGLA:
            # quitar peso es fácil (z <= -1); darle más peso exige evidencia fuerte (z >= 3 y 100+ partidos): hay 30 reglas y alguna saldrá «buena» solo por azar
            if z <= -1.0:
                mult_ = max(0.1, 1.0 + z / 6.0)
            elif z >= 3.0 and a["n"] >= 100:
                mult_ = min(1.25, 1.0 + (z - 2.0) / 8.0)
            if mult_ != 1.0:
                out["mult"][cod] = round(mult_, 3)
        filas.append({"codigo": cod, "n": a["n"], "dif": round(m, 5), "z": round(z, 2), "mult": round(mult_, 2),
                      "estado": ("ayuda" if (a["n"] >= 100 and z >= 3.0) else ("estorba" if (a["n"] >= MIN_REGLA and z <= -1.5) else
                                 ("sin datos" if a["n"] < MIN_REGLA else "neutra")))})
    out["reglas"] = sorted(filas, key=lambda x: -x["n"])
    # --- 3) segmentos que pierden
    segs = []
    for clave, s in ag.get("segmentos", {}).items():
        if s["n"] < 1:
            continue
        m, se = _media_se(s["n"], s["u"], s["u2"])
        sup = m + Z90 * se
        estado_ = "pocos datos"
        if s["n"] >= MIN_SEGMENTO:
            estado_ = "bloqueado" if sup < 0 else ("favorable" if m - Z90 * se > 0 else "neutro")
        segs.append({"clave": clave, "n": s["n"], "ganadas": s["g"], "roi": round(m * 100, 1), "limite_alto": round(sup * 100, 1) if se != float("inf") else None, "estado": estado_})
        if estado_ == "bloqueado":
            out["bloqueos"].append({"clave": clave, "n": s["n"], "roi": round(m * 100, 1), "limite_alto": round(sup * 100, 1)})
    out["segmentos"] = sorted(segs, key=lambda x: -x["n"])[:40]
    ap = ag.get("apuestas", {"n": 0, "g": 0, "u": 0.0})
    out["resumen"] = {"partidos_resueltos": n, "apuestas": ap["n"], "ganadas": ap["g"], "ganancia_u": round(ap["u"], 2),
                      "roi_pct": round(100 * ap["u"] / ap["n"], 1) if ap["n"] else None,
                      "lam_estimado": lam_hat, "lam": out["lam"], "calidad": info,
                      "min_regla": MIN_REGLA, "min_segmento": MIN_SEGMENTO}
    out["actualizado"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        guardar_json_atomico(RUTA, out)
        _cache["mt"] = None
    except OSError:
        pass
    return out
