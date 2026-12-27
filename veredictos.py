# -*- coding: utf-8 -*-
"""
veredictos.py
-------------
Tres pantallas simples, en lenguaje llano:

  1. «Qué apostar ahora»: veredicto del momento (Apostar / Posible / Evitar) juntando las apuestas sin riesgo, las de valor y los 1X2 del análisis.
  2. «Aciertos y errores»: historial de las apuestas del veredicto ya resueltas, con la lectura de cada error.
  3. «Lo que aprendió»: qué ajustó el programa solo (confianza en el contexto, reglas que ayudan o estorban, segmentos que pierden).

Todo sale de datos reales; si no hay datos suficientes la pantalla lo dice en vez de inventar.
"""
import html
import math
import time
from datetime import datetime, timedelta, timezone

import aprendizaje
from context_engine import CATALOGO
from predicciones import claves_segmento

E = html.escape
R3 = ("local", "empate", "visitante")

CSS_VD = r"""
.vd .vd-hero{border:2px solid var(--bd);background:var(--card);border-radius:16px;padding:16px 20px;margin:14px 0}
.vd .vd-hero.ok{border-color:var(--ac);background:var(--acbg)}.vd .vd-hero.no{border-color:var(--warn);background:var(--warnbg)}
.vd .vd-hero h2{margin:0 0 4px;font-size:1.3rem}.vd .vd-hero p{margin:4px 0;font-size:.95rem}
.vd .vd-cont{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
.vd .vd-n{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:6px 14px;font-size:.9rem}.vd .vd-n b{font-size:1.2rem}
.vd h3.vd-h{margin:22px 0 4px;font-size:1.12rem}.vd .vd-sub{color:var(--mut);font-size:.88rem;margin:0 0 8px}
.vd .vd-c{background:var(--card);border:1px solid var(--bd);border-left:6px solid var(--bd);border-radius:12px;padding:12px 16px;margin:10px 0}
.vd .vd-c.ap{border-left-color:var(--ac)}.vd .vd-c.po{border-left-color:var(--warn)}.vd .vd-c.evi{border-left-color:var(--bad)}
.vd .vd-top{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;align-items:baseline}
.vd .vd-tt{font-weight:700;font-size:1.02rem}.vd .vd-mt{color:var(--mut);font-size:.84rem}
.vd .vd-tipo{font-size:.74rem;font-weight:700;border-radius:999px;padding:1px 10px;border:1px solid var(--bd);color:var(--mut);margin-right:6px}
.vd .vd-acc{margin:8px 0 4px;font-size:.95rem}.vd .vd-acc li{margin:4px 0}.vd .vd-acc ul{margin:4px 0;padding-left:20px}
.vd .vd-conf{display:inline-block;font-size:.8rem;font-weight:700;border-radius:8px;padding:1px 10px;border:1px solid var(--bd)}
.vd .vd-conf.alta{background:var(--acbg);border-color:var(--ac);color:var(--ac)}.vd .vd-conf.media{background:var(--warnbg);border-color:var(--warn);color:var(--warn)}
.vd .vd-conf.baja{background:var(--badbg);border-color:var(--bad);color:var(--bad)}
.vd a.vd-go{display:inline-block;margin:2px 6px 2px 0;padding:3px 12px;border-radius:8px;border:1px solid var(--ac);color:var(--ac);font-size:.85rem;text-decoration:none;font-weight:600}
.vd .vd-riesgo{color:var(--mut);font-size:.84rem;margin:6px 0 0}
.vd .vd-note{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:8px 14px;margin:10px 0;font-size:.9rem}.vd .vd-note summary{font-weight:600}
.vd .vd-note ul{margin:6px 0 4px;padding-left:20px}.vd .vd-note li{margin:4px 0}
.vd .vd-kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:12px 0}
.vd .vd-k{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:10px 14px}.vd .vd-k span{display:block;color:var(--mut);font-size:.76rem}.vd .vd-k strong{font-size:1.4rem}
.vd .pos{color:var(--ac)}.vd .neg{color:var(--bad)}
.vd table.vd-t{width:100%;border-collapse:collapse;font-size:.88rem;background:var(--card);border:1px solid var(--bd);border-radius:12px;overflow:hidden}
.vd table.vd-t th{font-size:.72rem;text-transform:uppercase;color:var(--mut);text-align:left;padding:8px 10px;border-bottom:1px solid var(--bd)}
.vd table.vd-t td{padding:7px 10px;border-top:1px solid var(--bd);vertical-align:top}.vd .tw{overflow-x:auto}
.vd .vd-est{display:inline-block;font-size:.76rem;font-weight:700;border-radius:6px;padding:0 8px;border:1px solid var(--bd)}
.vd .vd-est.ganada,.vd .vd-est.ayuda,.vd .vd-est.favorable{background:var(--acbg);border-color:var(--ac);color:var(--ac)}
.vd .vd-est.perdida,.vd .vd-est.estorba,.vd .vd-est.bloqueado{background:var(--badbg);border-color:var(--bad);color:var(--bad)}
.vd .vd-barra{height:10px;background:var(--bd);border-radius:6px;overflow:hidden;margin:4px 0}.vd .vd-barra i{display:block;height:100%;background:var(--ac)}
.vd .vd-vacio{text-align:center;color:var(--mut);padding:22px;background:var(--card);border:1px dashed var(--bd);border-radius:12px}
"""


