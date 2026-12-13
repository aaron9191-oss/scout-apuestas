# -*- coding: utf-8 -*-
"""
Pestaña «Factor humano»: lo que casi nadie mira (momento, presión, fatiga, sesgos) con su nivel de evidencia.

1. «Lo que está medido»: 16 factores humanos contrastados con 19 mil partidos reales contra Pinnacle (data/sesgos_humanos.json).
2. «Partidos»: todos los partidos analizados (con o sin cuotas) con su perfil: índices por equipo, factores activos con su evidencia,
   probabilidad del mercado / con contexto / con señales respaldadas.
3. «Sesgos del apostador»: los errores de quien apuesta (no del mercado), que sí se pueden controlar.
"""
import json

CSS_HU = r"""
.hu .hu-hero{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:14px 0 8px}
.hu .hu-stat{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:12px 14px}
.hu .hu-stat span{display:block;color:var(--mut);font-size:.76rem;text-transform:uppercase;letter-spacing:.04em}
.hu .hu-stat strong{display:block;font-size:1.5rem;line-height:1.2;margin-top:2px}.hu .hu-stat small{color:var(--mut)}
.hu .hu-veredicto{border:1px solid var(--warn);background:var(--warnbg);color:var(--tx);border-radius:12px;padding:12px 16px;margin:10px 0}
.hu .hu-veredicto b{color:var(--warn)}
.hu h3{margin:22px 0 6px;font-size:1.1rem}.hu .hu-sub{color:var(--mut);font-size:.9rem;margin:0 0 8px}
.hu table.med{width:100%;border-collapse:collapse;font-size:.88rem;background:var(--card);border:1px solid var(--bd);border-radius:12px;overflow:hidden}
.hu table.med th{font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);text-align:left;padding:8px 10px;border-bottom:1px solid var(--bd)}
.hu table.med td{padding:7px 10px;border-top:1px solid var(--bd);vertical-align:top}.hu table.med td.n,.hu table.med th.n{text-align:right;white-space:nowrap}
.hu .tw{overflow-x:auto}
.hu .tier{display:inline-block;font-size:.72rem;font-weight:700;border-radius:999px;padding:1px 9px;white-space:nowrap;border:1px solid var(--bd)}
.hu .tier.confirmada{background:var(--acbg);color:var(--ac);border-color:var(--ac)}
.hu .tier.en_observacion{background:var(--warnbg);color:var(--warn);border-color:var(--warn)}
.hu .tier.sin_evidencia{color:var(--mut)}.hu .tier.sin_historial{color:var(--mut);border-style:dashed}
.hu .pos{color:var(--ac)}.hu .neg{color:var(--bad)}
.hu .hu-note{border:1px solid var(--bd);background:var(--card);border-radius:12px;padding:8px 14px;margin:8px 0;font-size:.9rem}
.hu .hu-note summary{font-weight:600;cursor:pointer}.hu .hu-note ul{margin:6px 0 4px;padding-left:20px}.hu .hu-note li{margin:4px 0}
.hu .hu-fbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:12px 0 4px}
.hu .hu-fbar input,.hu .hu-fbar select{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:10px;padding:8px 11px;font:inherit;font-size:.92rem}
.hu .hu-fbar input[type=search]{flex:1 1 220px;min-width:150px}
.hu .hu-fbar label.ck{display:flex;gap:6px;align-items:center;font-size:.9rem}
.hu .pm{background:var(--card);border:1px solid var(--bd);border-radius:14px;margin:10px 0;overflow:hidden}
.hu .pm>summary{list-style:none;cursor:pointer;padding:12px 16px;display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1.6fr) 110px;gap:10px;align-items:center}
.hu .pm>summary::-webkit-details-marker{display:none}
.hu .pm .tt{font-weight:700}.hu .pm .mt{color:var(--mut);font-size:.82rem}
.hu .bar3{display:flex;height:10px;border-radius:6px;overflow:hidden;background:var(--bd)}.hu .bar3 i{display:block;height:100%}
.hu .bar3 .l{background:#2f7dd1}.hu .bar3 .e{background:#9aa9b6}.hu .bar3 .v{background:#d1722f}
.hu .pl{display:flex;justify-content:space-between;font-size:.72rem;color:var(--mut);margin-top:2px}
.hu .tens{text-align:right}.hu .tens b{font-size:1.15rem}.hu .tens small{display:block;color:var(--mut);font-size:.72rem}
.hu .pm .cu{padding:4px 16px 14px;border-top:1px solid var(--bd)}
.hu .cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin-top:10px}
.hu .eqbox{border:1px solid var(--bd);border-radius:12px;padding:10px 12px}
.hu .eqbox h4{margin:0 0 6px;font-size:.95rem}
.hu .ixr{display:grid;grid-template-columns:96px 1fr 38px;gap:8px;align-items:center;margin:4px 0;font-size:.82rem}
.hu .ixb{position:relative;height:8px;background:var(--bd);border-radius:5px}.hu .ixb i{position:absolute;top:0;height:100%;border-radius:5px}
.hu .ixb::after{content:"";position:absolute;left:50%;top:-2px;width:1px;height:12px;background:var(--mut)}
.hu .ixr em{font-style:normal;text-align:right;font-weight:700}
.hu .fxl{margin:8px 0 0;padding:0;list-style:none}.hu .fxl li{border-top:1px solid var(--bd);padding:7px 0;font-size:.86rem}
.hu .fxl li:first-child{border-top:0}.hu .fxl small{color:var(--mut)}
.hu table.pr{width:100%;border-collapse:collapse;font-size:.86rem;margin-top:6px}
.hu table.pr th{font-size:.72rem;text-transform:uppercase;color:var(--mut);text-align:right;padding:4px 6px}.hu table.pr th:first-child{text-align:left}
.hu table.pr td{padding:5px 6px;border-top:1px solid var(--bd);text-align:right}.hu table.pr td:first-child{text-align:left}
.hu .vacio{padding:22px;text-align:center;color:var(--mut)}
.hu .cnt{color:var(--mut);font-size:.9rem;margin:4px 0}
@media(max-width:700px){.hu .pm>summary{grid-template-columns:1fr;gap:6px}.hu .tens{text-align:left}}
"""

