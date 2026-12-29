# -*- coding: utf-8 -*-
"""
analisis_ui.py
--------------
Pestaña principal «Análisis de partidos»: una tarjeta por partido con el contexto, la psicología, el momento, la presión, la fatiga,
el entorno, las noticias y la simulación, más las probabilidades frente a la cuota. Se renderiza en el servidor (HTML estático)
y un poco de JS filtra y ordena.
"""
import cuotas_promedio
import html
import json
import re

from analisis_partido import CAT_AYUDA, CAT_ICONO, CAT_ORDEN, ETIQ, R3, etiqueta_tension

E = html.escape

TIER_TXT = {"confirmada": "Respaldo estadístico", "en_observacion": "Respaldo débil", "sin_evidencia": "El mercado ya lo descuenta",
            "sin_historial": "Contexto (no medible)"}
TIER_AYUDA = {
    "confirmada": "Medido en miles de partidos: este factor sí se asocia a resultados distintos de lo que dice el mercado.",
    "en_observacion": "Se vio algo en la historia, pero puede ser azar: se aplica solo a media fuerza.",
    "sin_evidencia": "Se midió contra Pinnacle en 19 mil partidos y el precio ya lo contenía: no aporta ventaja.",
    "sin_historial": "No hay historia con la que medirlo (noticias, técnico, bajas, clima, presión de hinchas…). Entra al ajuste a media fuerza; con el selector «Cuánto pesa el contexto» puedes subirla o quitarla.",
}
V_TXT = {"seleccion": ("✅ Selección", "ok"), "valor_fino": ("🟡 Valor fino", "warn"), "sin_valor": ("Sin valor", ""), "sin_cuotas": ("Sin cuotas", "mut")}
DIMN = (("mo", "Momento", "Forma de los últimos partidos (lo reciente pesa más)."),
        ("fa", "Frescura", "Descanso y carga de calendario."),
        ("pr", "Motivación", "Lo que se juega en la tabla."),
        ("en", "Entorno y plantel", "Localía, viaje, clima, bajas, técnico y noticias."))

CSS_AN = r"""
.an .an-intro{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0 8px}
.an .an-stat{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:10px 14px}
.an .an-stat span{display:block;color:var(--mut);font-size:.76rem}.an .an-stat strong{font-size:1.45rem;line-height:1.2}
.an .an-simple{background:var(--acbg);border:1px solid var(--ac);border-radius:12px;padding:10px 14px;margin:0 0 6px;font-size:.97rem}
.an .an-t{width:100%;border-collapse:collapse;font-size:.88rem;margin:6px 0}
.an .an-t th,.an .an-t td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--bd)}
.an .an-ul{margin:4px 0 8px 18px;padding:0;font-size:.9rem}
.an .an-cxf{margin:8px 0}.an .an-cxf select{font:inherit;padding:6px 8px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:inherit}.an .an-mp{width:64px;font:inherit;padding:4px 6px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:inherit}.an .an-mpr{display:block;font-size:.78rem;font-weight:600}.an .an-mpr.pos{color:var(--ac)}.an .an-mpr.neg{color:var(--bad)}
.an .an-nota{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:10px 14px;margin:8px 0;font-size:.92rem}
.an .an-nota summary{font-weight:600}
.an .an-leyenda{display:flex;flex-wrap:wrap;gap:8px 14px;margin:8px 0 0;font-size:.85rem;color:var(--mut)}
.an .an-bar{position:sticky;top:0;z-index:5;background:var(--bg);padding:10px 0 8px;border-bottom:1px solid var(--bd)}
.an .an-fila{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}
.an .an-fila:last-child{margin:0}
.an .an-fila input,.an .an-fila select{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:10px;padding:9px 12px;font:inherit;font-size:.95rem}
.an .an-fila input[type=search]{flex:1 1 220px;min-width:140px}
.an .an-pills{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.an .an-pills b{font-size:.78rem;color:var(--mut);font-weight:600;margin-right:2px}
.an .an-pill{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:999px;padding:6px 13px;font:inherit;font-size:.88rem;cursor:pointer}
.an .an-pill.on{background:var(--ac);border-color:var(--ac);color:#fff;font-weight:600}
.an .an-cnt{color:var(--mut);font-size:.88rem;margin:10px 0 2px}
.an details.an-c{background:var(--card);border:1px solid var(--bd);border-radius:14px;margin:10px 0;overflow:hidden}
.an details.an-c[open]{border-color:var(--ac)}
.an details.an-c>summary{list-style:none;cursor:pointer;padding:12px 16px;color:var(--tx);font-weight:400;display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1.5fr) auto;gap:12px;align-items:center}
.an details.an-c>summary::-webkit-details-marker{display:none}
.an .an-tt{font-weight:700;font-size:1.02rem;color:var(--tx)}.an .an-mt{color:var(--mut);font-size:.84rem}
.an .an-chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
.an .an-chip{font-size:.76rem;border:1px solid var(--bd);border-radius:999px;padding:1px 9px;color:var(--mut)}
.an .an-chip.pos{border-color:var(--ac);color:var(--ac)}.an .an-chip.neg{border-color:var(--bad);color:var(--bad)}
.an .an-b3{display:flex;height:10px;border-radius:6px;overflow:hidden;background:var(--bd)}.an .an-b3 i{display:block;height:100%}
.an .an-b3 .l{background:#2f7dd1}.an .an-b3 .e{background:#9aa9b6}.an .an-b3 .v{background:#d1722f}
.an .an-pl{display:flex;justify-content:space-between;font-size:.74rem;color:var(--mut);margin-top:2px}
.an .an-r{display:flex;flex-direction:column;align-items:flex-end;gap:5px}
.an .an-badge{font-size:.78rem;font-weight:700;border-radius:8px;padding:2px 10px;border:1px solid var(--bd);white-space:nowrap;color:var(--mut)}
.an .an-badge.ok{background:var(--acbg);border-color:var(--ac);color:var(--ac)}.an .an-badge.warn{background:var(--warnbg);border-color:var(--warn);color:var(--warn)}
.an .an-tn{font-size:.78rem;color:var(--mut);white-space:nowrap}.an .an-tn b{color:var(--tx)}
.an .an-body{padding:2px 16px 16px;border-top:1px solid var(--bd)}
.an .an-body h4{margin:18px 0 6px;font-size:1rem}.an .an-body h4 small{font-weight:400;color:var(--mut);font-size:.82rem;margin-left:6px}
.an .an-lect{margin:6px 0;padding:10px 14px;background:var(--acbg);border-radius:10px}
.an .an-lect p{margin:5px 0;font-size:.94rem}
.an .an-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.an .an-eq{border:1px solid var(--bd);border-radius:12px;padding:10px 14px}.an .an-eq h5{margin:0 0 8px;font-size:1rem}
.an .an-ix{display:grid;grid-template-columns:104px 1fr 36px;gap:8px;align-items:center;margin:4px 0;font-size:.83rem}
.an .an-ixb{position:relative;height:8px;background:var(--bd);border-radius:5px}.an .an-ixb i{position:absolute;top:0;height:100%;border-radius:5px}
.an .an-ixb::after{content:"";position:absolute;left:50%;top:-2px;width:1px;height:12px;background:var(--mut)}
.an .an-ix em{font-style:normal;text-align:right;font-weight:700}
.an .an-cat{margin:12px 0 2px;font-size:.84rem;font-weight:700;color:var(--mut)}
.an ul.an-fx{list-style:none;margin:0;padding:0}.an ul.an-fx li{border-top:1px solid var(--bd);padding:7px 0;font-size:.88rem}
.an ul.an-fx li:first-child{border-top:0}.an ul.an-fx small{color:var(--mut)}
.an .an-t{display:inline-block;font-size:.7rem;font-weight:700;border-radius:999px;padding:0 8px;border:1px solid var(--bd);color:var(--mut);margin-left:4px;white-space:nowrap;cursor:help}
.an .an-t.confirmada{background:var(--acbg);border-color:var(--ac);color:var(--ac)}.an .an-t.en_observacion{background:var(--warnbg);border-color:var(--warn);color:var(--warn)}
.an .an-t.sin_historial{border-style:dashed}
.an .pos{color:var(--ac)}.an .neg{color:var(--bad)}
.an table.an-tb input{width:78px;background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:5px 8px;font:inherit;font-size:.88rem}
.an tr.an-best td{background:var(--acbg)}
.an .an-mkf{border:1px solid var(--bd);border-radius:12px;padding:10px 14px;margin:8px 0}.an .an-mkf select{max-width:100%}.an .an-mkb0{align-items:center;flex-wrap:wrap;gap:8px;margin-top:8px}
.an .an-mkp0{margin:8px 0 2px}.an .an-gr{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0}.an .an-gr>b{min-width:78px;font-size:.78rem;color:var(--mut);text-transform:uppercase;letter-spacing:.03em}.an .an-mkh1{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;justify-content:space-between}.an .an-seg{font-size:.86rem;white-space:nowrap}.an details.an-adv{border:1px dashed var(--bd);border-radius:10px;padding:6px 12px;margin:8px 0}.an details.an-adv>summary{cursor:pointer;font-weight:600;font-size:.9rem;color:var(--mut)}.an .an-clr{margin-left:auto;font-weight:600}.an .an-qb{padding:5px 12px}.an .an-qb.on{box-shadow:0 0 0 2px var(--ac) inset}
.an .an-sg{border:1px solid var(--ac);border-radius:12px;padding:8px 12px;margin:8px 0;background:var(--card)}.an .an-sg .neg{color:var(--bad)}.an .an-sg .pos{color:var(--ac)}.an .an-mml{display:inline-block;font-size:.8rem;border:1px solid var(--bd);border-radius:8px;padding:1px 8px;margin-top:3px}.an .an-mml.pos{border-color:var(--ac);background:var(--acbg);color:var(--ac)}.an .an-mm{border:1px solid var(--ac);border-radius:12px;padding:8px 12px;margin:8px 0;background:var(--card)}.an .an-mm h5{margin:6px 0}.an .an-mm .neg{color:var(--bad)}.an .an-mm .pos{color:var(--ac)}.an .an-mkb1{align-items:center;flex-wrap:wrap;gap:8px;margin-top:6px}.an .an-sv,.an .an-pd,.an .an-cp,.an .an-dl,.an .an-qb,.an .an-mkf1,.an .an-mkx0,.an .an-mka{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:999px;padding:4px 12px;font:inherit;font-size:.82rem;cursor:pointer}
.an .an-qb.on,.an .an-mkf1{background:var(--acbg);border-color:var(--ac);color:var(--ac);font-weight:700}.an .an-mka{color:var(--ac);border-color:var(--ac);font-weight:700}
.an .an-mkact{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 4px;align-items:center}.an .an-mkl{display:block;font-size:.78rem}
.an details.an-mg{border:1px solid var(--bd);border-radius:10px;margin:8px 0;padding:6px 12px}.an details.an-mg>summary{cursor:pointer}
.an tr.an-mkh td{font-weight:700;color:var(--mut);padding-top:12px;background:transparent}
.an input.an-mkq{width:84px}.an .an-mkr{display:block;font-size:.78rem;margin-top:2px}.an .an-mkc{color:var(--tx)}
.an .an-mkb{margin-top:8px}
.an .an-mas{display:block;margin:14px auto;background:var(--card);color:var(--ac);border:1px solid var(--ac);border-radius:10px;padding:10px 22px;font:inherit;font-weight:600;cursor:pointer}
.an .an-vacio{text-align:center;color:var(--mut);padding:28px}
@media(max-width:720px){.an details.an-c>summary{grid-template-columns:1fr;gap:8px}.an .an-r{flex-direction:row;align-items:center;flex-wrap:wrap}
 .an .an-ix{grid-template-columns:92px 1fr 34px}}
"""