def N(x, d=1, sg=False):
    if x is None:
        return "–"
    return (f"{x:+.{d}f}" if sg else f"{x:.{d}f}").replace(".", ",")


def _url(u):
    return u if isinstance(u, str) and u[:8].lower().startswith(("https://", "http://")) else ""


def _lima(ms):
    d = datetime.fromtimestamp(ms / 1000, timezone.utc) - timedelta(hours=5)
    dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    return f"{dias[d.weekday()]} {d.strftime('%d/%m %H:%M')} (Lima)"


def _lima_iso(iso):
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return _lima(d.timestamp() * 1000)
    except (ValueError, TypeError):
        return str(iso)


def _tarjeta(clase, tipo, titulo, meta, acciones, conf, motivo, enlaces="", riesgo=""):
    enl_html = f'<div style="margin-top:6px">{enlaces}</div>' if enlaces else ""
    riesgo_html = f'<p class="vd-riesgo">{riesgo}</p>' if riesgo else ""
    return (f"<div class='vd-c {clase}'><div class='vd-top'><div><span class='vd-tipo'>{E(tipo)}</span><span class='vd-tt'>{E(titulo)}</span></div>"
            f"<span class='vd-mt'>{E(meta)}</span></div><div class='vd-acc'>{acciones}</div>"
            f"<div><span class='vd-conf {conf.lower()}'>Confianza {conf.lower()}</span> <span class='vd-mt'>{E(motivo)}</span></div>"
            f"{enl_html}{riesgo_html}</div>")


# ------------------------------------------------------------------ candidatos
def _surebets(sb, casas, ahora_ms):
    out = []
    for r in (sb or {}).get("r", []):
        if not r.get("ok") or r.get("f") or r["pf"] < 0.3 or r["i"] - ahora_ms < 30 * 60000:
            continue
        if any(l.get("ly") for l in r["l"]) or len(r["l"]) < 2:
            continue
        if ahora_ms - (r.get("s") or 0) > 3 * 3600000:
            continue  # dato viejo
        out.append(r)
    out.sort(key=lambda r: (r.get("d") != "Football", -r["pf"]))
    items = []
    for r in out[:3]:
        inv = [1 / l["e"] for l in r["l"]]
        tot = sum(inv)
        pasos = "".join(f"<li>Apuesta <b>{N(100 * x / tot, 1)} %</b> de tu dinero a <b>{E(l['m'])}</b> en <b>{E((casas.get(l['b']) or {}).get('n', l['b']))}</b> a cuota <b>{N(l['o'], 2)}</b></li>"
                        for l, x in zip(r["l"], inv))
        links = "".join(f"<a class='vd-go' href='{E(_url(l['w']))}' target='_blank' rel='noopener noreferrer'>Abrir {E((casas.get(l['b']) or {}).get('n', l['b']))} ↗</a>" for l in r["l"] if _url(l.get("w")))
        items.append(("ap", _tarjeta("ap", "Ganancia sin riesgo", f"{r['h']} – {r['a']}".strip(" –"), f"{_lima(r['i'])} · {r['t']}",
                                     f"<ul>{pasos}</ul>Ganancia asegurada si ambas cuotas se mantienen: <b class='pos'>+{N(r['pf'], 2)} %</b>.",
                                     "Media", "La ganancia es pequeña pero no depende del resultado. Lo difícil es llegar a ambas casas antes de que cambie una cuota.", links,
                                     "Riesgos: que una cuota cambie mientras apuestas la otra, límites bajos de apuesta y que algunas casas limiten cuentas que hacen esto. Apuesta primero la pata menos estable.")))
    return items


