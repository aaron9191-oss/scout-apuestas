"""
contexto_valuebets.py
---------------------
Puente entre el motor de contexto (clima, forma, descanso, motivación, noticias) y las valuebets de SureBet.

- resumen_partido(): resume lo que se sabe de un partido de fútbol analizado (compacto, para incrustar en la web).
- veredicto(): compara una valuebet concreta con ese contexto y responde: ¿el contexto la respalda (F), la contradice (C),
  es neutro (N) o no hay forma de juzgarla (-)?

Aviso de honestidad: el backtest propio (19 055 partidos) no halló señales de contexto que mejoren la predicción de forma
significativa. El veredicto es una ayuda para *descartar* apuestas dudosas y se audita con el CLV real (pestaña Fiabilidad);
no es una garantía.
"""
from datetime import datetime

# Umbrales del veredicto (en puntos del Context Score para resultados; en goles para totales)
UMBRAL_RESULTADO = 5.0
UMBRAL_GOLES = 0.40
LLUVIA_MM = 2.0

LADOS = {
    "win1": {"local"}, "winOnly1": {"local"}, "win1RetX": {"local"}, "ah1": {"local"}, "eh1": {"local"},
    "win2": {"visitante"}, "winOnly2": {"visitante"}, "win2RetX": {"visitante"}, "ah2": {"visitante"}, "eh2": {"visitante"},
    "draw": {"empate"},
    "win1X": {"local", "empate"}, "_1x": {"local", "empate"},
    "winX2": {"empate", "visitante"}, "_x2": {"empate", "visitante"},
    "win12": {"local", "visitante"}, "_12": {"local", "visitante"},
}
ETIQ = {"local": "local", "empate": "empate", "visitante": "visita"}


