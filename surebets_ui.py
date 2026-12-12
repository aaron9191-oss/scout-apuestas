# -*- coding: utf-8 -*-
"""
Panel «Surebets» de la página: arbitraje PREMATCH de SureBet con filtros por casa, deporte, beneficio, mercado, frescura y hora,
reparto de la apuesta por pata con tu banca y tus cuotas reales, enlace directo al evento en cada casa.
En vivo NO está disponible (la fuente no lo entrega). Los datos se recargan solos cada minuto desde surebets.json
(que un proceso rápido de GitHub Actions regenera cada ~10 min).
"""
import json

CSS_SB = r"""
.sb-card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:12px 14px;margin:10px 0;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.sb-card.viejo{opacity:.62}
.sb-top{display:flex;gap:12px;align-items:flex-start;flex-wrap:wrap}
.sb-pf{background:var(--acbg);color:var(--ac);border:1px solid var(--ac);border-radius:10px;padding:4px 10px;font-weight:800;font-size:1.2rem;min-width:84px;text-align:center}
.sb-pf small{display:block;font-weight:500;font-size:.68rem;color:var(--mut)}
.sb-tit{flex:1 1 240px;min-width:0}.sb-tit b{font-size:1.02rem}.sb-sub{color:var(--mut);font-size:.84rem;margin-top:2px}
.sb-chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.sb-chip{font-size:.76rem;border:1px solid var(--bd);border-radius:999px;padding:1px 9px;background:var(--bg);color:var(--mut)}
.sb-chip.w{border-color:var(--warn);color:var(--warn);background:var(--warnbg)}.sb-chip.g{border-color:var(--ac);color:var(--ac);background:var(--acbg)}
.sb-legs{width:100%;border-collapse:collapse;margin-top:10px;font-size:.9rem}
.sb-legs th{font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);text-align:left;padding:3px 6px;font-weight:700}
.sb-legs td{padding:6px;border-top:1px solid var(--bd);vertical-align:middle}.sb-legs td.n,.sb-legs th.n{text-align:right;white-space:nowrap}
.sb-legs input{width:78px;text-align:right;background:var(--bg);color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:4px 6px;font:inherit}
.sb-res{margin-top:8px;font-weight:700}.sb-res.no{color:var(--warn)}.sb-res small{font-weight:400;color:var(--mut)}
.sb-nota{color:var(--mut);font-size:.82rem;margin:4px 0 0}
@media(max-width:620px){.sb-legs .mk{display:none}.sb-legs input{width:64px}}
"""

