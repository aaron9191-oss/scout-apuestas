"""
sitio_web.py
------------
Genera la página web estática (docs/index.html + docs/datos.json). HTML puro, sin servidores ni librerías:
GitHub Pages solo la publica. Pestañas: Selecciones (con filtros y calculadora), Rendimiento, Historial y Metodología.
"""
import html
import json
import os
from datetime import datetime, timezone

from config import BASE_DIR
from scraper import parse_fecha

E = html.escape
ETIQ_ES = {
    "tecnico_nuevo": "Técnico nuevo", "tecnico_cuerda_floja": "Técnico en duda", "regreso_figura": "Vuelve una figura",
    "baja_sensible": "Baja sensible", "semana_convulsionada": "Club en crisis", "sin_publico": "Sin público",
}
RES_ES = {"local": "Local", "empate": "Empate", "visitante": "Visitante"}
ESTADO_ES = {"pendiente": "Pendiente", "ganada": "Ganada", "perdida": "Perdida", "anulada": "Anulada", "revisar": "Revisar"}

CSS = """
:root{--bg:#f4f6f8;--card:#fff;--tx:#14202b;--mut:#5d6b78;--bd:#dde3e9;--ac:#0b6e4f;--acbg:#e3f4ed;--bad:#b3261e;--badbg:#fbe9e7;--warn:#8a5a00;--warnbg:#fff3d6}
@media(prefers-color-scheme:dark){:root{--bg:#10161c;--card:#18212a;--tx:#e8eef3;--mut:#9aa9b6;--bd:#2a3744;--ac:#4cc79b;--acbg:#12372b;--bad:#ff8a80;--badbg:#3a1f1c;--warn:#ffc857;--warnbg:#3a2f12}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header,main,footer{max-width:1000px;margin:0 auto;padding:0 16px}header{padding-top:22px}
h1{font-size:1.55rem;margin:0 0 2px}.sub{color:var(--mut);margin:0 0 12px;font-size:.95rem}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}.chip{background:var(--card);border:1px solid var(--bd);border-radius:999px;padding:3px 12px;font-size:.85rem}
.chip.ok{background:var(--acbg);border-color:var(--ac);color:var(--ac)}.chip.warn{background:var(--warnbg);border-color:var(--warn);color:var(--warn)}
.aviso{border-radius:10px;padding:10px 14px;margin:10px 0;background:var(--warnbg);color:var(--warn);border:1px solid var(--warn)}
nav.tabs{display:flex;gap:4px;border-bottom:1px solid var(--bd);margin:14px 0 0;overflow-x:auto}
nav.tabs button{background:none;border:0;border-bottom:3px solid transparent;color:var(--mut);font:inherit;font-weight:600;padding:10px 14px;cursor:pointer;white-space:nowrap}
nav.tabs button.on{color:var(--ac);border-bottom-color:var(--ac)}
section.panel{display:none;padding-bottom:20px}section.panel.on{display:block}
.filtros{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 4px;align-items:center}
.filtros select,.filtros input,.calc input{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:7px 10px;font:inherit;font-size:.92rem}
.filtros input[type=search]{flex:1;min-width:150px}.contador{color:var(--mut);font-size:.88rem;margin:4px 0}
.card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:16px 18px;margin:14px 0}
.top{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}.card h2{font-size:1.15rem;margin:0}
.evb{background:var(--acbg);color:var(--ac);font-weight:700;border-radius:8px;padding:2px 10px;white-space:nowrap}
.meta{color:var(--mut);font-size:.88rem;margin:2px 0 10px}
.pick{display:flex;flex-wrap:wrap;align-items:center;gap:10px;background:var(--acbg);border-radius:10px;padding:9px 14px;margin:6px 0 12px}
.pick b{font-size:1.05rem;color:var(--ac)}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));gap:8px;margin:6px 0 10px}
.kpi{border:1px solid var(--bd);border-radius:10px;padding:7px 10px}.kpi span{display:block;color:var(--mut);font-size:.76rem}.kpi strong{font-size:1.05rem}
.kpi.g strong{color:var(--ac)}.kpi.r strong{color:var(--bad)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 10px}.cx{font-size:.8rem;border:1px solid var(--bd);border-radius:999px;padding:1px 10px}
.cx.p{border-color:var(--ac);color:var(--ac)}.cx.m{border-color:var(--bad);color:var(--bad)}
.calc{display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:.9rem;margin:8px 0}.calc input{width:96px}.calc .res{font-weight:700}
.res.si{color:var(--ac)}.res.no{color:var(--bad)}
table{width:100%;border-collapse:collapse;font-size:.9rem}th,td{padding:6px 8px;text-align:left;border-bottom:1px solid var(--bd)}th{color:var(--mut);font-weight:600}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}.sc{overflow-x:auto}
h3{font-size:1rem;margin:16px 0 6px}.por p{margin:6px 0;font-size:.94rem}.ctx{list-style:none;padding:0;margin:0}.ctx li{padding:5px 0;border-bottom:1px solid var(--bd);font-size:.91rem}
.p{color:var(--ac);font-weight:700}.m{color:var(--bad);font-weight:700}.tag{display:inline-block;font-size:.72rem;border:1px solid var(--bd);border-radius:6px;padding:0 6px;margin-left:6px;color:var(--mut)}
.news{font-size:.9rem;margin:4px 0;padding-left:18px}.news a{color:var(--ac)}details{margin:10px 0}summary{cursor:pointer;color:var(--ac);font-weight:600}
.vacio{text-align:center;padding:34px 16px;color:var(--mut)}footer{color:var(--mut);font-size:.82rem;padding:10px 16px 40px}
.est{display:inline-block;border-radius:6px;padding:0 8px;font-size:.78rem;font-weight:700;border:1px solid var(--bd)}
.est.ganada{background:var(--acbg);color:var(--ac);border-color:var(--ac)}.est.perdida{background:var(--badbg);color:var(--bad);border-color:var(--bad)}
.est.pendiente{color:var(--mut)}.est.anulada,.est.revisar{background:var(--warnbg);color:var(--warn);border-color:var(--warn)}
svg.curva{width:100%;height:auto;max-height:220px;border:1px solid var(--bd);border-radius:10px;background:var(--card)}
.nota{color:var(--mut);font-size:.88rem}.doc p,.doc li{font-size:.94rem}.doc h3{margin-top:18px}
"""

