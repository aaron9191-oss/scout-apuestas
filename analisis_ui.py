# -*- coding: utf-8 -*-
"""
analisis_ui.py
--------------
Pestaña principal «Análisis de partidos»: una tarjeta por partido con el contexto, la psicología, el momento, la presión, la fatiga,
el entorno, las noticias y la simulación, más las probabilidades frente a la cuota. Se renderiza en el servidor (HTML estático)
y un poco de JS filtra y ordena.
"""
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
.an .an-mkf{align-items:center;flex-wrap:wrap;gap:8px}.an .an-mkf select{max-width:100%}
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
var lista=$('.an-lista'),cards=$$('details.an-c',lista),PAG=30;
var S={q:'',lg:'',cu:'todo',ver:'todo',ord:'fecha',n:PAG,mk:'1x2',mt:'total',ml:2.5,ms:'mas',mp:0.6};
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
  if(S.mk!=='1x2'){var r=pmk(c);if(!r||r.p<S.mp)return false;c._mkp=r;}
  return true;}
function render(){
  var L=cards.filter(pasa);
  var o=S.ord;L.sort(function(a,b){
    if(o==='tension')return b.dataset.tn-a.dataset.tn||a.dataset.ts-b.dataset.ts;
    if(o==='ventaja')return b.dataset.ev-a.dataset.ev||a.dataset.ts-b.dataset.ts;
    if(o==='contextos')return b.dataset.nc-a.dataset.nc||a.dataset.ts-b.dataset.ts;
    if(o==='mk'&&a._mkp&&b._mkp)return b._mkp.p-a._mkp.p||a.dataset.ts-b.dataset.ts;
    return a.dataset.ts-b.dataset.ts;});
  cards.forEach(function(c){c.style.display='none';});
  L.forEach(function(c,i){lista.appendChild(c);c.style.display=i<S.n?'':'none';if(i<S.n)mkCard(c);});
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

// ===== mercados: goles, córners, tarjetas, faltas, tiros, tiros a puerta (totales, por equipo y hándicaps)
var MKN={goles:'goles',corners:'córners',tarjetas:'tarjetas',faltas:'faltas',tiros:'tiros',tiros_puerta:'tiros a puerta'};
var DEF={total:{goles:2.5,corners:9.5,tarjetas:4.5,faltas:24.5,tiros:24.5,tiros_puerta:8.5},local:{goles:1.5,corners:4.5,tarjetas:2.5,faltas:12.5,tiros:12.5,tiros_puerta:4.5},
 visitante:{goles:0.5,corners:3.5,tarjetas:2.5,faltas:12.5,tiros:10.5,tiros_puerta:3.5},hcp:{goles:-0.5,corners:-1.5,tarjetas:-0.5,faltas:-0.5,tiros:-2.5,tiros_puerta:-1.5}};
var MKQ=JSON.parse(root.getAttribute('data-mkq')||'{}');
function lgm(x){var c=[76.18009172947146,-86.50532032941677,24.01409824083091,-1.231739572450155,0.1208650973866179e-2,-0.5395239384953e-5],y=x,t=x+5.5,s=1.000000000190015,j;t-=(x+0.5)*Math.log(t);for(j=0;j<6;j++){y+=1;s+=c[j]/y;}return -t+Math.log(2.5066282746310005*s/x);}
function nbp(mu,k,n){var p=[],i,s=0;mu=Math.max(mu,1e-6);if(k<1e-4){for(i=0;i<n;i++){p[i]=Math.exp(i*Math.log(mu)-mu-lgm(i+1));s+=p[i];}}
  else{var r=1/k,pp=r/(r+mu);for(i=0;i<n;i++){p[i]=Math.exp(lgm(i+r)-lgm(r)-lgm(i+1)+r*Math.log(pp)+i*Math.log(1-pp));s+=p[i];}}
  return p.map(function(x){return x/s;});}
function pMas(mu,k,L){var p=nbp(mu,k,100),s=0,i,f=Math.floor(L);for(i=0;i<=f&&i<p.length;i++)s+=p[i];return Math.min(1,Math.max(0,1-s));}
function erf(x){var t=1/(1+0.3275911*Math.abs(x)),y=1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-0.284496736)*t+0.254829592)*t*Math.exp(-x*x);return x>=0?y:-y;}
function phi(z){return 0.5*(1+erf(z/Math.SQRT2));}
function pHcp(stat,s,L){var mh=s[0],ma=s[1];
  if(stat==='goles'){var a=nbp(mh,0,25),b=nbp(ma,0,25),t=0,i,j;for(i=0;i<25;i++)for(j=0;j<25;j++)if(i+L>j)t+=a[i]*b[j];return t;}
  return phi((mh-ma+L)/(s[3]||4));}