JS_AN = r"""
(function(){
'use strict';
var root=document.getElementById('an');if(!root)return;
function $(s,r){return (r||root).querySelector(s);}function $$(s,r){return Array.prototype.slice.call((r||root).querySelectorAll(s));}
function norm(s){return String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
var LAST=[],lista=$('.an-lista'),cards=$$('details.an-c',lista),PAG=30;
var S={q:'',lg:'',cu:'todo',ver:'todo',ord:'fecha',n:PAG};
function limitesHoy(){var d=new Date();d.setHours(0,0,0,0);return d.getTime();}
function pasa(c){
  if(S.lg&&c.dataset.liga!==S.lg)return false;
  if(S.q&&c.dataset.txt.indexOf(norm(S.q))<0)return false;
  var ts=+c.dataset.ts,h0=limitesHoy(),dia=864e5;
  if(S.cu==='hoy'&&!(ts>=h0&&ts<h0+dia))return false;
  if(S.cu==='manana'&&!(ts>=h0+dia&&ts<h0+2*dia))return false;
  if(S.cu==='semana'&&!(ts>=h0&&ts<h0+7*dia))return false;
  if(S.ver==='cuotas'&&c.dataset.v==='sin_cuotas')return false;
  if(S.ver==='ventaja'&&!(c.dataset.v==='seleccion'||c.dataset.v==='valor_fino'))return false;
  if(S.ver==='tension'&&+c.dataset.tn<50)return false;
  if(S.ver==='mercado'&&!mejorDe(c).valor)return false;
  if(!pasaMk(c))return false;
  return true;}
function render(){
  var L=cards.filter(pasa);
  var o=S.ord;L.sort(function(a,b){
    if(o==='tension')return b.dataset.tn-a.dataset.tn||a.dataset.ts-b.dataset.ts;
    if(o==='ventaja')return b.dataset.ev-a.dataset.ev||a.dataset.ts-b.dataset.ts;
    if(o==='contextos')return b.dataset.nc-a.dataset.nc||a.dataset.ts-b.dataset.ts;
    if(o==='evm'){var ea=mejorDe(a).mejor,eb=mejorDe(b).mejor;return (eb?eb.ev:-99)-(ea?ea.ev:-99)||a.dataset.ts-b.dataset.ts;}
    if(o==='inc'){var ia=mejorDe(a).inc[0],ib=mejorDe(b).inc[0];return (ib?ib.pr:-1)-(ia?ia.pr:-1)||a.dataset.ts-b.dataset.ts;}
    if(o==='fl'&&a._fp&&b._fp){var ma=a._fp.reduce(function(x,y){return x+y;},0)/a._fp.length,mb=b._fp.reduce(function(x,y){return x+y;},0)/b._fp.length;return mb-ma||a.dataset.ts-b.dataset.ts;}
    return a.dataset.ts-b.dataset.ts;});
  LAST=L;cards.forEach(function(c){c.style.display='none';});
  L.forEach(function(c,i){lista.appendChild(c);c.style.display=i<S.n?'':'none';if(i<S.n)mkChips(c);});
  $('.an-cnt').textContent=L.length?('Mostrando '+Math.min(S.n,L.length)+' de '+L.length+' partidos'):'';
  var mas=$('.an-mas');mas.style.display=L.length>S.n?'':'none';mas.textContent='Mostrar más ('+(L.length-S.n)+' restantes)';
  $('.an-vacio').style.display=L.length?'none':'';}
function reset(){S.n=PAG;render();}
$('.f-q').addEventListener('input',function(){S.q=this.value;reset();});
$('.f-lg').addEventListener('change',function(){S.lg=this.value;reset();});
$('.f-o').addEventListener('change',function(){S.ord=this.value;reset();});
$$('.an-pill').forEach(function(b){b.addEventListener('click',function(){
  var g=b.dataset.g;$$('.an-pill[data-g="'+g+'"]').forEach(function(x){x.classList.toggle('on',x===b);});S[g]=b.dataset.v;reset();});});
$('.an-mas').addEventListener('click',function(){S.n+=PAG;render();});
// calculadora «tu cuota»
root.addEventListener('input',function(e){var i=e.target;if(!i.classList.contains('an-tc'))return;
  var p=parseFloat(i.dataset.p),o=parseFloat(String(i.value).replace(',','.')),r=i.parentNode.querySelector('.an-res');
  if(!(o>1)){r.textContent='';r.className='an-res';return;}
  var ev=(p*o-1)*100;r.textContent=(ev>=0?'+':'')+ev.toFixed(1).replace('.',',')+' % '+(ev>=3?'· valor':(ev>0?'· mínimo':'· sin valor'));
  r.className='an-res '+(ev>0?'pos':'neg');});

// peso del contexto: recalcula probabilidades y valor de cada tarjeta con otro beta
function ajustar(cx,beta){
  var f=0.5+0.5*Math.max(0,Math.min(1,cx.c)),tope=Math.min(0.15,Math.max(0.05,0.05*beta/0.4)),b=[],s=0,i;
  for(i=0;i<3;i++){b[i]=cx.j[i]*Math.exp(beta*f*cx.cs[i]/100);s+=b[i];}
  var p=b.map(function(x){return x/s;});
  for(var it=0;it<10;it++){p=p.map(function(x,k){return Math.min(Math.max(x,cx.j[k]-tope),cx.j[k]+tope);});s=p.reduce(function(a,x){return a+x;},0);p=p.map(function(x){return Math.max(1e-6,x/s);});}
  if(cx.l!==undefined&&cx.l<0.999&&beta<=0.4001){var q=p.map(function(x,k){return Math.pow(cx.j[k],1-cx.l)*Math.pow(x,cx.l);}),t=q.reduce(function(a,x){return a+x;},0);p=q.map(function(x){return x/t;});}
  return p;}
function fm(x,d,sg){var t=(sg&&x>=0?'+':'')+x.toFixed(d);return t.replace('.',',');}
function aplicarCx(beta){
  cards.forEach(function(c){var raw=c.getAttribute('data-cx');if(!raw)return;var cx=JSON.parse(raw);
    if(c.dataset.ev0===undefined){c.dataset.ev0=c.dataset.ev;var tn=c.querySelector('.an-mj');c._tn0=tn?tn.innerHTML:null;}
    var p=ajustar(cx,beta),rows=c.querySelectorAll('.an-tb tbody tr'),best=-999,bi=0,i;
    for(i=0;i<3&&i<rows.length;i++){var ev=(p[i]*cx.q[i]-1)*100,td=rows[i].children;
      td[4].innerHTML='<b>'+fm(p[i]*100,1)+' %</b>';td[6].textContent=fm(ev,1,1)+' %';td[6].className='n '+(ev>0?'pos':'neg');
      var inp=rows[i].querySelector('.an-tc');if(inp)inp.dataset.p=p[i].toFixed(5);
      if(ev>best){best=ev;bi=i;}}
    c.dataset.ev=best;
    var tn=c.querySelector('.an-mj');
    if(tn&&c._tn0!==null){tn.innerHTML=(Math.abs(beta-0.4)<1e-9)?c._tn0:'Mejor opción con este peso: <b>'+cx.n[bi]+'</b> @ '+fm(cx.q[bi],2)+' · EV '+fm(best,1,1)+' % <i>(simulado)</i>';}});
  if(S.ord==='ventaja')render();}
$('.f-cx').addEventListener('change',function(){aplicarCx(parseFloat(this.value));});
// mi probabilidad
root.addEventListener('input',function(e){var i=e.target;if(!i.classList.contains('an-mp'))return;
  var p=parseFloat(String(i.value).replace(',','.')),q=parseFloat(i.dataset.q),r=i.parentNode.querySelector('.an-mpr');
  if(!(p>0&&p<100)){r.textContent='';r.className='an-mpr';return;}
  var ev=(p/100*q-1)*100,min=100/p;
  r.textContent=(ev>=0?'+':'')+ev.toFixed(1).replace('.',',')+' % '+(ev>=3?'· convendría':(ev>0?'· mínimo':'· no conviene'))+' · cuota mínima '+min.toFixed(2).replace('.',',');
  r.className='an-mpr '+(ev>0?'pos':'neg');});

// ===== mercados: goles/resultado, ambos anotan, córners, tarjetas, faltas, tiros, tiros a puerta (totales, por equipo, hándicaps)
var GN={goles:'Goles y resultado',corners:'Córners',tarjetas:'Tarjetas',faltas:'Faltas',tiros:'Tiros',tiros_puerta:'Tiros a puerta'};
var UN={goles:'goles',corners:'córners',tarjetas:'tarjetas',faltas:'faltas',tiros:'tiros',tiros_puerta:'tiros a puerta'};
function rango(a,b,st){var o=[],x;for(x=a;x<=b+1e-9;x+=st)o.push(Math.round(x*2)/2);return o;}
var LIN={goles:{t:rango(0.5,5.5,1),e:rango(0.5,3.5,1),h:rango(-3,3,0.5),dt:2.5,de:1.5,dh:-0.5},
 corners:{t:rango(6.5,13.5,1),e:rango(2.5,7.5,1),h:rango(-5.5,5.5,0.5),dt:9.5,de:4.5,dh:-1.5},
 tarjetas:{t:rango(2.5,7.5,1),e:rango(0.5,4.5,1),h:rango(-2.5,2.5,0.5),dt:4.5,de:2.5,dh:-0.5},
 faltas:{t:rango(18.5,32.5,1),e:rango(8.5,16.5,1),h:rango(-6,6,0.5),dt:24.5,de:12.5,dh:-0.5},
 tiros:{t:rango(18.5,32.5,1),e:rango(8.5,18.5,1),h:rango(-9,9,0.5),dt:24.5,de:12.5,dh:-2.5},
 tiros_puerta:{t:rango(5.5,12.5,1),e:rango(2.5,7.5,1),h:rango(-4,4,0.5),dt:8.5,de:4.5,dh:-1.5}};
var GEN=[['mas','t'],['menos','t'],['l_mas','e'],['l_menos','e'],['v_mas','e'],['v_menos','e'],['h_l','h'],['h_v','h']];
var GOL=[['btts_si',0],['btts_no',0],['mas','t'],['menos','t'],['w1',0],['wx',0],['w2',0],['dc_1x',0],['dc_x2',0],['dc_12',0],['dnb_1',0],['dnb_2',0],
 ['l_mas','e'],['l_menos','e'],['v_mas','e'],['v_menos','e'],['h_l','h'],['h_v','h'],['cs_l',0],['cs_v',0],['wn_l',0],['wn_v',0],['par',0],['impar',0],['bm','t']];
var RAP=[['goles','btts_si',null,'Ambos anotan: Sí','Goles'],['goles','btts_no',null,'Ambos anotan: No','Goles'],['goles','mas',2.5,'Más de 2,5','Goles'],['goles','menos',2.5,'Menos de 2,5','Goles'],
 ['goles','mas',1.5,'Más de 1,5','Goles'],['goles','mas',3.5,'Más de 3,5','Goles'],['goles','menos',3.5,'Menos de 3,5','Goles'],
 ['goles','w1',null,'Gana el local','Resultado'],['goles','w2',null,'Gana la visita','Resultado'],['goles','dc_1x',null,'Local o empate','Resultado'],['goles','dc_x2',null,'Empate o visitante','Resultado'],['goles','dc_12',null,'Hay ganador','Resultado'],['goles','cs_l',null,'Local no recibe gol','Resultado'],
 ['corners','mas',9.5,'Más de 9,5','Córners'],['corners','menos',9.5,'Menos de 9,5','Córners'],['corners','mas',10.5,'Más de 10,5','Córners'],
 ['tarjetas','mas',3.5,'Más de 3,5','Tarjetas'],['tarjetas','mas',4.5,'Más de 4,5','Tarjetas'],['tarjetas','menos',4.5,'Menos de 4,5','Tarjetas'],
 ['faltas','mas',24.5,'Más de 24,5','Faltas'],['faltas','menos',24.5,'Menos de 24,5','Faltas'],
 ['tiros','mas',24.5,'Más de 24,5','Tiros'],['tiros_puerta','mas',8.5,'Más de 8,5 a puerta','Tiros'],['tiros_puerta','menos',8.5,'Menos de 8,5 a puerta','Tiros']];
var MKQ=JSON.parse(root.getAttribute('data-mkq')||'{}');
S.fl=[];
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');}
function nl(x){return (x===null||x===undefined)?'…':String(x).replace('.',',');}
function sg(x){return (x===null||x===undefined)?'…':((x>0?'+':'')+nl(x));}
function etq(id,L,c,g){var lo=c?c.dataset.loc:'local',vi=c?c.dataset.vis:'visitante',u=UN[g],cap=function(s){return s.charAt(0).toUpperCase()+s.slice(1);};
 switch(id){
  case 'btts_si':return 'Ambos anotan: Sí';case 'btts_no':return 'Ambos anotan: No';
  case 'mas':return 'Más de '+nl(L)+' '+u;case 'menos':return 'Menos de '+nl(L)+' '+u;
  case 'l_mas':return cap(lo)+': más de '+nl(L)+' '+u;case 'l_menos':return cap(lo)+': menos de '+nl(L)+' '+u;
  case 'v_mas':return cap(vi)+': más de '+nl(L)+' '+u;case 'v_menos':return cap(vi)+': menos de '+nl(L)+' '+u;
  case 'h_l':return 'Hándicap '+lo+' '+sg(L)+' ('+u+')';case 'h_v':return 'Hándicap '+vi+' '+sg(L)+' ('+u+')';
  case 'w1':return 'Gana '+lo;case 'wx':return 'Empate';case 'w2':return 'Gana '+vi;
  case 'dc_1x':return cap(lo)+' o empate';case 'dc_x2':return 'Empate o '+vi;case 'dc_12':return 'Hay ganador (no empate)';
  case 'dnb_1':return 'Empate no apuesta: '+lo;case 'dnb_2':return 'Empate no apuesta: '+vi;
  case 'cs_l':return cap(lo)+' no recibe gol';case 'cs_v':return cap(vi)+' no recibe gol';
  case 'wn_l':return cap(lo)+' gana sin recibir gol';case 'wn_v':return cap(vi)+' gana sin recibir gol';
  case 'par':return 'Total de goles par';case 'impar':return 'Total de goles impar';
  case 'bm':return 'Ambos anotan y más de '+nl(L)+' goles';}
 return id;}
function plant(g){return g==='goles'?GOL:GEN;}
function lineas(g,k){return k==='t'?LIN[g].t:(k==='e'?LIN[g].e:LIN[g].h);}
function defL(g,k){return k==='t'?LIN[g].dt:(k==='e'?LIN[g].de:LIN[g].dh);}
function kindDe(g,id){var p=plant(g),i;for(i=0;i<p.length;i++)if(p[i][0]===id)return p[i][1];return 0;}
function lgm(x){var c=[76.18009172947146,-86.50532032941677,24.01409824083091,-1.231739572450155,0.1208650973866179e-2,-0.5395239384953e-5],y=x,t=x+5.5,s=1.000000000190015,j;t-=(x+0.5)*Math.log(t);for(j=0;j<6;j++){y+=1;s+=c[j]/y;}return -t+Math.log(2.5066282746310005*s/x);}
function nbp(mu,k,n){var p=[],i,s=0;mu=Math.max(mu,1e-6);if(k<1e-4){for(i=0;i<n;i++){p[i]=Math.exp(i*Math.log(mu)-mu-lgm(i+1));s+=p[i];}}
  else{var r=1/k,pp=r/(r+mu);for(i=0;i<n;i++){p[i]=Math.exp(lgm(i+r)-lgm(r)-lgm(i+1)+r*Math.log(pp)+i*Math.log(1-pp));s+=p[i];}}
  return p.map(function(x){return x/s;});}
function pMas(mu,k,L){var p=nbp(mu,k,100),s=0,i,f=Math.floor(L);for(i=0;i<=f&&i<p.length;i++)s+=p[i];return Math.min(1,Math.max(0,1-s));}
function erf(x){var t=1/(1+0.3275911*Math.abs(x)),y=1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-0.284496736)*t+0.254829592)*t*Math.exp(-x*x);return x>=0?y:-y;}
function phi(z){return 0.5*(1+erf(z/Math.SQRT2));}
function hc(E,sd,L){if(Math.abs(L-Math.round(L))>1e-9)return {p:phi((E+L)/sd),pp:0};var a=phi((E+L-0.5)/sd),b=phi((E+L+0.5)/sd);return {p:a,pp:Math.max(0,b-a)};}
function mkData(c){if(c._mk===undefined){var raw=c.getAttribute('data-mk');c._mk=raw?JSON.parse(raw):null;}return c._mk;}
function mat(c){if(c._m!==undefined)return c._m;var d=mkData(c),M=null,i,j,t=0;
  if(d&&d.j&&d.j.length===64){M=[];for(i=0;i<8;i++){M[i]=[];for(j=0;j<8;j++){M[i][j]=d.j[i*8+j];t+=M[i][j];}}for(i=0;i<8;i++)for(j=0;j<8;j++)M[i][j]/=t;}
  else if(d&&d.s&&d.s.goles){var a=nbp(d.s.goles[0],0,8),b=nbp(d.s.goles[1],0,8);M=[];for(i=0;i<8;i++){M[i]=[];for(j=0;j<8;j++)M[i][j]=a[i]*b[j];}}
  c._m=M;return M;}
function sm(M,f){var t=0,i,j;for(i=0;i<8;i++)for(j=0;j<8;j++)if(f(i,j))t+=M[i][j];return t;}
function calc(c,g,id,L){var d=mkData(c);if(!d||!d.s)return null;var p,pp=0,s,M;
  if(g==='goles'){M=mat(c);if(!M)return null;
    switch(id){
     case 'btts_si':p=sm(M,function(i,j){return i>0&&j>0;});break;
     case 'btts_no':p=1-sm(M,function(i,j){return i>0&&j>0;});break;
     case 'mas':p=sm(M,function(i,j){return i+j>L;});break;
     case 'menos':p=sm(M,function(i,j){return i+j<L;});break;
     case 'l_mas':p=sm(M,function(i,j){return i>L;});break;
     case 'l_menos':p=sm(M,function(i,j){return i<L;});break;
     case 'v_mas':p=sm(M,function(i,j){return j>L;});break;
     case 'v_menos':p=sm(M,function(i,j){return j<L;});break;
     case 'h_l':p=sm(M,function(i,j){return i+L>j;});pp=sm(M,function(i,j){return i+L===j;});break;
     case 'h_v':p=sm(M,function(i,j){return j+L>i;});pp=sm(M,function(i,j){return j+L===i;});break;
     case 'w1':p=sm(M,function(i,j){return i>j;});break;
     case 'wx':p=sm(M,function(i,j){return i===j;});break;
     case 'w2':p=sm(M,function(i,j){return j>i;});break;
     case 'dc_1x':p=sm(M,function(i,j){return i>=j;});break;
     case 'dc_x2':p=sm(M,function(i,j){return j>=i;});break;
     case 'dc_12':p=sm(M,function(i,j){return i!==j;});break;
     case 'dnb_1':p=sm(M,function(i,j){return i>j;});pp=sm(M,function(i,j){return i===j;});break;
     case 'dnb_2':p=sm(M,function(i,j){return j>i;});pp=sm(M,function(i,j){return i===j;});break;
     case 'cs_l':p=sm(M,function(i,j){return j===0;});break;
     case 'cs_v':p=sm(M,function(i,j){return i===0;});break;
     case 'wn_l':p=sm(M,function(i,j){return i>j&&j===0;});break;
     case 'wn_v':p=sm(M,function(i,j){return j>i&&i===0;});break;
     case 'par':p=sm(M,function(i,j){return (i+j)%2===0;});break;
     case 'impar':p=sm(M,function(i,j){return (i+j)%2===1;});break;
     case 'bm':p=sm(M,function(i,j){return i>0&&j>0&&i+j>L;});break;
     default:return null;}
    return {p:p,pp:pp};}
  s=d.s[g];if(!s)return null;var mh=s[0],ma=s[1],k=s[2],sd=s[3]||4;
  switch(id){
   case 'mas':p=pMas(mh+ma,k,L);break;case 'menos':p=1-pMas(mh+ma,k,L);break;
   case 'l_mas':p=pMas(mh,k,L);break;case 'l_menos':p=1-pMas(mh,k,L);break;
   case 'v_mas':p=pMas(ma,k,L);break;case 'v_menos':p=1-pMas(ma,k,L);break;
   case 'h_l':return hc(mh-ma,sd,L);case 'h_v':return hc(ma-mh,sd,L);
   default:return null;}
  return {p:p,pp:0};}
function pcv(r){return r.pp>0.0005?r.p/Math.max(1-r.pp,0.001):r.p;}
function pasaMk(c){if(!S.fl.length){c._fp=null;return true;}var out=[],i;
  for(i=0;i<S.fl.length;i++){var f=S.fl[i],r=calc(c,f.g,f.id,f.L);if(!r)return false;var q=pcv(r);if(q<f.min-1e-9)return false;out.push(q);}
  c._fp=out;return true;}
function mkChips(c){var el=c.querySelector('.an-mkc');if(!el)return;
  if(!S.fl.length){el.innerHTML='';return;}
  el.innerHTML=S.fl.map(function(f){var r=calc(c,f.g,f.id,f.L);if(!r)return '';var q=pcv(r);
    return '<span class="an-mkl">'+esc(etq(f.id,f.L,c,f.g))+': <b>'+fm(q*100,0)+' %</b> · justa '+fm(1/Math.max(q,0.001),2)+'</span>';}).join('');}
function cerca(lst,v,n){return lst.slice().sort(function(a,b){return Math.abs(a-v)-Math.abs(b-v);}).slice(0,n).sort(function(a,b){return a-b;});}
function filasDe(c,g){var d=mkData(c),R=[],M,i,j;
  function H(t){R.push(t);}function A(id,L){R.push([id,L===undefined?null:L]);}
  if(g==='goles'){M=mat(c);
    H('Resultado');['w1','wx','w2','dc_1x','dc_x2','dc_12','dnb_1','dnb_2'].forEach(function(x){A(x);});
    H('Ambos anotan');A('btts_si');A('btts_no');A('bm',2.5);
    H('Total de goles');[0.5,1.5,2.5,3.5,4.5].forEach(function(L){A('mas',L);A('menos',L);});
    H('Goles por equipo');[0.5,1.5,2.5].forEach(function(L){A('l_mas',L);A('l_menos',L);A('v_mas',L);A('v_menos',L);});
    H('Hándicap de goles');[-1.5,-1,-0.5,0,0.5,1,1.5].forEach(function(L){A('h_l',L);});[-1.5,-1,-0.5,0,0.5,1,1.5].forEach(function(L){A('h_v',L);});
    H('Otros');['cs_l','cs_v','wn_l','wn_v','par','impar'].forEach(function(x){A(x);});
    H('Marcadores más probables');var sc=[];for(i=0;i<8;i++)for(j=0;j<8;j++)sc.push([M[i][j],i,j]);sc.sort(function(a,b){return b[0]-a[0];});
    sc.slice(0,6).forEach(function(x){R.push(['sc',x[1],x[2],x[0]]);});return R;}
  var s=d.s[g],mu=s[0]+s[1],E=s[0]-s[1],LN=LIN[g];
  H('Total del partido');cerca(LN.t,mu,4).forEach(function(L){A('mas',L);A('menos',L);});
  H('Total por equipo');cerca(LN.e,s[0],3).forEach(function(L){A('l_mas',L);A('l_menos',L);});cerca(LN.e,s[1],3).forEach(function(L){A('v_mas',L);A('v_menos',L);});
  H('Hándicap');cerca(LN.h,-E,5).forEach(function(L){A('h_l',L);});cerca(LN.h,E,5).forEach(function(L){A('h_v',L);});
  return R;}
function refOdds(d,g,id,L){var rf=d&&d.r;if(!rf||g!=='goles')return '';
  if(rf.total&&Math.abs(rf.total.linea-L)<1e-9){if(id==='mas')return rf.total.mas;if(id==='menos')return rf.total.menos;}
  if(rf.handicap){if(id==='h_l'&&Math.abs(rf.handicap.linea_local-L)<1e-9)return rf.handicap.local;if(id==='h_v'&&Math.abs(rf.handicap.linea_local+L)<1e-9)return rf.handicap.visitante;}
  return '';}
function fila(c,g,id,L,r,nom,key,ref){var q=pcv(r),val='';try{val=localStorage.getItem('mkq|'+key)||'';}catch(e){}
  if(!val&&ref)val=String(ref).replace('.',',');
  return '<tr><td>'+esc(nom)+(r.pp>0.005?' <small class="an-mt">(devuelve '+fm(r.pp*100,0)+' %)</small>':'')+'</td><td class="n">'+fm(q*100,1)+' %</td><td class="n">'+fm(1/Math.max(q,0.001),2)+'</td>'
   +'<td><input class="an-mkq" inputmode="decimal" data-k="'+esc(key)+'" data-p="'+q.toFixed(5)+'" data-pp="'+r.pp.toFixed(5)+'" value="'+esc(val)+'" placeholder="tu cuota"><span class="an-mkr"></span></td></tr>';}
function mkTabla(c,det){if(det._ok)return;det._ok=1;var g=det.dataset.g,d=mkData(c),body=det.querySelector('.an-mgb'),h='',s=d.s[g];
  filasDe(c,g).forEach(function(it){
    if(typeof it==='string'){h+='<tr class="an-mkh"><td colspan="4">'+esc(it)+'</td></tr>';return;}
    if(it[0]==='sc'){var r0={p:it[3],pp:0};h+=fila(c,g,'sc',it[1]+'-'+it[2],r0,'Marcador '+it[1]+'-'+it[2],[c.dataset.id,g,'sc',it[1]+'-'+it[2]].join('|'),'');return;}
    var r=calc(c,g,it[0],it[1]);if(!r)return;
    h+=fila(c,g,it[0],it[1],r,etq(it[0],it[1],c,g),[c.dataset.id,g,it[0],it[1]].join('|'),refOdds(d,g,it[0],it[1]));});
  var ex=g==='goles'?(d.j?'simulación del partido (ajustada a las cuotas)':'goles esperados de la simulación, reparto de Poisson'):((s&&s[4])||'historia');
  body.innerHTML='<div class="sc"><table class="an-tb"><thead><tr><th>Opción</th><th class="n">Prob.</th><th class="n">Cuota justa</th><th>Tu cuota</th></tr></thead><tbody>'+h+'</tbody></table></div>'
   +'<p class="an-mt">Esperado: '+esc(c.dataset.loc)+' '+fm(s[0],1)+' · '+esc(c.dataset.vis)+' '+fm(s[1],1)+' · total '+fm(s[0]+s[1],1)+' ('+ex+'). Escribe la cuota de tu casa para ver el valor esperado (EV). Si una opción devuelve la apuesta en algún caso, la probabilidad mostrada es «sin devolución».</p>';
  $$('.an-mkq',body).forEach(function(i){evMk(i);});}
function mkBody(c){var box=c.querySelector('.an-mkb');if(!box||box._ok)return;box._ok=1;var d=mkData(c);
  if(!d||!d.s){box.innerHTML='';return;}
  var h='',first=S.fl.length?S.fl[0].g:'goles';
  Object.keys(GN).forEach(function(g){if(g==='goles'?!mat(c):!d.s[g])return;h+='<details class="an-mg" data-g="'+g+'"'+(g===first?' open':'')+'><summary><b>'+GN[g]+'</b></summary><div class="an-mgb"></div></details>';});
  box.innerHTML=bloqueMejor(c)+h;$$('.an-mg[open]',box).forEach(function(x){mkTabla(c,x);});}
function evMk(i){var p=parseFloat(i.dataset.p),pp=parseFloat(i.dataset.pp||0),o=parseFloat(String(i.value).replace(',','.')),r=i.parentNode.querySelector('.an-mkr');
  if(!(o>1)){r.textContent='';r.className='an-mkr';return;}
  var ev=(p*(1-pp)*o+pp-1)*100;r.textContent=(ev>=0?'+':'')+ev.toFixed(1).replace('.',',')+' % '+(ev>=40?'· ¿cuota bien escrita?':(ev>=3?'· valor':(ev>0?'· mínimo':'· sin valor')));r.className='an-mkr '+(ev>0?'pos':'neg');}
root.addEventListener('input',function(e){var i=e.target;if(!i.classList||!i.classList.contains('an-mkq'))return;evMk(i);try{localStorage.setItem('mkq|'+i.dataset.k,i.value);}catch(x){}var cc=i.closest('details.an-c');if(cc){chipMejor(cc);var mb=cc.querySelector('.an-mm');if(mb){var nb=document.createElement('div');nb.innerHTML=bloqueMejor(cc);mb.parentNode.replaceChild(nb.firstChild,mb);}panelMejor();}});
root.addEventListener('toggle',function(e){var c=e.target;if(!c||!c.classList)return;
  if(c.classList.contains('an-c')&&c.open)mkBody(c);
  if(c.classList.contains('an-mg')&&c.open){var card=c.closest('details.an-c');if(card)mkTabla(card,c);}},true);
function nota(){var seen={},t=[];S.fl.forEach(function(f){if(seen[f.g])return;seen[f.g]=1;
  if(f.g==='goles'){var gv=MKQ._goles_val,ms=gv&&gv.mercados,sb=function(k){return ms&&ms[k]?(ms[k].sesgo_pp>0?'+':'')+fm(ms[k].sesgo_pp,1)+' pp':'';};
    t.push('Goles, resultado y ambos anotan salen de la simulación del partido, ajustada a las cuotas.'+(ms?(' Probado en '+gv.n.toLocaleString('es')+' partidos con cuotas de Pinnacle (modelo simple con las mismas cuotas): sesgo de ambos anotan '+sb('ambos anotan')+', más de 1,5 '+sb('más de 1,5')+', más de 3,5 '+sb('más de 3,5')+', empate '+sb('empate')+', local gana por 2+ '+sb('local gana por 2+')+' (negativo = el modelo se queda corto). Par/impar y marcadores exactos no se pudieron validar.'):' No se pudo validar con historial.'));return;}
  var q=MKQ[f.g];if(!q)return;
  t.push(GN[f.g]+': '+(q.mejora>=3?('el total mejora '+fm(q.mejora,1)+' % al promedio de la liga'):(q.mejora>=1?('el total mejora poco ('+fm(q.mejora,1)+' %)'):'el total casi no supera al promedio de la liga'))
   +'; la diferencia entre equipos (hándicap) '+(q.dif>=10?('tiene señal real'):(q.dif>=5?'tiene señal leve':'casi no tiene señal'))+' (medido en '+q.n.toLocaleString('es')+' partidos).');});
  return t.join(' ');}
function actFl(){var box=$('.an-mkact');
  box.innerHTML=S.fl.length?(S.fl.map(function(f,i){return '<button class="an-mkf1" data-i="'+i+'" title="Quitar este filtro">'+esc(etq(f.id,f.L,null,f.g))+' · ≥ '+Math.round(f.min*100)+' % ✕</button>';}).join('')+'<button class="an-mkx0">Quitar todos</button>'):'<span class="an-mt">Aún no elegiste nada: se muestran todos los partidos.</span>';
  $('.an-mkn').textContent=S.fl.length?nota():'';var gcd=$('.an-gcd');if(gcd)gcd.style.display=S.fl.length?'':'none';
  $$('.an-qb').forEach(function(b){var r=RAP[+b.dataset.i];b.classList.toggle('on',S.fl.some(function(f){return f.g===r[0]&&f.id===r[1]&&f.L===r[2];}));});
  var fo=$('.f-o');if(S.fl.length&&S.ord!=='fl'){S.ord='fl';fo.value='fl';}else if(!S.fl.length&&S.ord==='fl'){S.ord='fecha';fo.value='fecha';}
  cards.forEach(function(c){c._mkb=0;});reset();}
function limpiarTodo(){S.q='';S.lg='';S.cu='todo';S.ver='todo';S.ord='fecha';S.fl=[];
  $('.f-q').value='';$('.f-lg').value='';$('.f-o').value='fecha';
  $$('.an-pill').forEach(function(x){x.classList.toggle('on',x.dataset.v==='todo');});actFl();}
function addFl(g,id,L,min){var i,f;for(i=0;i<S.fl.length;i++){f=S.fl[i];if(f.g===g&&f.id===id&&f.L===L){f.min=min;actFl();return;}}S.fl.push({g:g,id:id,L:L,min:min});actFl();}
function minSel(){return parseFloat($('.f-mp').value);}
function popMm(){var g=$('.f-mg').value,sel=$('.f-mm');sel.innerHTML='';plant(g).forEach(function(t){var o=document.createElement('option');o.value=t[0];o.textContent=etq(t[0],null,null,g);sel.appendChild(o);});popLn();}
function popLn(){var g=$('.f-mg').value,id=$('.f-mm').value,k=kindDe(g,id),sel=$('.f-ml');sel.innerHTML='';
  if(!k){sel.style.display='none';return;}sel.style.display='';
  lineas(g,k).forEach(function(L){var o=document.createElement('option');o.value=L;o.textContent=(k==='h'?sg(L):nl(L));sel.appendChild(o);});sel.value=defL(g,k);}
(function(){var q=$('.an-mkp0'),mg=$('.f-mg');
  var gr=[],mp={};RAP.forEach(function(r,i){if(!mp[r[4]]){mp[r[4]]=[];gr.push(r[4]);}mp[r[4]].push('<button class="an-qb" data-i="'+i+'">'+r[3]+'</button>');});
  q.innerHTML=gr.map(function(g){return '<div class="an-gr"><b>'+g+'</b>'+mp[g].join('')+'</div>';}).join('');
  Object.keys(GN).forEach(function(g){var o=document.createElement('option');o.value=g;o.textContent=GN[g];mg.appendChild(o);});popMm();
  q.addEventListener('click',function(e){var b=e.target.closest('.an-qb');if(!b)return;var r=RAP[+b.dataset.i],i,f;
    for(i=0;i<S.fl.length;i++){f=S.fl[i];if(f.g===r[0]&&f.id===r[1]&&f.L===r[2]){S.fl.splice(i,1);actFl();return;}}
    addFl(r[0],r[1],r[2],minSel());});
  mg.addEventListener('change',popMm);$('.f-mm').addEventListener('change',popLn);
  $('.an-mka').addEventListener('click',function(){var g=mg.value,id=$('.f-mm').value,k=kindDe(g,id);addFl(g,id,k?parseFloat($('.f-ml').value):null,minSel());});
  $('.f-mp').addEventListener('change',function(){if(S.fl.length){S.fl.forEach(function(f){f.min=minSel();});actFl();}});
  $('.an-clr').addEventListener('click',limpiarTodo);
  $('.an-mkact').addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;
    if(b.classList.contains('an-mkx0')){S.fl=[];actFl();return;}
    if(b.classList.contains('an-mkf1')){S.fl.splice(+b.dataset.i,1);actFl();}});})();


// ===== mejor mercado de cada partido (todos los mercados): con cuota real/escrita → EV; sin cuota → inclinación del modelo y cuota mínima
function pnv(a,b){var x=1/a,y=1/b;return x/(x+y);}
function leyenda(x){return x;}
function candCuota(c){var d=mkData(c),out=[],g,i,k,raw,o,r,rf=d&&d.r,mm=[];
  try{mm=JSON.parse(c.getAttribute('data-mm')||'[]');}catch(e){}
  mm.forEach(function(x){out.push({nom:x.n,o:x.o,p:x.p,ev:(x.p*x.o-1)*100,src:'1X2 del análisis'});});
  if(rf&&rf.total){var pm=pnv(rf.total.mas,rf.total.menos);
    out.push({nom:'Más de '+nl(rf.total.linea)+' goles',o:rf.total.mas,p:pm,ev:(pm*rf.total.mas-1)*100,src:'cuota de mercado (ESPN)'});
    out.push({nom:'Menos de '+nl(rf.total.linea)+' goles',o:rf.total.menos,p:1-pm,ev:((1-pm)*rf.total.menos-1)*100,src:'cuota de mercado (ESPN)'});}
  if(rf&&rf.handicap){var ph=pnv(rf.handicap.local,rf.handicap.visitante),L=rf.handicap.linea_local;
    out.push({nom:'Hándicap '+c.dataset.loc+' '+sg(L)+' (goles)',o:rf.handicap.local,p:ph,ev:(ph*rf.handicap.local-1)*100,src:'cuota de mercado (ESPN)'});
    out.push({nom:'Hándicap '+c.dataset.vis+' '+sg(-L)+' (goles)',o:rf.handicap.visitante,p:1-ph,ev:((1-ph)*rf.handicap.visitante-1)*100,src:'cuota de mercado (ESPN)'});}
  // cuotas que escribiste tú (usan la probabilidad del modelo)
  Object.keys(GN).forEach(function(g){if(g==='goles'?!mat(c):!(d&&d.s&&d.s[g]))return;
    filasDe(c,g).forEach(function(it){if(typeof it==='string'||it[0]==='sc')return;
      try{raw=localStorage.getItem('mkq|'+[c.dataset.id,g,it[0],it[1]].join('|'));}catch(e){raw=null;}
      o=raw?parseFloat(String(raw).replace(',','.')):NaN;if(!(o>1))return;
      r=calc(c,g,it[0],it[1]);if(!r)return;
      out.push({nom:etq(it[0],it[1],c,g),o:o,p:r.p,pp:r.pp,ev:(r.p*(1-r.pp)*o+r.pp-1)*100,src:'tu cuota · probabilidad del modelo'});});});
  inclin(c).forEach(function(x){try{raw=localStorage.getItem('mkq|'+[c.dataset.id,'sg',x.f].join('|'));}catch(e){raw=null;}
    o=raw?parseFloat(String(raw).replace(',','.')):NaN;if(!(o>1))return;
    out.push({nom:x.nom,o:o,p:x.p,pp:0,ev:(x.p*o-1)*100,src:'tu cuota · probabilidad del modelo'});});
  return out;}
function inclin(c){var o=[];try{o=JSON.parse(c.getAttribute('data-sg')||'[]');}catch(e){}return o;}
function mejorDe(c){if(c._bm!==undefined)return c._bm;var cd=[],inc=[];try{cd=candCuota(c);inc=inclin(c);}catch(e){}
  cd.sort(function(a,b){return b.ev-a.ev;});
  c._bm={cand:cd,inc:inc,valor:cd.filter(function(x){return x.ev>=3&&x.ev<=40;})[0]||null,mejor:cd[0]||null};return c._bm;}
function chipMejor(c){var el=c.querySelector('.an-mmc');if(!el)return;c._bm=undefined;var b=mejorDe(c),h='',t=b.inc[0];
  if(b.valor)h='<span class="an-mml pos">🎯 Mejor mercado: <b>'+esc(b.valor.nom)+'</b> @ '+fm(b.valor.o,2)+' · EV '+fm(b.valor.ev,1,1)+' %</span>';
  else if(t){var pr=t.precio;h='<span class="an-mml">🧭 Más se inclina: <b>'+esc(t.nom)+'</b> '+fm(t.p*100,0)+' % (liga '+fm(t.pb*100,0)+' %) · '+(pr?(pr.ev>=3?'conviene':'no conviene a '+fm(pr.o,2)):'paga ≥ '+fm(t.min,2))+'</span>';}
  el.innerHTML=h;}
function bloqueMejor(c){var b=mejorDe(c),h='<div class="an-mm"><h5>🎯 Mejor mercado de este partido</h5>';
  if(b.cand.length){h+='<table class="an-tb"><thead><tr><th>Mercado con cuota</th><th class="n">Cuota</th><th class="n">Prob.</th><th class="n">EV</th><th>Origen</th></tr></thead><tbody>'
   +b.cand.slice(0,8).map(function(x){return '<tr><td>'+esc(x.nom)+'</td><td class="n">'+fm(x.o,2)+'</td><td class="n">'+fm(x.p*100,1)+' %</td><td class="n '+(x.ev>0?'pos':'neg')+'">'+fm(x.ev,1,1)+' %</td><td class="an-mt">'+esc(x.src)+'</td></tr>';}).join('')+'</tbody></table>';
   h+=b.valor?'<p class="an-mt">Hay valor en <b>'+esc(b.valor.nom)+'</b>. Confírmalo con la cuota de tu casa.</p>':'<p class="an-mt">Ningún mercado con cuota tiene ventaja ahora. En totales y hándicap la cuota de mercado ya es la mejor estimación (el modelo no la mejora al medirlo en la historia), así que ahí no se espera ventaja.</p>';}
  else h+='<p class="an-mt">No hay cuotas automáticas de otros mercados para este partido.</p>';
  return h+'</div>';}
function panelMejor(){var box=document.getElementById('vd-mm');if(!box)return;var val=[],inc=[];
  cards.forEach(function(c){var b=mejorDe(c),t=c.querySelector('.an-tt'),mt=c.querySelector('.an-mt'),nom=t?t.textContent:'',meta=mt?mt.textContent:'';
    if(b.valor)val.push({nom:nom,meta:meta,x:b.valor});
    if(b.inc.length)inc.push({nom:nom,meta:meta,x:b.inc[0]});});
  val.sort(function(a,b){return b.x.ev-a.x.ev;});inc.sort(function(a,b){return b.x.pr-a.x.pr;});
  var h='<h3 class="vd-h">🎯 Mejor mercado de cada partido</h3>';
  if(val.length){h+='<p class="vd-sub">Mercados con cuota donde hay ventaja estimada (incluye lo que escribiste en las tablas).</p>'+val.slice(0,8).map(function(v){
    return '<div class="vd-c po"><div class="vd-top"><div><span class="vd-tipo">Mejor mercado</span><span class="vd-tt">'+esc(v.nom)+'</span></div><span class="vd-mt">'+esc(v.meta)+'</span></div><div class="vd-acc"><ul><li>Apuesta a <b>'+esc(v.x.nom)+'</b> a cuota <b>'+fm(v.x.o,2)+'</b> o más · probabilidad '+fm(v.x.p*100,0)+' % · ventaja estimada <b class="pos">'+fm(v.x.ev,1,1)+' %</b></li></ul></div><div><span class="vd-conf media">Confianza media</span> <span class="vd-mt">'+esc(v.x.src)+'</span></div></div>';}).join('');}
  else h+='<p class="vd-sub">Con las cuotas automáticas disponibles ningún mercado (1X2, total de goles ni hándicap) tiene ventaja ahora.</p>';
  if(inc.length){h+='<p class="vd-sub">Qué mercado se inclina más en cada partido (el modelo mira ambos anotan, más/menos goles, córners, tarjetas, faltas y tiros sin mirar cuotas) y si conviene con la cuota de mercado donde existe:</p><div class="tw"><table class="vd-t"><thead><tr><th>Partido</th><th>Mercado que más se inclina</th><th>Modelo / liga</th><th>¿Conviene?</th></tr></thead><tbody>'
   +inc.slice(0,14).map(function(v){var pr=v.x.precio,tx=pr?(pr.ev>=3?'<b class="pos">✅ conviene</b> a '+fm(pr.o,2)+' (EV '+fm(pr.ev,1,1)+' %)':'<b class="neg">❌ no conviene</b> a '+fm(pr.o,2)+' (EV '+fm(pr.ev,1,1)+' %)'):'paga <b>≥ '+fm(v.x.min,2)+'</b> en tu casa';
    return '<tr><td>'+esc(v.nom)+'<br><span class="vd-mt">'+esc(v.meta)+'</span></td><td>'+esc(v.x.nom)+'</td><td>'+fm(v.x.p*100,0)+' % / '+fm(v.x.pb*100,0)+' %</td><td>'+tx+'</td></tr>';}).join('')+'</tbody></table></div>';}
  box.innerHTML=h;}
// ===== filtros guardados, copiar y descargar
function presets(){try{return JSON.parse(localStorage.getItem('an_presets')||'{}');}catch(e){return {};}}
function guardaPr(o){try{localStorage.setItem('an_presets',JSON.stringify(o));}catch(e){}}
function popPr(sel){var sl=$('.f-pr'),p=presets();sl.innerHTML='<option value="">Mis filtros guardados…</option>'+Object.keys(p).map(function(k){return '<option value="'+esc(k)+'">'+esc(k)+'</option>';}).join('');if(sel)sl.value=sel;$('.an-pd').style.display=sl.value?'':'none';}
function filasLista(){return LAST.map(function(c){var tt=c.querySelector('.an-tt'),mt=c.querySelector('.an-mt'),ps=S.fl.map(function(f){var r=calc(c,f.g,f.id,f.L);return r?fm(pcv(r)*100,1)+' %':'';});
  return {txt:(tt?tt.textContent:''),meta:(mt?mt.textContent:''),ps:ps};});}
function textoLista(){var cab=S.fl.map(function(f){return etq(f.id,f.L,null,f.g)+' (≥'+Math.round(f.min*100)+' %)';}).join(' + ');
  return 'Partidos que cumplen: '+(cab||'(sin filtros de mercado)')+'\n'+filasLista().map(function(r){return '• '+r.txt+' · '+r.meta+(r.ps.length?' · '+r.ps.join(' / '):'');}).join('\n');}
function csvLista(){var q=function(x){return '"'+String(x).replace(/"/g,'""')+'"';},cab=['Partido','Liga y fecha'].concat(S.fl.map(function(f){return etq(f.id,f.L,null,f.g)+' (prob.)';}));
  return '\ufeff'+[cab.map(q).join(',')].concat(filasLista().map(function(r){return [r.txt,r.meta].concat(r.ps).map(q).join(',');})).join('\n');}
$('.an-sv').addEventListener('click',function(){if(!S.fl.length){$('.an-mkn').textContent='Añade al menos un filtro de mercado para poder guardarlo.';return;}
  var n=window.prompt('Nombre para este conjunto de filtros:');if(!n)return;var p=presets();p[n]=S.fl.map(function(f){return {g:f.g,id:f.id,L:f.L,min:f.min};});guardaPr(p);popPr(n);});
$('.f-pr').addEventListener('change',function(){var p=presets()[this.value];$('.an-pd').style.display=this.value?'':'none';if(!p)return;S.fl=p.map(function(f){return {g:f.g,id:f.id,L:f.L,min:f.min};});actFl();});
$('.an-pd').addEventListener('click',function(){var k=$('.f-pr').value;if(!k)return;var p=presets();delete p[k];guardaPr(p);popPr();});
$('.an-cp').addEventListener('click',function(){var t=textoLista(),b=this,ok=function(){var o=b.textContent;b.textContent='✓ Copiado';setTimeout(function(){b.textContent=o;},1500);};
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(ok,function(){});}else{var ta=document.createElement('textarea');ta.value=t;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');ok();}catch(e){}document.body.removeChild(ta);}});
$('.an-dl').addEventListener('click',function(){var bl=new Blob([csvLista()],{type:'text/csv;charset=utf-8'}),a=document.createElement('a');a.href=URL.createObjectURL(bl);a.download='partidos_filtrados.csv';document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);document.body.removeChild(a);},500);});
popPr();
$$('.an-sgq').forEach(function(i){try{var v=localStorage.getItem('mkq|'+i.dataset.k);if(v){i.value=v;evMk(i);}}catch(e){}});
cards.forEach(function(c){chipMejor(c);});panelMejor();
// quita separadores del texto de búsqueda y arranca
cards.forEach(function(c){c.dataset.txt=norm(c.dataset.txt);});
actFl();
})();
"""