def _valuebets(vb, casas, ahora_ms):
    ap, po, ev = [], [], []
    for r in (vb or {}).get("r", []):
        if r["i"] - ahora_ms < 30 * 60000 or not (1.3 <= r["o"] <= 8):
            continue
        o_ef = 1 + (r["o"] - 1) * (1 - (r.get("c") or 0))
        e = (r["q"] * o_ef - 1) * 100
        if e < 2:
            continue
        item = (e, r)
        if r["s"] >= 7 and r["k"] >= 3 and r["n"] >= 2 and e >= 3 and e <= 25:
            ap.append(item)
        elif r["s"] >= 5 and r["k"] >= 2 and e <= 25:
            po.append(item)
        elif e >= 8 and r["s"] < 5:
            ev.append(item)
    out = {"ap": [], "po": [], "ev": []}
    for clave, lista, tope in (("ap", ap, 4), ("po", po, 4), ("ev", ev, 3)):
        lista.sort(key=lambda t: (-t[1]["s"], -t[0]) if clave != "ev" else -t[0])
        for e, r in lista[:tope]:
            casa = (casas.get(r["b"]) or {}).get("n", r["b"])
            fiab = "A" if r["s"] >= 7 else ("B" if r["s"] >= 5 else ("C" if r["s"] >= 3 else "D"))
            enl = f"<a class='vd-go' href='{E(_url(r.get('w')))}' target='_blank' rel='noopener noreferrer'>Abrir {E(casa)} ↗</a>" if _url(r.get("w")) else ""
            acc = (f"<ul><li>Apuesta a <b>{E(r['m'])}</b> en <b>{E(casa)}</b> a cuota <b>{N(r['o'], 2)}</b></li>"
                   f"<li>Cuota justa según las otras casas: <b>{N(1 / r['q'], 2)}</b> → ventaja estimada <b class='{'pos' if e > 0 else 'neg'}'>{N(e, 1, True)} %</b></li></ul>")
            if clave == "ev":
                conf, mot = "Baja", f"Calidad {fiab}: grupo de comparación pequeño o mercado raro. Las «gangas» enormes suelen ser datos desfasados."
                clase = "evi"
            else:
                conf = "Alta" if (fiab == "A" and e <= 12) else "Media"
                mot = f"Calidad {fiab}: comparada con {r['g']} cuotas, confirmada por {r['k']} referencias."
                clase = clave
            out[clave].append((clase, _tarjeta(clase, "Cuota con valor" if clave != "ev" else "Cuidado", f"{r['h']} – {r['a']}".strip(" –"), f"{_lima(r['i'])} · {r['t']}", acc, conf, mot, enl,
                                                "La ventaja es una estimación: compara con la cuota real de tu casa antes de apostar.")))
    return out


def _resultados_1x2(analisis):
    ap, po, ev = [], [], []
    for r in analisis:
        if r["v"] not in ("seleccion", "valor_fino") or not r.get("mejor"):
            continue
        b = r["mejor"]
        bloq = aprendizaje.bloqueos_de(claves_segmento(r["led"])) if r.get("led") else []
        acc = (f"<ul><li>Apuesta a <b>{E(b['etiqueta'])}</b> solo si tu casa paga <b>{N(b['cj'], 2)} o más</b> (cuota de referencia {N(b['cuota'], 2)}).</li>"
               f"<li>Probabilidad estimada: <b>{N(b['p'], 0)} %</b> · ventaja estimada <b class='pos'>{N(b['ev'], 1, True)} %</b>.</li></ul>")
        cabeza = f"{r['local']} – {r['visitante']}"
        meta = f"{r['fecha']} · {r['liga']}"
        if bloq:
            motivo = "; ".join(f"{x['clave']} (rendimiento {N(x['roi'], 0, True)} % en {x['n']} apuestas)" for x in bloq[:2])
            ev.append(_tarjeta("evi", "Resultado 1X2 · bloqueada", cabeza, meta, acc, "Baja", f"El programa aprendió a evitarla: {motivo}.", ""))
        elif r["v"] == "seleccion":
            ap.append(_tarjeta("ap", "Resultado 1X2", cabeza, meta, acc, "Media", "Cumple todos los filtros de valor y contexto. Aún sin historial propio suficiente para confianza alta.", ""))
        else:
            po.append(_tarjeta("po", "Resultado 1X2 · valor fino", cabeza, meta, acc, "Baja", "Tiene valor esperado positivo pero no cumple todos los filtros: úsala solo como pista.", ""))
    return ap, po, ev