function prob(s,stat,tipo,L,lado){var p,mu;
  if(tipo==='total'){mu=s[0]+s[1];p=pMas(mu,s[2],L);return {p:lado==='mas'?p:1-p,mu:mu};}
  if(tipo==='local'||tipo==='visitante'){mu=tipo==='local'?s[0]:s[1];p=pMas(mu,s[2],L);return {p:lado==='mas'?p:1-p,mu:mu};}
  p=pHcp(stat,s,L);return {p:lado==='local'?p:1-p,mu:s[0]-s[1]};}
function mkData(c){if(c._mk===undefined){var raw=c.getAttribute('data-mk');c._mk=raw?JSON.parse(raw):null;}return c._mk;}
function pmk(c){var d=mkData(c);if(!d||!d.s||!d.s[S.mk])return null;return prob(d.s[S.mk],S.mk,S.mt,S.ml,S.ms);}
function nl(x){return String(x).replace('.',',');}
function lineaTxt(tipo,L,stat){return tipo==='hcp'?('Local '+(L>0?'+':'')+nl(L)):('más de '+nl(L));}
function txtOpcion(tipo,lado,L,stat,c){var n=MKN[stat];
  if(tipo==='total')return (lado==='mas'?'Más':'Menos')+' de '+nl(L)+' '+n;
  if(tipo==='hcp')return lado==='local'?('Hándicap '+(c.dataset.loc)+' '+(L>0?'+':'')+nl(L)+' ('+n+')'):('Hándicap '+(c.dataset.vis)+' '+(-L>0?'+':'')+nl(-L)+' ('+n+')');
  return (lado==='mas'?'Más':'Menos')+' de '+nl(L)+' '+n+' de '+(tipo==='local'?c.dataset.loc:c.dataset.vis);}
