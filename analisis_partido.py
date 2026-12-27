# -*- coding: utf-8 -*-
"""
analisis_partido.py
-------------------
Análisis COMPLETO de cada partido (con o sin cuotas): es el programa principal del proyecto —contexto, psicología, momento, presión,
fatiga, entorno, noticias y simulación— y ya no depende de que el partido pase el filtro estricto de «selección».

Cada registro dice, además, qué tan respaldado está cada factor (evidencia medida por sesgos_humanos.py) y si hay o no valor frente a la cuota.
La interfaz está en analisis_ui.py.
"""
from factor_humano import REGLA_A_SENAL, REGLA_A_SENAL_MULTI as REGLA_MULTI, tiers

R3 = ("local", "empate", "visitante")
ETIQ = {"local": "1", "empate": "X", "visitante": "2"}
CAT_ORDEN = ["Rachas y ánimo", "Tabla y motivación", "Calendario y descanso", "Localía y entorno", "Plantel y noticias", "Enfrentamiento y estilos"]
CAT_ICONO = {"Rachas y ánimo": "🔥", "Tabla y motivación": "🎯", "Calendario y descanso": "🔋", "Localía y entorno": "🏟️",
             "Plantel y noticias": "📰", "Enfrentamiento y estilos": "⚔️"}
CAT_AYUDA = {
    "Rachas y ánimo": "Cómo llega cada equipo emocionalmente: rachas, goleadas, euforia, desgaste.",
    "Tabla y motivación": "Cuánto se juega cada uno: título, descenso, nada en juego.",
    "Calendario y descanso": "Fatiga y carga de partidos: días de descanso, partidos entre semana, parones.",
    "Localía y entorno": "Público, viaje, clima, cancha, ambiente hostil.",
    "Plantel y noticias": "Técnico, bajas, regresos y noticias leídas en todo el mundo.",
    "Enfrentamiento y estilos": "Historial entre ellos, estilos y revancha.",
}


def _fuerza(a):
    return max(abs(v) for v in a["deltas"].values())


def _benef(a):
    """+1 si el factor favorece al equipo al que se refiere, -1 si lo perjudica, 0 si es neutro (o del partido)."""
    lado = a["lado"]
    if lado not in ("local", "visitante"):
        return 0
    d = a["deltas"].get(lado, 0)
    return 1 if d > 0.15 else (-1 if d < -0.15 else 0)


def etiqueta_tension(tn):
    return "alta" if tn >= 50 else ("media" if tn >= 25 else "baja")


