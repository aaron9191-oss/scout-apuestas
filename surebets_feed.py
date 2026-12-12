# -*- coding: utf-8 -*-
"""
Apuestas seguras (surebets) y apuestas al medio (middles) de la API oficial de SureBet. SOLO PREMATCH.

Verificado contra la API: ningún parámetro (live, inplay, mode…) devuelve partidos ya iniciados; todo lo que entrega es prematch.
SureBet retiró el arbitraje en vivo de su producto, así que aquí no hay datos en vivo y no se inventan.

Surebet: varias patas (prongs) en casas distintas. `profit` de la API es el beneficio garantizado en %. Si las patas son complementarias simples
(1X2, más/menos, hándicap opuesto) coincide con 1/Σ(1/cuota efectiva) − 1 y se puede repartir la apuesta; con líneas parciales o reembolsos
la API usa otro cálculo y se marca como «compuesta».

Apuesta al medio: dos patas con líneas que se solapan (p. ej. «más de 2,5» en una casa y «menos de 3,5» en otra). Si el resultado cae en el
medio ganas las dos; si cae fuera ganas una y pierdes la otra (pérdida pequeña o nula si las cuotas son buenas). La probabilidad del medio sale
de las probabilidades justas de cada pata: P(medio) = pA + pB − 1.

Patas «contra» (lay) de exchanges: `value` es la cuota equivalente SIN comisión (= 1 + 1/(cuota contra − 1)); se aplica la comisión aparte. Lo que se desembolsa es la responsabilidad.
"""
import os
import time

import requests

from surebet_api import (AMPLIA, DEPORTES, EXTRA, GRANDES, NOTAS_CASA, PERU, SHARPS, TOKEN_PRUEBA, UA, URL, _vari, _sim, _toks, efectiva,
                         enlace_evento, es_principal, etiqueta, nombre_casa)

TOKEN_ENV = "SUREBET_API_TOKEN"
ESPECIALES = ("corner", "card", "booking", "shot", "foul", "offside", "throw", "penalt")  # mercados que algunas casas liquidan por reglas propias
PRODUCTOS = {"surebets": "surebets.json", "middles": "middles.json"}


def casas_consulta():
    return list(dict.fromkeys(AMPLIA + EXTRA + PERU))


def _una_pasada(ses, producto, fuentes, log, max_paginas, pausa):
    """Una consulta paginada. Devuelve (registros, ok)."""
    params = {"product": producto, "source": "|".join(fuentes), "sport": "|".join(DEPORTES), "limit": 100, "oddsFormat": "eu"}
    regs, cursor = [], None
    for _ in range(max_paginas):
        q = dict(params)
        if cursor:
            q["cursor"] = cursor
        d = None
        for intento in range(3):
            try:
                r = ses.get(URL, params=q, timeout=45)
                if r.status_code == 429:
                    time.sleep(2.5 * (intento + 1))
                    continue
                if r.status_code in (401, 403):
                    if log:
                        log.error("SureBet %s: HTTP %s (token, producto o casa no válidos)", producto, r.status_code)
                    return regs, bool(regs)
                r.raise_for_status()
                d = r.json()
                break
            except (requests.RequestException, ValueError) as exc:
                if log:
                    log.warning("SureBet %s intento %d: %s", producto, intento + 1, exc)
                time.sleep(1.5)
        if not d:
            return regs, bool(regs)
        lote = d.get("records") or []
        regs += lote
        if not d.get("can_forward") or not lote:
            break
        u = lote[-1]
        cursor = f"{u.get('sort_by')}:{u.get('id')}"
        time.sleep(pausa)
    return regs, True


def pasadas_consulta():
    """La API recorta las consultas grandes: una pasada general y otras centradas en Jokerbet/Betara (Totogaming) y tus casas."""
    jb = list(dict.fromkeys(["jokerbet", "totogaming"] + SHARPS + GRANDES))
    return [casas_consulta(), jb, list(dict.fromkeys(PERU + EXTRA))]


