# -*- coding: utf-8 -*-
"""
cuotas_promedio.py — cuotas promedio del mercado sin claves ni registro.

Fuentes públicas:
  * football-data.co.uk/fixtures.csv: promedio (Avg), mejor cuota (Max), varias casas y Betfair Exchange (BFE) de 1X2, más/menos 2,5 y hándicap asiático.
    Solo publica las jornadas próximas de sus ligas; el resto de partidos no aparece.
  * ESPN (una sola casa, normalmente DraftKings) cuando el partido no está en football-data. Se rotula como una casa, no como promedio.
Nadie publica gratis el promedio de los demás mercados. Doble oportunidad, sin empate, otras líneas de goles y ambos anotan se DERIVAN de esos promedios
(tipo «d»): son una estimación de lo que pagaría una casa media, no una cuota publicada. Córners, tarjetas, faltas y tiros no se pueden derivar.

Probabilidad: mercado sin margen (Betfair Exchange si está; si no, el promedio) + lo que mueve el contexto del partido. El modelo propio no supera al mercado
en goles (medido), así que no se usa para corregirlo.
"""
import math

import numpy as np

import mercados as M

CASAS = {"B365": "Bet365", "BFD": "Betfred", "BV": "BetVictor", "BW": "bwin", "PP": "Paddy Power", "SKB": "Sky Bet", "PS": "Pinnacle"}


def _f(v):
    try:
        x = float(v)
        return x if 1.01 <= x <= 1000 else None
    except (TypeError, ValueError):
        return None


def _grupo(row, sufijos, claves):
    """{clave: {o: promedio, mx: mejor, cm: casa de la mejor, bf: Betfair Exchange}} de un mercado completo, o None."""
    out = {}
    for s, k in zip(sufijos, claves):
        o = _f(row.get("Avg" + s))
        if not o:
            return None
        mx = max(_f(row.get("Max" + s)) or o, o)
        cm = [n for p, n in CASAS.items() if (_f(row.get(p + s)) or 0) >= mx - 1e-9]
        out[k] = {"o": o, "mx": mx, "cm": ", ".join(cm[:2]), "bf": _f(row.get("BFE" + s))}
    s = sum(1 / x["o"] for x in out.values())
    return out if 1.0 <= s <= 1.25 else None


def de_fila(row):
    """Cuotas promedio de una fila de football-data (fixtures)."""
    if not row:
        return None
    out = {}
    g = _grupo(row, ("H", "D", "A"), ("local", "empate", "visitante"))
    if g:
        out["h2h"] = g
    g = _grupo(row, (">2.5", "<2.5"), ("mas", "menos"))
    if g:
        out["ou"] = dict(g, L=2.5)
    g = _grupo(row, ("AHH", "AHA"), ("local", "visitante"))
    try:
        ln = float(row.get("AHh"))
    except (TypeError, ValueError):
        ln = None
    if g and ln is not None:
        out["ah"] = dict(g, L=ln)
    if out:
        out["src"] = "promedio de casas"
        out["n"] = 2
    return out or None


def de_espn(m):
    """Una sola casa (la que publica ESPN), para los partidos que football-data no trae."""
    out = {}
    cu, mk = m.get("cuotas") or {}, m.get("mercados") or {}
    una = lambda o: {"o": o, "mx": o, "cm": "", "bf": None}  # noqa: E731
    if all(_f(cu.get(k)) for k in ("local", "empate", "visitante")):
        out["h2h"] = {k: una(float(cu[k])) for k in ("local", "empate", "visitante")}
    t, h = mk.get("total"), mk.get("handicap")
    if t:
        out["ou"] = {"mas": una(t["mas"]), "menos": una(t["menos"]), "L": float(t["linea"])}
    if h:
        out["ah"] = {"local": una(h["local"]), "visitante": una(h["visitante"]), "L": float(h["linea_local"])}
    if out:
        src = str(mk.get("fuente") or cu.get("fuente") or "una casa")
        out["src"] = "una casa: " + src.replace("ESPN (", "").replace(")", "").replace("Draft Kings", "DraftKings")
        out["n"] = 1
    return out or None


def _justas(g, claves):
    """Probabilidades sin margen: Betfair Exchange si está completa y es coherente; si no, el promedio."""
    bf = [g[k].get("bf") for k in claves]
    usa = all(bf) and 0.985 <= sum(1 / x for x in bf) <= 1.06
    return [float(x) for x in M._devig(bf if usa else [g[k]["o"] for k in claves])]