JS_HU = r"""
(function(){
'use strict';
var root=document.getElementById('hu');if(!root)return;
var node=document.getElementById('hu-datos');if(!node)return;
var D;try{D=JSON.parse(node.textContent);}catch(e){return;}
function $(s,r){return (r||root).querySelector(s);}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function norm(s){return String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
function pc(x,d){return x==null?'–':(x*100).toFixed(d==null?0:d).replace('.',',')+' %';}
function sg(x,d){var v=(Math.round(x*Math.pow(10,d||1))/Math.pow(10,d||1)).toFixed(d||1).replace('.',',');return (x>0?'+':'')+v;}
var TIER={confirmada:'Confirmada',en_observacion:'En observación',sin_evidencia:'Sin evidencia',sin_historial:'Sin historial medible',muestra_insuficiente:'Muestra insuficiente'};
function tier(t){return '<span class="tier '+esc(t)+'" title="'+esc(({confirmada:'Significativa con corrección por pruebas múltiples y repetida en temporadas de prueba.',en_observacion:'Llamativa pero puede ser azar: se aplica con la mitad de su efecto.',sin_evidencia:'Se midió y el mercado ya lo tenía en el precio.',sin_historial:'No hay historia con la que medirlo (altura, noticias, bajas…): se muestra como contexto, sin peso en la probabilidad.',muestra_insuficiente:'Pocos casos para medir.'})[t]||'')+'">'+esc(TIER[t]||t)+'</span>';}
var DIMN={mo:'Momento',fa:'Frescura',pr:'Motivación',en:'Entorno y plantel'};
var DIMT={mo:'Forma ponderada de los últimos 8 partidos (los recientes pesan más).',fa:'Días de descanso desde el último partido y carga de calendario.',pr:'Lo que se juega en la tabla (descenso, título, nada en juego).',en:'Localía, viaje, clima, bajas, técnico y noticias.'};
function ixHTML(i){var h='';['mo','fa','pr','en'].forEach(function(k){var v=i[k];
  if(v==null){h+='<div class="ixr" title="'+esc(DIMT[k])+'"><span>'+DIMN[k]+'</span><div class="ixb"></div><em>–</em></div>';return;}
  var w=Math.abs(v)/2,left=v>=0?50:50-w;
  h+='<div class="ixr" title="'+esc(DIMT[k])+'"><span>'+DIMN[k]+'</span><div class="ixb"><i style="left:'+left+'%;width:'+w+'%;background:'+(v>=0?'var(--ac)':'var(--bad)')+'"></i></div><em class="'+(v>=0?'pos':'neg')+'">'+(v>0?'+':'')+v+'</em></div>';});return h;}
function barra(p){if(!p)return '<div class="mt">sin cuotas 1X2</div>';
  return '<div class="bar3" title="Local / Empate / Visita"><i class="l" style="width:'+p.l*100+'%"></i><i class="e" style="width:'+p.e*100+'%"></i><i class="v" style="width:'+p.v*100+'%"></i></div><div class="pl"><span>'+pc(p.l)+'</span><span>'+pc(p.e)+'</span><span>'+pc(p.v)+'</span></div>';}
function fecha(iso){var d=new Date(iso);if(isNaN(d))return '';var p=function(n){return (n<10?'0':'')+n;};return p(d.getDate())+'/'+p(d.getMonth()+1)+' '+p(d.getHours())+':'+p(d.getMinutes());}
function fxHTML(r,lado){var L=r.fx.filter(function(f){return f.lado===lado;});if(!L.length)return '<small>Sin factores activos para este equipo.</small>';
  return '<ul class="fxl">'+L.map(function(f){return '<li><b>'+esc(f.n)+'</b> '+tier(f.t)+'<br><small>'+esc(f.x)+'</small></li>';}).join('')+'</ul>';}
function detalle(r){
  var pm=r.pm,pc_=r.pc,ph=r.ph,q=r.q;
  var tab='';
  if(pm){tab='<table class="pr"><thead><tr><th></th><th>Cuota</th><th>Mercado</th><th>Con contexto</th><th>Señales respaldadas</th><th>EV (señales)</th></tr></thead><tbody>'+
    [['l','Local: '+r.h],['e','Empate'],['v','Visita: '+r.a]].map(function(x){var k=x[0];var ev=r.ev?r.ev[({l:'local',e:'empate',v:'visitante'})[k]]:null;
      return '<tr><td>'+esc(x[1])+'</td><td>'+(q?q[({l:'local',e:'empate',v:'visitante'})[k]].toFixed(2):'–')+'</td><td>'+pc(pm[k],1)+'</td><td>'+pc(pc_[k],1)+'</td><td><b>'+pc(ph[k],1)+'</b></td><td class="'+(ev>0?'pos':'neg')+'">'+(ev==null?'–':sg(ev,1)+' %')+'</td></tr>';}).join('')+'</tbody></table>'+
    '<div class="mt" style="margin-top:4px">Margen de la casa: '+(r.ov!=null?r.ov.toFixed(1).replace('.',',')+' %':'–')+'. «Con contexto» = ajuste de las 30 reglas (sin respaldo estadístico). «Señales respaldadas» = mercado + solo factores confirmados o en observación (a media fuerza)'+
    (r.us&&r.us.length?': aquí actúan '+r.us.map(function(u){return esc(u.c.replace(/_/g,' '))+' ('+(u.eq==='local'?'local':'visita')+', '+(u.t==='confirmada'?'confirmada':'en observación')+')';}).join(', '):': hoy no se activa ninguna, por eso coincide con el mercado')+'.</div>';
    if(r.sm&&r.sm.length)tab+='<div class="mt" style="margin-top:6px">⚖ Sesgo medido del propio mercado en este rango: '+r.sm.map(function(s){return ({local:'local',empate:'empate',visitante:'visita'})[s.r]+' '+s.rg[0]+'–'+s.rg[1]+' %: la realidad queda '+sg(s.d,1)+' pp frente al precio (z='+s.z+', n='+s.n+')';}).join(' · ')+'. Es débil y no supera el margen de la casa.</div>';
  }else tab='<div class="mt">Sin cuotas 1X2 públicas: se muestra el perfil humano pero no hay probabilidades.</div>';
  var nw=r.nw&&r.nw.length?'<h4 style="margin:12px 0 4px;font-size:.95rem">Noticias leídas</h4><ul class="fxl">'+r.nw.map(function(n){return '<li><b>'+esc(n.eq)+':</b> '+(n.u?'<a href="'+esc(n.u)+'" target="_blank" rel="noopener noreferrer">'+esc(n.t)+'</a>':esc(n.t))+(n.r?'<br><small>'+esc(n.r)+'</small>':'')+'</li>';}).join('')+'</ul>':'';
  return '<div class="cu">'+tab+'<div class="cols"><div class="eqbox"><h4>🏠 '+esc(r.h)+' <small class="mt">forma: '+esc(r.fo.l||'–')+'</small></h4>'+ixHTML(r.ix.l)+fxHTML(r,'local')+'</div>'+
    '<div class="eqbox"><h4>✈ '+esc(r.a)+' <small class="mt">forma: '+esc(r.fo.v||'–')+'</small></h4>'+ixHTML(r.ix.v)+fxHTML(r,'visitante')+'</div></div>'+
    (r.fx.filter(function(f){return f.lado==='partido';}).length?'<h4 style="margin:12px 0 4px;font-size:.95rem">Del partido</h4><ul class="fxl">'+r.fx.filter(function(f){return f.lado==='partido';}).map(function(f){return '<li><b>'+esc(f.n)+'</b> '+tier(f.t)+'<br><small>'+esc(f.x)+'</small></li>';}).join('')+'</ul>':'')+nw+
    '<div class="mt" style="margin-top:8px">Datos disponibles: '+r.cp+' %. Índices: +100 muy favorable, −100 muy desfavorable. Son descriptivos, no probabilidades.</div></div>';}
var S={q:'',lg:'',orden:'ko',solo:0,cuotas:0};
var R=D.r||[];
function pasa(r){if(S.lg&&r.lg!==S.lg)return false;if(S.cuotas&&!r.q)return false;if(S.solo&&!(r.fx.length||(r.us&&r.us.length)))return false;
  if(S.q&&norm(r.h+' '+r.a+' '+r.lg).indexOf(norm(S.q))<0)return false;return true;}
function diverg(r){if(!r.pm||!r.ph)return 0;return Math.abs(r.ph.l-r.pm.l)+Math.abs(r.ph.e-r.pm.e)+Math.abs(r.ph.v-r.pm.v);}
function render(){var L=R.filter(pasa);
  L.sort(S.orden==='tn'?function(a,b){return b.tn-a.tn;}:S.orden==='div'?function(a,b){return diverg(b)-diverg(a)||b.tn-a.tn;}:function(a,b){return String(a.ko).localeCompare(String(b.ko));});
  $('.cnt').textContent=L.length+' de '+R.length+' partidos';
  var shown=L.slice(0,80);
  $('.lista').innerHTML=shown.length?shown.map(function(r,i){
    return '<details class="pm" data-i="'+R.indexOf(r)+'"><summary><div><div class="tt">'+esc(r.h)+' – '+esc(r.a)+'</div><div class="mt">'+esc(r.lg||'')+' · '+esc(fecha(r.ko))+'</div></div><div>'+barra(r.ph||r.pm)+'</div><div class="tens"><b>'+r.tn+'</b><small>tensión</small></div></summary><div class="cu-slot"></div></details>';}).join('')+(L.length>shown.length?'<div class="vacio">Mostrando 80: afina con los filtros.</div>':''):'<div class="vacio">Ningún partido cumple estos filtros.</div>';}
root.addEventListener('toggle',function(e){var d=e.target;if(!d.classList||!d.classList.contains('pm')||!d.open)return;var slot=d.querySelector('.cu-slot');if(slot&&!slot.innerHTML)slot.innerHTML=detalle(R[+d.dataset.i]);},true);
var lgs={};R.forEach(function(r){if(r.lg)lgs[r.lg]=(lgs[r.lg]||0)+1;});
$('.f-lg').innerHTML='<option value="">Todas las ligas</option>'+Object.keys(lgs).sort().map(function(l){return '<option value="'+esc(l)+'">'+esc(l)+' ('+lgs[l]+')</option>';}).join('');
$('.f-q').addEventListener('input',function(){S.q=this.value;render();});
$('.f-lg').addEventListener('change',function(){S.lg=this.value;render();});
$('.f-o').addEventListener('change',function(){S.orden=this.value;render();});
$('.f-s').addEventListener('change',function(){S.solo=this.checked?1:0;render();});
$('.f-c').addEventListener('change',function(){S.cuotas=this.checked?1:0;render();});
render();
})();
"""