def lectura_partido(m, ev, valor, perf, veredicto, mejor):
    """Resumen en palabras llanas (sin tecnicismos) de lo que pasa en el partido y de qué tanto cuenta frente a la cuota."""
    h, a = m["local"]["nombre"], m["visitante"]["nombre"]
    ix = (perf or {}).get("ix") or {}
    il, iv = ix.get("l") or {}, ix.get("v") or {}
    fo = (perf or {}).get("fo") or {}
    L = []
    # 1) momento
    if il.get("ppg") is not None and iv.get("ppg") is not None:
        d = il["ppg"] - iv["ppg"]
        if abs(d) < 0.3:
            L.append(f"**Momento:** llegan parejos ({h} {il['ppg']:.1f} pts/partido ponderado por lo reciente, {a} {iv['ppg']:.1f}).")
        else:
            mj, pr = (h, a) if d > 0 else (a, h)
            L.append(f"**Momento:** {mj} llega mejor ({max(il['ppg'], iv['ppg']):.1f} vs {min(il['ppg'], iv['ppg']):.1f} pts/partido ponderado por lo reciente frente a {pr}).")
    if fo.get("l") or fo.get("v"):
        L.append(f"Últimos resultados (el más reciente primero; G ganó, E empató, P perdió): {h} {fo.get('l') or '–'} · {a} {fo.get('v') or '–'}.")
    # 2) fatiga
    dl, dv = il.get("d"), iv.get("d")
    cortos = [(n, d) for n, d in ((h, dl), (a, dv)) if d is not None and d <= 4]
    if cortos:
        L.append("**Fatiga:** " + " y ".join(f"{n} solo tuvo {d:g} días de descanso" for n, d in cortos) + ".")
    elif dl is not None and dv is not None:
        L.append(f"**Fatiga:** sin problemas de calendario ({h} descansó {dl:g} días, {a} {dv:g}).")
    # 3) presión / motivación y entorno, con las reglas que se activaron
    acts = sorted(ev["activaciones"], key=lambda x: -_fuerza(x))
    pres = [x for x in acts if x["categoria"] in ("Tabla y motivación", "Rachas y ánimo") and _fuerza(x) >= 0.4][:3]
    if pres:
        L.append("**Presión y ánimo:** " + "; ".join(f"{x['nombre'].lower()} ({x['equipo']})" for x in pres) + ".")
    ent = [x for x in acts if x["categoria"] in ("Localía y entorno", "Plantel y noticias", "Enfrentamiento y estilos") and _fuerza(x) >= 0.4][:3]
    if ent:
        L.append("**Entorno y plantel:** " + "; ".join(f"{x['nombre'].lower()} ({x['equipo']})" for x in ent) + ".")
    if not pres and not ent and not cortos:
        L.append("**Contexto:** no se detectó ningún factor fuerte; el partido se parece a lo que ya dice la cuota.")
    # 4) tensión
    tn = (perf or {}).get("tn")
    if tn is not None:
        L.append(f"**Tensión psicológica:** {etiqueta_tension(tn)} ({tn}/100). Mide cuánta presión hay en juego; no predice quién gana.")
    # 5) contexto frente al mercado
    if valor:
        rs = valor["resultados"]
        cambios = sorted(((rs[k]["p_ajustada"] - rs[k]["p_justa"], k) for k in R3), key=lambda t: -abs(t[0]))
        dif, k = cambios[0]
        nom = {"local": h, "empate": "el empate", "visitante": a}[k]
        L.append(f"**Contexto frente a la cuota:** el mercado (sin margen) da {rs['local']['p_justa']:.0f} % / {rs['empate']['p_justa']:.0f} % / {rs['visitante']['p_justa']:.0f} % (1 / X / 2). "
                 f"Tras el contexto, el mayor cambio es {dif:+.1f} pp para {nom}: " + ("el contexto casi no mueve la probabilidad." if abs(dif) < 1.0 else "un ajuste moderado."))
        us = (perf or {}).get("us") or []
        if us:
            L.append("Además actúa(n) señal(es) con respaldo estadístico débil (en observación): " + ", ".join(sorted({u['c'].replace('_', ' ') for u in us})) + " — aplicada(s) a media fuerza.")
    # 6) veredicto
    if veredicto == "seleccion":
        L.append("**Veredicto:** cumple todos los filtros de valor y contexto → está en «Selecciones».")
    elif veredicto == "valor_fino" and mejor:
        L.append(f"**Veredicto:** la mejor opción ({mejor['etiqueta']}) tiene un valor esperado de {mejor['ev']:+.1f} %, pero no cumple todos los filtros: úsalo solo como pista.")
    elif veredicto == "sin_valor" and mejor:
        L.append(f"**Veredicto:** con estas cuotas no hay valor (la mejor opción, {mejor['etiqueta']}, tiene {mejor['ev']:+.1f} %). El contexto describe el partido, pero la cuota ya lo cobra.")
    elif veredicto == "sin_cuotas":
        L.append("**Veredicto:** no hay cuotas públicas 1X2 para este partido: se muestra el contexto, pero no se puede medir valor.")
    return L


def _registro_libro(m, ev, valor, perf, veredicto, mejor, h, a):
    """Lo que el libro de predicciones necesita para aprender de este partido cuando termine (ver predicciones.py)."""
    from datetime import datetime, timedelta
    from scraper import parse_fecha
    kd = parse_fecha(m["kickoff_utc"])
    lima = (kd - timedelta(hours=5)) if kd else None
    k = mejor["k"]
    rs = valor["resultados"]
    fuertes = sorted((x for x in ev["activaciones"] if x["deltas"].get(k, 0) > 0), key=lambda x: -x["deltas"][k])[:3]
    r6 = lambda d: [round(float(d[x]), 5) for x in R3]  # noqa: E731
    return {"id": str(m["id"]), "lc": m.get("liga_codigo"), "lg": m.get("liga_nombre") or "", "h": h, "a": a, "ko": m["kickoff_utc"],
            "q": [rs[x]["cuota"] for x in R3], "pb": r6(valor["base"]), "pc": r6(valor["crudas"]), "pf": [round(rs[x]["p_ajustada"] / 100, 5) for x in R3],
            "sc": [round(float(ev["scores"].get(x, 0)), 2) for x in R3], "comp": round(valor["comp"], 3), "beta": valor["beta_eff"], "tope": valor["tope_pp"],
            "lam": valor.get("lam", 1.0),
            "rl": [[x["codigo"], x["lado"][0], x["deltas"].get("local", 0), x["deltas"].get("empate", 0), x["deltas"].get("visitante", 0)]
                   for x in ev["activaciones"] if any(abs(v) > 0 for v in x["deltas"].values())],
            "v": veredicto, "k": k, "ck": mejor["cuota"], "ev": mejor["ev"], "hr": lima.hour if lima else 12, "dw": lima.weekday() if lima else 0,
            "tnx": etiqueta_tension((perf or {}).get("tn", 0)), "top": [x["nombre"] for x in fuertes]}


