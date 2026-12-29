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
from valuebets_ui import CSS_VB, JS_VB, panel_html as vb_panel_html
from surebets_ui import CSS_SB, JS_SB, panel_html as sb_panel_html
from humano_ui import CSS_HU, JS_HU, panel_html as hu_panel_html
from analisis_ui import CSS_AN, JS_AN, panel_html as an_panel_html
from micasa_ui import CSS_MC, JS_MC, panel_html as mc_panel_html
import envivo
from combinadas_ui import CSS_CB, JS_CB, panel_html as cb_panel_html
import veredictos as vd
import factor_humano

E = html.escape
ETIQ_ES = {
    "tecnico_nuevo": "Técnico nuevo", "tecnico_cuerda_floja": "Técnico en duda", "regreso_figura": "Vuelve una figura",
    "baja_sensible": "Baja sensible", "semana_convulsionada": "Club en crisis", "sin_publico": "Sin público",
}
RES_ES = {"local": "Local", "empate": "Empate", "visitante": "Visitante"}
ESTADO_ES = {"pendiente": "Pendiente", "ganada": "Ganada", "perdida": "Perdida", "anulada": "Anulada", "revisar": "Revisar"}

CSS = """
:root{--bg:#f4f6f8;--card:#fff;--tx:#14202b;--mut:#5d6b78;--bd:#dde3e9;--ac:#0b6e4f;--acbg:#e3f4ed;--bad:#b3261e;--badbg:#fbe9e7;--warn:#8a5a00;--warnbg:#fff3d6;color-scheme:light}
:root[data-tema=oscuro]{--bg:#10161c;--card:#18212a;--tx:#e8eef3;--mut:#9aa9b6;--bd:#2a3744;--ac:#4cc79b;--acbg:#12372b;--bad:#ff8a80;--badbg:#3a1f1c;--warn:#ffc857;--warnbg:#3a2f12;color-scheme:dark}
@media(prefers-color-scheme:dark){:root:not([data-tema=claro]){--bg:#10161c;--card:#18212a;--tx:#e8eef3;--mut:#9aa9b6;--bd:#2a3744;--ac:#4cc79b;--acbg:#12372b;--bad:#ff8a80;--badbg:#3a1f1c;--warn:#ffc857;--warnbg:#3a2f12;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header,main,footer{max-width:1180px;margin:0 auto;padding:0 16px}header{padding-top:22px}
h1{font-size:1.55rem;margin:0 0 2px}.sub{color:var(--mut);margin:0 0 12px;font-size:.95rem}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}.hd{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}.tema{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:10px;padding:6px 10px;cursor:pointer;font-size:1rem}.chip{background:var(--card);border:1px solid var(--bd);border-radius:999px;padding:3px 12px;font-size:.85rem}
.chip.ok{background:var(--acbg);border-color:var(--ac);color:var(--ac)}.chip.warn{background:var(--warnbg);border-color:var(--warn);color:var(--warn)}
.aviso{border-radius:10px;padding:10px 14px;margin:10px 0;background:var(--warnbg);color:var(--warn);border:1px solid var(--warn)}
nav.grupos{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:14px 0 0}
nav.grupos button{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:12px;font:inherit;font-weight:700;padding:11px 8px;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:1px;line-height:1.2}
nav.grupos button span{font-size:1.25rem}nav.grupos button.on{background:var(--ac);border-color:var(--ac);color:#fff}
.subnav{border-bottom:1px solid var(--bd);margin:10px 0 0}
nav.tabs{display:flex;gap:4px;overflow-x:auto}
nav.tabs button{background:none;border:0;border-bottom:3px solid transparent;color:var(--mut);font:inherit;font-weight:600;padding:9px 14px;cursor:pointer;white-space:nowrap}
nav.tabs button.on{color:var(--ac);border-bottom-color:var(--ac)}
.guia{color:var(--mut);font-size:.88rem;margin:4px 2px 8px}
details.uso{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:8px 14px;margin:10px 0 0}
details.uso ol{margin:6px 0 4px;padding-left:20px;font-size:.92rem}details.uso li{margin:3px 0}
@media(max-width:560px){nav.grupos{gap:4px}nav.grupos button{font-size:.7rem;padding:8px 2px}nav.grupos button span{font-size:1.1rem}}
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
.simbox{border:1px solid var(--bd);border-radius:12px;padding:10px 12px;margin:6px 0}.simhead{display:flex;flex-wrap:wrap;gap:8px}.simhead .kpi{display:block}
td small{white-space:nowrap}.sbars{margin:8px 0 2px}.sb{display:flex;align-items:center;gap:8px;margin:4px 0}.sl{width:16px;font-weight:700}.sv{min-width:110px;font-size:.85rem}.sv small{color:var(--mut)}
.sbar{position:relative;flex:1;height:12px;background:var(--bd);border-radius:6px;overflow:hidden}.sbar i{position:absolute;left:0;top:0;bottom:0;background:var(--mut);opacity:.55}
.sb.sel .sbar i{background:var(--ac);opacity:.7}.sbar u{position:absolute;top:3px;height:6px;background:var(--tx);opacity:.55;border-radius:3px;text-decoration:none}
.simrow{display:flex;flex-wrap:wrap;gap:18px;margin-top:8px}.simrow .tag{margin:2px 4px 2px 0}.hist{display:flex;align-items:flex-end;gap:6px;height:64px}
.hc{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;font-size:.72rem;color:var(--mut)}.hc i{display:block;width:16px;background:var(--ac);opacity:.7;border-radius:3px 3px 0 0}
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

  // pestañas agrupadas
  function mostrar(id){var ok=false;$$('section.panel').forEach(function(p){var on=p.id==='p-'+id;p.classList.toggle('on',on);ok=ok||on});
    if(!ok){id='veredictos';$('#p-veredictos').classList.add('on')}
    var btn=$('nav.tabs button[data-tab="'+id+'"]'), g=btn?btn.parentNode.parentNode.dataset.grupo:'veredicto';
    $$('.subnav').forEach(function(n){n.style.display=n.dataset.grupo===g?'':'none'});
    $$('nav.grupos button').forEach(function(b){b.classList.toggle('on',b.dataset.grupo===g)});
    $$('nav.tabs button').forEach(function(b){b.classList.toggle('on',b.dataset.tab===id)});}
  $$('nav.tabs button').forEach(function(b){b.addEventListener('click',function(){location.hash=b.dataset.tab;mostrar(b.dataset.tab)})});
  $$('nav.grupos button').forEach(function(b){b.addEventListener('click',function(){var f=$('.subnav[data-grupo="'+b.dataset.grupo+'"] nav.tabs button');if(f){location.hash=f.dataset.tab;mostrar(f.dataset.tab)}})});
  mostrar((location.hash||'').slice(1)||'veredictos');
  // tema claro / oscuro / automático
  var TB=$('#tema'),TM=['auto','claro','oscuro'],tm='auto';try{tm=localStorage.getItem('scout.tema')||'auto'}catch(e){}
  function aplicaTema(){var r=document.documentElement;if(tm==='auto')r.removeAttribute('data-tema');else r.setAttribute('data-tema',tm);
    if(TB){TB.textContent=tm==='oscuro'?'🌙':(tm==='claro'?'☀️':'🌓');TB.title='Tema: '+tm+' (toca para cambiar)';}}
  if(TB)TB.addEventListener('click',function(){tm=TM[(TM.indexOf(tm)+1)%3];try{localStorage.setItem('scout.tema',tm)}catch(e){}aplicaTema();});aplicaTema();

  // filtros y orden
  var lista=$('#lista'); if(lista && $('#f-liga')){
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


def _miles(n):
    return f"{int(n):,}".replace(",", ".")


def _sim_html(f):
    sim = f.get("simulacion")
    if not sim:
        return ""
    s = sim["seleccion"]
    rot = {"robusta": "Robusta", "moderada": "Moderada", "fragil": "Frágil"}[s["nivel"]]
    cls = {"robusta": "g", "moderada": "", "fragil": "r"}[s["nivel"]]
    pr = sim["probabilidades"]
    et = {"local": "1", "empate": "X", "visitante": "2"}
    barras = ""
    for k in ("local", "empate", "visitante"):
        p = pr[k]
        sel = " sel" if k == f["seleccion"] else ""
        barras += (f"<div class='sb{sel}'><span class='sl'>{et[k]}</span><span class='sbar'><i style='width:{min(100, p['media']):.1f}%'></i>"
                   f"<u style='left:{p['p10']:.1f}%;width:{max(0.5, p['p90'] - p['p10']):.1f}%'></u></span>"
                   f"<span class='sv'>{_num(p['media'],1)}% <small>({_num(p['p10'],0)}–{_num(p['p90'],0)})</small></span></div>")
    marc = "".join(f"<span class='tag'>{E(x['marcador'])} · {_num(x['pct'],0)}%</span>" for x in sim["marcadores_probables"])
    ge = sim["goles_esperados"]
    dist = sim["distribucion_goles_pct"]
    mx = max(dist) or 1
    hist = "".join(f"<div class='hc'><i style='height:{max(3, 46 * v / mx):.0f}px' title='{v}%'></i><span>{n}</span></div>"
                   for n, v in zip(("0", "1", "2", "3", "4", "5+"), dist))
    extra = ""
    if sim.get("remontada_pct") is not None:
        extra += f"<span class='tag'>Remontada de la selección: {_num(sim['remontada_pct'],0)}%</span>"
    extra += f"<span class='tag'>Con expulsión: {_num(sim['expulsion_pct'],0)}%</span>"
    for nota in sim.get("notas_clima", []):
        extra += f"<span class='tag'>{E(nota)}</span>"
    acuerdo = {"confirma": "confirma el valor detectado por el ajuste por contexto",
               "sin_valor": "estima una probabilidad parecida a la del ajuste por contexto, pero con esa cuota no queda valor",
               "difiere": "difiere del ajuste por contexto: toma la selección con más cautela"}[s.get("veredicto", "difiere")]
    return f"""
    <h3>Simulación del partido ({_miles(sim['n_simulaciones'])} partidos en {sim['mundos']} escenarios)</h3>
    <div class="simbox">
      <div class="simhead"><span class="kpi {cls}"><span>Robustez</span><strong>{_num(s['robustez_pct'],0)}% · {rot}</strong></span>
        <span class="kpi"><span>EV simulado</span><strong>{_num(s['ev_pct'],1,True)}%</strong></span>
        <span class="kpi"><span>Goles esperados</span><strong>{_num(ge['local'],2)} – {_num(ge['visitante'],2)}</strong></span></div>
      <p class="nota">En el {_num(s['robustez_pct'],0)}% de los escenarios simulados la selección sigue teniendo valor con la cuota de referencia
      (necesita ≥ {_num(s['p_minima_pct'],1)}% de probabilidad real). La simulación {E(acuerdo)} ({_num(s['dif_vs_ajuste_pp'],1,True)} pp).</p>
      <div class="sbars">{barras}</div>
      <div class="nota">Barra = probabilidad media; franja = rango probable (p10–p90) según la incertidumbre de forma y contextos.</div>
      <div class="simrow"><div><b>Marcadores más probables</b><div>{marc}</div></div>
        <div><b>Goles totales</b><div class="hist">{hist}</div></div></div>
      <div class="simrow"><div><b>Mercados de goles (orientativo, sin cuota de referencia)</b>
        <div><span class="tag">Más de 2,5: {_num(sim['over_2_5_pct'],0)}%</span><span class="tag">Menos de 2,5: {_num(sim['under_2_5_pct'],0)}%</span>
        <span class="tag">Ambos marcan: {_num(sim['ambos_marcan_pct'],0)}%</span>{extra}</div></div></div>
    </div>"""


def _chip_sim(f):
    sim = f.get("simulacion")
    if not sim:
        return ""
    s = sim["seleccion"]
    cls = {"robusta": "p", "moderada": "", "fragil": "m"}[s["nivel"]]
    rot = {"robusta": "robusta", "moderada": "moderada", "fragil": "frágil"}[s["nivel"]]
    return f"<span class='cx {cls}'>Simulación: ventaja {rot} ({_num(s['robustez_pct'],0)}%)</span>"


def _descartes_html(desc, cercanos=None):
    out = ""
    if cercanos:
        et = {"local": "1", "empate": "X", "visitante": "2"}
        filas = "".join(f"<tr><td>{E(c['partido'])}<br><small>{E(c['liga'])} · {E(c['fecha'])}</small></td><td>{et[c['resultado']]} @ {_num(c['cuota'])}</td>"
                        f"<td class='n'>{_num(c['ev_pct'],1,True)}%</td><td>{E(str(c['motivo']))}</td></tr>" for c in cercanos)
        out += ("<h3>Los más cercanos a tener valor (no cumplen los criterios)</h3><div class='sc'><table><thead><tr><th>Partido</th><th>Resultado</th>"
                f"<th class='n'>EV</th><th>Por qué no</th></tr></thead><tbody>{filas}</tbody></table></div>"
                "<p class='nota'>Son información, no recomendaciones: su ventaja es menor que el margen de la casa o no resiste la simulación.</p>")
    if desc:
        simulacion = [(k, v) for k, v in desc.items() if "simulaci" in str(v)]
        if simulacion:
            out += "<h3>Descartados por la simulación</h3><ul>" + "".join(f"<li><b>{E(k)}</b> — {E(str(v))}</li>" for k, v in simulacion[:10]) + "</ul>"
    return out


def _validacion_html():
    try:
        from storage_and_logger import DATA_DIR
        with open(os.path.join(DATA_DIR, "informe_validacion.json"), "r", encoding="utf-8") as f:
            inf = json.load(f)
    except (OSError, ValueError):
        return "<div class='card doc'><p>Aún no hay informe de validación. Ejecuta <code>python backtest.py</code> para generarlo.</p></div>"
    mer, wf, ap = inf["mercado"], inf["walk_forward"], inf.get("apuestas_simuladas", {})
    ligas = ", ".join(f"{k} ({v})" for k, v in inf["ligas"].items())
    veredicto = ("Las señales de contexto medibles <b>sí</b> mejoran al mercado fuera de muestra." if wf["significativo"] else
                 "Las señales de contexto medibles <b>no mejoran</b> la predicción del mercado fuera de muestra: el modelo validado usa el mercado tal cual.")
    filas = "".join(
        f"<tr><td>{E(s['senal'].replace('_', ' '))}</td><td class='n'>{_num(s['mejora_logloss']*1000,3,True)}</td>"
        f"<td class='n'>[{_num(s['ic95'][0]*1000,3,True)}; {_num(s['ic95'][1]*1000,3,True)}]</td><td>{'aporta' if s['aporta'] else 'no aporta'}</td></tr>"
        for s in inf.get("senales", []))
    cal = "".join(f"<tr><td>{E(c['resultado'])}</td><td>{E(c['tramo'])}</td><td class='n'>{c['n']}</td><td class='n'>{_num(c['prob_mercado_pct'],1)}%</td><td class='n'>{_num(c['frecuencia_real_pct'],1)}%</td></tr>"
                  for c in inf.get("calibracion_cierre", []))
    tot = inf.get("totales")
    tot_html = (f"<p>Más de 2,5 goles en {tot['partidos']} partidos: ocurrió {_num(tot['over25_real_pct'],1)}% y el mercado de Pinnacle daba {_num(tot['over25_mercado_pct'],1)}%.</p>" if tot else "")
    return f"""