JS = """
(function(){
  var B=document.body, GEN=B.dataset.gen, SEG=parseInt(B.dataset.refresco||"600",10), VIEJA=parseFloat(B.dataset.vieja||"4");
  function $(s,r){return (r||document).querySelector(s)} function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))}
  function edad(){var el=$('#edad');if(!el||!GEN)return;var h=(Date.now()-new Date(GEN).getTime())/36e5;
    var t=h<1?Math.max(1,Math.round(h*60))+' min':(h<48?(Math.round(h*10)/10)+' h':Math.round(h/24)+' días');
    el.textContent='hace '+t;el.parentNode.className='chip '+(h>VIEJA?'warn':'ok');}
  edad();setInterval(edad,60000);
  setInterval(function(){fetch('datos.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
    if(d.generado&&d.generado!==GEN&&!document.activeElement.matches('input'))location.reload();}).catch(function(){});},SEG*1000);

  // pestañas
  function mostrar(id){var ok=false;$$('section.panel').forEach(function(p){var on=p.id==='p-'+id;p.classList.toggle('on',on);ok=ok||on});
    if(!ok){id='selecciones';$('#p-selecciones').classList.add('on')}
    $$('nav.tabs button').forEach(function(b){b.classList.toggle('on',b.dataset.tab===id)});}
  $$('nav.tabs button').forEach(function(b){b.addEventListener('click',function(){location.hash=b.dataset.tab;mostrar(b.dataset.tab)})});
  mostrar((location.hash||'').slice(1)||'selecciones');

  // filtros y orden
  var lista=$('#lista'); if(lista){
    var cards=$$('.pick-card',lista), fl=$('#f-liga'), fd=$('#f-dias'), fo=$('#f-orden'), fq=$('#f-buscar'), cnt=$('#contador');
    function aplicar(){var ahora=Date.now(), lim=parseFloat(fd.value)*36e5, q=(fq.value||'').toLowerCase().trim(), n=0;
      var ord=fo.value; cards.sort(function(a,b){
        if(ord==='fecha')return a.dataset.ts-b.dataset.ts; return parseFloat(b.dataset[ord])-parseFloat(a.dataset[ord]);});
      cards.forEach(function(c){lista.appendChild(c);
        var ok=(!fl.value||c.dataset.liga===fl.value)&&(!lim||(c.dataset.ts-ahora)<=lim)&&(!q||c.dataset.txt.indexOf(q)>-1);
        c.style.display=ok?'':'none'; if(ok)n++;});
      cnt.textContent='Mostrando '+n+' de '+cards.length; var v=$('#sin-filtro'); if(v)v.style.display=(n===0&&cards.length)?'':'none';}
    [fl,fd,fo].forEach(function(x){x.addEventListener('change',aplicar)}); fq.addEventListener('input',aplicar); aplicar();
    // calculadora con tu cuota
    $$('.calc input',lista).forEach(function(inp){inp.addEventListener('input',function(){
      var c=inp.closest('.pick-card'), p=parseFloat(c.dataset.p), o=parseFloat(inp.value.replace(',','.')), r=$('.res',c);
      if(!(o>1)){r.textContent='';r.className='res';return}
      var ev=(p*o-1)*100; r.textContent='EV con tu cuota: '+(ev>=0?'+':'')+ev.toFixed(1)+'% '+(ev>=3?'· tiene valor':(ev>0?'· valor mínimo':'· sin valor, no la juegues'));
      r.className='res '+(ev>=3?'si':'no');});});
  }
})();
"""