# ------------------------------------------------------------------ pantalla 1
def panel_veredictos(analisis, sb_arb, sb_web, ahora_ms=None):
    ahora_ms = ahora_ms or int(time.time() * 1000)
    casas = dict((sb_arb or {}).get("casas", {}))
    casas.update((sb_web or {}).get("casas", {}))
    s_items = _surebets(sb_arb, casas, ahora_ms)
    v = _valuebets(sb_web, casas, ahora_ms)
    x_ap, x_po, x_ev = _resultados_1x2(analisis)
    apostar = [h for _, h in s_items] + [h for _, h in v["ap"]] + x_ap
    posibles = [h for _, h in v["po"]] + x_po
    evitar = [h for _, h in v["ev"]] + x_ev
    na, npo, nev = len(apostar), len(posibles), len(evitar)
    if na:
        hero = (f"<div class='vd-hero ok'><h2>✅ Hay {na} oportunidad{'es' if na != 1 else ''} para apostar ahora</h2><p>Las ordené de la más segura a la menos segura. "
                f"Antes de apostar, confirma que la cuota de tu casa sigue siendo la indicada.</p>")
    else:
        hero = ("<div class='vd-hero no'><h2>⏸ Ahora no hay nada claro para apostar</h2><p>Lo más rentable cuando no hay ventaja es <b>esperar</b>. "
                "Las casas ya cobran casi todo lo que se ve desde afuera; este panel solo marca «Apostar» cuando la ventaja es real y resiste los filtros.</p>")
    hero += (f"<div class='vd-cont'><span class='vd-n'><b>{na}</b> para apostar</span><span class='vd-n'><b>{npo}</b> posibles</span><span class='vd-n'><b>{nev}</b> a evitar</span></div></div>")
    secc = ""
    if apostar:
        secc += "<h3 class='vd-h'>✅ Apostar</h3><p class='vd-sub'>Ventaja clara y fiable según los filtros de hoy.</p>" + "".join(apostar)
    if posibles:
        secc += "<h3 class='vd-h'>🟡 Posibles (con cuidado)</h3><p class='vd-sub'>Hay ventaja, pero la señal es más débil o menos fiable.</p>" + "".join(posibles)
    if evitar:
        secc += "<h3 class='vd-h'>⛔ Evitar</h3><p class='vd-sub'>Parecen buenas, pero hay una razón para no tocarlas.</p>" + "".join(evitar)
    if not secc:
        secc = "<div class='vd-vacio'>Sin candidatos en este momento. Vuelve en la próxima actualización (cada hora).</div>"
    bl = aprendizaje.cargar().get("bloqueos", [])
    bl_txt = ("<li><b>Segmentos bloqueados por el aprendizaje:</b> " + "; ".join(E(b["clave"]) for b in bl) + ".</li>") if bl else "<li>Por ahora el programa no ha bloqueado ningún segmento (necesita 25 apuestas resueltas en un mismo segmento para decidirlo).</li>"
    reglas = ("<details class='vd-note'><summary>¿Cómo decide este veredicto?</summary><ul>"
              "<li><b>Ganancia sin riesgo</b>: solo apuestas de dos o más casas donde las cuotas aseguran ganancia, vistas hace menos de 3 h y sin patas «en contra».</li>"
              "<li><b>Cuota con valor</b>: se compara la cuota con la probabilidad que dan las demás casas (Pinnacle manda). «Apostar» exige calidad A (muchas casas comparadas, 3 referencias y varias lecturas) y ventaja entre 3 y 25 %; ventajas mayores son sospechosas.</li>"
              "<li><b>Mejor mercado de cada partido</b>: primero el modelo mira todos los mercados sin mirar cuotas (ambos anotan, más/menos goles, córners, tarjetas, faltas, tiros, tiros a puerta) y marca el que más se aleja de lo normal en la liga, reducido por lo que la historia confirmó. Después compara con la cuota de mercado donde existe (1X2, más/menos 2,5, hándicap) y calcula si conviene; donde no hay cuota te da la cuota mínima y puedes escribir la de Pinnacle o tu casa. En goles el mercado ya sabe casi todo, así que ahí casi nunca habrá ventaja.</li>"
              "<li><b>Resultado 1X2</b>: viene del análisis de contexto y psicología; «Apostar» exige pasar todos los filtros y la simulación.</li>"
              f"{bl_txt}<li>Nada es garantía. Usa siempre una parte pequeña de tu banca.</li></ul></details>")
    return f"<div class='vd'>{hero}{secc}<div id='vd-mm'></div>{reglas}</div>"