function mkCard(c){var chip=c.querySelector('.an-mkc'),box=c.querySelector('.an-mkb');if(!chip&&!box)return;
  var d=mkData(c);
  if(S.mk==='1x2'){if(chip)chip.textContent='';if(box)box.innerHTML='<p class="an-mt">Elige un mercado en el filtro «📊 Mercado» (arriba) para ver aquí las líneas, la probabilidad y la cuota justa.</p>';return;}
  if(!d||!d.s||!d.s[S.mk]){if(chip)chip.textContent='';if(box)box.innerHTML='<p class="an-mt">No hay datos históricos de '+MKN[S.mk]+' para esta liga o estos equipos.</p>';return;}
  var s=d.s[S.mk],r=prob(s,S.mk,S.mt,S.ml,S.ms);
  if(chip)chip.innerHTML=txtOpcion(S.mt,S.ms,S.ml,S.mk,c)+': <b>'+fm(r.p*100,0)+' %</b> · justa '+fm(1/Math.max(r.p,0.001),2);
  if(!box||!c.open)return;
  var tot=s[0]+s[1],cen,ls=[],i,rows='',A=S.mt==='hcp'?'local':'mas',B=S.mt==='hcp'?'visitante':'menos';
  if(S.mt==='hcp'){cen=Math.round(-(s[0]-s[1])-0.5)+0.5;}else{var mu=S.mt==='total'?tot:(S.mt==='local'?s[0]:s[1]);cen=Math.floor(mu)+0.5;}
  for(i=-3;i<=3;i++){var L=cen+i;if(S.mt!=='hcp'&&L<0.5)continue;ls.push(L);}
  function celda(L,lado){var q=prob(s,S.mk,S.mt,L,lado),ref='',key=[c.dataset.id,S.mk,S.mt,L,lado].join('|'),val='';
    var rf=d.r;if(rf&&S.mk==='goles'){if(S.mt==='total'&&rf.total&&Math.abs(rf.total.linea-L)<1e-9)ref=lado==='mas'?rf.total.mas:rf.total.menos;
      if(S.mt==='hcp'&&rf.handicap&&Math.abs(rf.handicap.linea_local-L)<1e-9)ref=lado==='local'?rf.handicap.local:rf.handicap.visitante;}
    try{val=localStorage.getItem('mkq|'+key)||'';}catch(e){}
    if(!val&&ref)val=String(ref).replace('.',',');
    return '<td class="n">'+fm(q.p*100,1)+' %</td><td class="n">'+fm(1/Math.max(q.p,0.001),2)+'</td><td><input class="an-mkq" inputmode="decimal" data-k="'+key+'" data-p="'+q.p.toFixed(5)+'" value="'+val+'" placeholder="tu cuota"><span class="an-mkr"></span></td>';}
  ls.forEach(function(L){rows+='<tr><td>'+(S.mt==='hcp'?('Local '+(L>0?'+':'')+nl(L)):nl(L))+'</td>'+celda(L,A)+celda(L,B)+'</tr>';});
  var tit=S.mt==='hcp'?['Local cubre','Visitante cubre']:['Más','Menos'];
  box.innerHTML='<div class="sc"><table class="an-tb"><thead><tr><th>Línea</th><th class="n">'+tit[0]+'</th><th class="n">Cuota justa</th><th>Tu cuota</th><th class="n">'+tit[1]+'</th><th class="n">Cuota justa</th><th>Tu cuota</th></tr></thead><tbody>'+rows+'</tbody></table></div>'
   +'<p class="an-mt">Esperado: '+c.dataset.loc+' '+fm(s[0],1)+' · '+c.dataset.vis+' '+fm(s[1],1)+' · total '+fm(tot,1)+' ('+(d.s[S.mk][4]||'historia')+'). Escribe la cuota de tu casa en «tu cuota»: verás el valor esperado (EV). Cuota mínima para tener ventaja = cuota justa + 3 %.</p>';
  $$('.an-mkq',box).forEach(function(inp){evMk(inp);});}
function evMk(i){var p=parseFloat(i.dataset.p),o=parseFloat(String(i.value).replace(',','.')),r=i.parentNode.querySelector('.an-mkr');
  if(!(o>1)){r.textContent='';r.className='an-mkr';return;}
  var ev=(p*o-1)*100;r.textContent=(ev>=0?'+':'')+ev.toFixed(1).replace('.',',')+' % '+(ev>=40?'· ¿cuota bien escrita?':(ev>=3?'· valor':(ev>0?'· mínimo':'· sin valor')));r.className='an-mkr '+(ev>0?'pos':'neg');}
root.addEventListener('input',function(e){var i=e.target;if(!i.classList.contains('an-mkq'))return;evMk(i);try{localStorage.setItem('mkq|'+i.dataset.k,i.value);}catch(x){}});
root.addEventListener('toggle',function(e){var c=e.target;if(c&&c.classList&&c.classList.contains('an-c')&&c.open)mkCard(c);},true);
function lineasOpc(){var t=S.mt,st=S.mk,out=[],i;
  if(t==='hcp'){for(i=-6;i<=6;i++)out.push(i+0.5);return out;}
  var b=DEF[t][st];for(i=-5;i<=5;i++){if(b+i>=0.5)out.push(b+i);}return out;}
function nota(){var q=MKQ[S.mk];if(!q)return '';var t=[];
  t.push('Total: '+(q.mejora>=3?('mejora '+fm(q.mejora,1)+' % al promedio de la liga'):(q.mejora>=1?('mejora leve ('+fm(q.mejora,1)+' %)'):'casi sin ventaja sobre el promedio de la liga')));
  t.push('Diferencia entre equipos (hándicap): '+(q.dif>=10?('señal real ('+fm(q.dif,0)+' % de la variación explicada)'):(q.dif>=5?('señal leve ('+fm(q.dif,0)+' %)'):'casi sin señal')));
  return 'Precisión medida hacia adelante en '+q.n.toLocaleString('es')+' partidos: '+t.join(' · ')+'. No hay cuotas históricas gratis de este mercado, así que se mide la predicción, no si vence a las casas.';}
