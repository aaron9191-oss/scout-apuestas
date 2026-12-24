"""
value_calculator.py
-------------------
Cálculos de valor sobre cuotas 1X2:

  1. Probabilidad implícita (1 / cuota) y margen de la casa (overround).
  2. Probabilidad justa quitando el margen (método de potencia o proporcional).
  3. Ajuste CONSERVADOR según el Context Score de cada resultado:
        p_aj ∝ p_justa · exp(beta · factor_completitud · score / 100)
     con tope de ±max_ajuste_pp puntos porcentuales por resultado y
     renormalización para que las tres probabilidades sumen 100 %.
  4. Edge (pp) = p_ajustada − p_implícita   ·   EV = p_ajustada · cuota − 1
  5. Fracción de Kelly referencial (1/4 de Kelly por defecto, con tope).

Sin contexto a favor, el EV de cualquier resultado es negativo (el margen de la
casa juega en contra): solo aparece valor cuando los contextos empujan lo
suficiente en una dirección. Es una estimación heurística, no una garantía.
"""
import math

import aprendizaje

RESULTADOS = ("local", "empate", "visitante")


def cuotas_completas(cuotas):
    if not isinstance(cuotas, dict):
        return False
    try:
        return all(float(cuotas.get(r) or 0) > 1.0 for r in RESULTADOS)
    except (TypeError, ValueError):
        return False


def probabilidades_implicitas(cuotas):
    return {r: 1.0 / float(cuotas[r]) for r in RESULTADOS}


def overround(cuotas):
    return sum(probabilidades_implicitas(cuotas).values()) - 1.0


def quitar_margen(cuotas, metodo="potencia"):
    """Probabilidades justas (suman 1). 'potencia' reparte el margen de forma no
    lineal (más margen en los resultados poco probables, sesgo favorito-sorpresa)."""
    imp = probabilidades_implicitas(cuotas)
    suma = sum(imp.values())
    if metodo == "proporcional" or suma <= 1.0:
        return {r: imp[r] / suma for r in RESULTADOS}
    bajo, alto = 1.0, 6.0
    for _ in range(100):
        k = (bajo + alto) / 2
        total = sum(p ** k for p in imp.values())
        if total > 1.0:
            bajo = k
        else:
            alto = k
    k = (bajo + alto) / 2
    justas = {r: imp[r] ** k for r in RESULTADOS}
    s = sum(justas.values())
    return {r: v / s for r, v in justas.items()}


def ajustar_por_contexto(p_justa, scores, completitud, cfg_valor):
    beta = float(cfg_valor.get("beta_contexto", 0.6))
    tope = float(cfg_valor.get("max_ajuste_pp", 5.0)) / 100.0
    factor = 0.5 + 0.5 * max(0.0, min(1.0, float(completitud or 0)))
    bruto = {r: p_justa[r] * math.exp(beta * factor * float(scores.get(r, 0.0)) / 100.0) for r in RESULTADOS}
    s = sum(bruto.values())
    p = {r: v / s for r, v in bruto.items()}
    for _ in range(10):
        p = {r: min(max(p[r], p_justa[r] - tope), p_justa[r] + tope) for r in RESULTADOS}
        s = sum(p.values())
        p = {r: max(1e-6, v / s) for r, v in p.items()}
        if all(abs(p[r] - p_justa[r]) <= tope + 1e-9 for r in RESULTADOS):
            break
    return p, factor


def kelly(prob, cuota, fraccion=0.25, tope_pct=3.0):
    if cuota <= 1.0:
        return 0.0
    f = (prob * cuota - 1.0) / (cuota - 1.0)
    return round(max(0.0, min(f * fraccion * 100.0, tope_pct)), 2)


_MODELO = {"cargado": False, "datos": None}


def _modelo_validado():
    if not _MODELO["cargado"]:
        _MODELO["cargado"] = True
        try:
            import modelo_validado
            _MODELO["datos"] = modelo_validado.cargar()
        except Exception:  # noqa: BLE001
            _MODELO["datos"] = None
    return _MODELO["datos"]