def _num(x, dec=2, signo=False):
    try:
        return f"{float(x):+.{dec}f}" if signo else f"{float(x):.{dec}f}"
    except (TypeError, ValueError):
        return "–"


def _url_segura(u):
    return u if isinstance(u, str) and u.startswith(("http://", "https://")) else ""


def _epoch_ms(iso):
    dt = parse_fecha(iso)
    return int(dt.timestamp() * 1000) if dt else 0


def _ficha_html(i, f):
    sel = f["seleccion"]
    etiq = {"local": "1", "empate": "X", "visitante": "2"}
    c = f["cuotas"]
    p_aj = f["probabilidades"][sel]["ajustada"] / 100.0
    filas = ""
    for k in ("local", "empate", "visitante"):
        p = f["probabilidades"][k]
        marca = " ◄" if k == sel else ""
        filas += (f"<tr><td>{etiq[k]} · {E(RES_ES[k])}{marca}</td><td class='n'>{_num(c[k])}</td><td class='n'>{_num(p['implicita'],1)}%</td>"
                  f"<td class='n'>{_num(p['justa'],1)}%</td><td class='n'>{_num(p['ajustada'],1)}%</td></tr>")
    ctx, chips = "", ""
    for x in f.get("contextos_activados", []):
        imp = x.get("impacto_seleccion") or 0
        cls, sg = ("p", "+") if imp > 0 else (("m", "−") if imp < 0 else ("", "·"))
        ctx += (f"<li><span class='{cls}'>[{sg}]</span> <b>{E(x['nombre'])}</b> — {E(str(x['equipo']))} "
                f"<span class='tag'>impacto {_num(imp,1,True)}</span><span class='tag'>{E(str(x.get('fuente','')))}</span></li>")
    for x in f.get("contextos_activados", [])[:4]:
        imp = x.get("impacto_seleccion") or 0
        if imp != 0:
            chips += f"<span class='cx {'p' if imp > 0 else 'm'}'>{'+' if imp > 0 else '−'} {E(x['nombre'])}</span>"
    por = "".join(f"<p>{E(l)}</p>" for l in f.get("por_que", "").split("\n") if l.strip())
    noticias = ""
    for n in f.get("noticias", []):
        txt = n.get("resumen_es") or n.get("titular") or ""
        et = "".join(f"<span class='tag'>{E(ETIQ_ES.get(t, t))}</span>" for t in n.get("etiquetas", []))
        u = _url_segura(n.get("url"))
        enlace = f"<a href='{E(u)}' target='_blank' rel='noopener noreferrer'>{E(txt)}</a>" if u else E(txt)
        noticias += f"<li>{enlace} <span class='tag'>{E(str(n.get('fuente','')))}</span>{et}</li>"
    bloque_noticias = (f"<h3>Noticias que se leyeron (de todo el mundo)</h3><ul class='news'>{noticias}</ul>" if noticias else "")
    cs = f["context_score"]
    ev_cls = "g" if f["ev_pct"] > 0 else "r"
    texto_busqueda = E(f"{f['local']} {f['visitante']} {f['liga']}".lower(), quote=True)
    return f"""
<article class="card pick-card" data-liga="{E(f['liga'], quote=True)}" data-ts="{_epoch_ms(f['kickoff_utc'])}" data-ev="{f['ev_pct']}" data-edge="{f['edge_pp']}" data-cs="{f['context_score_seleccion']}" data-p="{p_aj:.5f}" data-txt="{texto_busqueda}">
  <div class="top"><h2>{E(f['local'])} vs {E(f['visitante'])}</h2><span class="evb">EV {_num(f['ev_pct'],1,True)}%</span></div>
  <div class="meta">{E(f['liga'])} · {E(f['fecha_hora_local'])} (hora de Lima){(' · ' + E(f['estadio'])) if f.get('estadio') else ''}</div>
  <div class="pick"><b>{E(f['mercado_sugerido'])}</b><span>juégala solo si tu casa paga ≥ {_num(f['cuota_justa'])}</span></div>
  <div class="grid">
    <div class="kpi g"><span>Edge</span><strong>{_num(f['edge_pp'],1,True)} pp</strong></div>
    <div class="kpi {ev_cls}"><span>Valor esperado (EV)</span><strong>{_num(f['ev_pct'],1,True)}%</strong></div>
    <div class="kpi"><span>Prob. estimada</span><strong>{_num(f['probabilidades'][sel]['ajustada'],1)}%</strong></div>
    <div class="kpi"><span>Kelly 1/4 (ref.)</span><strong>{_num(f['kelly_pct'],1)}% del bank</strong></div>
    <div class="kpi"><span>Datos completos</span><strong>{_num(f['completitud_datos_pct'],0)}%</strong></div>
  </div>
  <div class="chips">{chips}</div>
  <div class="calc"><label>Cuota de tu casa: <input type="text" inputmode="decimal" placeholder="{_num(f['cuota_seleccion'])}" aria-label="Cuota de tu casa"></label><span class="res"></span></div>
  <details><summary>Ver análisis completo</summary>
    <div class="sc"><table><thead><tr><th>Resultado</th><th class="n">Cuota</th><th class="n">Implícita</th><th class="n">Justa</th><th class="n">Ajustada</th></tr></thead><tbody>{filas}</tbody></table></div>
    <div class="meta" style="margin-top:6px">Cuotas de referencia: {E(str(f['fuente_cuotas']))} · margen de la casa {_num(f['overround_pct'],1)}% · Context Score → 1: {_num(cs['local'],1,True)} · X: {_num(cs['empate'],1,True)} · 2: {_num(cs['visitante'],1,True)}</div>
    <h3>¿Por qué fue elegido?</h3><div class="por">{por}</div>
    <p><b>Alternativa conservadora:</b> {E(f['alternativa_conservadora'])}</p>
    <h3>Contextos activados</h3><ul class="ctx">{ctx}</ul>
    {bloque_noticias}
  </details>
</article>"""