<div class="card doc">
<p><b>Qué se hizo:</b> {inf['partidos']} partidos de {E(ligas)}, temporadas {E(inf['temporadas'])}, con cuotas de Pinnacle (apertura y cierre). El modelo se entrenó con temporadas anteriores y se evaluó en la siguiente (walk-forward), sin ver el futuro.</p>
<h3>1. El listón: qué tan bueno es el mercado</h3>
<p>Error de predicción (log-loss, menor es mejor): cierre de Pinnacle <b>{_num(mer['cierre_logloss'],4)}</b>, apertura {_num(mer['apertura_logloss'],4)}. Margen medio de la casa en el cierre: {_num(mer['margen_medio_pct'],2)}%. Para aportar valor hay que bajar de esa cifra y, además, superar el margen.</p>
<h3>2. ¿Mejoran las señales de contexto al mercado?</h3>
<p>{veredicto} Mejora media del log-loss: {_num(wf['mejora_media']*1000,3,True)}×10⁻³ (IC 95%: {_num(wf['ic95'][0]*1000,3,True)} a {_num(wf['ic95'][1]*1000,3,True)}); escala aplicada en la app: {_num(wf['mejor_escala'] if wf['significativo'] else 0,2)} (0 = solo mercado).</p>
<div class="sc"><table><thead><tr><th>Señal</th><th class="n">Mejora ×10⁻³</th><th class="n">IC 95%</th><th>Veredicto</th></tr></thead><tbody>{filas}</tbody></table></div>
<p class="nota">Se probaron descanso, forma, diferencia de goles, rachas de derrotas, invicto y empates, y goleadas recibidas. Las reglas basadas en noticias, lesiones y estado anímico no existen en el histórico: no se pueden validar así y por eso pesan la mitad en la app (se juzgarán con el Seguimiento).</p>
<h3>3. Apostar con el modelo sobre la apertura de Pinnacle</h3>
<p>Criterio: {E(str(ap.get('criterio','')))}. Apuestas que lo cumplen: <b>{ap.get('n', 0)}</b>. {('ROI ' + _num(ap['roi_pct'],2,True) + '%, CLV medio ' + _num(ap['clv_medio_pct'],2,True) + '%.') if ap.get('n') else 'Ninguna apuesta alcanzó el umbral: el modelo no encontró valor frente al mercado.'} Apostar a ciegas a todos los partidos da {_num(ap.get('roi_ciego_pct', 0),2,True)}% por el margen.</p>
<h3>4. Calibración del mercado (cierre de Pinnacle)</h3>
<div class="sc"><table><thead><tr><th>Resultado</th><th>Tramo</th><th class="n">Partidos</th><th class="n">Prob. mercado</th><th class="n">Frecuencia real</th></tr></thead><tbody>{cal}</tbody></table></div>
{tot_html}
<p class="nota">Conclusión práctica: el mercado es muy eficiente. La app muestra una selección solo si sobrevive a la simulación (robustez) y la marca como confianza baja o media, nunca alta, hasta que el Seguimiento acumule resultados reales con CLV positivo.</p>
</div>"""


def _mercados_html(f):
    sim = f.get("simulacion") or {}
    filas = ""
    for x in sim.get("mercados", []):
        if x.get("cuota_ref"):
            val = (f"<td class='n'>{_num(x['cuota_ref'])}</td><td class='n'>{_num(x['ev_pct'],1,True)}%</td><td class='n'>{_num(x['robustez_pct'],0)}%</td>")
        else:
            val = "<td class='n'>—</td><td class='n'>—</td><td class='n'>—</td>"
        mk = f"{_num(x['prob_mercado_pct'],1)}%" if x.get("prob_mercado_pct") is not None else "—"
        filas += (f"<tr><td>{E(x['nombre'])}</td><td class='n'>{_num(x['prob_pct'],1)}% <small>({_num(x['p10'],0)}–{_num(x['p90'],0)})</small></td>"
                  f"<td class='n'>{mk}</td><td class='n'>{_num(x['cuota_justa'])}</td>{val}</tr>")
    if not filas:
        return ""
    return f"""<h3>Otros mercados del partido (simulación)</h3>
    <div class="sc"><table><thead><tr><th>Mercado</th><th class="n">Prob. simulada</th><th class="n">Prob. del mercado</th><th class="n">Cuota justa</th><th class="n">Cuota ref.</th><th class="n">EV</th><th class="n">Robustez</th></tr></thead><tbody>{filas}</tbody></table></div>
    <p class="nota">Solo hay cuota de referencia (ESPN/DraftKings) para el total de goles y el hándicap; el resto muestra la cuota justa para que la compares con tu casa en la calculadora. Estos mercados <b>no están validados</b> con backtest propio: úsalos como información, no como selección. Si la probabilidad simulada y la del mercado difieren mucho, confía más en el mercado.</p>"""


def _surebet_ficha(f):
    lst = f.get("surebet") or []
    if not lst:
        return ""
    filas = "".join(
        f"<tr><td>{E(x['casa'])}</td><td>{E(x['mercado'])}</td><td class='n'>{_num(x['cuota'])}</td><td class='n'>{_num(x['prob_pct'],1)}%</td>"
        f"<td class='n'>{_num(x['ev_pct'],1,True)}%</td></tr>" for x in lst)
    return (f"<h3>SureBet también marca valor en este partido</h3><div class='sc'><table><thead><tr><th>Casa</th><th>Mercado</th><th class='n'>Cuota</th>"
            f"<th class='n'>Prob. justa</th><th class='n'>EV</th></tr></thead><tbody>{filas}</tbody></table></div>"
            "<p class='nota'>Datos de la API de SureBet: probabilidad justa calculada comparando varias casas. Que dos métodos independientes coincidan es buena señal, pero no una garantía.</p>")


def _surebet_html(st, vig=None):
    if not st:
        return "<div class='card vacio'><p>La conexión con SureBet está desactivada o no respondió en esta actualización.</p></div>"
    t = st.get("total", {})
    ult = st.get("ultima", {})
    prueba = ("<div class='aviso'><b>Modo prueba:</b> SureBet solo entrega valuebets con sobrevaloración de 0 % a 5 % y con 1 minuto de retraso. "
              "Sirve para medir si sus señales baten al cierre del mercado antes de pagar el plan de API.</div>") if st.get("modo_prueba") else ""
    if t.get("n"):
        clv = (f"<tr><td>CLV medio</td><td class='n'>{_num(t['clv_medio_pct'],2,True)}%</td></tr>"
               f"<tr><td>Intervalo 95 %</td><td class='n'>{_num(t['ic95_pct'][0],2,True)}% a {_num(t['ic95_pct'][1],2,True)}%</td></tr>"
               f"<tr><td>Con CLV positivo</td><td class='n'>{_num(t['positivos_pct'],1)}%</td></tr>"
               f"<tr><td>EV medio al alertar</td><td class='n'>{_num(t['ev_alerta_medio_pct'],2,True)}%</td></tr>")
    else:
        clv = "<tr><td colspan='2'>Aún no hay partidos cerrados con lectura fiable de cierre (se acumulan solos cada hora).</td></tr>"
    sub = ""
    for nombre, clave in (("Mercados principales (1X2, totales, hándicap)", "principales"), ("Mercados secundarios (córners, tarjetas, remates…)", "secundarias"),
                          ("Confirmadas por 2 o 3 referencias", "confirmadas")):
        r = st.get(clave, {})
        if r.get("n"):
            sub += (f"<tr><td>{E(nombre)}</td><td class='n'>{r['n']}</td><td class='n'>{_num(r['clv_medio_pct'],2,True)}%</td>"
                    f"<td class='n'>{_num(r['ic95_pct'][0],1,True)}% a {_num(r['ic95_pct'][1],1,True)}%</td></tr>")
    ctxt = "".join(f"<tr><td>{E(c)}</td><td class='n'>{r['n']}</td><td class='n'>{_num(r['clv_medio_pct'],2,True)}%</td>"
                   f"<td class='n'>{_num(r['ic95_pct'][0],1,True)}% a {_num(r['ic95_pct'][1],1,True)}%</td></tr>" for c, r in st.get("por_contexto", {}).items())
    casas = "".join(f"<tr><td>{E(c)}</td><td class='n'>{r['n']}</td><td class='n'>{_num(r['clv_medio_pct'],2,True)}%</td>"
                    f"<td class='n'>{_num(r['ic95_pct'][0],1,True)}% a {_num(r['ic95_pct'][1],1,True)}%</td></tr>" for c, r in st.get("por_casa", {}).items())
    ts = datetime.fromtimestamp(ult["ms"] / 1000, timezone.utc).strftime("%d/%m/%Y %H:%M UTC") if ult.get("ms") else "—"
    return f"""{prueba}