def N(x, d=1, signo=False):
    if x is None:
        return "–"
    s = f"{x:+.{d}f}" if signo else f"{x:.{d}f}"
    return s.replace(".", ",")


def md(t):
    """Escapa y convierte **negrita** en <b>."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E(str(t)))


def _tier(t):
    return f"<span class='an-t {t}' title='{E(TIER_AYUDA.get(t, ''), quote=True)}'>{E(TIER_TXT.get(t, t))}</span>"


def _barra3(p):
    if not p:
        return "<div class='an-mt'>Sin cuotas 1X2 públicas</div>"
    tot = (p["local"] + p["empate"] + p["visitante"]) or 1
    w = {k: p[k] / tot * 100 for k in R3}
    return (f"<div class='an-b3' title='Probabilidad con contexto: local / empate / visita'><i class='l' style='width:{w['local']:.1f}%'></i><i class='e' style='width:{w['empate']:.1f}%'></i>"
            f"<i class='v' style='width:{w['visitante']:.1f}%'></i></div><div class='an-pl'><span>{N(p['local'],0)} %</span><span>{N(p['empate'],0)} %</span><span>{N(p['visitante'],0)} %</span></div>")


def _indices(i):
    out = ""
    for k, nom, ayuda in DIMN:
        v = (i or {}).get(k)
        if v is None:
            out += f"<div class='an-ix' title='{E(ayuda, quote=True)}'><span>{nom}</span><div class='an-ixb'></div><em>–</em></div>"
            continue
        w = abs(v) / 2
        left = 50 if v >= 0 else 50 - w
        col = "var(--ac)" if v >= 0 else "var(--bad)"
        out += (f"<div class='an-ix' title='{E(ayuda, quote=True)}'><span>{nom}</span><div class='an-ixb'><i style='left:{left}%;width:{w}%;background:{col}'></i></div>"
                f"<em class='{'pos' if v >= 0 else 'neg'}'>{'+' if v > 0 else ''}{v}</em></div>")
    return out


def _lista_ctx(items):
    """Contextos agrupados por categoría."""
    if not items:
        return "<p class='an-mt'>Sin factores activos para este equipo.</p>"
    out = ""
    for cat in CAT_ORDEN:
        sub = [c for c in items if c["cat"] == cat]
        if not sub:
            continue
        out += f"<div class='an-cat' title='{E(CAT_AYUDA.get(cat, ''), quote=True)}'>{CAT_ICONO.get(cat, '')} {E(cat)}</div><ul class='an-fx'>"
        for c in sub:
            signo = {1: "<span class='pos'>▲ le favorece</span>", -1: "<span class='neg'>▼ le perjudica</span>", 0: ""}[c["b"]]
            cub = " <span class='an-t sin_historial' title='La historia mide este efecto: su dato real reemplaza la intuición de esta regla y por eso no suma al puntaje.'>medido en la historia</span>" if c.get("cb") else ""
            out += (f"<li><b>{E(c['n'])}</b> {_tier(c['t'])}{cub} {signo}<br><small>{E(c['x'])}</small></li>")
        out += "</ul>"
    return out


def _tabla_prob(r):
    if not r.get("prob"):
        return "<p class='an-mt'>Este partido no tiene cuotas 1X2 públicas: no se pueden calcular probabilidades ni valor.</p>"
    ph = r.get("ph") or {}
    filas = ""
    for k, nom in (("local", f"1 · {r['local']}"), ("empate", "X · Empate"), ("visitante", f"2 · {r['visitante']}")):
        p = r["prob"][k]
        mejor = " class='an-best'" if r["mejor"] and r["mejor"]["k"] == k else ""
        phv = ph.get(k[0])
        filas += (f"<tr{mejor}><td>{E(nom)}</td><td class='n'>{N(r['cuotas'][k], 2)}</td><td class='n'>{N(p['i'])} %</td><td class='n'>{N(p['j'])} %</td>"
                  f"<td class='n'><b>{N(p['a'])} %</b></td><td class='n'>{N(phv * 100) + ' %' if phv is not None else '–'}</td>"
                  f"<td class='n {'pos' if p['ev'] > 0 else 'neg'}'>{N(p['ev'], 1, True)} %</td>"
                  f"<td class='n'><input class='an-tc' inputmode='decimal' placeholder='{N(r['cuotas'][k], 2)}' data-p='{p['a'] / 100:.5f}' aria-label='Tu cuota para {E(nom, quote=True)}'> <span class='an-res'></span></td>"
                  f"<td class='n'><input class='an-mp' inputmode='decimal' placeholder='%' data-q='{r['cuotas'][k]}' aria-label='Mi probabilidad (%) para {E(nom, quote=True)}'> <span class='an-mpr'></span></td></tr>")
    extra = ""
    if r.get("sm"):
        extra = "<p class='an-mt'>⚖ Sesgo medido del propio mercado en este rango: " + " · ".join(
            f"{ {'local': 'local', 'empate': 'empate', 'visitante': 'visita'}[s['r']] } {s['rg'][0]}–{s['rg'][1]} %: la realidad queda {N(s['d'], 1, True)} pp frente al precio (z = {s['z']}, n = {s['n']})" for s in r["sm"]) + ". Es débil y no supera el margen de la casa.</p>"
    return (f"<div class='sc'><table class='an-tb'><thead><tr><th>Resultado</th><th class='n'>Cuota</th><th class='n'>Implícita</th><th class='n'>Justa (sin margen)</th>"
            f"<th class='n'>Con contexto</th><th class='n'>Señales respaldadas</th><th class='n'>Valor (EV)</th><th class='n'>Si tu casa paga…</th><th class='n' title='Tu propia lectura: escribe qué % crees que tiene de ganar y ves si esa cuota te conviene'>Mi probabilidad</th></tr></thead><tbody>{filas}</tbody></table></div>"
            f"<p class='an-mt'>Fuente de cuotas: {E(str(r['fuente']))} · margen de la casa {N(r['ov'])} %. «Justa» = probabilidad que da el mercado sin su margen. «Con contexto» = ajuste por las 30 reglas de contexto (aún sin respaldo estadístico fuerte). "
            f"«Señales respaldadas» = mercado + solo factores con evidencia (a media fuerza). Escribe la cuota de tu casa para ver si tiene valor con la probabilidad «con contexto». O escribe <b>tu propia probabilidad</b> (por ejemplo, «creo que el United tiene 18 %») y mira si la cuota actual te conviene.</p>{extra}")


def _sim_bloque(r):
    sim = r.get("sim")
    if not sim:
        return ""
    from sitio_web import _mercados_html, _num, _sim_html  # import tardío: evita el ciclo
    if r["v"] == "seleccion":
        return _sim_html({"seleccion": r["mejor"]["k"], "simulacion": sim}) + _mercados_html({"simulacion": sim})
    pr = sim["probabilidades"]
    barras = ""
    for k in R3:
        p = pr[k]
        barras += (f"<div class='sb'><span class='sl'>{ETIQ[k]}</span><span class='sbar'><i style='width:{min(100, p['media']):.1f}%'></i>"
                   f"<u style='left:{p['p10']:.1f}%;width:{max(0.5, p['p90'] - p['p10']):.1f}%'></u></span>"
                   f"<span class='sv'>{_num(p['media'], 1)}% <small>({_num(p['p10'], 0)}–{_num(p['p90'], 0)})</small></span></div>")
    marc = "".join(f"<span class='tag'>{E(x['marcador'])} · {_num(x['pct'], 0)}%</span>" for x in sim["marcadores_probables"])
    dist = sim["distribucion_goles_pct"]
    mx = max(dist) or 1
    hist = "".join(f"<div class='hc'><i style='height:{max(3, 46 * v / mx):.0f}px' title='{v}%'></i><span>{n}</span></div>" for n, v in zip(("0", "1", "2", "3", "4", "5+"), dist))
    ge = sim["goles_esperados"]
    notas = "".join(f"<span class='tag'>{E(n)}</span>" for n in sim.get("notas_clima", []))
    s = sim["seleccion"]
    return (f"<div class='simbox'><div class='simhead'><span class='kpi'><span>Goles esperados</span><strong>{_num(ge['local'], 2)} – {_num(ge['visitante'], 2)}</strong></span>"
            f"<span class='kpi'><span>Más de 2,5 goles</span><strong>{_num(sim['over_2_5_pct'], 0)}%</strong></span><span class='kpi'><span>Ambos marcan</span><strong>{_num(sim['ambos_marcan_pct'], 0)}%</strong></span>"
            f"<span class='kpi'><span>Con expulsión</span><strong>{_num(sim['expulsion_pct'], 0)}%</strong></span></div>"
            f"<div class='sbars'>{barras}</div><div class='nota'>Barra = probabilidad media; franja = rango probable (p10–p90) según la incertidumbre de forma y contextos. "
            f"Se simularon {sim['n_simulaciones']:,} partidos en {sim['mundos']} escenarios.".replace(",", ".") + "</div>"
            f"<div class='simrow'><div><b>Marcadores más probables</b><div>{marc}</div></div><div><b>Goles totales</b><div class='hist'>{hist}</div></div></div>"
            f"<div class='simrow'><div>{notas}</div></div></div>"
            f"<p class='nota'>La mejor opción ({E(r['mejor']['etiqueta'])}) mantiene valor en el {_num(s['robustez_pct'], 0)} % de los escenarios simulados: "
            f"{'la ventaja es frágil o inexistente con estas cuotas' if s['robustez_pct'] < 50 else 'la ventaja resiste la incertidumbre del modelo'}.</p>" + _mercados_html({"simulacion": sim}))


def _noticias(nw):
    if not nw:
        return ""
    from sitio_web import ETIQ_ES, _url_segura  # import tardío
    li = ""
    for n in nw:
        txt = n.get("resumen_es") or n.get("titular") or ""
        et = "".join(f"<span class='tag'>{E(ETIQ_ES.get(t, t))}</span>" for t in n.get("etiquetas", []))
        u = _url_segura(n.get("url"))
        enlace = f"<a href='{E(u)}' target='_blank' rel='noopener noreferrer'>{E(txt)}</a>" if u else E(txt)
        li += f"<li><b>{E(str(n.get('equipo', '')))}:</b> {enlace} <span class='tag'>{E(str(n.get('fuente', '')))}</span>{et}</li>"
    return f"<h4>📰 Noticias que se leyeron <small>de todo el mundo</small></h4><ul class='news'>{li}</ul>"


def _duro(x, base, k):
    """▲/▼ de un equipo frente a la liga (más de ±12 % se marca)."""
    if not x or not base or not base.get(k) or x.get(k) is None:
        return ""
    r = (x[k] / (base[k] / 2.0)) if k in ("yc", "rc", "f") else 1.0
    return " <span class='an-chip neg'>▲ más que el promedio</span>" if r >= 1.12 else (" <span class='an-chip pos'>▼ menos que el promedio</span>" if r <= 0.88 else "")


def _fila_eq(nom, e, base):
    if not e:
        return f"<tr><td>{E(nom)}</td><td colspan='4' class='an-mt'>sin datos de disciplina todavía</td></tr>"
    return (f"<tr><td>{E(nom)}</td><td>{N(e.get('yc'), 2)}{_duro(e, base, 'yc')}</td><td>{N(e.get('rc'), 2)}</td><td>{N(e.get('f'), 1)}</td>"
            f"<td class='an-mt'>{E(str(e.get('fuente', '')))} · {e.get('n', 0)} partidos</td></tr>")


def _conducta(r):
    """Árbitro, entrenadores y disciplina de los jugadores. Cada dato lleva su fuente y sus límites (ver comportamiento.py)."""
    b = r.get("beh")
    if not b:
        return ("<h4>🟨 Árbitro, entrenadores y disciplina</h4><p class='an-mt'>Todavía no hay datos de disciplina de estos equipos. "
                "El programa los va midiendo con cada partido que termina.</p>")
    base = b.get("base")
    out = ["<h4>🟨 Árbitro, entrenadores y disciplina <small>cómo se juega y cómo se pita</small></h4>"]
    esp = b.get("esp")
    if esp:
        txt = f"Se esperan unas <b>{N(esp['yc'], 1)} amarillas</b> y unas <b>{N(esp['f'], 0)} faltas</b>"
        if base:
            txt += f" (promedio de la liga: {N(base.get('yc'), 1)} amarillas y {N(base.get('f'), 0)} faltas)"
        out.append(f"<p>{txt}. Es un cálculo con el historial de los dos equipos; sirve para entender el estilo del partido (¿cortado y áspero o fluido?).</p>")
    if b.get("h") or b.get("a"):
        out.append("<table class='an-t'><thead><tr><th>Equipo</th><th>Amarillas por partido</th><th>Rojas</th><th>Faltas</th><th>Fuente</th></tr></thead><tbody>"
                   + _fila_eq(r["local"], b.get("h"), base) + _fila_eq(r["visitante"], b.get("a"), base) + "</tbody></table>")
    arb = b.get("arb")
    pr = b.get("prueba") or {}
    if arb and arb.get("perfil"):
        p = arb["perfil"]
        out.append(f"<p><b>⚖️ Árbitro:</b> {E(arb['nombre'])} · {N(p['yc'], 1)} amarillas y {N(p['f'], 0)} faltas por partido en {p['n']} partidos; "
                   f"el local ganó el {N(p['hw'], 0)} % de ellos.</p>")
    elif arb:
        out.append(f"<p><b>⚖️ Árbitro:</b> {E(arb['nombre'])} (sin perfil histórico en nuestras fuentes).</p>")
    else:
        out.append("<p><b>⚖️ Árbitro:</b> <span class='an-mt'>ninguna fuente gratuita publica quién pitará este partido, así que no se inventa. "
                   "Se usa el promedio de la liga.</span></p>")
    if pr.get("mej_arb") is not None:
        npart = f"{int(pr.get('n') or 0):,}".replace(",", ".")
        out.append(f"<p class='an-mt'>Prueba honesta: con {npart} partidos de 8 ligas, conocer al árbitro mejora solo {N(pr['mej_arb'], 2)} % la predicción de amarillas "
                   f"(conocer a los equipos, {N(pr.get('mej_eq'), 2)} %). Los árbitros se parecen mucho entre sí: úsalo como dato de color, no como ventaja para apostar.</p>")
    ent = b.get("ent") or {}
    if ent:
        li = ""
        for lado, nom in (("h", r["local"]), ("a", r["visitante"])):
            e = ent.get(lado)
            if e and e.get("coach"):
                d = e.get("dias")
                tiempo = f" · lleva unos {d} días en el cargo" if isinstance(d, int) and d >= 0 else ""
                nuevo = " <span class='an-chip neg'>técnico nuevo: aún se está acomodando</span>" if isinstance(d, int) and 0 <= d <= 60 else ""
                li += f"<li><b>{E(nom)}:</b> {E(e['coach'])}{tiempo}{nuevo}</li>"
        if li:
            out.append(f"<p><b>🧑‍💼 Entrenadores</b> <span class='an-mt'>(según Wikidata; puede estar desactualizado)</span></p><ul class='an-ul'>{li}</ul>")
    jug = b.get("jug") or {}
    if jug:
        li = ""
        for lado, nom in (("h", r["local"]), ("a", r["visitante"])):
            for j in jug.get(lado) or []:
                aviso = " <span class='an-chip neg'>a una amarilla de la sanción</span>" if j.get("cerca") else ""
                rojas = f" · {j['rc']} roja(s)" if j.get("rc") else ""
                li += f"<li><b>{E(nom)}:</b> {E(j['n'])} · {j['yc']} amarillas{rojas}{aviso}</li>"
        if li:
            out.append(f"<p><b>🟨 Jugadores con más tarjetas</b> <span class='an-mt'>(Premier League, fuente: Fantasy Premier League)</span></p><ul class='an-ul'>{li}</ul>")
    return "".join(out)


def _simple(r):
    """«En pocas palabras»: la conclusión del partido en una o dos frases sin jerga."""
    v = r["v"]
    m = r.get("mejor")
    if v == "seleccion" and m:
        t = f"✅ <b>Hay una apuesta con ventaja:</b> {E(m['etiqueta'])} a cuota {N(m['cuota'], 2)}. Aun así, nada es seguro: apuesta poco."
    elif v == "valor_fino" and m:
        t = f"🟡 <b>Ventaja pequeña:</b> {E(m['etiqueta'])} a cuota {N(m['cuota'], 2)}. Es borderline; mejor esperar si no hay nada más."
    elif v == "sin_valor":
        t = "⚪ <b>Las cuotas están bien puestas.</b> No se ve ventaja: lo más inteligente es no apostar aquí."
    else:
        t = "⚫ <b>Sin cuotas todavía.</b> Se muestra el contexto, pero no se puede evaluar si conviene apostar."
    t += f" Tensión del partido: <b>{E(etiqueta_tension(r['tn']))}</b>."
    return f"<div class='an-simple'>{t}</div>"


def _medidas(r):
    """Señales con efecto MEDIDO en la historia que están activas en este partido (y ya mueven la probabilidad)."""
    med = r.get("med") or []
    af = r.get("af")
    nota_af = ""
    if af:
        p = af["p"]
        nota_af = (f"<p class='an-mt'>🎯 La probabilidad base mezcla la cuota de la casa con <b>{E(str(af['fuente']))}</b> ({round(af['w'] * 100)} % de peso a este mercado más afilado: "
                   f"{N(p['local'])} / {N(p['empate'])} / {N(p['visitante'])} %).</p>")
    if not med:
        return nota_af
    nom = {"local": r["local"], "visitante": r["visitante"]}
    li = ""
    for x in med:
        a, b, c = x["pp"]
        li += (f"<li><b>{E(x['n'])}</b> · {E(nom.get(x['eq'], ''))} {_tier(x['t'])}<br><small>Efecto medido (pp, ya con su peso): gana {N(a, 1, True)} · empata {N(b, 1, True)} · pierde {N(c, 1, True)}. "
               f"Es lo que se desvió la realidad del precio de Pinnacle en miles de partidos con esta misma señal.</small></li>")
    return nota_af + (f"<h4>📏 Señales medidas en la historia <small>mueven la probabilidad con su efecto real</small></h4><ul class='an-fx'>{li}</ul>")


MK_ORDEN = ("goles", "corners", "tarjetas", "faltas", "tiros", "tiros_puerta")
MK_NOM = {"goles": "Goles", "corners": "Córners", "tarjetas": "Tarjetas", "faltas": "Faltas", "tiros": "Tiros", "tiros_puerta": "Tiros a puerta"}


def _mk_attr(r):
    """Datos compactos para que el navegador calcule líneas, hándicaps y valor: {mercado: [local, visita, dispersión, sd diferencia, fuente]}."""
    mk = r.get("mk")
    if not mk or not mk.get("s"):
        return ""
    s = {k: [v["mu"][0], v["mu"][1], v.get("k") or 0.0, v.get("sd"), v.get("src", "historia")] for k, v in mk["s"].items()}
    d = {"s": s}
    if mk.get("j"):
        d["j"] = mk["j"]
    ref = mk.get("ref") or {}
    if ref:
        d["r"] = {k: ref[k] for k in ("total", "handicap") if ref.get(k)}
    return " data-mk='" + E(json.dumps(d, ensure_ascii=False, separators=(",", ":")), quote=True) + "'"


CX_NOM = {"derbi": "derbi o clásico", "fin_temporada": "final de temporada (desde el 22 de abril)", "noche": "partido de noche (desde las 19:00 UK)",
          "temprano": "partido temprano (antes de las 13:00 UK)", "entre_semana": "partido entre semana"}


def _mk_ctx(mk):
    cx = mk.get("cx") or {}
    if not cx:
        return ""
    partes = []
    for st, d in cx.items():
        for k, v in d.items():
            partes.append(f"{CX_NOM.get(k, k)}: {MK_NOM.get(st, st).lower()} {v:+.1f} %".replace(".", ","))
    return ("<p class='an-mt'>📅 <b>Ajustes de contexto aplicados</b> (medidos en la historia, ya incluidos en los esperados de arriba): " + " · ".join(partes) + ".</p>")


def _mk_oos(q):
    """Texto con la mejora fuera de muestra al añadir las cuotas del partido (si está medida)."""
    nom = {"corners": "córners", "tarjetas": "tarjetas", "faltas": "faltas", "tiros": "tiros", "tiros_puerta": "tiros a puerta"}
    t = []
    for k in ("tiros", "tiros_puerta", "corners", "tarjetas", "faltas"):
        o = (q.get(k) or {}).get("oos_reg")
        if o and o.get("mejora_pct") is not None:
            t.append(f"{nom[k]} {N(o['mejora_pct'], 1)} %")
    return (" — error medio fuera de muestra que se reduce: " + ", ".join(t)) if t else ""


def _sg_veredicto(x):
    pr = x.get("precio")
    justa = N(x["justa"], 2)
    if pr:
        ev = pr["ev"]
        base = f"cuota de Claude {justa} · el mercado paga {N(pr['o'], 2)} ({E(pr['src'])}) → EV {N(ev, 1, True)} %"
        if ev >= 3:
            return f"<b class='pos'>✅ Conviene</b> · {base}"
        if ev >= 0:
            return f"<b>≈ Marginal</b> · {base}"
        extra = f" · con la mejor cuota del mercado ({N(pr['omax'], 2)}) EV {N(pr['evmax'], 1, True)} %" if pr.get("omax", pr["o"]) > pr["o"] + 0.005 else ""
        return f"<b class='neg'>❌ No conviene</b> · {base}{extra}"
    return f"Sin cuota automática · cuota de Claude {justa}: <b>conviene si tu casa paga {N(x['min'], 2)} o más</b>"


def _pin_html(r):
    """Todos los mercados con cuota de Pinnacle frente a la probabilidad del modelo (con el contexto del partido): dónde hay valor y dónde solo se paga el margen."""
    mk = r.get("mk") or {}
    pc = mk.get("pc")
    if not pc:
        return ""
    fam = {"1x2": "1X2", "goles": "Goles", "ah": "Hándicap", "btts": "Ambos anotan", "dnb": "Sin empate", "corners": "Córners", "tarjetas": "Tarjetas"}
    filas = ""
    for x in pc[:40]:
        ev = x["ev"]
        veredicto = ("<b class='pos'>✅ Valor</b>" if ev >= 3 else ("<b>≈ Marginal</b>" if ev >= 0 else "<b class='neg'>❌ Solo margen</b>"))
        cx = f"{N(x['ctx_pp'], 1, True)} pp" if x.get("ctx_pp") is not None and abs(x["ctx_pp"]) >= 0.05 else "—"
        fia = ("medida" if x.get("t", 0) >= 5 else "débil") if x.get("t") is not None else ("el mercado + contexto" if x["f"] != "1x2" else "reglas de contexto")
        filas += (f"<tr><td class='an-mt'>{fam.get(x['f'], x['f'])}</td><td><b>{E(x['nom'])}</b></td><td class='n'><b>{N(x['o'], 2)}</b></td><td class='n'>{N(x['pn'] * 100, 1)} %</td>"
                  f"<td class='n'>{N(x['p'] * 100, 1)} %</td><td class='n'>{cx}</td><td class='n'><b>{N(x['justa'], 2)}</b></td><td class='n'><b>{N(ev, 1, True)} %</b></td><td>{veredicto}</td><td class='an-mt'>{fia}</td></tr>")
    n_val = sum(1 for x in pc if x["ev"] >= 3)
    cabecera = (f"{n_val} mercado{'s' if n_val != 1 else ''} con valor a la cuota de Pinnacle" if n_val else "ningún mercado con valor claro a la cuota de Pinnacle")
    return (f"<h4>🎯 Pinnacle contra el modelo, mercado por mercado <small>{cabecera}</small></h4>"
            f"<div class='sc'><table class='an-tb'><thead><tr><th>Mercado</th><th>Apuesta</th><th class='n'>Cuota Pinnacle</th><th class='n'>Sin margen</th><th class='n'>Modelo</th><th class='n'>Contexto</th><th class='n'>Cuota justa de Claude</th><th class='n'>EV</th><th></th><th>Base</th></tr></thead><tbody>{filas}</tbody></table></div>"
            f"<p class='an-mt'>Cómo leerlo: «Sin margen» es lo que Pinnacle cree de verdad (su cuota sin la comisión). «Modelo» parte de eso y le suma lo que el <b>contexto de este partido</b> cambia (columna Contexto). "
            f"En goles, ambos anotan y hándicaps el modelo propio no supera al mercado (medido), por eso casi todo sale «Solo margen»: lo normal es perder el margen de Pinnacle (≈ 2–3 % en 1X2 y totales). "
            f"En córners y tarjetas el modelo de los dos equipos sí aporta (se muestra su fiabilidad medida). Un «Valor» es una pista para mirar el partido con calma, no una promesa: con pocos partidos el azar domina.</p>")


def _sg_html(r):
    """Qué mercado se inclina más (sin mirar cuotas) y, donde hay cuota de mercado, si conviene."""
    mk = r.get("mk") or {}
    sg = mk.get("sg")
    if not sg:
        return ""
    top = sg[0]
    filas = ""
    for i, x in enumerate(sg):
        conf = ("medida" if x["t"] >= 5 else ("débil" if x["t"] >= 2 else "no confirmada"))
        key = f"{r['id']}|sg|{x['f']}"
        cx = ""
        if x.get("ctx_pp") is not None and abs(x["ctx_pp"]) >= 0.05:
            cx = f"<br><small class='an-mt'>contexto: {N(x['ctx_pp'], 1, True)} pp</small>"
        elif x.get("ctx_n"):
            cx = f"<br><small class='an-mt'>contexto: {E(x['ctx_n'])}</small>"
        filas += (f"<tr><td class='n'>{i + 1}</td><td><b>{E(x['nom'])}</b>{cx}<br><small class='an-mt'>{('esperado ' + N(x['mu'], 1) + ' (liga ' + N(x['mul'], 1) + ') · ') if x.get('mu') is not None else ''}{E(x['fuente'])}</small></td>"
                  f"<td class='n'>{N(x['p'] * 100, 0)} %</td><td class='n'>{N(x['pb'] * 100, 0)} %</td><td class='n'><b>{N(abs(x['dp']), 1)} pp</b></td>"
                  f"<td class='an-mt'>{conf} (×{N(x['w'], 2)})</td><td class='n'><b>{N(x['justa'], 2)}</b></td><td>{_sg_veredicto(x)}</td>"
                  f"<td><input class='an-mkq an-sgq' inputmode='decimal' data-k='{E(key, quote=True)}' data-p='{x['p']:.5f}' data-pp='0' placeholder='cuota Pinnacle'><span class='an-mkr'></span></td></tr>")
    pr_top = top.get("precio")
    if pr_top:
        concl = ("conviene a la cuota de mercado" if pr_top["ev"] >= 3 else ("es marginal a la cuota de mercado" if pr_top["ev"] >= 0 else "no conviene a la cuota de mercado: la casa ya lo cobra"))
    else:
        concl = f"no hay cuota automática: la cuota justa de Claude es {N(top['justa'], 2)}; conviene si Pinnacle o tu casa pagan {N(top['min'], 2)} o más"
    ctx_n = [c["n"] for c in (r.get("ctx") or []) if max(abs(v) for v in c["d"]) >= 0.4][:3]
    ctx_t = (f"<p class='an-mt'>Contexto del partido que ya está dentro de las cifras: {E('; '.join(ctx_n))}.</p>" if ctx_n else "")
    return (f"<h4>🧭 ¿Qué mercado conviene más? <small>el modelo mira todos los mercados sin mirar la cuota; después se compara la cuota justa de Claude con la del mercado</small></h4>"
            f"<div class='an-sg'><p><b>Mercado que más se inclina:</b> {E(top['nom'])} — el modelo lo ve en {N(top['p'] * 100, 0)} % frente a {N(top['pb'] * 100, 0)} % que es lo normal en esta liga; {concl}.</p>{ctx_t}"
            f"<div class='sc'><table class='an-tb'><thead><tr><th class='n'>#</th><th>Mercado</th><th class='n'>Modelo</th><th class='n'>Liga</th><th class='n'>Diferencia</th><th>Fiabilidad medida</th><th class='n'>Cuota justa de Claude</th><th>¿Conviene?</th><th>Tu cuota</th></tr></thead><tbody>{filas}</tbody></table></div>"
            f"<p class='an-mt'>Cómo leerlo: la <b>cuota justa de Claude</b> es 1 ÷ la probabilidad del modelo, ya con el contexto del partido (reglas de contexto sobre el 1X2, derbi, fin de temporada, hora…). Apostar tiene sentido cuando la casa paga <b>más</b> que esa cuota (con margen de +3 %). "
            f"«Diferencia» es cuánto se aleja el modelo de lo habitual de la liga, ya reducida por lo que la historia confirmó (la «fiabilidad» es la parte de esa diferencia que de verdad se cumplió en partidos que el modelo no había visto). "
            f"Donde hay cuota de mercado (más/menos 2,5) se calcula el EV; en ambos anotan, córners, tarjetas, faltas y tiros no hay cuota automática. "
            f"Importante: la línea de tu casa casi nunca es la que se muestra aquí (cada casa ajusta la línea al partido); abre la tabla de ese mercado más abajo, mira la línea de tu casa y escribe su cuota para ver el EV exacto. Las cifras de goles reflejan lo que el propio mercado ya sabe, así que ahí casi nunca hay ventaja.</p></div>")


def _mk_html(r):
    """Resumen de lo que se espera en córners, tarjetas, faltas, tiros y goles + contenedor de líneas (lo rellena el navegador)."""
    import mercados as _m
    mk = r.get("mk")
    if not mk or not mk.get("s"):
        return ("<h4>📊 Córners, tarjetas, faltas, tiros y goles</h4><p class='an-mt'>Sin estadísticas históricas para esta liga: solo hay datos de las 8 ligas de football-data "
                "(Inglaterra 1 y 2, España, Alemania, Italia, Francia, Países Bajos y Portugal).</p>")
    q = _m.calidad()
    filas = ""
    for k in MK_ORDEN:
        v = mk["s"].get(k)
        if not v:
            continue
        c = q.get(k) or {}
        m = c.get("mejora")
        tot = ("<span class='an-t confirmada'>total: +%s %%</span>" % N(m, 1) if m is not None and m >= 3 else
               ("<span class='an-t en_observacion'>total: leve +%s %%</span>" % N(m, 1) if m is not None and m >= 1 else "<span class='an-t sin_evidencia'>total: sin ventaja medida</span>"))
        d = c.get("dif")
        dif = ("<span class='an-t confirmada'>hándicap: señal %s %%</span>" % N(d, 0) if d is not None and d >= 10 else
               ("<span class='an-t en_observacion'>hándicap: leve %s %%</span>" % N(d, 0) if d is not None and d >= 5 else "<span class='an-t sin_evidencia'>hándicap: casi sin señal</span>"))
        fuente = "simulación" if v.get("src") == "simulacion" else "historia"
        filas += (f"<tr><td>{MK_NOM[k]}</td><td class='n'>{N(v['mu'][0], 1)}</td><td class='n'>{N(v['mu'][1], 1)}</td><td class='n'><b>{N(v['mu'][0] + v['mu'][1], 1)}</b></td>"
                  f"<td>{tot} {dif}</td><td class='an-mt'>{fuente}</td></tr>")
    return (f"<h4>📊 Córners, tarjetas, faltas, tiros y goles <small>esperado para este partido · abajo, todas las líneas con su cuota justa</small></h4>"
            f"<div class='sc'><table class='an-tb'><thead><tr><th>Mercado</th><th class='n'>{E(r['local'])}</th><th class='n'>{E(r['visitante'])}</th><th class='n'>Total</th><th>Precisión medida</th><th>Base</th></tr></thead><tbody>{filas}</tbody></table></div>"
            f"{_mk_ctx(mk)}<div class='an-mkb'></div>"
            f"<p class='an-mt'>Cómo se calcula: media de la liga × cuánto genera el equipo × cuánto concede el rival (últimos partidos pesan más), calibrado con la historia. "
            f"Los goles salen de la simulación del partido (ya ajustada a las cuotas). En córners, tarjetas, faltas y tiros, además, se usan los goles esperados que implican las cuotas 1X2 y de más/menos 2,5 "
            f"(un partido que el mercado ve de goles o con favorito claro tiene más tiros y córners){_mk_oos(q)}. No son predicciones de apuesta: sirven para comparar con la cuota de tu casa.</p>")


def _tarjeta(r, ts_ms):
    v = r["v"]
    vt, vc = V_TXT[v]
    ev_best = r["mejor"]["ev"] if r["mejor"] else -999
    ctx_fuertes = [c for c in r["ctx"] if max(abs(x) for x in c["d"]) >= 0.4][:3]
    chips = "".join(f"<span class='an-chip {'pos' if c['b'] > 0 else ('neg' if c['b'] < 0 else '')}' title='{E(c['eq'], quote=True)}'>{'▲' if c['b'] > 0 else ('▼' if c['b'] < 0 else '•')} {E(c['n'])}</span>" for c in ctx_fuertes)
    pa = {k: r["prob"][k]["a"] for k in R3} if r.get("prob") else None
    mejor_txt = ""
    if r["mejor"] and v != "sin_cuotas":
        mejor_txt = f"<span class='an-tn an-mj'>Mejor opción: <b>{E(r['mejor']['etiqueta'])}</b> @ {N(r['mejor']['cuota'], 2)} · EV {N(r['mejor']['ev'], 1, True)} %</span>"
    txt = f"{r['local']} {r['visitante']} {r['liga']}".lower()
    ix = r.get("ix") or {}
    n_ctx = len(r["ctx"])
    lado_l = [c for c in r["ctx"] if c["lado"] == "local"]
    lado_v = [c for c in r["ctx"] if c["lado"] == "visitante"]
    lado_p = [c for c in r["ctx"] if c["lado"] not in ("local", "visitante")]
    fo = r.get("fo") or {}
    lect = "".join(f"<p>{md(t)}</p>" for t in r["lectura"])
    por = ""
    if r.get("por_que"):
        por = "<h4>¿Por qué fue elegido?</h4><div class='por'>" + "".join(f"<p>{E(l)}</p>" for l in r["por_que"].split("\n") if l.strip()) + f"</div><p><b>Alternativa conservadora:</b> {E(r.get('alt', ''))}</p>"
    motivo = ""
    if v in ("valor_fino", "sin_valor") and r.get("motivo"):
        motivo = f"<details><summary>Por qué no es una «selección»</summary><p class='an-mt'>{E(str(r['motivo']))}</p></details>"
    equipos = (f"<div class='an-cols'><div class='an-eq'><h5>🏠 {E(r['local'])} <small class='an-mt'>forma: {E(fo.get('l') or '–')}</small></h5>{_indices(ix.get('l'))}{_lista_ctx(lado_l)}</div>"
               f"<div class='an-eq'><h5>✈ {E(r['visitante'])} <small class='an-mt'>forma: {E(fo.get('v') or '–')}</small></h5>{_indices(ix.get('v'))}{_lista_ctx(lado_v)}</div></div>")
    partido = f"<h5 style='margin:14px 0 0'>🤝 Del partido (los dos equipos)</h5>{_lista_ctx(lado_p)}" if lado_p else ""
    est = f" · {E(r['estadio'])}" if r.get("estadio") else ""
    cx = ""
    if r.get("prob") and r.get("cs"):
        cx = json.dumps({"j": [r["prob"][k].get("jb", r["prob"][k]["j"]) / 100 for k in R3], "q": [r["cuotas"][k] for k in R3], "cs": [float(r["cs"].get(k, 0)) for k in R3],
                         "c": (r.get("comp") or 0) / 100, "l": r.get("lam", 1.0), "n": [f"1 · {r['local']}", "X · Empate", f"2 · {r['visitante']}"]},
                        ensure_ascii=False, separators=(",", ":"))
        cx = f" data-cx='{E(cx, quote=True)}'"
    sgd = ""
    if (r.get("mk") or {}).get("sg"):
        sgd = " data-sg='" + E(json.dumps(r["mk"]["sg"][:6], ensure_ascii=False, separators=(",", ":")), quote=True) + "'"
    mm = ""
    if r.get("prob") and r.get("cuotas"):
        lst = [{"n": {"local": f"Gana {r['local']} (1X2)", "empate": "Empate (1X2)", "visitante": f"Gana {r['visitante']} (1X2)"}[k],
                "o": r["cuotas"][k], "p": round(r["prob"][k]["a"] / 100, 4)} for k in R3]
        mm = " data-mm='" + E(json.dumps(lst, ensure_ascii=False, separators=(",", ":")), quote=True) + "'"
    return f"""<details class="an-c"{cx}{mm}{sgd} {_mk_attr(r)} data-id="{E(str(r['id']), quote=True)}" data-loc="{E(r['local'], quote=True)}" data-vis="{E(r['visitante'], quote=True)}" data-liga="{E(r['liga'], quote=True)}" data-ts="{ts_ms}" data-v="{v}" data-tn="{r['tn']}" data-ev="{ev_best}" data-nc="{n_ctx}" data-txt="{E(txt, quote=True)}">
