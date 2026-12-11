"""
modelo_validado.py
------------------
Señales de contexto que SÍ se pueden medir igual en el histórico y en vivo, y sus coeficientes
APRENDIDOS y VALIDADOS por backtest (ver backtest.py). Es la parte "probada" de la app.

Idea: el mercado (cuota sin margen) es el punto de partida. Sobre su logit se suma un ajuste pequeño
    logit_k' = logit_k + escala * (X · B_k)
donde B se estimó con regresión regularizada sobre miles de partidos y `escala` (0 a 1,5) se eligió por
validación fuera de muestra (walk-forward por temporadas). Si el backtest muestra que las señales no
aportan, `escala` queda en 0 y el modelo devuelve exactamente el mercado: nunca inventa ventajas.
"""
import json
import math
import os

from storage_and_logger import DATA_DIR

RUTA = os.path.join(DATA_DIR, "modelo_validado.json")
NOMBRES = [
    "descanso_dif", "poco_descanso_local", "poco_descanso_visita",
    "forma5_dif", "dif_goles5_dif",
    "racha_derrotas_local", "racha_derrotas_visita",
    "racha_invicta_local", "racha_invicta_visita",
    "goleada_en_contra_local", "goleada_en_contra_visita",
    "racha_empates_local", "racha_empates_visita",
]
RES = ("local", "empate", "visitante")


def rasgos_equipo(hist, fecha):
    """hist: lista [(fecha_datetime, goles_favor, goles_contra), ...] ordenada ascendente, solo partidos PREVIOS."""
    prev = [h for h in hist if h[0] < fecha]
    if not prev:
        return None
    u5 = prev[-5:]
    pts = [3 if gf > gc else (1 if gf == gc else 0) for _, gf, gc in u5]
    descanso = min(14.0, (fecha - prev[-1][0]).total_seconds() / 86400.0)
    rd = 0
    for _, gf, gc in reversed(prev):
        if gf < gc:
            rd += 1
        else:
            break
    ri = 0
    for _, gf, gc in reversed(prev):
        if gf >= gc:
            ri += 1
        else:
            break
    re_ = 0
    for _, gf, gc in reversed(prev):
        if gf == gc:
            re_ += 1
        else:
            break
    _, gf, gc = prev[-1]
    return {"descanso": descanso, "forma5": sum(pts) / len(pts), "gd5": sum(g - c for _, g, c in u5) / len(u5),
            "racha_derrotas": rd, "racha_invicta": ri, "racha_empates": re_, "goleada_en_contra": 1.0 if gc - gf >= 3 else 0.0,
            "n": len(prev)}


def vector(rl, rv):
    """Vector de características (mismo orden que NOMBRES). rl/rv = rasgos_equipo del local y la visita."""
    if not rl or not rv or rl["n"] < 5 or rv["n"] < 5:
        return None
    return [
        max(-7.0, min(7.0, rl["descanso"] - rv["descanso"])) / 3.0,
        1.0 if rl["descanso"] < 4 else 0.0, 1.0 if rv["descanso"] < 4 else 0.0,
        (rl["forma5"] - rv["forma5"]) / 1.5, (rl["gd5"] - rv["gd5"]) / 1.5,
        1.0 if rl["racha_derrotas"] >= 3 else 0.0, 1.0 if rv["racha_derrotas"] >= 3 else 0.0,
        1.0 if rl["racha_invicta"] >= 8 else 0.0, 1.0 if rv["racha_invicta"] >= 8 else 0.0,
        rl["goleada_en_contra"], rv["goleada_en_contra"],
        1.0 if rl["racha_empates"] >= 3 else 0.0, 1.0 if rv["racha_empates"] >= 3 else 0.0,
    ]


def cargar(ruta=RUTA):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("nombres") == NOMBRES and len(d.get("coef", [])) == 3:
            return d
    except (OSError, ValueError):
        pass
    return None


def ajustar(p_justa, x, modelo):
    """p_justa: {'local','empate','visitante'} (0-1). Devuelve (p_nueva, ajuste_pp por resultado)."""
    if not modelo or x is None or not float(modelo.get("escala", 0)):
        return dict(p_justa), {r: 0.0 for r in RES}
    esc = float(modelo["escala"])
    lg = {}
    for k, r in enumerate(RES):
        lg[r] = math.log(max(p_justa[r], 1e-6)) + esc * sum(b * v for b, v in zip(modelo["coef"][k], x))
    m = max(lg.values())
    e = {r: math.exp(v - m) for r, v in lg.items()}
    s = sum(e.values())
    p = {r: v / s for r, v in e.items()}
    return p, {r: round((p[r] - p_justa[r]) * 100, 2) for r in RES}


def historial_desde_recientes(recientes):
    """Convierte la lista 'recientes' del scraper en [(fecha, gf, gc)] ascendente (solo partidos con marcador)."""
    from datetime import datetime
    out = []
    for r in recientes or []:
        try:
            f = datetime.fromisoformat(str(r["fecha"]).replace("Z", "+00:00")).replace(tzinfo=None)
            out.append((f, int(r["gf"]), int(r["gc"])))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda t: t[0])


def vector_en_vivo(m):
    """Vector de señales del partido en vivo (mismas definiciones que el backtest) o None si faltan datos."""
    from datetime import datetime
    try:
        ko = datetime.fromisoformat(str(m["kickoff_utc"]).replace("Z", "+00:00")).replace(tzinfo=None)
    except (KeyError, ValueError):
        return None
    ctx = m.get("contexto") or {}
    rl = rasgos_equipo(historial_desde_recientes((ctx.get("local") or {}).get("recientes")), ko)
    rv = rasgos_equipo(historial_desde_recientes((ctx.get("visitante") or {}).get("recientes")), ko)
    return vector(rl, rv)