def calcular_valor(partido, evaluacion, cfg):
    """Devuelve el detalle de valor por resultado o None si no hay cuotas válidas."""
    cuotas = partido.get("cuotas")
    if not cuotas_completas(cuotas):
        return None
    cfg_valor = cfg.get("valor", {})
    metodo = cfg_valor.get("metodo_margen", "potencia")
    imp = probabilidades_implicitas(cuotas)
    justas = quitar_margen(cuotas, metodo)
    # 0) segunda opinión: si hay cuotas de un mercado más afilado (Pinnacle / Betfair / promedio) para el mismo partido, la probabilidad
    #    base mezcla ambas (por defecto 60 % la afilada). El EV se sigue calculando contra la cuota de la casa.
    afilado = None
    ref = partido.get("cuotas_ref")
    if ref and cuotas_completas(ref):
        try:
            jr = quitar_margen(ref, metodo)
            w = float(cfg_valor.get("peso_mercado_afilado", 0.6))
            mez = {r: (1 - w) * justas[r] + w * jr[r] for r in RESULTADOS}
            s_ = sum(mez.values())
            justas_base = {r: mez[r] / s_ for r in RESULTADOS}
            afilado = {"fuente": ref.get("fuente", "mercado afilado"), "w": w, "p": {r: round(jr[r] * 100, 2) for r in RESULTADOS}}
        except Exception:  # noqa: BLE001
            justas_base = justas
    else:
        justas_base = justas
    # 1) señales PROBADAS en el backtest (escala 0 si no aportan: entonces queda el mercado tal cual)
    base, ajuste_val = justas_base, {r: 0.0 for r in RESULTADOS}
    modelo = _modelo_validado()
    if modelo and float(modelo.get("escala", 0)) > 0:
        try:
            import modelo_validado
            base, ajuste_val = modelo_validado.ajustar(justas_base, modelo_validado.vector_en_vivo(partido), modelo)
        except Exception:  # noqa: BLE001
            base, ajuste_val = justas_base, {r: 0.0 for r in RESULTADOS}
    # 1b) señales medidas en la historia (confirmadas / en observación): mueven la base con su desvío real (ver senales_medidas.py)
    sh = evaluacion.get("shift_medido") or {}
    if any(abs(sh.get(r, 0.0)) > 0 for r in RESULTADOS):
        base = {r: max(0.01, base[r] + float(sh.get(r, 0.0))) for r in RESULTADOS}
        s_ = sum(base.values())
        base = {r: base[r] / s_ for r in RESULTADOS}
    # 2) contextos heurísticos SIN validar: pesan menos (peso_no_validado) hasta que el seguimiento los respalde
    cfg_ctx = dict(cfg_valor)
    cfg_ctx["beta_contexto"] = float(cfg_valor.get("beta_contexto", 0.6)) * float(cfg_valor.get("peso_no_validado", 0.5))
    ajustadas, factor = ajustar_por_contexto(base, evaluacion.get("scores", {}), evaluacion.get("completitud", 0), cfg_ctx)
    crudas = dict(ajustadas)
    # 3) autoaprendizaje: si en los partidos ya jugados el contexto no mejoró al mercado, se le confía menos (λ<1; ver aprendizaje.py)
    lam_ap = aprendizaje.lam()
    if lam_ap < 0.999:
        ajustadas = aprendizaje.mezclar(base, ajustadas, lam_ap)
    resultados = {}
    for r in RESULTADOS:
        c = float(cuotas[r])
        pa = ajustadas[r]
        resultados[r] = {
            "cuota": round(c, 3),
            "p_implicita": round(imp[r] * 100, 2),
            "p_justa": round(justas[r] * 100, 2),
            "p_ajustada": round(pa * 100, 2),
            "cuota_justa": round(1.0 / pa, 3),
            "edge_pp": round((pa - imp[r]) * 100, 2),
            "ev_pct": round((pa * c - 1.0) * 100, 2),
            "kelly_pct": kelly(pa, c, float(cfg_valor.get("fraccion_kelly", 0.25)), float(cfg_valor.get("kelly_max_pct", 3.0))),
        }
    return {"overround_pct": round(overround(cuotas) * 100, 2), "metodo": metodo,
            "factor_completitud": round(factor, 3), "fuente": cuotas.get("fuente", "desconocida"),
            "base": base, "crudas": crudas, "beta_eff": cfg_ctx["beta_contexto"], "tope_pp": float(cfg_valor.get("max_ajuste_pp", 5.0)),
            "comp": float(evaluacion.get("completitud", 0) or 0), "lam": lam_ap,
            "ajuste_validado_pp": ajuste_val, "medidas": evaluacion.get("medidas") or [], "afilado": afilado, "modelo_validado_activo": bool(modelo and float(modelo.get("escala", 0)) > 0),
            "resultados": resultados}