# ---------------------------------------------------------------- rendimiento / historial
def _curva_svg(curva):
    if len(curva) < 2:
        return "<p class='nota'>La curva aparece cuando haya al menos 2 selecciones resueltas.</p>"
    w, h, pad = 640, 200, 26
    lo, hi = min(0, min(curva)), max(0, max(curva))
    rango = (hi - lo) or 1.0
    pts = []
    for i, v in enumerate(curva):
        x = pad + (w - 2 * pad) * i / (len(curva) - 1)
        y = h - pad - (h - 2 * pad) * (v - lo) / rango
        pts.append(f"{x:.1f},{y:.1f}")
    y0 = h - pad - (h - 2 * pad) * (0 - lo) / rango
    return (f"<svg class='curva' viewBox='0 0 {w} {h}' role='img' aria-label='Ganancia acumulada en unidades'>"
            f"<line x1='{pad}' y1='{y0:.1f}' x2='{w - pad}' y2='{y0:.1f}' stroke='currentColor' stroke-opacity='.35' stroke-dasharray='4 4'/>"
            f"<polyline points='{' '.join(pts)}' fill='none' stroke='var(--ac)' stroke-width='2.5' stroke-linejoin='round'/>"
            f"<text x='{pad}' y='14' font-size='11' fill='currentColor' fill-opacity='.7'>Ganancia acumulada (unidades): {curva[-1]:+.2f}</text></svg>")