<div class="card"><h3 style="margin-top:0">¿Las valuebets de SureBet baten al mercado? (CLV)</h3>
<p><b>{E(st.get('veredicto',''))}</b></p>
<div class="sc"><table><tbody>
<tr><td>Valuebets registradas</td><td class="n">{_miles(st.get('registradas',0))}</td></tr>
<tr><td>Ya cerradas / con cierre fiable</td><td class="n">{_miles(st.get('cerradas',0))} / {_miles(st.get('con_cierre_fiable',0))}</td></tr>
{clv}</tbody></table></div>
{('<h3>Por tipo de señal</h3><div class="sc"><table><thead><tr><th>Tipo</th><th class="n">Cierres</th><th class="n">CLV medio</th><th class="n">IC 95 %</th></tr></thead><tbody>'+sub+'</tbody></table></div>') if sub else ''}
{('<h3>¿Sirve el contexto? (clima, forma, descanso, motivación)</h3><div class="sc"><table><thead><tr><th>Veredicto de contexto</th><th class="n">Cierres</th><th class="n">CLV medio</th><th class="n">IC 95 %</th></tr></thead><tbody>'+ctxt+'</tbody></table></div><p class="nota">Si «a favor» no supera de forma sostenida a «en contra», el contexto no aporta y la página lo mostrará aquí con datos, no con opiniones.</p>') if ctxt else ''}
{('<h3>Por casa de apuestas</h3><div class="sc"><table><thead><tr><th>Casa</th><th class="n">Cierres</th><th class="n">CLV medio</th><th class="n">IC 95 %</th></tr></thead><tbody>'+casas+'</tbody></table></div>') if casas else ''}
<p class="nota"><b>Cómo se mide:</b> CLV = cuota a la que apareció la valuebet × probabilidad justa vista por última vez antes del partido − 1. Si es positivo de forma sostenida y significativa,
la señal tiene valor real (el mercado se movió hacia ella); si es cero o negativo, el "valor" era ruido. Se necesitan al menos {st.get('muestra_minima',100)} cierres fiables antes de concluir.
Un cierre es "fiable" si hubo al menos dos lecturas y la última fue como máximo 100 min antes del inicio. Última lectura: {E(ts)}. Partidos del scout con valuebets de SureBet: {st.get('enlazadas',0)}.</p></div>
<div class="card doc"><h3 style="margin-top:0">¿Y si el CLV sale positivo?</h3>
<p>Entonces el plan de API de SureBet tendría respaldo medido (100 € al mes por casa; elige solo las que usas) y la página quedaría lista para usarlo: basta con guardar el token como secreto <code>SUREBET_API_TOKEN</code> en GitHub y desaparece el límite del 5 %.
Si sale cero o negativo, te ahorraste el pago.</p></div>"""


def _chip_conf(f):
    c = f.get("confianza")
    if not c:
        return ""
    txt = {"media": "Confianza media", "baja": "Confianza baja"}.get(c["nivel"], "")
    cls = "p" if c["nivel"] == "media" else "m"
    return f"<span class='cx {cls}' title='{E(c['motivo'], quote=True)}'>{txt}</span>" if txt else ""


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
  <div class="chips">{_chip_conf(f)}{_chip_sim(f)}{chips}</div>
  <div class="calc"><label>Cuota de tu casa: <input type="text" inputmode="decimal" placeholder="{_num(f['cuota_seleccion'])}" aria-label="Cuota de tu casa"></label><span class="res"></span></div>
  <details><summary>Ver análisis completo</summary>
    <div class="sc"><table><thead><tr><th>Resultado</th><th class="n">Cuota</th><th class="n">Implícita</th><th class="n">Justa</th><th class="n">Ajustada</th></tr></thead><tbody>{filas}</tbody></table></div>
    <div class="meta" style="margin-top:6px">Cuotas de referencia: {E(str(f['fuente_cuotas']))} · margen de la casa {_num(f['overround_pct'],1)}% · Context Score → 1: {_num(cs['local'],1,True)} · X: {_num(cs['empate'],1,True)} · 2: {_num(cs['visitante'],1,True)}</div>
    {_sim_html(f)}
    {_mercados_html(f)}
    {_surebet_ficha(f)}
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
<li><b>Simulación del partido.</b> Cada selección se juega decenas de miles de veces (Monte Carlo): se calibra al mercado sin margen y se perturba con los contextos activados, la incertidumbre sobre la forma real de cada equipo, la fiabilidad de cada fuente, el clima y la dinámica del juego (el que pierde arriesga, expulsiones, final abierto). Resultado: probabilidades con rango, marcadores probables, goles esperados y la <b>robustez</b> (en qué % de los escenarios la selección conserva valor).</li>
<li><b>Seguimiento.</b> Cada selección se guarda una vez, se compara su cuota con la última vista (CLV) y, al terminar el partido, se calcula su resultado a los 90 minutos.</li>
</ol>
<h3>Valuebets (pestaña Valuebets)</h3>
<ul>
<li><b>De dónde salen.</b> De la API oficial de SureBet.com. Una valuebet es una cuota de una casa mayor que la "justa", que se calcula con las cuotas de otras casas (sin su margen). SureBet no publica el algoritmo exacto: tómalo como una señal, no como un hecho.</li>
<li><b>Tres referencias.</b> Cada lectura se hace con tres grupos de casas distintos (Perú + sharps; las grandes; 40 casas). Si la misma apuesta sale en 2 o 3, está confirmada por referencias distintas (●●●).</li>
<li><b>Calidad A–D (0–9 puntos).</b> Mide la fiabilidad de la señal, no su rentabilidad: tamaño del grupo comparado (≥100: 3 pts, ≥50: 2, ≥20: 1), confirmación (3 referencias: 2 pts, 2: 1), mercado principal (+2), cuota ≤ 6 (+1) y probabilidad ≥ 15 % (+1). A ≥ 7, B 5–6, C 3–4, D &lt; 3.</li>
<li><b>Contexto.</b> Para fútbol de las ligas analizadas se cruza cada valuebet con el motor de contexto: en resultados (1X2, doble oportunidad, hándicap) se suma el Context Score de los resultados que cubre la apuesta (≥ +5 puntos: a favor; ≤ −5: en contra); en totales de goles se compara el ritmo esperado por la forma reciente (goles a favor y en contra de los últimos 6 partidos, con ajuste por lluvia) con la línea. Los demás mercados y deportes quedan «sin datos». Es una ayuda para descartar, no una garantía: el backtest no halló señales significativas, y la pestaña Fiabilidad mide el resultado real de cada veredicto.</li>
<li><b>Bajas y alineaciones.</b> Premier League: lesiones, sanciones y probabilidad de jugar desde Fantasy Premier League, ponderadas por cuánto juega cada jugador (titular habitual pesa más). Todas las ligas de ESPN: once y formación cuando el club los confirma (≈1 h antes), y cuántos titulares cambian respecto al partido anterior (rotación). Esto ajusta el veredicto en apuestas de resultado. No hay fuente gratuita fiable de bajas fuera de la Premier ni de árbitro asignado; cuando falta el dato, la página lo dice.</li>
<li><b>Movimiento.</b> ▲/▼ compara el EV de ahora con el de la primera lectura. Una señal que se debilita suele ser un error de cuota ya corregido; una que se mantiene en varias lecturas es más creíble.</li>
<li><b>Comisión.</b> En exchanges (Betfair) el EV se calcula con la cuota neta de comisión. Las apuestas "lay" (en contra) no se muestran.</li>
<li><b>Apuesta sugerida.</b> Kelly fraccionado (1/8, 1/4 o 1/2) con tope del 3 % de tu banca; el EV teórico es pequeño y muy incierto, así que la sugerencia es deliberadamente prudente.</li>
<li><b>Honestidad.</b> El backtest propio (19 055 partidos) muestra que el mercado de Pinnacle es muy eficiente. Por eso la pestaña Fiabilidad mide el CLV real de estas señales antes de darles crédito.</li>
</ul>
<h3>Glosario</h3>
<ul>
<li><b>Cuota justa</b>: 1 / probabilidad estimada. Si tu casa paga más, hay valor; si paga menos, no.</li>
<li><b>Kelly 1/4</b>: fracción orientativa del bank según el edge. Es una referencia, no una instrucción.</li>
<li><b>Robustez</b>: porcentaje de escenarios simulados donde la probabilidad real supera a la que exige la cuota. Alta (≥70%) = la ventaja aguanta la incertidumbre; frágil = depende de que todo salga a favor.</li>
<li><b>CLV</b>: si la cuota a la que se avisó es mayor que la última cuota antes del partido, el mercado confirmó la selección.</li>
<li><b>Muestra pequeña</b>: con pocas apuestas, el resultado depende de la suerte; no saques conclusiones.</li>
</ul>
<h3>Límites que debes conocer</h3>
<ul>
<li>Las cuotas son de referencia (no necesariamente las de tu casa). Usa la calculadora de cada tarjeta con la cuota real que veas.</li>
<li>Las cuotas de partidos lejanos cambian mucho hasta el pitazo; los avisos con más de una semana de anticipación son menos fiables.</li>
<li>La simulación no añade información nueva: recombina el mercado y los contextos con incertidumbre. Sirve para medir qué tan sólida es una ventaja; los mercados de goles (más/menos 2,5, ambos marcan) son orientativos porque no hay cuota de referencia.</li>
<li>Las reglas y sus pesos son heurísticas, no un modelo entrenado; el apartado Rendimiento mostrará con el tiempo si funcionan.</li>
<li>Esto no es asesoría financiera ni de apuestas. Juega solo dinero que puedas perder.</li>
</ul>
</div>"""