def descargar(producto="surebets", log=None, max_paginas=12, pausa=0.6):
    """Devuelve (registros sin repetir, ok, modo_prueba)."""
    token = os.environ.get(TOKEN_ENV, "").strip() or TOKEN_PRUEBA
    ses = requests.Session()
    ses.headers.update({"Authorization": f"Bearer {token}", "User-Agent": UA, "Accept": "application/json"})
    vistos, regs, ok_alguna = set(), [], False
    for fuentes in pasadas_consulta():
        lote, ok = _una_pasada(ses, producto, fuentes, log, max_paginas, pausa)
        ok_alguna = ok_alguna or ok
        for r in lote:
            if r.get("id") not in vistos:
                vistos.add(r.get("id"))
                regs.append(r)
    return regs, ok_alguna, token == TOKEN_PRUEBA


def _pata(p):
    t = p.get("type") or {}
    lay = t.get("back") is False
    com = float(p.get("commission") or 0)
    m = etiqueta(t)
    if p.get("sport_id") == "AmericanFootball":
        m = m.replace("Goles", "Puntos")
    val = float(p["value"])
    mk = (p.get("preferred_nav") or {}).get("markers") or {}
    try:
        lo = float(mk.get("inValue")) if lay else 0.0   # cuota «contra» real en el exchange
    except (TypeError, ValueError):
        lo = 0.0
    # cuota efectiva (con comisión). Verificado contra el `ev` que calcula la API: en «contra» `value` NO incluye la comisión,
    # la cuota equivalente es 1 + (1 − comisión)/(cuota contra − 1)
    if lay and lo <= 1:
        lo = 1 + 1 / (val - 1) if val > 1 else 0.0
    ef = (1 + (1 - com) / (lo - 1)) if (lay and lo > 1) else efectiva(val, com)
    tn = (p.get("tournament") or "").lower()
    return {"b": p.get("bk"), "o": val, "e": round(ef, 5), "cm": round(com, 4), "ly": 1 if lay else 0, "lo": lo, "m": m,
            "p": 1 if es_principal(t) else 0, "w": enlace_evento(p), "n": " – ".join(((p.get("teams") or ["", ""])[0], (p.get("teams") or ["", ""])[-1])),
            "x": p.get("tournament", ""), "lm": p.get("limit") or 0, "mo": p.get("currency") or "", "s": int(p.get("scan_time") or 0),
            "v": _vari(t.get("variety", "")),
            "es": 1 if any(k in (t.get("variety") or "").lower() for k in ESPECIALES) or any(k in tn for k in ("corners", "cards", "bookings", "shots", "fouls")) else 0,
            "pe": t.get("period") or "", "pr": round(float(p.get("probability") or 0), 4), "tp": t.get("type") or "", "cd": t.get("condition")}


def _banderas(ls, pf, calc):
    f = []
    if pf is not None and abs(calc - pf) > 0.15:
        f.append("comp")      # compuesta: líneas parciales / reembolsos, el reparto simple no aplica
    if any(x["es"] for x in ls):
        f.append("esp")       # corners/tarjetas/…: cada casa liquida con sus reglas
    if len({x["pe"] for x in ls}) > 1:
        f.append("per")       # periodos distintos (p. ej. con y sin prórroga)
    ref = _toks(ls[0]["n"])
    if any(_sim(ref, _toks(x["n"])) < 0.5 for x in ls[1:]):
        f.append("nom")       # nombres de equipo distintos entre casas
    return f


def normalizar_surebets(recs, ahora_ms):
    out = []
    for r in recs:
        try:
            patas = r["prongs"]
            pf = float(r["profit"])
            inicio = int(r["time"])
            if len(patas) < 2 or not (0 < pf < 100) or inicio < ahora_ms:
                continue
            ls = [_pata(p) for p in patas]
            calc = (1 / sum(1 / x["e"] for x in ls) - 1) * 100
            p0 = patas[0]
            fl = _banderas(ls, pf, calc)
            out.append({"id": r.get("id"), "i": inicio, "d": p0.get("sport_id") or "", "t": p0.get("tournament", ""),
                        "h": (p0.get("teams") or ["", ""])[0], "a": (p0.get("teams") or ["", ""])[-1],
                        "pf": round(pf, 3), "ok": 0 if "comp" in fl else 1, "f": fl, "l": ls, "s": min(x["s"] for x in ls) or 0,
                        "cr": int(r.get("created") or 0), "u": max(x["s"] for x in ls) or 0})
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
    out.sort(key=lambda z: -z["pf"])
    return out