JS_SB = r"""
(function(){
'use strict';
var node=document.getElementById('sb-datos'); if(!node) return;
var D; try{D=JSON.parse(node.textContent);}catch(e){return;}
function $(s,r){return (r||document).querySelector(s);} function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function lsGet(k,d){try{var v=localStorage.getItem(k);return v?JSON.parse(v):d;}catch(e){return d;}}
function lsSet(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
function norm(s){return String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
function f1(x){return (Math.round(x*10)/10).toFixed(1).replace('.',',');} function f2(x){return (Math.round(x*100)/100).toFixed(2).replace('.',',');}
var ICON={Football:'⚽',Basketball:'🏀',Tennis:'🎾',Hockey:'🏒',Volleyball:'🏐',Handball:'🤾',TableTennis:'🏓',AmericanFootball:'🏈'};
var DEF={casas:null,modo:'todas',deps:null,pmin:0,patas:'',cat:'todos',simple:0,noesp:0,fresh:0,vent:0,q:'',orden:'profit'};
var S=Object.assign({},DEF,lsGet('scout.sb.estado',{}));
var BANCA=Object.assign({banca:100,moneda:'S/'},lsGet('scout.sb.banca',{}));
var PAGE=25, shown=PAGE, R=[], CAS={}, DEP={}, GEN=0, PERU=[], SHARPS=[];
var DOM=lsGet('scout.dominios',{});
function guardar(){lsSet('scout.sb.estado',S);}

function destino(l){var u=l&&l.w;if(typeof u!=='string'||!/^https?:\/\//i.test(u))return '';
  var h=DOM[l.b];if(h){h=String(h).replace(/^https?:\/\//i,'').replace(/[\/?#].*$/,'').trim();
    if(/^[a-z0-9.-]+$/i.test(h)){try{var x=new URL(u);x.hostname=h;return x.toString();}catch(e){}}}
  return u;}
function casaN(b){return (CAS[b]||{n:b}).n;}
function go(l,txt,cls){var u=destino(l);return u?'<a class="'+(cls||'go')+'" href="'+esc(u)+'" target="_blank" rel="noopener noreferrer" title="Abrir el evento en '+esc(casaN(l.b))+' (otra pestaña)">'+txt+'</a>':'<span class="sb-chip" title="Esta casa no dio enlace directo">sin enlace</span>';}
function efec(o,c){return 1+(o-1)*(1-(c||0));}

function cargar(d){
  D=d;R=d.r||[];CAS=d.casas||{};DEP=d.deportes||{};GEN=d.gen||0;
  PERU=Object.keys(CAS).filter(function(c){return CAS[c].pe;});SHARPS=Object.keys(CAS).filter(function(c){return CAS[c].s;});
  R.forEach(function(r,i){r._i=i;r._h=r.i;r._age=Math.max(0,GEN-(r.s||GEN));
    r._x=norm([r.h,r.a,r.t,(DEP[r.d]||r.d)].concat(r.l.map(function(l){return casaN(l.b)+' '+l.m;})).join(' '));
    r._p=r.l.every(function(l){return l.p;});r._f=r.f||[];});
}
cargar(D);

function pasa(r,omit){
  var bs=r.l.map(function(l){return l.b;});
  if(omit!=='casas'&&S.casas){var ok=S.modo==='alguna'?bs.some(function(b){return S.casas.indexOf(b)>=0;}):bs.every(function(b){return S.casas.indexOf(b)>=0;});if(!ok)return false;}
  if(omit!=='deps'&&S.deps&&S.deps.indexOf(r.d)<0)return false;
  if(r.pf<S.pmin)return false;
  if(S.patas==='2'&&r.l.length!==2)return false; if(S.patas==='3'&&r.l.length<3)return false;
  if(S.cat==='principal'&&!r._p)return false;
  if(S.simple&&!r.ok)return false;
  if(S.noesp&&r._f.indexOf('esp')>=0)return false;
  if(S.fresh&&r._age>S.fresh*60000)return false;
  if(S.vent){var h=(r.i-Date.now())/36e5;if(h>S.vent)return false;}
  if(S.q&&r._x.indexOf(norm(S.q))<0)return false;
  return true;}
function lista(){var L=R.filter(function(r){return pasa(r);});
  L.sort(S.orden==='pronto'?function(a,b){return a.i-b.i;}:(S.orden==='fresco'?function(a,b){return a._age-b._age;}:function(a,b){return b.pf-a.pf;}));return L;}

function fecha(ms){var d=new Date(ms);return d.toLocaleString('es-PE',{weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});}
function rel(ms){var m=Math.round((ms-Date.now())/60000);if(m<0)return 'empezó';if(m<60)return 'en '+m+' min';var h=Math.floor(m/60);return h<24?'en '+h+' h '+(m%60)+' min':'en '+Math.floor(h/24)+' d '+(h%24)+' h';}
function haceMin(ms){var m=Math.max(0,Math.round((Date.now()-ms)/60000));return m<1?'hace <1 min':(m<60?'hace '+m+' min':'hace '+Math.floor(m/60)+' h '+(m%60)+' min');}

// reparto con cuotas editables: stake_i = B·(1/o_i)/Σ(1/o_j)
function calc(r,odds){var w=0,i,e=[];for(i=0;i<r.l.length;i++){e[i]=efec(odds[i],r.l[i].c);w+=1/e[i];}
  var B=BANCA.banca,ret=B/w;return {pct:(1/w-1)*100,ret:ret,gan:ret-B,st:e.map(function(x){return B*(1/x)/w;})};}
var FLAGS={comp:['Compuesta','Incluye líneas parciales o reembolsos: el reparto simple no aplica. Calcula con la calculadora de SureBet y confirma las reglas de cada casa.',1],
  esp:['Mercado especial','Corners, tarjetas, etc.: cada casa liquida con sus propias reglas (qué cuenta, anulaciones). Riesgo de que una pata se anule y la otra no.',1],
  per:['Periodos distintos','Una pata incluye prórroga y la otra no: revisa que realmente cubran todos los resultados.',1],
  nom:['Nombres distintos','Las casas escriben distinto el nombre del equipo: confirma que es el mismo partido.',1]};
function chips(r){var h='';r._f.forEach(function(f){if(FLAGS[f])h+='<span class="sb-chip w" title="'+esc(FLAGS[f][1])+'">⚠ '+FLAGS[f][0]+'</span>';});
  var mine=PERU.length&&r.l.every(function(l){return PERU.indexOf(l.b)>=0;});if(mine)h+='<span class="sb-chip g" title="Todas las patas están en casas de Perú o Jokerbet">🇵🇪 tus casas</span>';
  var sh=r.l.some(function(l){return CAS[l.b]&&CAS[l.b].s;});if(sh)h+='<span class="sb-chip" title="Alguna pata está en una casa sharp (Pinnacle, Betfair, Asian…), que suele limitar rápido o cambiar la cuota">★ casa sharp</span>';
  r.l.forEach(function(l){if(l.lm)h+='<span class="sb-chip" title="Límite máximo de apuesta informado por la casa">límite '+esc(casaN(l.b))+' '+l.lm+' '+esc(l.mo)+'</span>';});
  return h;}
function legsHTML(r){var odds=r.l.map(function(l){return l.o;}),k=calc(r,odds);
  var rows=r.l.map(function(l,j){
    var nt=CAS[l.b]&&CAS[l.b].nt?' <span class="sb-chip" title="'+esc(CAS[l.b].nt)+'">ℹ</span>':'';
    return '<tr><td><b>'+esc(casaN(l.b))+'</b> '+go(l,'↗','go ic')+nt+'</td><td class="mk">'+esc(l.m)+(l.n&&l.n!==(r.h+' – '+r.a)?'<br><small class="sb-nota">'+esc(l.n)+'</small>':'')+'</td>'
     +'<td class="n"><input type="text" inputmode="decimal" class="sb-o" data-j="'+j+'" value="'+f2(l.o).replace(',','.')+'" aria-label="Tu cuota en '+esc(casaN(l.b))+'"></td>'
     +'<td class="n sb-st" data-j="'+j+'">'+(r.ok?BANCA.moneda+' '+k.st[j].toFixed(2):'—')+'</td></tr>';}).join('');
  return '<table class="sb-legs"><thead><tr><th>Casa</th><th class="mk">Mercado</th><th class="n">Tu cuota</th><th class="n">Apostar</th></tr></thead><tbody>'+rows+'</tbody></table>'
   +'<div class="sb-res" data-res></div>';}
function resTxt(r,k){if(!r.ok)return {t:'Compuesta: el beneficio ('+f2(r.pf)+' %) lo calcula SureBet con reembolsos parciales; no reparto la apuesta aquí.',c:''};
  if(k.pct<=0)return {t:'Con tus cuotas ya no hay surebet ('+f2(k.pct)+' %). No la juegues.',c:'no'};
  return {t:'Beneficio garantizado '+f2(k.pct)+' %: apostando '+BANCA.moneda+' '+BANCA.banca+' recuperas '+BANCA.moneda+' '+k.ret.toFixed(2)+' (ganancia '+BANCA.moneda+' '+k.gan.toFixed(2)+').',c:''};}
function cardHTML(r){var viejo=r._age>30*60000;
  return '<article class="sb-card'+(viejo?' viejo':'')+'" data-i="'+r._i+'"><div class="sb-top"><div class="sb-pf">+'+f2(r.pf)+'%<small>beneficio</small></div>'
   +'<div class="sb-tit"><b>'+esc(r.h)+' – '+esc(r.a)+'</b><div class="sb-sub">'+(ICON[r.d]||'')+' '+esc(r.t)+' · '+esc(fecha(r.i))+' · '+rel(r.i)+' · lectura '+haceMin(GEN-r._age)+'</div>'
   +'<div class="sb-chips">'+chips(r)+'</div></div></div>'+legsHTML(r)+'</article>';}

function chipsCasas(){var cnt={},cnt2={};R.forEach(function(r){if(!pasa(r,'casas'))return;var seen={};r.l.forEach(function(l){seen[l.b]=1;});Object.keys(seen).forEach(function(b){cnt[b]=(cnt[b]||0)+1;});});
  var ids=Object.keys(CAS).sort(function(a,b){return (cnt[b]||0)-(cnt[a]||0)||casaN(a).localeCompare(casaN(b));});
  var pres='<button type="button" class="pre'+(S.casas&&PERU.length&&S.casas.length===PERU.length&&PERU.every(function(c){return S.casas.indexOf(c)>=0;})?' on':'')+'" data-pre="peru" title="Apuesta Total, Bet4, BetWarrior, Rushbet y Jokerbet">🇵🇪 Perú + Jokerbet</button>'
   +'<button type="button" class="pre" data-pre="mis">Mis casas</button><button type="button" class="pre'+(!S.casas?' on':'')+'" data-pre="todas">Todas</button>';
  return pres+ids.map(function(b){var on=S.casas&&S.casas.indexOf(b)>=0,n=cnt[b]||0;
    return '<button type="button" data-b="'+esc(b)+'" class="'+(on?'on':'')+(n?'':' off')+'">'+esc(casaN(b))+(CAS[b].s?' ★':'')+' <i>'+n+'</i></button>';}).join('');}
function chipsDeps(){var cnt={};R.forEach(function(r){if(pasa(r,'deps'))cnt[r.d]=(cnt[r.d]||0)+1;});
  return Object.keys(DEP).sort(function(a,b){return (cnt[b]||0)-(cnt[a]||0);}).map(function(d){var on=S.deps&&S.deps.indexOf(d)>=0;
    return '<button type="button" data-d="'+esc(d)+'" class="'+(on?'on':'')+((cnt[d]||0)?'':' off')+'">'+(ICON[d]||'')+' '+esc(DEP[d])+' <i>'+(cnt[d]||0)+'</i></button>';}).join('');}

function hero(L){var best=L.length?L[0].pf:0;if(S.orden!=='profit'&&L.length)best=Math.max.apply(null,L.map(function(r){return r.pf;}));
  var mine=R.filter(function(r){return PERU.length&&r.l.every(function(l){return PERU.indexOf(l.b)>=0;});}).length;
  $('#sb-hero').innerHTML='<div class="vb-stat hi"><span>Surebets que cumplen</span><strong>'+L.length+'</strong><small>de '+R.length+' en total</small></div>'
   +'<div class="vb-stat"><span>Mejor beneficio</span><strong>'+(L.length?f2(best)+'%':'—')+'</strong></div>'
   +'<div class="vb-stat"><span>Con solo tus casas</span><strong>'+mine+'</strong><small>Perú + Jokerbet</small></div>'
   +'<div class="vb-stat"><span>Datos</span><strong id="sb-edad">'+haceMin(GEN).replace('hace ','')+'</strong><small>se recargan solos cada minuto</small></div>';}
function nFiltros(){var n=0;if(S.casas)n++;if(S.deps)n++;if(S.pmin>0)n++;if(S.patas)n++;if(S.cat!=='todos')n++;if(S.simple)n++;if(S.noesp)n++;if(S.fresh)n++;if(S.vent)n++;if(S.q)n++;return n;}

function render(){
  var L=lista();hero(L);
  var nf=nFiltros(),b=$('#sb-nf');b.style.display=nf?'':'none';b.textContent=nf;
  $('#sb-casas').innerHTML=chipsCasas();$('#sb-deps').innerHTML=chipsDeps();
  $('#sb-cnt').textContent=L.length+' surebets que cumplen tus filtros'+(L.length>shown?' · mostrando '+shown:'');
  $('#sb-fresh').textContent='Datos '+haceMin(GEN)+(Date.now()-GEN>30*60000?' · probablemente caducados':'');
  $('#sb-lista').innerHTML=L.length?L.slice(0,shown).map(cardHTML).join('')
    :'<div class="card vacio"><h3>Ninguna surebet cumple estos filtros</h3><p>'+(R.length?'Prueba a quitar filtros (botón «Restablecer») o a elegir «alguna pata» en vez de «todas las patas» en las casas.':'La fuente no devolvió surebets en esta lectura. Es normal: aparecen y desaparecen en minutos.')+'</p></div>';
  $('#sb-mas').style.display=L.length>shown?'':'none';
  $$('#sb-lista .sb-card').forEach(function(a){fill(a);});
  $$('#sb-modo button').forEach(function(x){x.classList.toggle('on',x.dataset.v===S.modo);});
  $$('#sb-cat button').forEach(function(x){x.classList.toggle('on',x.dataset.v===S.cat);});
  $$('#sb-patas button').forEach(function(x){x.classList.toggle('on',x.dataset.v===S.patas);});
}
function fill(a){var r=R[+a.dataset.i],odds=$$('.sb-o',a).map(function(i){var v=parseFloat(String(i.value).replace(',','.'));return v>1?v:r.l[+i.dataset.j].o;});
  var k=calc(r,odds);if(r.ok)$$('.sb-st',a).forEach(function(c){c.textContent=BANCA.moneda+' '+k.st[+c.dataset.j].toFixed(2);});
  var t=resTxt(r,k),e=$('[data-res]',a);e.textContent=t.t;e.className='sb-res '+t.c;}
function cambio(){shown=PAGE;guardar();render();}
function on(sel,ev,fn){var e=$(sel);if(e)e.addEventListener(ev,fn);}

function reset(){S=Object.assign({},DEF);$('#sb-q').value='';cargarUI();cambio();}
function cargarUI(){$('#sb-q').value=S.q;$('#sb-orden').value=S.orden;$('#sb-pmin').value=S.pmin;$('#sb-pminv').textContent=f1(S.pmin)+'%';
  $('#sb-fresh-s').value=S.fresh;$('#sb-vent').value=S.vent;$('#sb-simple').checked=!!S.simple;$('#sb-noesp').checked=!!S.noesp;
  $('#sb-banca').value=BANCA.banca;$('#sb-moneda').value=BANCA.moneda;}
document.addEventListener('click',function(ev){var t=ev.target;if(!t.closest||!$('#sb')||!$('#sb').contains(t))return;
  var pr=t.closest('button[data-pre]');if(pr){var p=pr.dataset.pre;
    if(p==='peru')S.casas=PERU.length?PERU.slice():null;else if(p==='todas')S.casas=null;
    else{var m=lsGet('scout.vb.miscasas',null);if(m&&m.length){S.casas=m.filter(function(x){return CAS[x];});if(!S.casas.length)S.casas=null;}else{alert('Aún no guardaste «Mis casas»: elige tus casas y pulsa «Guardar como mis casas».');return;}}
    cambio();return;}
  var bb=t.closest('#sb-casas button[data-b]');if(bb){var b=bb.dataset.b;if(!S.casas)S.casas=[b];else{var i=S.casas.indexOf(b);if(i>=0)S.casas.splice(i,1);else S.casas.push(b);if(!S.casas.length)S.casas=null;}cambio();return;}
  var bd=t.closest('#sb-deps button[data-d]');if(bd){var d=bd.dataset.d;if(!S.deps)S.deps=[d];else{var j=S.deps.indexOf(d);if(j>=0)S.deps.splice(j,1);else S.deps.push(d);if(!S.deps.length)S.deps=null;}cambio();return;}
  var sg=t.closest('.seg button');if(sg){var par=sg.parentNode.id;if(par==='sb-modo')S.modo=sg.dataset.v;else if(par==='sb-cat')S.cat=sg.dataset.v;else if(par==='sb-patas')S.patas=sg.dataset.v;cambio();return;}
});
on('#sb-q','input',function(){S.q=this.value;cambio();});
on('#sb-orden','change',function(){S.orden=this.value;cambio();});
on('#sb-pmin','input',function(){S.pmin=+this.value;$('#sb-pminv').textContent=f1(S.pmin)+'%';cambio();});
on('#sb-fresh-s','change',function(){S.fresh=+this.value;cambio();});
on('#sb-vent','change',function(){S.vent=+this.value;cambio();});
on('#sb-simple','change',function(){S.simple=this.checked?1:0;cambio();});
on('#sb-noesp','change',function(){S.noesp=this.checked?1:0;cambio();});
on('#sb-reset','click',reset);
on('#sb-mas','click',function(){shown+=PAGE;render();});
on('#sb-filtros-btn','click',function(){var p=$('#sb-fpanel'),a=!p.classList.contains('on');p.classList.toggle('on',a);lsSet('scout.sb.fabierto',a);});
on('#sb-guardar','click',function(){if(!S.casas){alert('Primero elige tus casas y luego guarda.');return;}lsSet('scout.vb.miscasas',S.casas);var b=this;b.textContent='✓ Guardadas';setTimeout(function(){b.textContent='Guardar como mis casas';},1800);});
on('#sb-banca','change',function(){var v=parseFloat(this.value);if(v>0){BANCA.banca=v;lsSet('scout.sb.banca',BANCA);render();}});
on('#sb-moneda','change',function(){BANCA.moneda=(this.value||'S/').slice(0,4);lsSet('scout.sb.banca',BANCA);render();});
document.addEventListener('input',function(ev){var t=ev.target;if(!t.classList||!t.classList.contains('sb-o'))return;fill(t.closest('.sb-card'));});
document.addEventListener('scout-dom',function(){DOM=lsGet('scout.dominios',{});render();});
if(lsGet('scout.sb.fabierto',false))$('#sb-fpanel').classList.add('on');
cargarUI();render();

// recarga automática: surebets.json lo regenera un proceso rápido cada ~10 min; la página lo consulta cada minuto
function recargar(){var p=document.getElementById('p-surebets');if(!p||!p.classList.contains('on')||document.hidden)return;
  if(!/^https?:$/.test(location.protocol))return;
  fetch('surebets.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(d){
    if(d&&d.r&&d.gen&&d.gen>GEN){cargar(d);render();}}).catch(function(){});}
setInterval(recargar,60000);
document.addEventListener('visibilitychange',function(){if(!document.hidden)recargar();});
var tabs=document.querySelector('nav.tabs');if(tabs)tabs.addEventListener('click',function(e){if(e.target.dataset&&e.target.dataset.tab==='surebets')setTimeout(recargar,50);});
setInterval(function(){var e=$('#sb-edad');if(e)e.textContent=haceMin(GEN).replace('hace ','');var f=$('#sb-fresh');if(f)f.textContent='Datos '+haceMin(GEN)+(Date.now()-GEN>30*60000?' · probablemente caducados':'');},30000);
})();
"""