def _tabla_grupo(titulo, col, filas, minimo):
    if not filas:
        return ""
    cuerpo = ""
    for r in filas:
        chica = " <span class='tag'>muestra pequeña</span>" if r["n"] < minimo else ""
        cuerpo += (f"<tr><td>{E(str(r['nombre']))}{chica}</td><td class='n'>{r['n']}</td><td class='n'>{_num(r['aciertos_pct'],1)}%</td>"
                   f"<td class='n'>{_num(r['ganancia_u'],2,True)}</td><td class='n'>{_num(r['roi_pct'],1,True)}%</td></tr>")
    return (f"<h3>{E(titulo)}</h3><div class='sc'><table><thead><tr><th>{E(col)}</th><th class='n'>Picks</th>"
            f"<th class='n'>Aciertos</th><th class='n'>Gan. (u)</th><th class='n'>ROI</th></tr></thead><tbody>{cuerpo}</tbody></table></div>")


def _rendimiento_html(st):
    if not st:
        return "<div class='card vacio'><h2>Aún sin datos de rendimiento</h2><p>Aparecerán cuando se registren las primeras selecciones.</p></div>"
    t, clv, minimo = st.get("total"), st.get("clv") or {}, st.get("muestra_minima", 30)
    k = lambda et, val, cls="": f"<div class='kpi {cls}'><span>{et}</span><strong>{val}</strong></div>"
    if t:
        cls = "g" if t["ganancia_u"] > 0 else ("r" if t["ganancia_u"] < 0 else "")
        kpis = (k("Selecciones resueltas", t["n"]) + k("Aciertos", f"{_num(t['aciertos_pct'],1)}%") +
                k("ROI (stake plano)", f"{_num(t['roi_pct'],1,True)}%", cls) + k("Ganancia", f"{_num(t['ganancia_u'],2,True)} u", cls) +
                k("EV esperado medio", f"{_num(t['ev_esperado_pct'],1,True)}%") + k("Cuota media", _num(t["cuota_media"])))
    else:
        kpis = k("Selecciones resueltas", 0)
    kpis += k("Pendientes", st["pendientes"])
    if clv.get("n"):
        kpis += k("CLV medio", f"{_num(clv['medio_pct'],2,True)}%", "g" if clv["medio_pct"] > 0 else "r") + k("CLV positivo", f"{_num(clv['positivos_pct'],0)}% de {clv['n']}")
    aviso = ""
    if not t or t["n"] < minimo:
        n = t["n"] if t else 0
        aviso = (f"<div class='aviso'>Con {n} selecciones resueltas el ROI y los aciertos todavía <b>no son concluyentes</b> "
                 f"(hacen falta {minimo}+ y, aun así, hay mucha varianza). Mira el CLV: se estabiliza antes y es el mejor indicador de valor real.</div>")
    extra = ""
    if st.get("anuladas") or st.get("revisar"):
        extra = f"<p class='nota'>Anuladas/aplazadas: {st['anuladas']} · para revisar a mano (prórroga, penales o sin resultado automático): {st['revisar']}. No cuentan en el ROI.</p>"
    return (f"<div class='grid'>{kpis}</div>{aviso}<h3>Ganancia acumulada</h3>{_curva_svg(st.get('curva') or [])}{extra}"
            + _tabla_grupo("Por liga", "Liga", st.get("por_liga"), minimo) + _tabla_grupo("Por resultado elegido", "Resultado", st.get("por_seleccion"), minimo)
            + _tabla_grupo("Por contexto activado a favor", "Contexto", st.get("por_contexto"), minimo)
            + "<p class='nota'>Stake plano de 1 unidad por selección, a la cuota del momento de la alerta. CLV = cuota de la alerta frente a la última cuota "
              "vista antes del partido (positivo = el mercado se movió a favor).</p>")