# ------------------------------------------------------------------ pantalla 2
def _lectura_error(b):
    k = R3.index(b["k"])
    p, pm = b["p"], b["pm"]
    real = ["gana el local", "empate", "gana la visita"][b["o"]]
    L = [f"Resultado real: {b['sc']} ({real}).",
         f"El programa le daba {N(p * 100, 0)} % a su apuesta (el mercado, {N(pm * 100, 0)} %): perder así ocurre {N(100 - p * 100, 0)} de cada 100 veces. Una pérdida sola no prueba que el análisis estuviera mal."]
    if p - pm >= 0.02:
        L.append(f"El contexto había empujado esta apuesta {N((p - pm) * 100, 1, True)} puntos por encima del mercado y esta vez el mercado tenía razón.")
    if b.get("ctx"):
        L.append("Factores en los que se apoyó: " + ", ".join(b["ctx"]) + ".")
    return L


FAM_NOM = {"ou25": "Más/menos 2,5 goles", "btts": "Ambos anotan", "corners": "Córners", "tarjetas": "Tarjetas", "faltas": "Faltas", "tiros": "Tiros", "tiros_puerta": "Tiros a puerta"}


def _hist_mk(d):
    """Historial de los mercados (ambos anotan, goles, córners, tarjetas, faltas, tiros): lo que pensó el modelo y lo que pasó."""
    mk = (d.get("agregado") or {}).get("mk") or {}
    res = d.get("mk_res") or []
    pend = len(d.get("pend_mk") or {})
    if not mk:
        return (f"<h3 class='vd-h'>📊 Historial de mercados (ambos anotan, goles, córners, tarjetas, faltas, tiros)</h3><div class='vd-vacio'><b>Todavía no hay mercados resueltos.</b><br>"
                f"El programa ya guardó {pend} partidos con lo que pensaba de cada mercado y los cerrará con las cifras reales (goles, córners, tarjetas, faltas, tiros) cuando terminen.</div>")
    filas = ""
    for f in ("ou25", "btts", "corners", "tarjetas", "faltas", "tiros", "tiros_puerta"):
        a = mk.get(f)
        if not a or not a["n"]:
            continue
        n = a["n"]
        acierto, prom, base = 100 * a["h"] / n, 100 * a["sp"] / n, 100 * a["sb"] / n
        mejora = (1 - a["br"] / a["brb"]) * 100 if a["brb"] else 0.0
        top = f"{a['ht']}/{a['nt']}" if a["nt"] else "–"
        roi = (f"<b class='{'pos' if a['u'] >= 0 else 'neg'}'>{N(100 * a['u'] / a['np'], 1, True)} %</b> ({a['np']})" if a["np"] else "–")
        filas += (f"<tr><td>{E(FAM_NOM[f])}</td><td>{n}</td><td>{N(acierto, 0)} %</td><td>{N(prom, 0)} %</td><td>{N(base, 0)} %</td>"
                  f"<td class='{'pos' if mejora > 0 else 'neg'}'>{N(mejora, 1, True)} %</td><td>{top}</td><td>{roi}</td></tr>")
    kp = ("<div class='tw'><table class='vd-t'><thead><tr><th>Mercado</th><th>Predicciones</th><th>Aciertos</th><th>Lo que decía el modelo</th><th>Tasa normal de la liga</th>"
          "<th>Mejora sobre la liga</th><th>Su favorito (acertó)</th><th>Rendimiento a cuota (n)</th></tr></thead>"
          f"<tbody>{filas}</tbody></table></div><p class='vd-sub'>«Mejora sobre la liga» compara el error del modelo con el de apostar siempre a la tasa normal de la liga (positivo = el modelo aporta). "
          "«Su favorito» es el mercado que más se inclinaba en cada partido. El rendimiento a cuota solo existe donde hubo cuota de mercado (más/menos 2,5).</p>")
    tr = ""
    for e in reversed(res[-40:]):
        top = next((x for x in e["k"] if x.get("top")), e["k"][0])
        otros = sum(1 for x in e["k"] if x["hit"])
        cifra = {"ou25": "goles", "corners": "córners", "tarjetas": "tarjetas", "faltas": "faltas", "tiros": "tiros", "tiros_puerta": "tiros a puerta"}.get(top["f"])
        real = f"{top['v']} {cifra}" if cifra else ("Sí marcaron ambos" if top["v"] == 1 else "No marcaron ambos")
        u = f"<br><b class='{'pos' if top['u'] > 0 else 'neg'}'>{N(top['u'], 2, True)} u</b>" if top.get("u") is not None else ""
        tr += (f"<tr><td>{E(_lima_iso(e['ko']))}</td><td><b>{E(e['h'])} – {E(e['a'])}</b><br><small>{E(e.get('lg') or '')} · {E(e['sc'])}</small></td>"
               f"<td>{E(top['nom'])}<br><small>modelo {N(top['p'] * 100, 0)} % · liga {N(top['pb'] * 100, 0)} %</small></td><td>{E(real)}</td>"
               f"<td><span class='vd-est {'ganada' if top['hit'] else 'perdida'}'>{'Acertó' if top['hit'] else 'Falló'}</span>{u}<br><small>{otros}/{len(e['k'])} mercados acertados</small></td></tr>")
    tabla = ("<div class='tw'><table class='vd-t'><thead><tr><th>Cuándo</th><th>Partido</th><th>Mercado que más se inclinaba</th><th>Lo que pasó</th><th>Resultado</th></tr></thead>"
             f"<tbody>{tr}</tbody></table></div>")
    return ("<h3 class='vd-h'>📊 Historial de mercados (ambos anotan, goles, córners, tarjetas, faltas, tiros)</h3>"
            f"<p class='vd-sub'>{len(res)} partidos cerrados · {pend} pendientes. Cada partido guarda lo que el modelo pensaba de todos los mercados antes de empezar.</p>{kp}{tabla}")