def generar_sitio(fichas, meta, cfg, estado_ia, seg_stats=None, seg_hist=None, sb_stats=None, sb_web=None, sb_arb=None, sb_mid=None, humano=None, analisis=None, pred=None, apr=None):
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
                 "solo aparecen partidos con valor real (EV, edge, varios contextos a favor y una ventaja que resista la simulación). "
                 "Que no haya nada también es una respuesta: el backtest muestra que el mercado es muy eficiente y la mayoría de los días no hay ventaja medible.</p>"
                 + _descartes_html(meta.get("descartados"), meta.get("cercanos")) + "</div>")

    fuentes = "".join(
        f"<tr><td>{E(r['fuente'])}</td><td class='n'>{r['ok']}</td><td class='n'>{r['cache']}</td><td class='n'>{r['fallos']}</td></tr>"
        for r in meta.get("fuentes", []))
    hora = E(meta.get("generado", ""))[:16].replace("T", " ")
    nvb = f" ({len(sb_web['r'])})" if sb_web and sb_web.get("r") else ""
    nsb = f" ({len(sb_arb['r'])})" if sb_arb and sb_arb.get("r") else ""
    nmd = f" ({len(sb_mid['r'])})" if sb_mid and sb_mid.get("r") else ""
    hum = humano or {"perfiles": [], "sesgos": None}
    nhu = f" ({len(hum['perfiles'])})" if hum["perfiles"] else ""
    hu_html = hu_panel_html(hum["perfiles"], hum["sesgos"], factor_humano.resumen_global(hum["perfiles"], hum["sesgos"]))
    n_hist = (seg_stats or {}).get("pendientes", 0)
    an_html = an_panel_html(analisis or [])
    mc_html = mc_panel_html(analisis or [])
    cb_html = cb_panel_html(analisis or [])
    ev_html = envivo.panel_html(envivo.registrar(analisis or []))
    vd_ver = vd.panel_veredictos(analisis or [], sb_arb, sb_web)
    vd_his = vd.panel_historial(pred, apr)
    vd_apr = vd.panel_aprendizaje(pred, apr)
    GRUPOS = [
        ("veredicto", "🎯", "Veredictos", "Lo mejor para apostar en este momento, cómo le va al programa y qué ha aprendido de sus errores.",
         [("veredictos", "Qué apostar ahora", ""), ("aciertos", "Aciertos y errores", ""), ("aprendio", "Lo que aprendió", "")]),
        ("partidos", "⚽", "Partidos", "El análisis completo de cada partido: contexto, psicología, simulación y noticias. «Selecciones» son solo los que además tienen valor.",
         [("analisis", "Análisis de partidos", ""), ("envivo", "🔴 En vivo", ""), ("selecciones", "Selecciones del día", f" ({len(fichas)})")]),
        ("cuotas", "💰", "Cuotas", "Casas de apuestas que pagan distinto: ganancia sin riesgo, apuestas al medio y cuotas con valor. Filtra por casa.",
         [("surebets", "Apuestas seguras", nsb), ("middles", "Apuestas al medio", nmd), ("valuebets", "Apuestas de valor", nvb), ("micasa", "🏠 Mi casa (Doradobet)", ""), ("combinadas", "🎰 Combinadas", "")]),
        ("segui", "📈", "Seguimiento", "Cómo le va al programa con el tiempo.",
         [("rendimiento", "Rendimiento", ""), ("historial", "Historial", f" ({n_hist} pendientes)" if n_hist else ""), ("surebet", "Fiabilidad (CLV)", "")]),
        ("pruebas", "🔬", "Pruebas y método", "Qué factores están realmente medidos y cómo funciona el programa.",
         [("humano", "Factores medidos", ""), ("validacion", "Validación", ""), ("metodologia", "Cómo funciona", "")]),
    ]
    nav_html = '<nav class="grupos" aria-label="Secciones">' + "".join(
        f'<button data-grupo="{g}" type="button"><span aria-hidden="true">{ic}</span>{E(nom)}</button>' for g, ic, nom, _, _ in GRUPOS) + "</nav>"
    for g, _, _, guia, tabs in GRUPOS:
        nav_html += (f'<div class="subnav" data-grupo="{g}"><nav class="tabs" aria-label="{g}">' +
                     "".join(f'<button data-tab="{t}" type="button">{E(n)}{c}</button>' for t, n, c in tabs) + f'</nav><p class="guia">{E(guia)}</p></div>')
    nav_html += ('<details class="uso"><summary>¿Primera vez? Cómo usar esta página</summary><ol>'
                 '<li><b>🎯 Veredictos</b>: empieza aquí. «Qué apostar ahora» te dice lo mejor del momento (o que lo mejor es esperar). «Aciertos y errores» muestra lo que ganó y lo que perdió de verdad.</li>'
                 '<li><b>⚽ Partidos</b>: abre un partido para ver, en palabras simples, el contexto, la psicología, el estilo de juego, las tarjetas y el árbitro cuando se conoce.</li>'
                 '<li><b>💰 Cuotas</b>: busca diferencias entre casas (Pinnacle, Jokerbet, Betara…). En «🏠 Mi casa (Doradobet)» escribes la cuota que ves en tu casa y te dice si tiene ventaja.</li>'
                 '<li><b>Lo que aprendió</b>: el programa revisa sus propios errores y se desconfía solo de los contextos y situaciones que le hacen perder. Al principio hay pocos datos, y lo dice.</li>'
                 '<li>Nada aquí es garantía: usa la calculadora con la cuota real de tu casa antes de apostar.</li></ol></details>')
    html_doc = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(titulo)}</title><meta name="description" content="Selecciones de valor 1X2 con contexto previo, noticias de todo el mundo y seguimiento de resultados.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Ccircle cx='32' cy='32' r='30' fill='%230b6e4f'/%3E%3Cpath d='M18 40l10-10 8 6 12-16' stroke='white' stroke-width='5' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<style>{CSS}{CSS_VB}{CSS_SB}{CSS_HU}{CSS_AN}{vd.CSS_VD}{CSS_MC}{envivo.CSS_EV}{CSS_CB}</style></head>