function opcionesMk(){var t=S.mt,sel=$('.f-ml'),sl=$('.f-ms');sel.innerHTML='';lineasOpc().forEach(function(L){var o=document.createElement('option');o.value=L;o.textContent=(t==='hcp'?('Local '+(L>0?'+':'')+nl(L)):nl(L));sel.appendChild(o);});
  if(lineasOpc().indexOf(S.ml)<0)S.ml=t==='hcp'?DEF.hcp[S.mk]:DEF[t][S.mk];sel.value=S.ml;
  sl.innerHTML=t==='hcp'?'<option value="local">Local cubre</option><option value="visitante">Visitante cubre</option>':'<option value="mas">Más de</option><option value="menos">Menos de</option>';
  if(t==='hcp'&&(S.ms==='mas'||S.ms==='menos'))S.ms='local';if(t!=='hcp'&&(S.ms==='local'||S.ms==='visitante'))S.ms='mas';sl.value=S.ms;}
function mkUI(){var on=S.mk!=='1x2';$$('.an-mkx').forEach(function(x){x.style.display=on?'':'none';});
  if(on){opcionesMk();$('.an-mkn').textContent=nota();}else{$('.an-mkn').textContent='';}}
$('.f-mk').addEventListener('change',function(){S.mk=this.value;var fo=$('.f-o');
  if(S.mk!=='1x2'){S.mt='total';S.ml=DEF.total[S.mk];S.ms='mas';$('.f-mt').value='total';fo.value='mk';S.ord='mk';}else if(S.ord==='mk'){S.ord='fecha';fo.value='fecha';}
  mkUI();cards.forEach(function(c){var b=c.querySelector('.an-mkb');if(b&&c.open)mkCard(c);});reset();});