def panel_historial(pred, apr):
    d = pred or {}
    ap = d.get("apuestas", [])
    ag = (d.get("agregado") or {}).get("apuestas", {"n": 0, "g": 0, "u": 0.0})
    res = d.get("resueltas", [])
    pend = len(d.get("pendientes", {}))
    n, g = ag["n"], ag["g"]
    kp = (f"<div class='vd-kp'><div class='vd-k'><span>Apuestas resueltas</span><strong>{n}</strong></div>"
          f"<div class='vd-k'><span>Ganadas / perdidas</span><strong>{g} / {n - g}</strong></div>"
          f"<div class='vd-k'><span>Ganancia (unidades)</span><strong class='{'pos' if ag['u'] >= 0 else 'neg'}'>{N(ag['u'], 2, True)}</strong></div>"
          f"<div class='vd-k'><span>Rendimiento (ROI)</span><strong class='{'pos' if ag['u'] >= 0 else 'neg'}'>{N(100 * ag['u'] / n, 1, True) + ' %' if n else '–'}</strong></div></div>")
    # marcador simple de todos los partidos: ¿quién acierta más, el programa o el mercado?
    marc = ""
    if res:
        am = sum(1 for e in res if max(range(3), key=lambda i: e["pf"][i]) == e["o"])
        ab = sum(1 for e in res if max(range(3), key=lambda i: e["pb"][i]) == e["o"])
        marc = (f"<h3 class='vd-h'>Marcador general ({len(res)} partidos ya jugados)</h3><div class='vd-kp'>"
                f"<div class='vd-k'><span>El favorito del programa acertó</span><strong>{N(100 * am / len(res), 1)} %</strong></div>"
                f"<div class='vd-k'><span>El favorito del mercado acertó</span><strong>{N(100 * ab / len(res), 1)} %</strong></div></div>"
                "<p class='vd-sub'>Si los dos números son parecidos, el contexto aún no aporta una ventaja visible. Es lo esperado: el mercado es muy eficiente.</p>")
    if not ap:
        vacio = (f"<div class='vd-vacio'><b>Todavía no hay apuestas resueltas.</b><br>El programa ya guardó {pend} partidos con su predicción y los irá cerrando cuando terminen. "
                 f"Cada apuesta del veredicto aparecerá aquí con su resultado y la lectura de por qué ganó o perdió.</div>")
        return f"<div class='vd'>{kp}{marc}{vacio}{_hist_mk(d)}</div>"
    filas = ""
    for b in reversed(ap[-60:]):
        nom = {"local": b["h"], "empate": "Empate", "visitante": b["a"]}[b["k"]]
        filas += (f"<tr><td>{E(_lima_iso(b['ko']))}</td><td><b>{E(b['h'])} – {E(b['a'])}</b><br><small>{E(b['liga'])}</small></td>"
                  f"<td>{E(nom)} @ {N(b['ck'], 2)}<br><small>{'Selección' if b['v'] == 'seleccion' else 'Valor fino'} · ventaja estimada {N(b['ev'], 1, True)} %</small></td>"
                  f"<td>{E(b['sc'])}</td><td><span class='vd-est {b['estado']}'>{'Ganada' if b['estado'] == 'ganada' else 'Perdida'}</span><br><b class='{'pos' if b['u'] > 0 else 'neg'}'>{N(b['u'], 2, True)} u</b></td></tr>")
    tabla = ("<h3 class='vd-h'>Apuestas resueltas</h3><div class='tw'><table class='vd-t'><thead><tr><th>Cuándo</th><th>Partido</th><th>Apuesta</th><th>Marcador</th><th>Resultado</th></tr></thead>"
             f"<tbody>{filas}</tbody></table></div>")
    perdidas = [b for b in reversed(ap) if b["estado"] == "perdida"][:8]
    errores = ""
    if perdidas:
        errores = "<h3 class='vd-h'>📚 Errores para estudiar</h3><p class='vd-sub'>Lo que pasó en cada apuesta perdida y qué se puede aprender.</p>" + "".join(
            f"<div class='vd-c evi'><div class='vd-tt'>{E(b['h'])} – {E(b['a'])}</div><ul class='vd-acc'>{''.join('<li>' + E(x) + '</li>' for x in _lectura_error(b))}</ul></div>" for b in perdidas)
    return f"<div class='vd'>{kp}{marc}{tabla}{errores}{_hist_mk(d)}</div>"