def _historial_html(hist):
    if not hist:
        return "<div class='card vacio'><h2>Sin historial todavía</h2><p>Cada selección nueva queda registrada aquí con su resultado.</p></div>"
    filas = ""
    for a in hist:
        ko = parse_fecha(a["kickoff_utc"])
        fecha = ko.strftime("%d/%m %H:%M") + " UTC" if ko else "?"
        clv = (f"{(a['cuota_alerta'] / a['cuota_ultima'] - 1) * 100:+.1f}%" if a.get("actualizaciones", 0) >= 1 and a["cuota_ultima"] > 1 else "–")
        retirada = " <span class='tag'>retirada</span>" if a["estado"] == "pendiente" and not a.get("vigente", True) else ""
        gan = _num(a["ganancia_u"], 2, True) if a.get("ganancia_u") is not None else "–"
        filas += (f"<tr><td>{E(fecha)}</td><td>{E(a['local'])} vs {E(a['visitante'])}<br><span class='nota'>{E(a['liga'])}</span></td>"
                  f"<td>{E(a['mercado'])}</td><td class='n'>{_num(a['cuota_alerta'])}</td><td class='n'>{_num(a['cuota_ultima'])}</td><td class='n'>{clv}</td>"
                  f"<td><span class='est {a['estado']}'>{ESTADO_ES.get(a['estado'], a['estado'])}</span>{retirada}</td>"
                  f"<td>{E(str(a.get('marcador') or '–'))}</td><td class='n'>{gan}</td></tr>")
    return ("<div class='sc'><table><thead><tr><th>Partido (UTC)</th><th>Encuentro</th><th>Selección</th><th class='n'>Cuota alerta</th>"
            f"<th class='n'>Última cuota</th><th class='n'>CLV</th><th>Estado</th><th>Marcador</th><th class='n'>Gan. (u)</th></tr></thead><tbody>{filas}</tbody></table></div>"
            "<p class='nota'>\"Retirada\": la selección ya no cumple los filtros en la última actualización (la cuota o el contexto cambió). Sigue en el historial para no maquillar resultados.</p>")