SESGOS_APOSTADOR = [
    ("Sesgo de recencia", "Sobrevalorar lo último que pasó (la goleada de ayer, la racha de 3).",
     "La medición lo confirma: el precio de apertura de Pinnacle ya descuenta la racha reciente; apostar «por la racha» no tiene ventaja."),
    ("Falacia del jugador y «mano caliente»", "Creer que un equipo «ya le toca» ganar o que «está imparable».",
     "Cada partido se prueba contra el precio, no contra la historia reciente. Mira la columna «Mercado» antes que la narrativa."),
    ("Sesgo de narrativa", "Dejarse llevar por la historia más atractiva (venganza, crisis, equipo de moda).",
     "Las noticias aparecen como contexto sin peso en la probabilidad. Si una historia te emociona, es una señal para dudar, no para apostar."),
    ("Sesgo del favorito / equipo del corazón", "Apostar por quien te gusta o por el grande de siempre.",
     "El mercado de las casas populares cobra «impuesto de popularidad». Compara siempre con Pinnacle (por eso existe la pestaña Apuestas de valor)."),
    ("Exceso de confianza", "Sentir que dominas una liga y apostar más de lo que dice tu banca.",
     "Usa la calculadora con fracción de Kelly pequeña y respeta el tope por apuesta. La fiabilidad se mide con el CLV, no con las rachas."),
    ("Perseguir pérdidas", "Subir la apuesta después de perder para «recuperar».",
     "Define de antemano pérdida máxima diaria y semanal. Si la alcanzas, se acaba el día; no es un fallo del modelo."),
    ("Sesgo de confirmación", "Buscar solo los datos que respaldan la apuesta que ya elegiste.",
     "Mira primero qué contradice la apuesta (factores en rojo, cuota que bajó ▼, probabilidad del mercado)."),
]