<body data-gen="{generado_utc}" data-refresco="{int(sitio.get('refresco_segundos', 600))}" data-vieja="{sitio.get('alerta_vieja_horas', 4)}">
<header><div class="hd"><div><h1>{E(titulo)}</h1>
<p class="sub">Análisis de contexto y psicología de cada partido, y cuotas con ventaja. Se actualiza sola cada hora.</p></div><button class="tema" id="tema" type="button" aria-label="Cambiar tema">🌓</button></div>
<div class="bar">
  <span class="chip ok">Actualizado <b id="edad">…</b></span>
  <span class="chip">{hora} (Lima)</span>
  <span class="chip">{meta.get('partidos_analizados',0)} partidos analizados · {meta.get('partidos_con_cuotas',0)} con cuotas · próximos {int(sitio.get('dias_adelante', 15))} días</span>
  <span class="chip">Noticias: {E(estado_ia)}</span>
</div>{aviso}
{nav_html}
</header>
<main>
<section class="panel on" id="p-veredictos">{vd_ver}</section>
<section class="panel" id="p-aciertos">{vd_his}</section>
<section class="panel" id="p-aprendio">{vd_apr}</section>
<section class="panel" id="p-analisis">{an_html}</section>
<section class="panel" id="p-micasa">{mc_html}</section>
<section class="panel" id="p-envivo">{ev_html}</section>
<section class="panel" id="p-combinadas">{cb_html}</section>
<section class="panel" id="p-surebets">{sb_panel_html(sb_arb, "surebets")}</section>
<section class="panel" id="p-middles">{sb_panel_html(sb_mid, "middles")}</section>
<section class="panel" id="p-valuebets">{vb_panel_html(sb_web)}</section>
<section class="panel" id="p-humano">{hu_html}</section>
<section class="panel" id="p-selecciones">{filtros}<div id="lista">{lista}</div></section>
<section class="panel" id="p-rendimiento"><h2 style="margin-bottom:0">Rendimiento de las selecciones</h2>{_rendimiento_html(seg_stats)}</section>
<section class="panel" id="p-historial"><h2 style="margin-bottom:6px">Historial de selecciones</h2>{_historial_html(seg_hist)}</section>
<section class="panel" id="p-surebet"><h2 style="margin-bottom:6px">Fiabilidad de las valuebets (CLV)</h2>{_surebet_html(sb_stats)}</section>
<section class="panel" id="p-validacion"><h2 style="margin-bottom:0">Validación con datos históricos</h2>{_validacion_html()}</section>
<section class="panel" id="p-metodologia"><h2 style="margin-bottom:0">Metodología</h2>{METODOLOGIA}
<details><summary>Fuentes consultadas en esta actualización</summary><div class="sc"><table><thead><tr><th>Fuente</th><th class="n">ok</th><th class="n">caché</th><th class="n">fallos</th></tr></thead><tbody>{fuentes}</tbody></table></div></details></section>
</main>
<footer><p>Estimaciones heurísticas sobre cuotas referenciales; no garantizan resultados ni sustituyen tu criterio. Las cuotas de tu casa pueden ser distintas.
Juego responsable: apuesta solo dinero que puedas perder. Si el juego deja de ser un entretenimiento, busca ayuda.</p></footer>
<script>{JS}</script><script>{JS_VB}</script><script>{JS_SB}</script><script>{JS_HU}</script><script>{JS_AN}</script><script>{JS_MC}</script><script>{envivo.JS_EV}</script><script>{JS_CB}</script></body></html>"""
    with open(os.path.join(carpeta, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html_doc)
    with open(os.path.join(carpeta, "datos.json"), "w", encoding="utf-8") as fh:
        json.dump({"generado": generado_utc, "meta": meta, "seleccionados": fichas, "rendimiento": seg_stats}, fh, ensure_ascii=False, indent=1)
    if sb_web and sb_web.get("r"):
        with open(os.path.join(carpeta, "valuebets.json"), "w", encoding="utf-8") as fh:
            json.dump(sb_web, fh, ensure_ascii=False, separators=(",", ":"))
    for nombre, dato in (("surebets.json", sb_arb), ("middles.json", sb_mid)):
        if dato is not None:
            with open(os.path.join(carpeta, nombre), "w", encoding="utf-8") as fh:
                json.dump(dato, fh, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(carpeta, ".nojekyll"), "w").close()
    return carpeta