METODOLOGIA = """
<div class="card doc">
<h3 style="margin-top:0">Cómo funciona</h3>
<ol>
<li><b>Partidos y cuotas.</b> Se leen de fuentes públicas (ESPN, football-data.co.uk). La cuota se limpia del margen de la casa (método de la potencia) para obtener la <b>probabilidad justa</b>.</li>
<li><b>30 contextos previos</b> en 6 categorías: rachas y ánimo, calendario y fatiga, tabla y objetivos, localía/altura/clima, plantel y noticias, y duelo directo. Cada uno suma o resta puntos a local, empate o visitante (<b>Context Score</b>).</li>
<li><b>Probabilidad ajustada.</b> La probabilidad justa se mueve según el Context Score, con un tope de ±5 puntos porcentuales para no inventar ventajas.</li>
<li><b>Valor.</b> <b>Edge</b> = probabilidad ajustada − probabilidad justa. <b>EV</b> = probabilidad ajustada × cuota − 1. Solo se muestran partidos con EV y edge mínimos, varios contextos a favor y datos suficientes.</li>
<li><b>Noticias de todo el mundo.</b> Titulares de Google News y GDELT en varios idiomas; si hay clave de Gemini se leen con IA y se resumen en español, si no se leen por palabras clave.</li>
<li><b>Seguimiento.</b> Cada selección se guarda una vez, se compara su cuota con la última vista (CLV) y, al terminar el partido, se calcula su resultado a los 90 minutos.</li>
</ol>
<h3>Glosario</h3>
<ul>
<li><b>Cuota justa</b>: 1 / probabilidad estimada. Si tu casa paga más, hay valor; si paga menos, no.</li>
<li><b>Kelly 1/4</b>: fracción orientativa del bank según el edge. Es una referencia, no una instrucción.</li>
<li><b>CLV</b>: si la cuota a la que se avisó es mayor que la última cuota antes del partido, el mercado confirmó la selección.</li>
<li><b>Muestra pequeña</b>: con pocas apuestas, el resultado depende de la suerte; no saques conclusiones.</li>
</ul>
<h3>Límites que debes conocer</h3>
<ul>
<li>Las cuotas son de referencia (no necesariamente las de tu casa). Usa la calculadora de cada tarjeta con la cuota real que veas.</li>
<li>Las cuotas de partidos lejanos cambian mucho hasta el pitazo; los avisos con más de una semana de anticipación son menos fiables.</li>
<li>Las reglas y sus pesos son heurísticas, no un modelo entrenado; el apartado Rendimiento mostrará con el tiempo si funcionan.</li>
<li>Esto no es asesoría financiera ni de apuestas. Juega solo dinero que puedas perder.</li>
</ul>
</div>"""


def generar_sitio(fichas, meta, cfg, estado_ia, seg_stats=None, seg_hist=None):
    sitio = cfg.get("sitio", {})
    carpeta = os.path.join(BASE_DIR, sitio.get("carpeta", "docs"))
    os.makedirs(carpeta, exist_ok=True)
    generado_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    modo = meta.get("modo_datos")
    titulo = sitio.get("titulo", "Scout de valor 1X2")
    aviso = f"<div class='aviso'><b>Atención:</b> {E(meta.get('aviso',''))}</div>" if modo != "en_vivo" else ""

    if not fichas and modo in ("respaldo_demo", "sin_datos"):
        lista = ("<div class='card vacio'><h2>Sin datos reales en esta actualización</h2><p>Las fuentes no respondieron. "
                 "No se muestra nada para no inducir a error; la próxima actualización lo reintenta sola.</p></div>")
        filtros = ""
    elif fichas:
        ligas = sorted({f["liga"] for f in fichas})
        opciones = "".join(f"<option value='{E(l, quote=True)}'>{E(l)}</option>" for l in ligas)
        filtros = f"""<div class="filtros">
  <select id="f-liga" aria-label="Liga"><option value="">Todas las ligas</option>{opciones}</select>
  <select id="f-dias" aria-label="Cuándo"><option value="0">Todas las fechas</option><option value="24">Próximas 24 h</option><option value="72">Próximos 3 días</option><option value="168">Próximos 7 días</option></select>
  <select id="f-orden" aria-label="Orden"><option value="ev">Mayor EV</option><option value="edge">Mayor edge</option><option value="cs">Mayor Context Score</option><option value="fecha">Más próximos</option></select>
  <input type="search" id="f-buscar" placeholder="Buscar equipo o liga" aria-label="Buscar">
</div><div class="contador" id="contador"></div>"""
        lista = ("".join(_ficha_html(i, f) for i, f in enumerate(fichas, 1)) +
                 "<div class='card vacio' id='sin-filtro' style='display:none'>Ninguna selección coincide con esos filtros.</div>")
    else:
        filtros = ""
        lista = ("<div class='card vacio'><h2>Hoy ningún partido cumple todos los criterios</h2><p>El filtro es exigente a propósito: "
                 "solo aparecen partidos con valor real (EV, edge y varios contextos a favor). Que no haya nada también es una respuesta.</p></div>")

    fuentes = "".join(
        f"<tr><td>{E(r['fuente'])}</td><td class='n'>{r['ok']}</td><td class='n'>{r['cache']}</td><td class='n'>{r['fallos']}</td></tr>"
        for r in meta.get("fuentes", []))
    hora = E(meta.get("generado", ""))[:16].replace("T", " ")
    n_hist = (seg_stats or {}).get("pendientes", 0)
    html_doc = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(titulo)}</title><meta name="description" content="Selecciones de valor 1X2 con contexto previo, noticias de todo el mundo y seguimiento de resultados.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Ccircle cx='32' cy='32' r='30' fill='%230b6e4f'/%3E%3Cpath d='M18 40l10-10 8 6 12-16' stroke='white' stroke-width='5' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<style>{CSS}</style></head>