def _tier_html(v):
    return f'<span class="tier {v}">{ {"confirmada": "Confirmada", "en_observacion": "En observación", "sin_evidencia": "Sin evidencia", "muestra_insuficiente": "Muestra insuficiente"}.get(v, v) }</span>'


def _fmt(x, d=1):
    return f"{x:+.{d}f}".replace(".", ",")


def _tabla_medicion(sesgos):
    filas = []
    orden = {"confirmada": 0, "en_observacion": 1, "sin_evidencia": 2, "muestra_insuficiente": 3}
    for s in sorted(sesgos.get("senales", []), key=lambda s: (orden.get(s.get("veredicto"), 9), s["categoria"], s["nombre"])):
        if not s.get("resultados"):
            filas.append(f"<tr><td><b>{s['nombre']}</b><br><small>{s['categoria']}</small></td><td class='n'>{s['n']}</td><td colspan='4'>—</td><td>{_tier_html(s['veredicto'])}</td></tr>")
            continue
        r = s["resultados"]
        mj = max(r.items(), key=lambda kv: abs(kv[1]["z"]))
        nom = {"gana": "gana", "empata": "empata", "pierde": "pierde"}[mj[0]]
        v = mj[1]
        cls = "pos" if v["dif_pp"] > 0 else "neg"
        roi = s.get("roi_ganar_mejor_cuota_pct")
        roi_t = (f"{_fmt(roi['roi'])} % <small>[{roi['ic95'][0]:.0f}; {roi['ic95'][1]:.0f}]</small>").replace(".", ",") if roi else "–"
        filas.append(
            f"<tr><td><b>{s['nombre']}</b><br><small>{s['categoria']} · {s['hipotesis']}</small></td><td class='n'>{s['n']:,}".replace(",", ".") +
            f"</td><td class='n'>{nom}<br><small>real {v['real_pct']:.1f} % · mercado {v['mercado_pct']:.1f} %</small></td>"
            f"<td class='n {cls}'>{_fmt(v['dif_pp'])} pp<br><small>z = {v['z']:.1f}</small></td>"
            f"<td class='n'>{_fmt(v['dif_prueba_pp'])} pp<br><small>z = {v['z_prueba']:.1f}</small></td>"
            f"<td class='n'>{roi_t}</td><td>{_tier_html(s['veredicto'])}</td></tr>")
    return "\n".join(filas)