$('.f-mt').addEventListener('change',function(){S.mt=this.value;S.ml=S.mt==='hcp'?DEF.hcp[S.mk]:DEF[S.mt][S.mk];S.ms=S.mt==='hcp'?'local':'mas';mkUI();reset();});
$('.f-ml').addEventListener('change',function(){S.ml=parseFloat(this.value);reset();});
$('.f-ms').addEventListener('change',function(){S.ms=this.value;reset();});
$('.f-mp').addEventListener('change',function(){S.mp=parseFloat(this.value);reset();});
// quita separadores del texto de búsqueda y arranca
cards.forEach(function(c){c.dataset.txt=norm(c.dataset.txt);});
mkUI();render();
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
    ref = mk.get("ref") or {}
    if ref:
        d["r"] = {k: ref[k] for k in ("total", "handicap") if ref.get(k)}
    return " data-mk='" + E(json.dumps(d, ensure_ascii=False, separators=(",", ":")), quote=True) + "'"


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
    return (f"<h4>📊 Córners, tarjetas, faltas, tiros y goles <small>esperado para este partido · usa el filtro «Mercado» de arriba para ver líneas y cuotas justas</small></h4>"
            f"<div class='sc'><table class='an-tb'><thead><tr><th>Mercado</th><th class='n'>{E(r['local'])}</th><th class='n'>{E(r['visitante'])}</th><th class='n'>Total</th><th>Precisión medida</th><th>Base</th></tr></thead><tbody>{filas}</tbody></table></div>"
            f"<div class='an-mkb'></div>"
            f"<p class='an-mt'>Cómo se calcula: media de la liga × cuánto genera el equipo × cuánto concede el rival (últimos partidos pesan más), calibrado con la historia. "
            f"Los goles salen de la simulación del partido (ya ajustada a las cuotas). No son predicciones de apuesta: sirven para comparar con la cuota de tu casa.</p>")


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
    return f"""<details class="an-c"{cx} {_mk_attr(r)} data-id="{E(str(r['id']), quote=True)}" data-loc="{E(r['local'], quote=True)}" data-vis="{E(r['visitante'], quote=True)}" data-liga="{E(r['liga'], quote=True)}" data-ts="{ts_ms}" data-v="{v}" data-tn="{r['tn']}" data-ev="{ev_best}" data-nc="{n_ctx}" data-txt="{E(txt, quote=True)}">
<summary><div><div class="an-tt">{E(r['local'])} – {E(r['visitante'])}</div><div class="an-mt">{E(r['liga'])} · {E(r['fecha'])}{est}</div><div class="an-chips">{chips}</div></div>
<div>{_barra3(pa)}</div><div class="an-r"><span class="an-badge {vc}">{vt}</span><span class="an-tn">Tensión: <b>{etiqueta_tension(r['tn'])}</b> ({r['tn']})</span>{mejor_txt}<span class="an-tn an-mkc"></span></div></summary>
<div class="an-body">
{_simple(r)}
<h4>📝 Lectura del partido</h4><div class="an-lect">{lect}</div>{motivo}
<h4>🧠 Contexto y psicología <small>+100 = muy favorable · −100 = muy desfavorable · son descriptivos, no probabilidades</small></h4>{equipos}{partido}
{_medidas(r)}{_mk_html(r)}<h4>📈 Cuotas y probabilidades</h4>{_tabla_prob(r)}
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
<select class="f-o" aria-label="Ordenar"><option value="fecha">Ordenar: más próximos</option><option value="tension">Ordenar: mayor tensión</option><option value="ventaja">Ordenar: mejor valor</option><option value="contextos">Ordenar: más contextos</option><option value="mk">Ordenar: mayor probabilidad del mercado</option></select></div>
<div class="an-fila"><div class="an-pills"><b>Cuándo</b><button class="an-pill on" data-g="cu" data-v="todo">Todos</button><button class="an-pill" data-g="cu" data-v="hoy">Hoy</button><button class="an-pill" data-g="cu" data-v="manana">Mañana</button><button class="an-pill" data-g="cu" data-v="semana">7 días</button></div>
<div class="an-pills"><b>Ver</b><button class="an-pill on" data-g="ver" data-v="todo">Todos</button><button class="an-pill" data-g="ver" data-v="cuotas">Con cuotas</button><button class="an-pill" data-g="ver" data-v="ventaja">Con ventaja</button><button class="an-pill" data-g="ver" data-v="tension">Tensión alta</button></div></div>
</div>
<div class="an-fila an-cxf"><label><b>🧠 Cuánto pesa el contexto</b> <select class="f-cx" aria-label="Peso del contexto">
<option value="0">Nada: solo las cuotas</option><option value="0.4" selected>Actual (prudente)</option><option value="1">Alto: confío más en el contexto</option><option value="2">Muy alto</option><option value="3">Máximo (mi lectura manda)</option></select></label>
<span class="an-mt an-cxn">Cambia cuánto mueven las 30 reglas de contexto la probabilidad y recalcula el valor de todos los partidos. Los pesos altos <b>no están validados</b>: en 19 mil partidos el contexto no superó al mercado.</span></div>
<div class="an-fila an-mkf"><label><b>📊 Mercado</b> <select class="f-mk" aria-label="Mercado"><option value="1x2" selected>Resultado 1X2 (normal)</option><option value="goles">Goles</option><option value="corners">Córners</option><option value="tarjetas">Tarjetas</option><option value="faltas">Faltas</option><option value="tiros">Tiros</option><option value="tiros_puerta">Tiros a puerta</option></select></label>
<select class="f-mt an-mkx" aria-label="Tipo" style="display:none"><option value="total">Total del partido</option><option value="local">Total del local</option><option value="visitante">Total del visitante</option><option value="hcp">Hándicap</option></select>
<select class="f-ms an-mkx" aria-label="Lado" style="display:none"></select><select class="f-ml an-mkx" aria-label="Línea" style="display:none"></select>
<label class="an-mkx" style="display:none">con probabilidad de al menos <select class="f-mp" aria-label="Probabilidad mínima"><option value="0.5">50 %</option><option value="0.55">55 %</option><option value="0.6" selected>60 %</option><option value="0.65">65 %</option><option value="0.7">70 %</option><option value="0.75">75 %</option><option value="0.8">80 %</option></select></label>
<span class="an-mt an-mkn"></span></div>
<div class="an-cnt"></div>
<div class="an-lista">{tarjetas}</div>
<div class="an-vacio" style="display:none">Ningún partido cumple esos filtros. Prueba con «Todos».</div>
<button class="an-mas" type="button">Mostrar más</button>
</div>"""