<body data-gen="{generado_utc}" data-refresco="{int(sitio.get('refresco_segundos', 600))}" data-vieja="{sitio.get('alerta_vieja_horas', 4)}">
<header><h1>{E(titulo)}</h1>
<p class="sub">Selecciones 1X2 con valor y contexto previo. Se actualiza sola desde internet; no depende de ninguna persona ni de Claude.</p>
<div class="bar">
  <span class="chip ok">Actualizado <b id="edad">…</b></span>
  <span class="chip">{hora} (Lima)</span>
  <span class="chip">Analizados: {meta.get('partidos_analizados',0)} · con cuotas: {meta.get('partidos_con_cuotas',0)} · próximos {int(sitio.get('dias_adelante', 15))} días</span>
  <span class="chip ok">Seleccionados: {len(fichas)}</span>
  <span class="chip">Pendientes de resultado: {n_hist}</span>
  <span class="chip">Noticias: {E(estado_ia)}</span>
</div>{aviso}
<nav class="tabs" aria-label="Secciones"><button data-tab="selecciones" class="on">Selecciones ({len(fichas)})</button><button data-tab="rendimiento">Rendimiento</button><button data-tab="historial">Historial</button><button data-tab="metodologia">Metodología</button></nav>
</header>
<main>
<section class="panel on" id="p-selecciones">{filtros}<div id="lista">{lista}</div></section>
<section class="panel" id="p-rendimiento"><h2 style="margin-bottom:0">Rendimiento de las selecciones</h2>{_rendimiento_html(seg_stats)}</section>
<section class="panel" id="p-historial"><h2 style="margin-bottom:6px">Historial de selecciones</h2>{_historial_html(seg_hist)}</section>
<section class="panel" id="p-metodologia"><h2 style="margin-bottom:0">Metodología</h2>{METODOLOGIA}
<details><summary>Fuentes consultadas en esta actualización</summary><div class="sc"><table><thead><tr><th>Fuente</th><th class="n">ok</th><th class="n">caché</th><th class="n">fallos</th></tr></thead><tbody>{fuentes}</tbody></table></div></details></section>
</main>
<footer><p>Estimaciones heurísticas sobre cuotas referenciales; no garantizan resultados ni sustituyen tu criterio. Las cuotas de tu casa pueden ser distintas.
Juego responsable: apuesta solo dinero que puedas perder. Si el juego deja de ser un entretenimiento, busca ayuda.</p></footer>
<script>{JS}</script></body></html>"""
    with open(os.path.join(carpeta, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html_doc)
    with open(os.path.join(carpeta, "datos.json"), "w", encoding="utf-8") as fh:
        json.dump({"generado": generado_utc, "meta": meta, "seleccionados": fichas, "rendimiento": seg_stats}, fh, ensure_ascii=False, indent=1)
    open(os.path.join(carpeta, ".nojekyll"), "w").close()
    return carpeta