def _tabla_goles(sesgos):
    filas = []
    for g in sorted(sesgos.get("goles", []), key=lambda g: -abs(g["z"]))[:8]:
        cls = "pos" if g["dif_pp"] > 0 else "neg"
        est = "confirmada" if g["confirmada"] else ("en_observacion" if g.get("en_observacion") else "sin_evidencia")
        filas.append(f"<tr><td><b>{g['nombre']}</b></td><td class='n'>{g['n']:,}".replace(",", ".") +
                     f"</td><td class='n'>{g['real_over_pct']:.1f} % vs {g['mercado_over_pct']:.1f} %</td><td class='n {cls}'>{_fmt(g['dif_pp'])} pp<br><small>z = {g['z']:.1f}</small></td>"
                     f"<td class='n'>{_fmt(g['dif_prueba_pp'])} pp<br><small>z = {g['z_prueba']:.1f}</small></td><td>{_tier_html(est)}</td></tr>")
    return "\n".join(filas)


def panel_html(perfiles, sesgos, resumen):
    """`perfiles`: lista de factor_humano.perfil(); `sesgos`: data/sesgos_humanos.json (o None)."""
    datos = json.dumps({"r": perfiles}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    if sesgos:
        npart = f"{sesgos['partidos']:,}".replace(",", ".")
        nconf, nobs, ns = resumen["confirmadas"], resumen["observacion"], resumen["senales"]
        hero = (f"<div class='hu-hero'><div class='hu-stat'><span>Partidos analizados</span><strong>{resumen['n']}</strong><small>{resumen['con_cuotas']} con cuotas 1X2</small></div>"
                f"<div class='hu-stat'><span>Factores medidos</span><strong>{ns}</strong><small>en {npart} partidos reales ({sesgos['temporadas']})</small></div>"
                f"<div class='hu-stat'><span>Confirmados</span><strong class='{'pos' if nconf else ''}'>{nconf}</strong><small>significativos y repetidos en temporadas de prueba</small></div>"
                f"<div class='hu-stat'><span>En observación</span><strong>{nobs}</strong><small>pueden ser azar</small></div></div>")
        veredicto = (f"<div class='hu-veredicto'><b>Veredicto honesto de la medición:</b> de {ns} factores humanos "
                     f"{'solo ' + str(nconf) + ' se confirma' if nconf == 1 else str(nconf) + ' se confirman'} frente al precio de apertura de Pinnacle. "
                     "Momento, rachas, shocks emocionales, fatiga y presión de la tabla <b>ya están en el precio de las casas serias</b>: apostar «porque están en crisis» no tiene ventaja medible. "
                     "Eso no significa que no existan: significa que el mercado profesional ya los ve. Donde sí hay dinero que ganar es en las casas que NO copian ese precio "
                     "(pestañas <i>Apuestas de valor</i> y <i>Apuestas seguras</i>); este panel te dice <b>cuándo un factor humano respalda o contradice</b> esas apuestas y qué tan fiable es el factor.</div>")
        medicion = f"""<h3>Lo que está medido</h3>
<p class="hu-sub">Para cada factor: ¿el equipo que lo tiene gana, empata o pierde más (o menos) de lo que dice Pinnacle? «Prueba» = temporadas {sesgos['temporadas_prueba']}, no usadas para descubrir la señal. ROI = apostar a que gana ese equipo con la mejor cuota del mercado [intervalo 95 %].</p>
<div class="tw"><table class="med"><thead><tr><th>Factor</th><th class="n">Equipos</th><th class="n">Mayor desvío</th><th class="n">Diferencia total</th><th class="n">Diferencia prueba</th><th class="n">ROI</th><th>Veredicto</th></tr></thead><tbody>
{_tabla_medicion(sesgos)}
</tbody></table></div>
<details class="hu-note"><summary>Goles: ¿mueven estos factores el «más de 2,5»?</summary><div class="tw"><table class="med"><thead><tr><th>Factor</th><th class="n">Partidos</th><th class="n">Más de 2,5 real vs mercado</th><th class="n">Diferencia</th><th class="n">Prueba</th><th>Veredicto</th></tr></thead><tbody>
{_tabla_goles(sesgos)}
</tbody></table></div><p class="hu-sub">Con 16 factores probados, algunos saldrán «significativos» solo por azar (por eso se exige corrección y repetición en temporadas de prueba).</p></details>
<details class="hu-note"><summary>Cómo se midió (y sus límites)</summary><ul>
<li>{npart} partidos de {len(sesgos['ligas'])} ligas ({', '.join(sesgos['ligas'])}), con la cuota de apertura de Pinnacle sin margen como «lo que sabía el mercado».</li>
<li>Cada factor se calcula solo con información anterior al partido. «Suerte acumulada» = puntos reales menos esperados por el mercado en los últimos 6 partidos.</li>
<li>«Confirmada» exige p &lt; 0,05 con corrección de Bonferroni <b>y</b> el mismo signo con |z| &gt; 1,5 en las temporadas de prueba.</li>
<li>No se pueden medir con esta historia: altura y clima, técnico nuevo, bajas, noticias, clásicos. Se muestran como contexto («sin historial medible») y nunca mueven la probabilidad.</li>
<li>Los 8 campeonatos son europeos; en Sudamérica, Asia y Norteamérica el efecto podría diferir (no hay cuotas históricas abiertas para medirlo igual).</li></ul></details>"""
    else:
        hero = f"<div class='hu-hero'><div class='hu-stat'><span>Partidos analizados</span><strong>{resumen['n']}</strong><small>{resumen['con_cuotas']} con cuotas 1X2</small></div></div>"
        veredicto = "<div class='hu-veredicto'><b>Aún no hay medición histórica.</b> Ejecuta <code>python sesgos_humanos.py</code> (o espera la corrida semanal) para ver qué factores humanos tienen evidencia.</div>"
        medicion = ""
    apostador = "".join(f"<li><b>{t}:</b> {d} <br><small>{a}</small></li>" for t, d, a in SESGOS_APOSTADOR)
    return f"""<div class="hu" id="hu">
<p class="hu-sub" style="margin-top:10px">Lo que casi nadie mide al analizar partidos: momento, presión, fatiga, entorno y sesgos. Cada factor lleva su <b>nivel de evidencia</b>; solo los respaldados por la historia pueden mover una probabilidad.</p>
{hero}{veredicto}{medicion}
<h3>Partidos</h3>
<p class="hu-sub">Todos los partidos analizados (hasta 15 días). Toca uno para ver los índices por equipo, los factores activos con su evidencia y las probabilidades. «Tensión» (0–100) = cuánta presión psicológica hay en juego; es descriptiva, no predice el resultado.</p>
<div class="hu-fbar"><input class="f-q" type="search" placeholder="Buscar equipo o liga…" aria-label="Buscar"><select class="f-lg" aria-label="Liga"></select>
<select class="f-o" aria-label="Ordenar"><option value="ko">Por fecha</option><option value="tn">Mayor tensión</option><option value="div">Mayor diferencia con el mercado</option></select>
<label class="ck"><input type="checkbox" class="f-c"> Solo con cuotas</label><label class="ck"><input type="checkbox" class="f-s"> Solo con factores activos</label></div>
<div class="cnt"></div><div class="lista"></div>
<h3>Sesgos del apostador</h3>
<p class="hu-sub">Los sesgos del mercado ya los mide y corrige Pinnacle. Los que sí puedes controlar son los tuyos:</p>
<details class="hu-note" open><summary>Siete trampas y su antídoto</summary><ul>{apostador}</ul></details>
<script id="hu-datos" type="application/json">{datos}</script>
</div>"""