def _q(P, valor):
    """Probabilidad efectiva (1 ÷ cuota justa) de una apuesta con devoluciones. `valor` = matriz con el margen de goles respecto a la línea;
    en líneas de cuarto la apuesta se parte en dos mitades."""
    w = float((P * (0.5 * (valor - 0.25 > 1e-9) + 0.5 * (valor + 0.25 > 1e-9))).sum()) if _cuarto(valor) else float(P[valor > 1e-9].sum())
    l_ = float((P * (0.5 * (valor - 0.25 < -1e-9) + 0.5 * (valor + 0.25 < -1e-9))).sum()) if _cuarto(valor) else float(P[valor < -1e-9].sum())
    return w / (w + l_)


def _cuarto(v):
    x = abs(float(v[0, 0])) * 2
    return abs(x - round(x)) > 1e-6


def _sesgo_btts():
    try:
        return float(((M.cargar() or {}).get("meta") or {}).get("goles", {}).get("sg_btts", {}).get("sesgo", 0.0))
    except Exception:  # noqa: BLE001
        return 0.0


def filas(m, valor=None):
    """Selecciones con cuota promedio. {src, n, x: [{f, nom, p, pn, o, mx, cm, t}]}: t = «r» cuota publicada, «d» derivada de los promedios."""
    pr = m.get("prom") or de_espn(m)
    if not pr or not pr.get("h2h"):
        return None
    h, a = m["local"]["nombre"], m["visitante"]["nombre"]
    R3 = ("local", "empate", "visitante")
    p0 = _justas(pr["h2h"], R3)
    d = [0.0, 0.0, 0.0]
    if valor:      # movimiento por contexto, ya limitado por value_calculator
        af = valor.get("afilado")      # la base ya mezcla la segunda opinión del mercado: eso no es contexto y se descuenta
        w = af["w"] if af else 0.0
        d = [(valor["resultados"][k]["p_ajustada"] - (1 - w) * valor["resultados"][k]["p_justa"] - (w * af["p"][k] if af else 0.0)) / 100.0 for k in R3]
        md = sum(d) / 3
        d = [x - md for x in d]
    p1 = [min(0.97, max(0.01, x + y)) for x, y in zip(p0, d)]
    s = sum(p1)
    p1 = [x / s for x in p1]
    ou = pr.get("ou")
    pou = _justas(ou, ("mas", "menos")) if ou else None
    ln_ok = ou and abs(ou["L"] * 2 - round(ou["L"] * 2)) < 1e-9 and abs(ou["L"] - round(ou["L"])) > 0.1
    tot = (ou["L"], pou[0]) if ln_ok else None
    mu0 = M._mu_cuotas(p0, tot)
    mu1 = M._mu_cuotas(p1, tot) if mu0 else None
    out = []

    def add(f, nom, p, pn, o, mx=None, cm="", t="r"):
        p = min(0.985, max(0.005, p))
        out.append({"f": f, "nom": nom.replace(".", ",") if f in ("goles",) else nom, "p": round(p, 4), "pn": round(pn, 4), "o": round(o, 3), "mx": round(mx or o, 3), "cm": cm, "t": t})

    for i, (k, n) in enumerate(zip(R3, (f"Gana {h}", "Empate", f"Gana {a}"))):
        g = pr["h2h"][k]
        add("1x2", n, p1[i], p0[i], g["o"], g["mx"], g["cm"])
    o3 = [pr["h2h"][k]["o"] for k in R3]
    for n, i, j in (("Doble oportunidad: local o empate (1X)", 0, 1), ("Doble oportunidad: empate o visitante (X2)", 1, 2), ("Doble oportunidad: local o visitante (12)", 0, 2)):
        o = 1 / (1 / o3[i] + 1 / o3[j])
        if o > 1.02:
            add("dc", n, p1[i] + p1[j], p0[i] + p0[j], o, t="d")
    for n, i in ((f"Sin empate: {h}", 0), (f"Sin empate: {a}", 2)):
        add("dnb", n, p1[i] / (p1[0] + p1[2]), p0[i] / (p0[0] + p0[2]), o3[i] * (1 - 1 / o3[1]), t="d")
    if not (mu0 and mu1):
        return {"src": pr["src"], "n": pr["n"], "x": out}
    P0, P1 = M._mat(mu0), M._mat(mu1)
    T, D = M._II + M._JJ, M._II - M._JJ
    marg = sum(1 / ou[k]["o"] for k in ("mas", "menos")) if ou else sum(1 / x for x in o3)
    if ou:
        L = ou["L"]
        dq = _q(P1, T - L) - _q(P0, T - L)
        for k, n, i, sg in (("mas", "Más", 0, 1), ("menos", "Menos", 1, -1)):
            add("goles", f"{n} de {L:g} goles", pou[i] + sg * dq, pou[i], ou[k]["o"], ou[k]["mx"], ou[k]["cm"])
    if ln_ok:      # las demás líneas y ambos anotan solo tienen sentido si el total del mercado fija los goles esperados
        for L in (1.5, 2.5, 3.5):
            if abs(L - ou["L"]) < 0.01:
                continue
            a0, a1 = _q(P0, T - L), _q(P1, T - L)
            for n, x0, x1 in (("Más", a0, a1), ("Menos", 1 - a0, 1 - a1)):
                add("goles", f"{n} de {L:g} goles", x1, x0, max(1.01, 1 / (x0 * marg)), t="d")
        sb = _sesgo_btts()
        b0, b1 = [(1 - math.exp(-x[0])) * (1 - math.exp(-x[1])) + sb for x in (mu0, mu1)]
        for n, x0, x1 in (("Sí", b0, b1), ("No", 1 - b0, 1 - b1)):
            add("btts", f"Ambos anotan: {n}", x1, x0, max(1.01, 1 / (x0 * marg)), t="d")
    ah = pr.get("ah")
    if ah:
        L = ah["L"]
        q0 = _justas(ah, ("local", "visitante"))
        dq = _q(P1, D + L) - _q(P0, D + L)
        for k, eq, i, sg in (("local", h, 0, 1), ("visitante", a, 1, -1)):
            hh = L * sg
            add("ah", f"Hándicap {eq} " + (f"{hh:+g}" if hh else "0").replace(".", ","), q0[i] + sg * dq, q0[i], ah[k]["o"], ah[k]["mx"], ah[k]["cm"])
    return {"src": pr["src"], "n": pr["n"], "x": out}