def _ms(iso):
    try:
        return int(datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def resumen_partido(m, ev, forma, bajas=None):
    """Resumen compacto de un partido analizado. `forma` = {'local': {...}, 'visitante': {...}} del motor de contexto.
    `bajas` = {'local': {...}|None, 'visitante': {...}|None} de disponibilidad.Disponibilidad (solo Premier League)."""
    from disponibilidad import pts_rotacion
    ctx = m.get("contexto") or {}
    al = ctx.get("alineacion") or {}
    alin = {}
    for lado, k in (("local", "l"), ("visitante", "v")):
        d = al.get(lado)
        if d:
            alin[k] = {"f": d.get("formacion"), "c": d.get("cambios"), "x": [n for n in (d.get("nombres") or [])]}
    ba = {}
    for lado, k in (("local", "l"), ("visitante", "v")):
        b = (bajas or {}).get(lado)
        if b:
            ba[k] = {"n": b["n"], "p": b["pts"], "l": b["lista"]}
    pl = ba.get("l", {}).get("p", 0) + pts_rotacion((alin.get("l") or {}).get("c"))
    pv = ba.get("v", {}).get("p", 0) + pts_rotacion((alin.get("v") or {}).get("c"))
    aj = round(pl - pv, 1)  # positivo: el local llega en mejores condiciones de plantilla
    cl = ctx.get("clima") or {}
    clima = None
    if cl and (cl.get("temperatura") is not None or cl.get("lluvia_mm") is not None):
        clima = {"ci": cl.get("ciudad"), "t": cl.get("temperatura"), "hu": cl.get("humedad"), "ll": cl.get("lluvia_mm")}
    fx = []
    for a in sorted(ev["activaciones"], key=lambda a: -max(abs(v) for v in a["deltas"].values())):
        if max(abs(v) for v in a["deltas"].values()) < 0.5:
            continue
        fx.append({"n": a["nombre"], "eq": a["equipo"], "c": a["categoria"],
                   "d": {"l": a["deltas"].get("local", 0), "e": a["deltas"].get("empate", 0), "v": a["deltas"].get("visitante", 0)},
                   "x": str(a["explicacion"])[:260]})
        if len(fx) >= 7:
            break
    nws = []
    for a in (ctx.get("noticias") or []):
        if a.get("para") and (not a.get("analizada_ia") or a.get("relevante")) and a.get("titular"):
            nws.append({"eq": a["para"], "t": str(a["titular"])[:150], "u": a.get("url"), "r": str(a.get("resumen_es") or "")[:200]})
        if len(nws) >= 3:
            break
    return {"h": m["local"]["nombre"], "a": m["visitante"]["nombre"], "ko": _ms(m.get("kickoff_utc")), "lg": m.get("liga_nombre"),
            "cl": clima, "sc": ev["scores"], "fo": forma, "fx": fx, "cp": round(ev["completitud"] * 100), "nw": nws,
            "ba": ba, "al": alin, "aj": aj}


def _xg(fo):
    """Goles esperados por forma reciente (promedio de lo que marca uno y concede el otro). None si hay pocos datos."""
    l, v = (fo or {}).get("local") or {}, (fo or {}).get("visitante") or {}
    if (l.get("n") or 0) < 4 or (v.get("n") or 0) < 4:
        return None
    return (l["gf"] + v["gc"]) / 2 + (v["gf"] + l["gc"]) / 2


def veredicto(e, c):
    """(código, magnitud, nota) para una valuebet `e` de fútbol frente al contexto `c` del partido. Código: F, C, N o '-'."""
    tc, cond = e.get("tc"), e.get("cd")
    if not tc or e.get("bs") not in (None, "overall") or e.get("vr") != "goal" or e.get("pe") not in (None, "regularTime") \
            or e.get("gm") not in (None, "regular"):
        return "-", 0, "Mercado sin modelo de contexto (solo se juzgan resultados y totales de goles del partido)."
    cl = c.get("cl") or {}
    lluvia = cl.get("ll") or 0
    if tc in LADOS:
        aj = c.get("aj") or 0
        sc = {"local": c["sc"].get("local", 0) + aj, "empate": c["sc"].get("empate", 0), "visitante": c["sc"].get("visitante", 0) - aj}
        extra = f"; bajas y rotación: {aj:+.1f} para el local" if abs(aj) >= 1 else ""
        imp = round(sum(sc.get(o, 0) for o in LADOS[tc]), 1)
        quien = "/".join(ETIQ[o] for o in sorted(LADOS[tc]))
        if imp >= UMBRAL_RESULTADO:
            return "F", imp, f"El contexto favorece a {quien} (+{imp:.1f} pts en el Context Score{extra})."
        if imp <= -UMBRAL_RESULTADO:
            return "C", imp, f"El contexto juega en contra de {quien} ({imp:.1f} pts en el Context Score{extra})."
        return "N", imp, f"Contexto neutro para {quien} ({imp:+.1f} pts)."
    if tc in ("over", "under") and cond not in (None, ""):
        try:
            linea = float(cond)
        except (TypeError, ValueError):
            return "-", 0, "Línea no interpretable."
        xg = _xg(c.get("fo"))
        if xg is None:
            return "-", 0, "Pocos partidos recientes para estimar el ritmo de goles."
        aj = xg - (0.35 if lluvia >= LLUVIA_MM else 0)
        dif = (aj - linea) if tc == "over" else (linea - aj)
        extra = f"; lluvia prevista {lluvia:.1f} mm (juego más trabado)" if lluvia >= LLUVIA_MM else ""
        base = f"Ritmo esperado ≈ {aj:.1f} goles por la forma reciente de ambos, línea {linea:g}{extra}."
        if dif >= UMBRAL_GOLES:
            return "F", round(dif, 2), base + " Respalda la apuesta."
        if dif <= -UMBRAL_GOLES:
            return "C", round(dif, 2), base + " La contradice."
        return "N", round(dif, 2), base + " Sin ventaja clara."
    return "-", 0, "Mercado sin modelo de contexto."