def construir_analisis(m, ev, valor, perf, *, tr, seleccionado, motivo, fecha_txt, estadio_txt, noticias, sim=None, ficha=None, mejor_res=None, beh=None, mk=None):
    """Registro de análisis de un partido. `tr` = tiers(sesgos) de factor_humano. `ficha` (opcional) es la ficha de selección ya construida (aporta `por_que`, alternativa, confianza)."""
    h, a = m["local"]["nombre"], m["visitante"]["nombre"]
    nombres = {"local": h, "empate": "Empate", "visitante": a}
    rec = {"id": str(m["id"]), "liga": m.get("liga_nombre") or "", "ko": m.get("kickoff_utc"), "lc": m.get("liga_codigo"), "fecha": fecha_txt, "estadio": estadio_txt,
           "local": h, "visitante": a, "comp": round(ev.get("completitud", 0) * 100), "cs": ev.get("scores"),
           "forma": ev.get("forma"), "tn": (perf or {}).get("tn", 0), "ix": (perf or {}).get("ix"), "fo": (perf or {}).get("fo"),
           "us": (perf or {}).get("us") or [], "sm": (perf or {}).get("sm") or [], "nw": noticias, "motivo": motivo}
    # contextos: todos, con su explicación y su nivel de evidencia
    ctx = []
    for x in sorted(ev["activaciones"], key=lambda x: -_fuerza(x)):
        sen = REGLA_A_SENAL.get(x["codigo"]) or (REGLA_MULTI.get(x["codigo"]) or (None,))[0]
        ctx.append({"cb": 1 if x.get("cubierta") else 0, "n": x["nombre"], "cat": x["categoria"], "lado": x["lado"], "eq": x["equipo"], "i": round(float(x["intensidad"]), 2),
                    "d": [round(x["deltas"].get(k, 0), 1) for k in R3], "b": _benef(x), "x": str(x["explicacion"]),
                    "f": str(x.get("fuente", "")), "t": (tr.get(sen, "sin_evidencia") if sen else "sin_historial")})
    rec["ctx"] = ctx
    mejor = None
    if valor:
        rs = valor["resultados"]
        k = mejor_res or max(R3, key=lambda r: rs[r]["ev_pct"])
        r = rs[k]
        mejor = {"k": k, "etiqueta": {"local": f"1 · gana {h}", "empate": "X · empate", "visitante": f"2 · gana {a}"}[k], "cuota": r["cuota"],
                 "ev": r["ev_pct"], "edge": r["edge_pp"], "p": r["p_ajustada"], "cj": r["cuota_justa"], "kelly": r["kelly_pct"]}
        rec["cuotas"] = {x: rs[x]["cuota"] for x in R3}
        rec["prob"] = {x: {"i": rs[x]["p_implicita"], "j": rs[x]["p_justa"], "jb": round(valor["base"][x] * 100, 3), "a": rs[x]["p_ajustada"], "ev": rs[x]["ev_pct"]} for x in R3}
        rec["med"] = valor.get("medidas") or []
        rec["af"] = valor.get("afilado")
        rec["lam"] = round(float(valor.get("lam", 1.0)), 4)
        rec["ph"] = (perf or {}).get("ph")
        rec["ov"] = valor["overround_pct"]
        rec["fuente"] = valor["fuente"]
        veredicto = "seleccion" if seleccionado else ("valor_fino" if r["ev_pct"] >= 0 else "sin_valor")
    else:
        veredicto = "sin_cuotas"
    rec["mejor"] = mejor
    rec["v"] = veredicto
    if valor and mejor:
        rec["led"] = _registro_libro(m, ev, valor, perf, veredicto, mejor, h, a)
    rec["lectura"] = lectura_partido(m, ev, valor, perf, veredicto, mejor)
    if ficha:
        rec["por_que"] = ficha.get("por_que", "")
        rec["alt"] = ficha.get("alternativa_conservadora", "")
        rec["conf"] = ficha.get("confianza")
    rec["sim"] = sim
    rec["beh"] = beh
    rec["mk"] = mk
    rec["nombres"] = nombres
    return rec
