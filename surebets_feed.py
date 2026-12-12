# -*- coding: utf-8 -*-
"""
Surebets (arbitraje) de la API oficial de SureBet. SOLO PREMATCH.

Verificado contra la API: ningún parámetro (live, inplay, mode…) devuelve partidos ya iniciados; todo lo que entrega es prematch.
SureBet retiró el arbitraje en vivo de su producto, así que aquí no hay datos en vivo y no se inventan.

Cada surebet trae varias "patas" (prongs) en casas distintas. `profit` de la API es el beneficio garantizado en %. Cuando las patas son
complementarias simples (1X2, más/menos, hándicap opuesto) el beneficio coincide con 1/Σ(1/cuota efectiva) − 1 y se pueden repartir
apuestas; con líneas parciales o reembolsos (p. ej. «exacto 3» + «más de 3,25») la API usa otro cálculo y aquí se marca como compuesta.

Uso: `descargar()` → registros crudos; `para_web()` → dict compacto para la página (docs/surebets.json).
"""
import os
import time

import requests

from surebet_api import (AMPLIA, DEPORTES, EXTRA, NOTAS_CASA, PERU, SHARPS, TOKEN_PRUEBA, UA, URL, _vari, efectiva, enlace_evento,
                         es_principal, etiqueta, nombre_casa, _sim, _toks)

TOKEN_ENV = "SUREBET_API_TOKEN"
ESPECIALES = ("corner", "card", "booking", "shot", "foul", "offside", "throw", "penalt")  # mercados que algunas casas liquidan por reglas propias


def casas_consulta():
    return list(dict.fromkeys(AMPLIA + EXTRA + PERU))


def descargar(log=None, max_paginas=12, pausa=0.6):
    """Devuelve (registros, ok, modo_prueba)."""
    token = os.environ.get(TOKEN_ENV, "").strip() or TOKEN_PRUEBA
    ses = requests.Session()
    ses.headers.update({"Authorization": f"Bearer {token}", "User-Agent": UA, "Accept": "application/json"})
    params = {"product": "surebets", "source": "|".join(casas_consulta()), "sport": "|".join(DEPORTES), "limit": 100, "oddsFormat": "eu"}
    regs, cursor, ok = [], None, True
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
                        log.error("SureBet surebets: HTTP %s (token o casa no válidos)", r.status_code)
                    return regs, False, token == TOKEN_PRUEBA
                r.raise_for_status()
                d = r.json()
                break
            except (requests.RequestException, ValueError) as exc:
                if log:
                    log.warning("SureBet surebets intento %d: %s", intento + 1, exc)
                time.sleep(1.5)
        if not d:
            ok = bool(regs)
            break
        lote = d.get("records") or []
        regs += lote
        if not d.get("can_forward") or not lote:
            break
        u = lote[-1]
        cursor = f"{u.get('sort_by')}:{u.get('id')}"
        time.sleep(pausa)
    return regs, ok, token == TOKEN_PRUEBA


def _pata(p):
    t = p.get("type") or {}
    com = float(p.get("commission") or 0)
    var = _vari(t.get("variety", ""))
    m = etiqueta(t)
    if p.get("sport_id") == "AmericanFootball":
        m = m.replace("Goles", "Puntos")
    return {"b": p.get("bk"), "o": float(p["value"]), "c": round(com, 4), "m": m, "p": 1 if es_principal(t) else 0, "w": enlace_evento(p),
            "n": " – ".join(((p.get("teams") or ["", ""])[0], (p.get("teams") or ["", ""])[-1])), "x": p.get("tournament", ""),
            "lm": p.get("limit") or 0, "mo": p.get("currency") or "", "s": int(p.get("scan_time") or 0), "v": var,
            "e": 1 if any(k in (t.get("variety") or "").lower() for k in ESPECIALES) or any(k in (p.get("tournament") or "").lower() for k in ("corners", "cards", "bookings", "shots", "fouls")) else 0,
            "pe": t.get("period") or ""}


def normalizar(recs, ahora_ms):
    out = []
    for r in recs:
        try:
            patas = r["prongs"]
            if len(patas) < 2 or any((p.get("type") or {}).get("back") is False for p in patas):  # lay: otra fórmula, se excluyen
                continue
            pf = float(r["profit"])
            inicio = int(r["time"])
            if not (0 < pf < 100) or inicio < ahora_ms:
                continue
            ls = [_pata(p) for p in patas]
            w = sum(1 / efectiva(x["o"], x["c"]) for x in ls)
            calc = (1 / w - 1) * 100
            p0 = patas[0]
            flags = []
            if abs(calc - pf) > 0.15:
                flags.append("comp")          # compuesta: líneas parciales / reembolsos, el reparto simple no aplica
            if any(x["e"] for x in ls):
                flags.append("esp")           # corners/tarjetas/…: cada casa liquida con sus reglas
            if len({x["pe"] for x in ls}) > 1:
                flags.append("per")           # periodos distintos (p. ej. con y sin prórroga)
            if len({x["b"] for x in ls}) < len(ls):
                flags.append("mis")           # varias patas en la misma casa
            ref = _toks(ls[0]["n"])
            if any(_sim(ref, _toks(x["n"])) < 0.5 for x in ls[1:]):
                flags.append("nom")           # nombres de equipo distintos entre casas: verifica que es el mismo partido
            out.append({"id": r.get("id"), "i": inicio, "d": p0.get("sport_id") or "", "t": p0.get("tournament", ""),
                        "h": (p0.get("teams") or ["", ""])[0], "a": (p0.get("teams") or ["", ""])[-1],
                        "pf": round(pf, 3), "ok": 0 if "comp" in flags else 1, "f": flags, "l": ls, "s": min(x["s"] for x in ls) or 0})
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
    out.sort(key=lambda z: -z["pf"])
    return out


def para_web(log=None):
    """Descarga y devuelve el dict de la página, o None si la fuente no respondió y no hay nada que mostrar."""
    ahora = int(time.time() * 1000)
    regs, ok, prueba = descargar(log)
    lista = normalizar(regs, ahora)
    if log:
        log.info("Surebets: %d leídas, %d válidas%s", len(regs), len(lista), "" if ok else " (descarga incompleta)")
    if not ok and not lista:
        return None
    casas = {c: {"n": nombre_casa(c), "s": 1 if c in SHARPS else 0, "pe": 1 if c in PERU else 0} | ({"nt": NOTAS_CASA[c]} if c in NOTAS_CASA else {})
             for c in sorted(set(SHARPS + PERU) | {x["b"] for z in lista for x in z["l"]})}
    return {"gen": ahora, "prueba": prueba, "vivo": False, "casas": casas, "deportes": {d: DEPORTES.get(d, d) for d in sorted({z["d"] for z in lista})},
            "r": lista}
