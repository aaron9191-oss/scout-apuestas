# -*- coding: utf-8 -*-
"""
factor_humano.py
----------------
Perfil «humano» de cada partido (momento, presión, fatiga, entorno, sesgos del mercado) para la pestaña «Factor humano».

Principio rector: NO se inventa ventaja. Cada factor lleva su nivel de EVIDENCIA, medido por sesgos_humanos.py contra Pinnacle en 19 mil partidos:
    confirmada      → significativa con corrección por pruebas múltiples y repetida en temporadas de prueba
    en_observacion  → llamativa pero puede ser azar (se aplica con la mitad de su efecto medido, y se rotula así)
    sin_evidencia   → se midió y el mercado ya lo tenía en el precio (no mueve la probabilidad)
    sin_historial   → no hay historia medible (altura, noticias, técnico nuevo, bajas…): se muestra como contexto, sin peso en la probabilidad

La probabilidad «con señales respaldadas» (ph) parte de la del mercado sin margen y solo se mueve por factores confirmados o en observación.
Si no hay ninguno activo, ph == mercado.
"""
import json
import os
from datetime import timedelta

from storage_and_logger import DATA_DIR

RUTA_SESGOS = os.path.join(DATA_DIR, "sesgos_humanos.json")
R3 = ("local", "empate", "visitante")

# regla del motor de contexto -> señal medida en el histórico (None = sin historial medible)
REGLA_A_SENAL = {
    "desgaste_entre_semana": "poco_descanso", "partido_trampa": "poco_descanso", "paron_largo": "paron_largo",
    "desgaste_racha_invicta": "invicto_largo", "rebote_presion": "derrotas_3", "vestuario_golpeado": "derrotas_3",
    "reaccion_goleada": "goleada_contra", "euforia_relajacion": "goleada_favor", "urgencia_descenso": "presion_descenso",
    "sin_nada_en_juego": "nada_en_juego", "objetivo_cumplido": "nada_en_juego", "pelea_titulo_clasificacion": "pelea_titulo",
    "congestion_calendario": "congestion_3en8d", "sequia_goleadora": "sequia_goles", "solidez_defensiva": "solidez_defensiva",
    "calendario_festivo": "festivo",
}
# reglas con DOS señales posibles (según el lado): se resuelve con la señal viva del equipo
REGLA_A_SENAL_MULTI = {"descanso_relativo": ("descanso_desventaja", "descanso_ventaja")}
DIM = {"Rachas y ánimo": "mo", "Calendario y descanso": "fa", "Tabla y motivación": "pr", "Localía y entorno": "en", "Plantel y noticias": "en"}
CLAVES_TENSION = {"rebote_presion", "vestuario_golpeado", "urgencia_descenso", "sin_nada_en_juego", "objetivo_cumplido", "pelea_titulo_clasificacion",
                  "duelo_desigual_motivacion", "tecnico_cuerda_floja", "tecnico_nuevo", "semana_convulsionada", "ambiente_hostil_sancion",
                  "reaccion_goleada", "euforia_relajacion", "vestuario_golpeado", "partido_trampa"}