# ------------------------------------------------------------------ pantalla 3
def panel_aprendizaje(pred, apr):
    apr = apr or {}
    rs = apr.get("resumen") or {}
    n = rs.get("partidos_resueltos", 0)
    pend = len((pred or {}).get("pendientes", {}))
    meta_n = 150
    prog = min(100, round(100 * n / meta_n))
    cal = rs.get("calidad") or {}
    lam_ = apr.get("lam", 1.0)
    if cal:
        z = cal.get("z", 0)
        diag = ("El contexto <b>ayuda</b> a predecir mejor que el mercado solo." if z >= 2 else
                ("El contexto <b>estorba</b>: el programa le está quitando peso." if z <= -2 else "Todavía <b>no se distingue</b> si el contexto mejora o no al mercado (diferencia dentro del azar)."))
        ll = (f"<div class='vd-kp'><div class='vd-k'><span>Error del mercado solo</span><strong>{N(cal['ll_mercado'], 3)}</strong></div>"
              f"<div class='vd-k'><span>Error con contexto sin corregir</span><strong>{N(cal['ll_contexto'], 3)}</strong></div>"
              f"<div class='vd-k'><span>Error con lo aprendido</span><strong>{N(cal['ll_aprendido'], 3)}</strong></div></div>"
              f"<p class='vd-sub'>Mientras más bajo el número, mejor predice (pérdida logarítmica media). {diag}</p>")
    else:
        ll = "<p class='vd-sub'>Aún no hay suficientes partidos jugados para comparar (se necesitan al menos 20).</p>"
    estado = (f"<div class='vd-hero'><h2>🧠 Lo que el programa ha aprendido</h2><p>Partidos ya jugados y medidos: <b>{n}</b> · pendientes de jugarse: <b>{pend}</b>.</p>"
              f"<p>Para empezar a ajustar su confianza en el contexto necesita unos {meta_n} partidos.</p><div class='vd-barra'><i style='width:{prog}%'></i></div>"
              f"<p>Confianza actual en el contexto: <b>{N(lam_ * 100, 0)} %</b> (100 % = igual que al inicio; menos = el programa se fía más del mercado y menos de sus reglas).</p></div>")
    # reglas
    filas = ""
    for r in apr.get("reglas", [])[:30]:
        nom = (CATALOGO.get(r["codigo"]) or (r["codigo"],))[0]
        filas += (f"<tr><td>{E(nom)}</td><td>{r['n']}</td><td><span class='vd-est {r['estado']}'>{E({'ayuda': 'Ayuda', 'estorba': 'Estorba', 'neutra': 'Neutra', 'sin datos': 'Pocos datos'}[r['estado']])}</span></td>"
                  f"<td>×{N(r['mult'], 2)}</td></tr>")
    reglas = ("<h3 class='vd-h'>Reglas de contexto: ¿ayudan o estorban?</h3><p class='vd-sub'>Cada regla se mide sola: se compara la predicción con y sin ella cuando el partido termina. "
              f"Con {rs.get('min_regla', 30)}+ partidos y evidencia clara su peso sube o baja (nunca llega a cero).</p>" +
              (f"<div class='tw'><table class='vd-t'><thead><tr><th>Regla</th><th>Partidos</th><th>Efecto</th><th>Peso actual</th></tr></thead><tbody>{filas}</tbody></table></div>" if filas else
               "<div class='vd-vacio'>Aún no hay partidos resueltos con reglas activas.</div>"))
    # segmentos
    filas = ""
    for s in apr.get("segmentos", [])[:25]:
        filas += (f"<tr><td>{E(s['clave'])}</td><td>{s['n']}</td><td>{s['ganadas']}</td><td class='{'pos' if s['roi'] >= 0 else 'neg'}'>{N(s['roi'], 0, True)} %</td>"
                  f"<td><span class='vd-est {s['estado'].replace(' ', '')}'>{E(s['estado'].capitalize())}</span></td></tr>")
    segs = ("<h3 class='vd-h'>Dónde pierde o gana (liga, cuota, hora, tipo de apuesta…)</h3><p class='vd-sub'>"
            f"Si un segmento acumula {rs.get('min_segmento', 25)}+ apuestas y pierde con claridad, el veredicto lo marca como «Evitar» mientras siga así.</p>" +
            (f"<div class='tw'><table class='vd-t'><thead><tr><th>Segmento</th><th>Apuestas</th><th>Ganadas</th><th>Rendimiento</th><th>Estado</th></tr></thead><tbody>{filas}</tbody></table></div>" if filas else
             "<div class='vd-vacio'>Aún no hay apuestas resueltas para medir segmentos.</div>"))
    como = ("<details class='vd-note' open><summary>¿Cómo aprende, en simple?</summary><ul>"
            "<li><b>Guarda cada predicción</b> antes del partido y la compara con lo que pasó de verdad.</li>"
            "<li><b>Mide si el contexto mejora al mercado.</b> Si no, se fía menos de él (solo puede bajar su confianza, nunca inventarse ventaja).</li>"
            "<li><b>Mide cada regla por separado</b> y reduce las que empeoran la predicción.</li>"
            "<li><b>Marca como «Evitar»</b> los grupos de apuestas (liga, cuota, hora…) que pierden de forma clara.</li>"
            "<li><b>Va despacio a propósito</b>: con pocos partidos casi no toca nada, para no «aprender» del azar.</li></ul></details>")
    return f"<div class='vd'>{estado}{ll}{como}{reglas}{segs}</div>"