def seleccionar(valor, evaluacion, cfg):
    """Elige el resultado con mayor EV que cumpla todos los criterios.
    Devuelve (resultado | None, motivo_texto)."""
    crit = cfg.get("seleccion", {})
    if valor is None:
        return None, "sin cuotas 1X2 válidas"
    if valor["overround_pct"] > float(crit.get("max_overround_pct", 12)):
        return None, f"margen de la casa demasiado alto ({valor['overround_pct']:.1f}%)"
    comp = float(evaluacion.get("completitud", 0))
    if comp < float(crit.get("completitud_minima", 0.35)):
        return None, f"datos insuficientes (completitud {comp * 100:.0f}%)"
    candidatos, motivos = [], []
    for r in RESULTADOS:
        d = valor["resultados"][r]
        score = float(evaluacion["scores"].get(r, 0))
        a_favor = [a for a in evaluacion["activaciones"] if a["deltas"].get(r, 0) > 0 and not a.get("cubierta")]
        fallas = []
        if not (float(crit.get("cuota_min", 1.45)) <= d["cuota"] <= float(crit.get("cuota_max", 6.0))):
            fallas.append("cuota fuera de rango")
        if d["ev_pct"] < float(crit.get("ev_minimo_pct", 3.0)):
            fallas.append(f"EV {d['ev_pct']:+.1f}%")
        if d["edge_pp"] < float(crit.get("edge_minimo_pp", 1.5)):
            fallas.append(f"edge {d['edge_pp']:+.1f}pp")
        if score < float(crit.get("context_score_minimo", 12)):
            fallas.append(f"score {score:+.1f}")
        if len(a_favor) < int(crit.get("min_contextos_a_favor", 2)):
            fallas.append(f"{len(a_favor)} contextos a favor")
        if fallas:
            motivos.append(f"{r}: " + ", ".join(fallas))
        else:
            candidatos.append((d["ev_pct"], score, r))
    if not candidatos:
        return None, "; ".join(motivos)
    candidatos.sort(reverse=True)
    return candidatos[0][2], "cumple todos los criterios"


def doble_oportunidad(valor, seleccion, nombres):
    """Alternativa conservadora: doble oportunidad con su cuota justa estimada."""
    res = valor["resultados"]
    if seleccion == "empate":
        lado = "local" if res["local"]["p_ajustada"] >= res["visitante"]["p_ajustada"] else "visitante"
    else:
        lado = seleccion
    etiqueta = "1X" if lado == "local" else "X2"
    p = (res[lado]["p_ajustada"] + res["empate"]["p_ajustada"]) / 100.0
    return (f"Doble oportunidad {etiqueta} ({nombres[lado]} o empate): probabilidad estimada {p * 100:.1f}%, "
            f"cuota justa {1 / p:.2f}. Solo tiene valor si tu casa paga por encima de esa cifra.")