<summary><div><div class="an-tt">{E(r['local'])} – {E(r['visitante'])}</div><div class="an-mt">{E(r['liga'])} · {E(r['fecha'])}{est}</div><div class="an-chips">{chips}</div></div>
<div>{_barra3(pa)}</div><div class="an-r"><span class="an-badge {vc}">{vt}</span><span class="an-tn">Tensión: <b>{etiqueta_tension(r['tn'])}</b> ({r['tn']})</span>{mejor_txt}<span class="an-tn an-mkc"></span><span class="an-tn an-mmc"></span></div></summary>
<div class="an-body">
{_simple(r)}
<h4>📝 Lectura del partido</h4><div class="an-lect">{lect}</div>{motivo}
<h4>🧠 Contexto y psicología <small>+100 = muy favorable · −100 = muy desfavorable · son descriptivos, no probabilidades</small></h4>{equipos}{partido}
{_medidas(r)}{_sg_html(r)}{_pin_html(r)}{cuotas_promedio.tabla_html(r)}{_mk_html(r)}<h4>📈 Cuotas y probabilidades</h4>{_tabla_prob(r)}
{por}
<h4>🎲 Simulación del partido</h4>{_sim_bloque(r) or "<p class='an-mt'>Sin cuotas no se simula este partido.</p>"}
{_conducta(r)}
{_noticias(r.get('nw'))}
<p class="an-mt" style="margin-top:12px">Datos disponibles para este análisis: {r['comp']} %.</p>
</div></details>"""


def panel_html(registros, meta_txt=""):
    """`registros`: lista de construir_analisis(). Devuelve el HTML del panel (ya con filtros)."""
    from datetime import datetime
    n = len(registros)
    if not n:
        return ("<div class='an' id='an'><div class='card vacio'><h2>Sin partidos analizados en esta actualización</h2>"
                "<p>Las fuentes no respondieron. La próxima actualización lo reintenta sola.</p></div></div>")
    con_cuotas = sum(1 for r in registros if r["v"] != "sin_cuotas")
    con_ventaja = sum(1 for r in registros if r["v"] in ("seleccion", "valor_fino"))
    alta = sum(1 for r in registros if r["tn"] >= 50)
    ligas = {}
    for r in registros:
        ligas[r["liga"]] = ligas.get(r["liga"], 0) + 1
    opciones = "".join(f"<option value='{E(l, quote=True)}'>{E(l)} ({c})</option>" for l, c in sorted(ligas.items()))

    def ts(r):
        try:
            return int(datetime.fromisoformat(str(r["ko"]).replace("Z", "+00:00")).timestamp() * 1000)
        except Exception:  # noqa: BLE001
            return 0
    tarjetas = "".join(_tarjeta(r, ts(r)) for r in sorted(registros, key=ts))
    leyenda = "".join(f"<span>{_tier(t)}</span>" for t in ("confirmada", "en_observacion", "sin_evidencia", "sin_historial"))
    import mercados as _mk
    mkq = E(json.dumps(_mk.calidad(), ensure_ascii=False, separators=(",", ":")), quote=True)
    return f"""<div class="an" id="an" data-mkq="{mkq}">
