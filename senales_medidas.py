# -*- coding: utf-8 -*-
"""
senales_medidas.py
------------------
Une la intuición del motor de contexto con lo que la HISTORIA mide (data/sesgos_humanos.json, 19 mil partidos, cuotas de Pinnacle).

Problema que resuelve: varias reglas del motor asumen una dirección («poco descanso perjudica»), pero la medición dice otra cosa
(los equipos con poco descanso pierden MENOS de lo que el mercado espera). Y cuando varias reglas miden lo mismo se cuenta dos veces.

Qué hace, para cada partido:
  1. Detecta las señales medibles vivas de cada equipo (las mismas definiciones del backtest).
  2. Si la señal está CONFIRMADA o EN OBSERVACIÓN, mueve la probabilidad con el desvío MEDIDO (completo si está confirmada, a la
     mitad si solo está en observación), con tope de ±4 pp por resultado.
  3. Las reglas del motor que miden esa misma señal quedan «cubiertas»: se muestran, pero ya no suman al puntaje (así no se cuenta
     dos veces ni se aplica una dirección contraria a la medida).
Si no hay señal respaldada, no cambia nada. El resto de contextos (noticias, técnico, hinchas…) sigue como antes.
"""
import factor_humano as fh

R3 = ("local", "empate", "visitante")
TOPE_PP = 4.0
SENALES_REGLA = {**{k: (v,) for k, v in fh.REGLA_A_SENAL.items()}, **fh.REGLA_A_SENAL_MULTI}


def integrar(m, ev, sesgos):
    """Modifica `ev` (scores, activaciones) y devuelve la lista de señales medidas usadas. `ev['shift_medido']` = ajuste en probabilidad (0-1)."""
    ev["shift_medido"] = {r: 0.0 for r in R3}
    ev["medidas"] = []
    ev["scores_bruto"] = dict(ev.get("scores") or {})
    if not sesgos:
        return []
    idx = {s["codigo"]: s for s in sesgos.get("senales", [])}
    forma = ev.get("forma") or {}
    vivas = {}
    for lado in ("local", "visitante"):
        vivas[lado] = fh._senales_vivas(m, lado, (forma.get(lado) or {}).get("d"))[0]
    shift = {r: 0.0 for r in R3}
    usadas, respaldadas = [], {"local": set(), "visitante": set()}
    for lado, otro in (("local", "visitante"), ("visitante", "local")):
        for cod in sorted(vivas[lado]):
            s = idx.get(cod)
            if not s or s.get("veredicto") not in ("confirmada", "en_observacion") or not s.get("resultados"):
                continue
            k = 1.0 if s["veredicto"] == "confirmada" else 0.5
            r = s["resultados"]
            if cod == "descanso_ventaja" and "descanso_desventaja" in vivas[otro]:
                respaldadas[lado].add(cod)   # es el mismo hecho visto desde el otro lado: ya se contó una vez
                continue
            shift[lado] += k * r["gana"]["dif_pp"]
            shift["empate"] += k * r["empata"]["dif_pp"]
            shift[otro] += k * r["pierde"]["dif_pp"]
            respaldadas[lado].add(cod)
            usadas.append({"c": cod, "n": s.get("nombre", cod), "eq": lado, "t": s["veredicto"],
                           "pp": [round(k * r["gana"]["dif_pp"], 2), round(k * r["empata"]["dif_pp"], 2), round(k * r["pierde"]["dif_pp"], 2)]})
    shift = {r: max(-TOPE_PP, min(TOPE_PP, v)) / 100.0 for r, v in shift.items()}
    ev["shift_medido"], ev["medidas"] = shift, usadas
    # reglas del motor cubiertas por una señal respaldada: no suman al puntaje
    cubiertas = 0
    for a in ev["activaciones"]:
        lado = a.get("lado")
        if lado not in respaldadas:
            continue
        sens = [s for s in SENALES_REGLA.get(a["codigo"], ()) if s in respaldadas[lado]]
        if not sens:
            continue
        a["cubierta"] = sens[0]
        a["explicacion"] = str(a["explicacion"]) + (" [Ojo: la historia mide este efecto y su dato real reemplaza a la intuición de esta regla; "
                                                     "por eso aquí no suma al puntaje.]")
        cubiertas += 1
    if cubiertas:
        from context_engine import calcular_scores
        ev["scores"] = calcular_scores(ev["activaciones"])
    return usadas