def _zona(a, b):
    """Descripción del «medio» para totales y hándicaps simples (None si no se puede expresar)."""
    try:
        ta, tb = a["tp"], b["tp"]
        ca, cb = float(a["cd"]), float(b["cd"])
        if {ta, tb} == {"over", "under"}:
            o, u = (ca, cb) if ta == "over" else (cb, ca)
            return f"total entre {o:g} y {u:g}" if u > o else None
        if {ta, tb} == {"ah1", "ah2"}:
            c1, c2 = (ca, cb) if ta == "ah1" else (cb, ca)
            lo, hi = -c1, c2
            return f"margen (local − visita) entre {lo:g} y {hi:g}" if hi > lo else None
    except (TypeError, ValueError):
        return None
    return None


def normalizar_middles(recs, ahora_ms):
    out = []
    for r in recs:
        try:
            patas = r["prongs"]
            inicio = int(r["time"])
            if len(patas) != 2 or inicio < ahora_ms:
                continue
            ls = [_pata(p) for p in patas]
            pa, pb = ls[0]["pr"], ls[1]["pr"]
            if not (0 < pa < 1 and 0 < pb < 1):
                continue
            pm = max(0.0, min(1.0, pa + pb - 1))        # prob. de que caiga en el medio (ambas ganan)
            R = 1 / (1 / ls[0]["e"] + 1 / ls[1]["e"])   # cobro por unidad apostada si gana solo una pata (apuestas repartidas para igualarlo)
            ev = R * (1 + pm) - 1
            ev_api = r.get("ev")
            comp = ev_api is not None and abs(ev * 100 - float(ev_api) * 100) > 0.15   # línea entera con reembolso (push): el cálculo simple no aplica
            if ev_api is not None:
                ev = float(ev_api)                      # el EV de la fuente es el de referencia (incluye reembolsos)
            p0 = patas[0]
            out.append({"id": r.get("id"), "i": inicio, "d": p0.get("sport_id") or "", "t": p0.get("tournament", ""),
                        "h": (p0.get("teams") or ["", ""])[0], "a": (p0.get("teams") or ["", ""])[-1],
                        "ev": round(ev * 100, 3), "fu": round((R - 1) * 100, 3), "me": round((2 * R - 1) * 100, 3), "pm": round(pm, 4),
                        "z": _zona(ls[0], ls[1]) or "", "f": _banderas(ls, None, 0) + (["comp"] if comp else []), "l": ls, "s": min(x["s"] for x in ls) or 0,
                        "cr": int(r.get("created") or 0), "u": max(x["s"] for x in ls) or 0, "ok": 0 if comp else 1})
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
    out.sort(key=lambda z: -z["ev"])
    return out


def para_web(producto="surebets", log=None):
    """Descarga y devuelve el dict de la página, o None si la fuente no respondió y no hay nada que mostrar."""
    ahora = int(time.time() * 1000)
    regs, ok, prueba = descargar(producto, log)
    lista = (normalizar_surebets if producto == "surebets" else normalizar_middles)(regs, ahora)
    if log:
        log.info("%s: %d leídas, %d válidas%s", producto, len(regs), len(lista), "" if ok else " (descarga incompleta)")
    if not ok and not lista:
        return None
    casas = {c: {"n": nombre_casa(c), "s": 1 if c in SHARPS else 0, "pe": 1 if c in PERU else 0} | ({"nt": NOTAS_CASA[c]} if c in NOTAS_CASA else {})
             for c in sorted(set(SHARPS + PERU) | {x["b"] for z in lista for x in z["l"]})}
    return {"gen": ahora, "prueba": prueba, "vivo": False, "tipo": producto, "casas": casas,
            "deportes": {d: DEPORTES.get(d, d) for d in sorted({z["d"] for z in lista})}, "r": lista}