def panel_html(web):
    """Cuerpo del panel «Surebets». `web` es el dict de surebets_feed.para_web() (o None)."""
    web = web or {"gen": 0, "prueba": True, "vivo": False, "casas": {}, "deportes": {}, "r": []}
    datos = json.dumps(web, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    prueba = ("<div class='aviso'><b>Modo prueba:</b> con el token público de SureBet se observan surebets de hasta ~1 % de beneficio. "
              "Un plan de pago entrega más volumen y márgenes mayores; el panel funciona igual.</div>") if web.get("prueba") else ""
    return f"""<div class="vb sbx" id="sb">
<div class="aviso" style="margin-top:12px"><b>Solo prematch.</b> El arbitraje <b>en vivo</b> no está disponible: la fuente de datos (SureBet) no lo entrega
(probé todas las opciones de su API y solo devuelve partidos que no han empezado). No muestro nada en vivo para no inventarlo.</div>
{prueba}
<div class="vb-hero" id="sb-hero"></div>
<details class="vb-note" open><summary>Léelo antes de apostar</summary><ul>
<li>Una <b>surebet</b> son dos o tres apuestas en casas distintas que, juntas, garantizan ganancia sea cual sea el resultado. Aquí te digo cuánto apostar en cada pata con tu banca; puedes escribir <b>tu cuota real</b> y se recalcula.</li>
<li><b>Duran minutos.</b> La mayoría son cuotas viejas o errores que la casa corrige. Mira «lectura hace X min»: si pasa de 10–15 min, probablemente ya no existe. Los datos se recargan solos cada minuto, pero la fuente se actualiza cada ~10 min.</li>
<li><b>Riesgos reales:</b> que una pata cambie antes de apostar la otra, límites bajos, mercados que cada casa liquida con reglas distintas (⚠ especial / periodos) y que las casas limiten cuentas que hacen arbitraje. Confirma siempre las cuotas y las reglas en cada casa.</li>
<li>«Compuesta» = incluye líneas con reembolso parcial; el beneficio lo calcula SureBet y aquí no reparto la apuesta.</li></ul></details>
<div class="vb-fbar">
  <input type="search" id="sb-q" placeholder="Buscar equipo, liga, casa o mercado…" aria-label="Buscar">
  <select id="sb-orden" aria-label="Ordenar"><option value="profit">Mayor beneficio</option><option value="pronto">Más próximas</option><option value="fresco">Más recientes</option></select>
  <button class="bt" type="button" id="sb-filtros-btn">⚙ Filtros <span class="nb" id="sb-nf" style="display:none"></span></button>
  <button class="bt" type="button" id="sb-reset">Restablecer</button>
</div>
<div class="vb-fpanel" id="sb-fpanel">
  <div class="fg"><div class="fl">Casas de apuestas <small>toca una para ver solo esa; toca más para sumar</small></div><div class="chx" id="sb-casas"></div>
    <div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:8px;align-items:center"><span class="seg" id="sb-modo"><button type="button" data-v="todas">Todas las patas en esas casas</button><button type="button" data-v="alguna">Al menos una pata</button></span>
    <button class="bt" type="button" id="sb-guardar">Guardar como mis casas</button></div></div>
  <div class="fg"><div class="fl">Deporte</div><div class="chx" id="sb-deps"></div></div>
  <div class="fg"><div class="fl">Tipo de mercado</div><span class="seg" id="sb-cat"><button type="button" data-v="todos">Todos</button><button type="button" data-v="principal">Solo principales (1X2, totales, hándicap)</button></span></div>
  <div class="fgrid">
    <div><label for="sb-pmin">Beneficio mínimo <span class="rv" id="sb-pminv">0%</span></label><input type="range" id="sb-pmin" min="0" max="10" step="0.1" value="0"></div>
    <div><label>Número de patas</label><span class="seg" id="sb-patas"><button type="button" data-v="">Todas</button><button type="button" data-v="2">2</button><button type="button" data-v="3">3 o más</button></span></div>
    <div><label for="sb-fresh-s">Lectura de la fuente</label><select id="sb-fresh-s"><option value="0">Cualquiera</option><option value="5">Menos de 5 min</option><option value="15">Menos de 15 min</option><option value="30">Menos de 30 min</option></select></div>
    <div><label for="sb-vent">Empieza en</label><select id="sb-vent"><option value="0">Cualquier momento</option><option value="3">Próximas 3 h</option><option value="12">Próximas 12 h</option><option value="24">Próximas 24 h</option><option value="72">Próximos 3 días</option></select></div>
    <div><label>Calidad del cálculo</label><label style="text-transform:none;letter-spacing:0;font-weight:500;color:var(--tx)"><input type="checkbox" id="sb-simple"> Solo con reparto simple (sin «compuestas»)</label>
      <label style="text-transform:none;letter-spacing:0;font-weight:500;color:var(--tx);margin-top:4px"><input type="checkbox" id="sb-noesp"> Ocultar mercados especiales (corners, tarjetas…)</label></div>
  </div>
</div>
<div class="vb-tool"><span class="vb-cnt" id="sb-cnt"></span><span class="chip" id="sb-fresh"></span></div>
<div id="sb-lista"></div>
<button class="bt vb-mas" type="button" id="sb-mas">Mostrar más</button>
<details class="vb-banca"><summary>Banca para repartir la apuesta</summary><div class="fgrid">
  <div><label for="sb-banca">Total a repartir entre las patas</label><input type="number" id="sb-banca" min="1" step="10"></div>
  <div><label for="sb-moneda">Moneda</label><input type="text" id="sb-moneda" maxlength="4"></div></div>
  <p class="nota">Se guarda solo en tu navegador. El reparto iguala lo que cobras sea cual sea el resultado (con comisión si la casa es un exchange). Si tu casa usa otro dominio, cámbialo en la pestaña Valuebets → «Dominio de mis casas».</p></details>
<script id="sb-datos" type="application/json">{datos}</script>
</div>"""