<div class="an-intro">
<div class="an-stat"><span>Partidos analizados</span><strong>{n}</strong></div>
<div class="an-stat"><span>Con cuotas 1X2</span><strong>{con_cuotas}</strong></div>
<div class="an-stat"><span>Con alguna ventaja</span><strong>{con_ventaja}</strong></div>
<div class="an-stat"><span>Tensión alta</span><strong>{alta}</strong></div></div>
<details class="an-nota"><summary>¿Cómo leer esta pantalla? (30 segundos)</summary>
<p>Cada tarjeta es un partido. <b>Tócala para abrirla</b> y verás: una lectura en palabras sencillas, el contexto y la psicología de cada equipo (momento, fatiga, presión, entorno, noticias), las probabilidades frente a la cuota y una simulación del partido.</p>
<p>El análisis de contexto <b>describe</b> el partido. Solo se marca <b>✅ Selección</b> o <b>🟡 Valor fino</b> cuando, además, la cuota deja una ventaja. Que casi todos digan «Sin valor» es normal: las casas ya cobran la mayor parte de lo que se ve desde afuera.</p>
<p>Cada factor lleva una etiqueta con su <b>nivel de evidencia</b> (medida en 19 mil partidos reales contra Pinnacle):</p>
<div class="an-leyenda">{leyenda}</div></details>
<details class="an-nota"><summary>Palabras que se usan (glosario)</summary>
<p><b>Cuota:</b> lo que paga la casa por cada 1 que apuestas (2,00 devuelve el doble si aciertas). <b>EV (valor esperado):</b> cuánto ganarías en promedio por cada 100 apostados si nuestras probabilidades fueran correctas; positivo = ventaja. <b>Ventaja o edge:</b> cuánto más probable creemos que es un resultado que lo que dice la cuota. <b>Tensión:</b> qué tanta presión emocional hay en el partido (descenso, título, clásico…). <b>Evidencia:</b> si ese factor ya demostró funcionar en partidos pasados reales o solo es una idea razonable. <b>Simulación:</b> el partido jugado miles de veces en computadora para ver qué tan firme es la conclusión.</p></details>
<div class="an-bar">
<div class="an-fila"><input class="f-q" type="search" placeholder="Buscar equipo o liga…" aria-label="Buscar"><select class="f-lg" aria-label="Liga"><option value="">Todas las ligas</option>{opciones}</select>
<select class="f-o" aria-label="Ordenar"><option value="fecha">Ordenar: más próximos</option><option value="tension">Ordenar: mayor tensión</option><option value="ventaja">Ordenar: mejor valor</option><option value="contextos">Ordenar: más contextos</option><option value="evm">Ordenar: mejor mercado con cuota (EV)</option><option value="inc">Ordenar: mercado que más se inclina</option><option value="fl">Ordenar: mayor probabilidad de mis filtros</option></select></div>
<div class="an-fila"><div class="an-pills"><b>Cuándo</b><button class="an-pill on" data-g="cu" data-v="todo">Todos</button><button class="an-pill" data-g="cu" data-v="hoy">Hoy</button><button class="an-pill" data-g="cu" data-v="manana">Mañana</button><button class="an-pill" data-g="cu" data-v="semana">7 días</button></div>
<div class="an-pills"><b>Ver</b><button class="an-pill on" data-g="ver" data-v="todo">Todos</button><button class="an-pill" data-g="ver" data-v="cuotas">Con cuotas</button><button class="an-pill" data-g="ver" data-v="ventaja">Con ventaja (1X2)</button><button class="an-pill" data-g="ver" data-v="mercado">Mercado que conviene</button><button class="an-pill" data-g="ver" data-v="tension">Tensión alta</button></div><button class="an-clr" title="Quitar todos los filtros">↺ Limpiar todo</button></div>
</div>
<div class="an-mkf">
<div class="an-mkh1"><b>🎯 ¿Qué quieres encontrar?</b> <span class="an-mt">Toca lo que buscas; puedes juntar varios (el partido debe cumplirlos todos).</span>
<label class="an-seg">Seguridad mínima <select class="f-mp" aria-label="Probabilidad mínima"><option value="0.5">50 %</option><option value="0.55">55 %</option><option value="0.6" selected>60 %</option><option value="0.65">65 %</option><option value="0.7">70 %</option><option value="0.75">75 %</option><option value="0.8">80 %</option><option value="0.9">90 %</option></select></label></div>
<div class="an-mkp0"></div>
<div class="an-mkact"></div>
<details class="an-adv"><summary>🛠 Armar un filtro a medida (cualquier mercado y línea)</summary>
<div class="an-fila an-mkb0"><select class="f-mg" aria-label="Tipo de mercado"></select><select class="f-mm" aria-label="Opción"></select><select class="f-ml" aria-label="Línea"></select>
<button class="an-mka">＋ Añadir filtro</button></div></details>
<details class="an-adv an-gcd"><summary>💾 Guardar estos filtros, copiar o descargar la lista</summary>
<div class="an-fila an-mkb1"><button class="an-sv">💾 Guardar estos filtros</button><select class="f-pr" aria-label="Mis filtros guardados"></select><button class="an-pd" style="display:none">Borrar este guardado</button>
<span class="an-mt">|</span><button class="an-cp">📋 Copiar la lista</button><button class="an-dl">⬇ Descargar CSV</button></div></details>
<div class="an-mkn an-mt"></div></div>
<details class="an-adv"><summary>🧠 Ajuste avanzado: cuánto pesa el contexto</summary><div class="an-fila an-cxf"><label><b>🧠 Cuánto pesa el contexto</b> <select class="f-cx" aria-label="Peso del contexto">
<option value="0">Nada: solo las cuotas</option><option value="0.4" selected>Actual (prudente)</option><option value="1">Alto: confío más en el contexto</option><option value="2">Muy alto</option><option value="3">Máximo (mi lectura manda)</option></select></label>
<span class="an-mt an-cxn">Cambia cuánto mueven las 30 reglas de contexto la probabilidad y recalcula el valor de todos los partidos. Los pesos altos <b>no están validados</b>: en 19 mil partidos el contexto no superó al mercado.</span></div></details>
<div class="an-cnt"></div>
<div class="an-lista">{tarjetas}</div>
<div class="an-vacio" style="display:none">Ningún partido cumple esos filtros. Prueba con «Todos».</div>
<button class="an-mas" type="button">Mostrar más</button>
</div>"""