def cargar_sesgos():
    try:
        with open(RUTA_SESGOS, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def tiers(sesgos):
    """código de señal -> veredicto."""
    return {s["codigo"]: s.get("veredicto", "sin_evidencia") for s in (sesgos or {}).get("senales", [])}


def _clip(x, lo=-100.0, hi=100.0):
    return max(lo, min(hi, x))


def _recientes(team):
    return sorted([r for r in (team.get("recientes") or []) if r.get("fecha")], key=lambda r: r["fecha"], reverse=True)


def _senales_vivas(m, lado, kick_ms_dias):
    """Señales medibles que se pueden calcular en vivo para un equipo (con sus mismas definiciones que el histórico)."""
    ctx = (m.get("contexto") or {}).get(lado) or {}
    rec = _recientes(ctx)
    res = [r.get("resultado") for r in rec]
    act = set()
    if len(rec) >= 6:
        ri = 0
        for x in res:
            if x != "P":
                ri += 1
            else:
                break
        rd = 0
        for x in res:
            if x == "P":
                rd += 1
            else:
                break
        if ri >= 8:
            act.add("invicto_largo")
        if rd >= 3:
            act.add("derrotas_3")
        u = rec[0]
        if (u.get("gf", 0) or 0) - (u.get("gc", 0) or 0) >= 3:
            act.add("goleada_favor")
        if (u.get("gc", 0) or 0) - (u.get("gf", 0) or 0) >= 3:
            act.add("goleada_contra")
    if kick_ms_dias is not None:
        if kick_ms_dias <= 3.5:
            act.add("poco_descanso")
        if kick_ms_dias >= 10:
            act.add("paron_largo")
    # señales nuevas (mismas definiciones que sesgos_humanos.py); usan la fecha del partido y los últimos partidos del rival
    try:
        from scraper import parse_fecha
        ko = parse_fecha(m.get("kickoff_utc"))
        if ko is not None:
            if (ko.month, ko.day) >= (12, 20) or (ko.month, ko.day) <= (1, 3):
                act.add("festivo")
            if (ko - timedelta(hours=5)).weekday() in (1, 2, 3):
                act.add("entre_semana")
        fechas = [parse_fecha(r.get("fecha")) for r in rec]
        if len(rec) >= 6 and ko is not None and fechas[0] is not None:
            if fechas[1] is not None and (ko - fechas[1]).days <= 8 and (ko - fechas[0]).days <= 8:
                act.add("congestion_3en8d")
            if (rec[0].get("gf") or 0) == 0 and (rec[1].get("gf") or 0) == 0:
                act.add("sequia_goles")
            if all((rec[i].get("gc") or 0) == 0 for i in range(3)):
                act.add("solidez_defensiva")
            otro = "visitante" if lado == "local" else "local"
            rr = _recientes((m.get("contexto") or {}).get(otro) or {})
            fr = parse_fecha(rr[0].get("fecha")) if rr else None
            if fr is not None:
                d_own, d_riv = (ko - fechas[0]).total_seconds() / 86400.0, (ko - fr).total_seconds() / 86400.0
                if d_own <= 14 and d_riv <= 14:
                    if d_own - d_riv <= -2.5:
                        act.add("descanso_desventaja")
                    elif d_own - d_riv >= 2.5:
                        act.add("descanso_ventaja")
    except Exception:  # noqa: BLE001
        pass
    return act, rec, res


def _ppg_ponderado(res):
    pts = [3 if x == "G" else (1 if x == "E" else 0) for x in res[:8]]
    if len(pts) < 4:
        return None
    # res[0] es el más reciente
    w = [0.8 ** i for i in range(len(pts))]
    return sum(a * b for a, b in zip(pts, w)) / sum(w)


def _frescura(d):
    if d is None:
        return None
    pts = [(1.5, -90), (2.5, -75), (3.5, -40), (5, 10), (7, 40), (10, 25), (14, 0)]
    if d <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if d <= b:
            return va + (vb - va) * (d - a) / (b - a)
    return pts[-1][1]


def _norm(p):
    s = sum(p.values())
    return {k: v / s for k, v in p.items()} if s > 0 else p


def _sesgo_mercado(pm, calib):
    """Desviaciones medidas del propio mercado (Pinnacle) en el rango de probabilidad de cada resultado. Solo las que llegan a |z|≥1,9."""
    nombres = {"local": "Local", "empate": "Empate", "visitante": "Visitante"}
    out = []
    for k in R3:
        p = pm[k] * 100
        for c in calib or []:
            if c["resultado"] == nombres[k] and c["rango_pct"][0] <= p < c["rango_pct"][1] and abs(c["z"]) >= 1.9:
                out.append({"r": k, "rg": c["rango_pct"], "d": c["dif_pp"], "z": c["z"], "n": c["n"]})
    return out


def perfil(m, ev, valor, sesgos=None):
    """Perfil compacto de un partido. `valor` puede ser None (sin cuotas 1X2)."""
    sesgos = sesgos if sesgos is not None else cargar_sesgos()
    tr = tiers(sesgos)
    sen_idx = {s["codigo"]: s for s in (sesgos or {}).get("senales", [])}
    forma = ev.get("forma") or {}
    out = {"id": m["id"], "lg": m.get("liga_nombre"), "ko": m.get("kickoff_utc"), "h": m["local"]["nombre"], "a": m["visitante"]["nombre"]}

    # ---- señales vivas y probabilidades
    act, ppg, dias = {}, {}, {}
    for lado in ("local", "visitante"):
        d = (forma.get(lado) or {}).get("d")
        a, rec, res = _senales_vivas(m, lado, d)
        act[lado] = a
        ppg[lado] = _ppg_ponderado(res)
        dias[lado] = d
    pm = pc = ph = None
    cuotas = None
    if valor:
        rs = valor["resultados"]
        pm = {k: rs[k]["p_justa"] / 100.0 for k in R3}      # la app guarda las probabilidades en %
        pc = {k: rs[k]["p_ajustada"] / 100.0 for k in R3}
        cuotas = {k: rs[k]["cuota"] for k in R3}
        out["ov"] = valor.get("overround_pct")
        ph = dict(pm)
        usadas = []
        for lado, (iw, il) in (("local", ("local", "visitante")), ("visitante", ("visitante", "local"))):
            for cod in sorted(act[lado]):
                s = sen_idx.get(cod)
                if not s or s.get("veredicto") not in ("confirmada", "en_observacion") or not s.get("resultados"):
                    continue
                r = s["resultados"]
                ph[iw] += 0.5 * r["gana"]["dif_pp"] / 100.0
                ph["empate"] += 0.5 * r["empata"]["dif_pp"] / 100.0
                ph[il] += 0.5 * r["pierde"]["dif_pp"] / 100.0
                usadas.append({"c": cod, "eq": lado, "t": s["veredicto"]})
        ph = _norm({k: max(0.01, v) for k, v in ph.items()})
        out["us"] = usadas
        out["ev"] = {k: round((ph[k] * cuotas[k] - 1) * 100, 1) for k in R3}
        out["sm"] = _sesgo_mercado(pm, (sesgos or {}).get("calibracion"))
    out["q"] = cuotas
    r4 = lambda d: {k[0]: round(v, 4) for k, v in d.items()} if d else None  # noqa: E731
    out["pm"], out["pc"], out["ph"] = r4(pm), r4(pc), r4(ph)

    # ---- factores del motor, con su nivel de evidencia
    fx, dim_sum, tension = [], {l: {"mo": 0.0, "fa": 0.0, "pr": 0.0, "en": 0.0} for l in ("local", "visitante")}, 0.0
    for a in sorted(ev["activaciones"], key=lambda a: -max(abs(v) for v in a["deltas"].values())):
        cod = a["codigo"]
        sen = REGLA_A_SENAL.get(cod)
        t = tr.get(sen, "sin_evidencia") if sen else "sin_historial"
        lado = a["lado"]
        if lado in dim_sum and DIM.get(a["categoria"]):
            dim_sum[lado][DIM[a["categoria"]]] += a["deltas"].get(lado, 0.0)
        if cod in CLAVES_TENSION:
            tension += a["intensidad"] * a["peso"]
        if max(abs(v) for v in a["deltas"].values()) < 0.4:
            continue
        fx.append({"n": a["nombre"], "eq": a["equipo"], "lado": lado, "c": a["categoria"], "t": t, "s": sen,
                   "d": [round(a["deltas"].get(k, 0), 1) for k in R3], "x": str(a["explicacion"])[:300]})
    out["fx"] = fx[:14]
    out["tn"] = round(_clip(tension * 100 / 28.0, 0, 100))

    # ---- índices descriptivos por equipo (+ = favorable). No son probabilidades.
    ix = {}
    for lado, k in (("local", "l"), ("visitante", "v")):
        mo = None if ppg[lado] is None else _clip((ppg[lado] - 1.35) / 1.65 * 100)
        fa = _frescura(dias[lado])
        if fa is not None:
            fa = _clip(fa + dim_sum[lado]["fa"] * 3)
        ix[k] = {"mo": None if mo is None else round(mo), "fa": None if fa is None else round(fa),
                 "pr": round(_clip(dim_sum[lado]["pr"] * 10)), "en": round(_clip(dim_sum[lado]["en"] * 8)),
                 "ppg": None if ppg[lado] is None else round(ppg[lado], 2), "d": dias[lado],
                 "s": sorted(act[lado])}
    out["ix"] = ix
    out["fo"] = {"l": (forma.get("local") or {}).get("r"), "v": (forma.get("visitante") or {}).get("r")}
    out["cp"] = round(ev.get("completitud", 0) * 100)
    ctx = m.get("contexto") or {}
    nws = []
    for a in (ctx.get("noticias") or []):
        if a.get("para") and (not a.get("analizada_ia") or a.get("relevante")) and a.get("titular"):
            nws.append({"eq": a["para"], "t": str(a["titular"])[:150], "u": a.get("url"), "r": str(a.get("resumen_es") or "")[:220]})
        if len(nws) >= 3:
            break
    out["nw"] = nws
    return out


def resumen_global(perfiles, sesgos):
    """Cabecera de la pestaña: cuántos partidos, cuántos con cuotas y el veredicto de la medición."""
    ss = (sesgos or {}).get("senales", [])
    return {"n": len(perfiles), "con_cuotas": sum(1 for p in perfiles if p.get("q")),
            "senales": len(ss), "confirmadas": sum(1 for s in ss if s.get("veredicto") == "confirmada"),
            "observacion": sum(1 for s in ss if s.get("veredicto") == "en_observacion")}