def tabla_html(r):
    """Tabla «Cuotas promedio del mercado» para la tarjeta de análisis de un partido."""
    from html import escape as E
    pr = r.get("prom")
    if not pr or not pr.get("x"):
        return ""
    N = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")  # noqa: E731
    f = ""
    for x in sorted(pr["x"], key=lambda x: (x["t"] == "d", -(x["p"] * x["mx"]))):
        ev, evm = (x["p"] * x["o"] - 1) * 100, (x["p"] * x["mx"] - 1) * 100
        pub = x["t"] == "r"
        mejor = (f"<b>{N(x['mx'])}</b>" + (f" <span class='an-mt'>{E(x['cm'])}</span>" if x["cm"] else "")) if pub and pr["n"] > 1 else "—"
        ve = ("<b class='pos'>✅ Valor a la mejor cuota</b>" if evm >= 3 else ("≈ Marginal" if evm >= 0 else "<span class='neg'>Sin valor</span>")) if pub else "Estimada"
        f += (f"<tr><td><b>{E(x['nom'])}</b></td><td class='n'>{'' if pub else '≈ '}{N(x['o'])}</td><td class='n'>{mejor}</td><td class='n'>{N(x['p'] * 100, 1)} %</td><td class='n'>{N(1 / x['p'])}</td>"
              f"<td class='n'>{ev:+.1f} %</td><td class='n'>{f'{evm:+.1f} %' if pub and pr['n'] > 1 else '—'}</td><td>{ve}</td></tr>".replace("NaN", "—"))
    return (f"<h4>💶 Cuotas del mercado <small>{E(pr['src'])}</small></h4><div class='sc'><table class='an-tb'><thead><tr><th>Apuesta</th><th class='n'>{'Promedio' if pr['n'] > 1 else 'Cuota'}</th><th class='n'>Mejor cuota</th>"
            f"<th class='n'>Prob. con contexto</th><th class='n'>Cuota justa</th><th class='n'>EV promedio</th><th class='n'>EV mejor</th><th></th></tr></thead><tbody>{f}</tbody></table></div>"
            "<p class='an-mt'>Las marcadas con «≈» se calculan a partir del 1X2 y del más/menos publicados; no son cuotas publicadas. Compara siempre con lo que paga tu casa.</p>")
