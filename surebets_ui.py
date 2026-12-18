# -*- coding: utf-8 -*-
"""
Paneles «Apuestas seguras» y «Apuestas al medio». Mismo esquema que la página de SureBet: barra de herramientas, título con el número
encontrado y «« anteriores / siguientes »», tabla ▼Beneficio · Casa de apuestas · ▲▼ fecha · Evento · Mercado · Cuota, un bloque por
apuesta con una fila por pata, calculadora, ocultar (papelera), fijar y menú ⋮. Tema oscuro propio.

Solo prematch: la fuente no entrega en vivo. Los datos se recargan solos cada minuto desde surebets.json / middles.json
(que un proceso rápido de GitHub Actions regenera cada ~10 min).
"""
import json

CSS_SB = r"""
.sbt{--t-bg:#5b5b5b;--t-r1:#666;--t-r2:#5f5f5f;--t-tx:#f6f6f6;--t-mut:#d3d3d3;--t-ln:#7c7c7c;--t-bar:#33448c;--t-g:#7be08a;--t-r:#ff9a9a;--t-w:#ffd479;
  background:var(--t-bg);color:var(--t-tx);border-radius:12px;margin:12px 0;overflow:hidden;font-size:.92rem}
.sbt *{box-sizing:border-box}
.sbt a{color:var(--t-tx);text-decoration:none}.sbt a:hover{text-decoration:underline}
.sbt-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:var(--t-bar);padding:8px 10px}
.sbt-bar .sp{flex:1}
.sbt button.tb,.sbt-bar select{background:rgba(255,255,255,.14);color:#fff;border:1px solid rgba(255,255,255,.28);border-radius:8px;padding:6px 10px;font:inherit;font-size:.9rem;cursor:pointer}
.sbt button.tb:hover{background:rgba(255,255,255,.26)}.sbt button.tb.on{background:#fff;color:var(--t-bar);font-weight:700}
.sbt-bar select option{color:#222}
.sbt-bar input[type=search]{background:rgba(0,0,0,.28);color:#fff;border:1px solid rgba(255,255,255,.25);border-radius:8px;padding:6px 10px;font:inherit;min-width:160px;flex:1 1 260px}
.sbt-bar input::placeholder{color:#cfd6f3}
.sbt .xnb{display:inline-block;min-width:18px;text-align:center;background:#fff;color:var(--t-bar);border-radius:9px;font-size:.74rem;padding:0 5px;margin-left:4px;font-weight:700}
.sbt-fp{display:none;background:#505050;border-bottom:1px solid var(--t-ln);padding:12px 14px}.sbt-fp.on{display:block}
.sbt-fp h4{margin:10px 0 6px;font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;color:var(--t-mut)}.sbt-fp h4:first-child{margin-top:0}
.sbt-fp .xchx{display:flex;flex-wrap:wrap;gap:6px}
.sbt-fp .xchx button,.sbt-fp .xseg button{background:#6a6a6a;color:#fff;border:1px solid #858585;border-radius:999px;padding:4px 11px;font:inherit;font-size:.84rem;cursor:pointer}
.sbt-fp .xchx button i{color:#d6d6d6;font-style:normal;font-size:.78rem}
.sbt-fp .xchx button.on,.sbt-fp .xseg button.on{background:#fff;color:#2a3a78;border-color:#fff}.sbt-fp .xchx button.on i{color:#2a3a78}.sbt-fp .xchx button.off{opacity:.45}
.sbt-fp .xseg{display:inline-flex;flex-wrap:wrap;gap:6px}
.sbt-fp input[type=number],.sbt-fp select{background:#6a6a6a;color:#fff;border:1px solid #858585;border-radius:8px;padding:6px 8px;font:inherit;width:100%}
.sbt-fp .g{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px 18px;margin-top:12px}
.sbt-fp label{display:block;font-size:.76rem;color:var(--t-mut);text-transform:uppercase;letter-spacing:.04em;margin-bottom:3px}
.sbt-fp label.ck{text-transform:none;letter-spacing:0;font-size:.9rem;color:#fff;margin:3px 0}
.sbt-fp .two{display:flex;gap:6px}.sbt-fp input[type=range]{width:100%;accent-color:#9fb4ff}
.sbt-av{margin:10px 12px;border-radius:10px;padding:9px 12px;background:#d9ecf2;color:#17394a;font-size:.88rem}
.sbt-av.w{background:#fff0c9;color:#5c4200}.sbt-av b{font-weight:700}
.sbt-av details summary{cursor:pointer;font-weight:700;color:#17394a}.sbt-av ul{margin:6px 0 2px;padding-left:20px}.sbt-av li{margin:4px 0}
.sbt-h{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;justify-content:space-between;padding:10px 12px 4px}
.sbt-h h2{margin:0;font-size:1.25rem;font-weight:500;color:#ededed}.sbt-h small{display:block;color:var(--t-mut);font-size:.82rem;margin-top:2px;font-weight:400}
.sbt-pag{display:flex;gap:8px;justify-content:flex-end}
.sbt-pag button{background:#6c6c6c;color:#fff;border:1px solid #8a8a8a;border-radius:7px;padding:3px 10px;font:inherit;cursor:pointer}
.sbt-pag button:disabled{opacity:.4;cursor:default}
.sbt-th,.sbt-leg{display:grid;grid-template-columns:minmax(0,1.15fr) 66px minmax(0,1.9fr) minmax(0,1.3fr) 104px 22px;gap:0 8px;align-items:center}
.sbt-th{padding:8px 12px 8px calc(12px + 14%);border-bottom:1px solid var(--t-ln);font-weight:700;font-size:.9rem;position:relative}
.sbt-th span{cursor:default;color:#fff}.sbt-th .r{text-align:right}.sbt-th .th-pf{position:absolute;left:12px;cursor:pointer}.sbt-th .th-f{cursor:pointer}
.sbt-blk{display:grid;grid-template-columns:14% minmax(0,1fr);border-bottom:1px solid var(--t-ln);padding:6px 12px;background:var(--t-r1)}
.sbt-blk:nth-child(even){background:var(--t-r2)}
.sbt-blk.fij{outline:2px solid #ffd479;outline-offset:-2px}.sbt-blk.cad{opacity:.65}
.sbt-pf{padding:6px 8px 6px 0}
.sbt-pf .pf{font-size:1.12rem;font-weight:600}.sbt-pf .pf.neg{color:var(--t-r)}
.sbt-pf .s2{font-size:.82rem;color:var(--t-mut);white-space:nowrap}.sbt-pf .s2.neg{color:#ffb3b3}.sbt-pf .s2.pos{color:#bff0c6}
.sbt-pf .ag{font-size:.78rem;color:var(--t-mut);margin-top:2px}
.sbt-ic{display:flex;gap:2px;margin-top:6px;align-items:center;flex-wrap:wrap}
.sbt-ic>button,.sbt-ic summary{background:none;border:0;color:#fff;font-size:1.02rem;cursor:pointer;padding:2px 4px;border-radius:6px;list-style:none}
.sbt-ic>button:hover,.sbt-ic summary:hover{background:rgba(255,255,255,.2)}.sbt-ic summary::-webkit-details-marker{display:none}
.sbt-ic details{position:relative}.sbt-ic .menu{position:absolute;left:0;top:100%;z-index:6;background:#2b2b2b;border:1px solid #888;border-radius:8px;min-width:230px;padding:4px}
.sbt-ic .menu button{display:block;width:100%;text-align:left;font-size:.85rem;padding:6px 8px;background:none;border:0;color:#fff;cursor:pointer;border-radius:6px}
.sbt-ic .menu button:hover{background:rgba(255,255,255,.18)}
.sbt-legs{min-width:0}
.sbt-leg{padding:6px 0;border-top:1px solid rgba(255,255,255,.1)}.sbt-legs>.sbt-leg:first-of-type{border-top:0}
.sbt-leg .cs b{font-weight:600;font-size:1rem}.sbt-leg small{display:block;color:var(--t-mut);font-size:.78rem;line-height:1.25}
.sbt-leg .cs .xtag{display:inline-block;border:1px solid #9a9a9a;border-radius:5px;font-size:.68rem;padding:0 4px;margin-left:4px;color:var(--t-mut)}
.sbt-leg .fh{line-height:1.2;text-align:center;font-size:.86rem}
.sbt-leg .xev{min-width:0}.sbt-leg .xev b{font-weight:500;line-height:1.25;display:block}.sbt-leg .xev small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sbt-leg .mk{font-weight:500}
.sbt-leg .od{text-align:right;font-weight:700;font-size:1.04rem}.sbt-leg .od small{font-weight:400}.sbt-leg .od .up{color:var(--t-g)}.sbt-leg .od .dn{color:var(--t-r)}
.sbt-leg .xgo{margin-left:4px;font-size:.8rem;border:1px solid #bbb;border-radius:5px;padding:0 4px}.sbt-leg .xgo:hover{background:rgba(255,255,255,.22);text-decoration:none}
.sbt-leg .ar{text-align:center;cursor:pointer;color:#ddd;font-size:1.2rem;background:none;border:0;padding:0}
.sbt-foot{grid-column:2;text-align:right;font-size:.8rem;color:#e6e6e6;padding:2px 0}
.sbt-foot a{cursor:pointer;text-decoration:underline}
.sbt-fl{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 2px}
.sbt-fl span{font-size:.74rem;border:1px solid var(--t-w);color:var(--t-w);border-radius:999px;padding:0 8px}
.sbt-fl span.i{border-color:#bbb;color:#e3e3e3}.sbt-fl span.g{border-color:#9be5a6;color:#9be5a6}
.sbt-calc{grid-column:1 / -1;background:#4d4d4d;border-radius:10px;margin:6px 0 4px;padding:10px 12px;display:none}.sbt-calc.on{display:block}
.sbt-calc table{width:100%;border-collapse:collapse;font-size:.88rem}.sbt-calc th{font-size:.72rem;text-transform:uppercase;color:var(--t-mut);text-align:left;padding:3px 6px}
.sbt-calc td{padding:5px 6px;border-top:1px solid rgba(255,255,255,.12)}.sbt-calc td.n,.sbt-calc th.n{text-align:right;white-space:nowrap}
.sbt-calc input{width:84px;text-align:right;background:#666;color:#fff;border:1px solid #909090;border-radius:7px;padding:4px 6px;font:inherit}
.sbt-calc .xres{margin-top:8px;font-weight:700}.sbt-calc .xres.no{color:var(--t-r)}.sbt-calc .xres small{font-weight:400;color:var(--t-mut)}
.sbt-calc .bk{display:flex;gap:12px;align-items:center;margin-bottom:8px;flex-wrap:wrap}.sbt-calc .bk label{font-size:.85rem}.sbt-calc .bk input{width:100px}
.sbt-vacio{padding:26px 16px;text-align:center;color:#ececec}
.sbt-pie{padding:8px 12px 12px}
@media(max-width:860px){
  .sbt-th{display:none}
  .sbt-blk{grid-template-columns:1fr;padding:8px 10px}.sbt-foot{grid-column:1}
  .sbt-pf{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;padding:0 0 4px}.sbt-ic{margin-top:0}
  .sbt-leg{grid-template-columns:minmax(0,1fr) auto 22px;grid-template-areas:"cs od ar" "ev ev ev" "mk mk fh";gap:2px 8px}
  .sbt-leg .cs{grid-area:cs}.sbt-leg .od{grid-area:od}.sbt-leg .ar{grid-area:ar}.sbt-leg .xev{grid-area:ev}.sbt-leg .mk{grid-area:mk}.sbt-leg .fh{grid-area:fh;text-align:right}
}
"""

JS_SB = r"""
(function(){
'use strict';
function $(s,r){return (r||document).querySelector(s);} function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function lsGet(k,d){try{var v=localStorage.getItem(k);return v?JSON.parse(v):d;}catch(e){return d;}}
function lsSet(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
function norm(s){return String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
function nf(x,d){return (Math.round(x*Math.pow(10,d))/Math.pow(10,d)).toFixed(d).replace('.',',');}
function pct(x,d){return nf(x,d==null?2:d)+' %';}
function money(x){return x.toLocaleString('es-PE',{minimumFractionDigits:2,maximumFractionDigits:2});}
var ICON={Football:'⚽',Basketball:'🏀',Tennis:'🎾',Hockey:'🏒',Volleyball:'🏐',Handball:'🤾',TableTennis:'🏓',AmericanFootball:'🏈'};
var SPN={Football:'Fútbol',Basketball:'Baloncesto',Tennis:'Tenis',Hockey:'Hockey',Volleyball:'Voleibol',Handball:'Balonmano',TableTennis:'Tenis de mesa',AmericanFootball:'Fútbol americano'};
var FLAGS={comp:['Compuesta','Incluye líneas parciales o reembolsos: el reparto simple no aplica. Confirma las reglas de cada casa.'],
  esp:['Mercado especial','Corners, tarjetas, etc.: cada casa liquida con sus propias reglas (qué cuenta, anulaciones).'],
  per:['Periodos distintos','Una pata incluye prórroga y la otra no: revisa que cubran todos los resultados.'],
  nom:['Nombres distintos','Las casas escriben distinto el nombre del equipo: confirma que es el mismo partido.']};
var PAGE=20;

function iniciar(k){
var root=document.getElementById(k); if(!root) return;
var node=document.getElementById(k+'-datos'); if(!node) return;
var D; try{D=JSON.parse(node.textContent);}catch(e){return;}
var MID=(D.tipo==='middles'), NOUN=MID?'apuestas al medio':'apuestas seguras';
function q(s){return $(s,root);} function qq(s){return $$(s,root);}
var DEF={casas:null,modo:'todas',deps:null,bmin:'',bmax:'',patas:'',cat:'todos',simple:0,noesp:0,nolay:0,fresh:0,vent:0,q:'',orden:'pf_d',pmmin:0,fumax:0,auto:1};
var S=Object.assign({},DEF,lsGet('scout.'+k+'.estado',{}));
var BANCA=Object.assign({banca:100,moneda:'S/'},lsGet('scout.sb.banca',{}));
var OCULTAS=lsGet('scout.'+k+'.ocultas',[]), FIJAS=lsGet('scout.'+k+'.fijadas',{});
var DOM=lsGet('scout.dominios',{});
var R=[],CAS={},DEP={},GEN=0,PERU=[],EVC={},pag=0,ABIERTAS={};
function guardar(){lsSet('scout.'+k+'.estado',S);lsSet('scout.'+k+'.ocultas',OCULTAS.slice(-600));lsSet('scout.'+k+'.fijadas',FIJAS);}
function casaN(b){return (CAS[b]||{n:b}).n;}
function destino(l){var u=l&&l.w;if(typeof u!=='string'||!/^https?:\/\//i.test(u))return '';
  var h=DOM[l.b];if(h){h=String(h).replace(/^https?:\/\//i,'').replace(/[\/?#].*$/,'').trim();
    if(/^[a-z0-9.-]+$/i.test(h)){try{var x=new URL(u);x.hostname=h;return x.toString();}catch(e){}}}return u;}
function efec(l,odd){ // cuota efectiva (con comisión). Pata «contra»: odd = cuota contra real; si no, odd = cuota a favor
  if(l.ly){var lo=odd||l.lo;return lo>1?1+(1-(l.cm||0))/(lo-1):l.e;}
  return 1+(odd-1)*(1-(l.cm||0));}
function cargar(d){
  var prev={};R.forEach(function(r){r.l.forEach(function(l,j){prev[r.id+'|'+j]=l.o;});});
  D=d;R=d.r||[];CAS=d.casas||{};DEP=d.deportes||{};GEN=d.gen||0;
  PERU=Object.keys(CAS).filter(function(c){return CAS[c].pe;});
  var ev={};
  R.forEach(function(r,i){r._i=i;r._age=Math.max(0,GEN-(r.s||GEN));
    r._x=norm([r.h,r.a,r.t,(SPN[r.d]||r.d)].concat(r.l.map(function(l){return casaN(l.b)+' '+l.m+' '+l.n;})).join(' '));
    r._p=r.l.every(function(l){return l.p;});r._f=r.f||[];r._k=r.i+'|'+r.h+'|'+r.a;ev[r._k]=(ev[r._k]||0)+1;
    r._b=MID?r.ev:r.pf;
    r.l.forEach(function(l,j){var o=prev[r.id+'|'+j];l._d=(o!=null&&Math.abs(o-l.o)>1e-9)?(l.o>o?1:-1):0;});});
  EVC=ev;
}
cargar(D);

function visible(r){return OCULTAS.indexOf(r.id)<0;}
function pasa(r,omit){
  var bs=r.l.map(function(l){return l.b;});
  if(omit!=='casas'&&S.casas){var ok=S.modo==='alguna'?bs.some(function(b){return S.casas.indexOf(b)>=0;}):bs.every(function(b){return S.casas.indexOf(b)>=0;});if(!ok)return false;}
  if(omit!=='deps'&&S.deps&&S.deps.indexOf(r.d)<0)return false;
  if(S.bmin!==''&&r._b<+S.bmin)return false; if(S.bmax!==''&&r._b>+S.bmax)return false;
  if(S.patas==='2'&&r.l.length!==2)return false; if(S.patas==='3'&&r.l.length<3)return false;
  if(S.cat==='principal'&&!r._p)return false;
  if(S.simple&&!r.ok)return false;
  if(S.noesp&&r._f.indexOf('esp')>=0)return false;
  if(S.nolay&&r.l.some(function(l){return l.ly;}))return false;
  if(S.fresh&&r._age>S.fresh*60000)return false;
  if(S.vent){var h=(r.i-Date.now())/36e5;if(h>S.vent)return false;}
  if(MID){if(r.pm*100<S.pmmin)return false;if(S.fumax&&r.fu<-S.fumax)return false;}
  if(S.q&&r._x.indexOf(norm(S.q))<0)return false;
  return true;}
function lista(){
  var L=R.filter(function(r){return visible(r)&&pasa(r);});
  var o=S.orden;
  L.sort(o==='pf_a'?function(a,b){return a._b-b._b;}:o==='f_a'?function(a,b){return a.i-b.i;}:o==='f_d'?function(a,b){return b.i-a.i;}:o==='fresco'?function(a,b){return a._age-b._age;}:function(a,b){return b._b-a._b;});
  var ids={};
  var fij=Object.keys(FIJAS).map(function(id){var r=R.filter(function(x){return String(x.id)===id;})[0];if(r){ids[r.id]=1;return r;}
    var c=FIJAS[id].r;c._cad=1;c._i=-1;c._age=1e12;c._k=c.i+'|'+c.h+'|'+c.a;c._f=c.f||[];c.l.forEach(function(l){l._d=0;});ids[c.id]=1;return c;});
  return fij.concat(L.filter(function(r){return !ids[r.id];}));}

function fecha(ms){var d=new Date(ms),p=function(n){return (n<10?'0':'')+n;};return p(d.getDate())+'/'+p(d.getMonth()+1)+' '+p(d.getHours())+':'+p(d.getMinutes());}
function dur(ms){var m=Math.max(0,Math.round(ms/60000));if(m<60)return m+'min';var h=Math.floor(m/60);return h<48?h+'h':Math.floor(h/24)+'d';}
function haceMin(ms){var m=Math.max(0,Math.round((Date.now()-ms)/60000));return m<1?'hace <1 min':(m<60?'hace '+m+' min':'hace '+Math.floor(m/60)+' h '+(m%60)+' min');}

// ---------- cálculo (apuestas repartidas para que, si gana solo una pata, cobres lo mismo)
function calc(r,odds){var n=r.l.length,e=[],w=0,i;for(i=0;i<n;i++){e[i]=efec(r.l[i],odds[i]);w+=1/e[i];}
  var B=BANCA.banca,R1=1/w,cap=e.map(function(x){return B*(1/x)/w;});
  if(MID){var pm=r.pm;return {cap:cap,fu:R1-1,me:2*R1-1,ev:R1*(1+pm)-1};}
  return {cap:cap,pct:R1-1,ret:B*R1,gan:B*R1-B};}
function oddsInicial(r){return r.l.map(function(l){return l.ly?l.lo:l.o;});}

// ---------- HTML
function legHTML(r,l){
  var u=destino(l),c=casaN(l.b);
  var parts=String(l.m).split(' · '),main=parts.length>1?parts[1]:parts[0],minor=(parts.length>1?[parts[0]].concat(parts.slice(2)):[]).join(' · ');
  var lim=l.lm?money(+l.lm)+' '+(l.mo==='USD'?'$':l.mo==='GBP'?'£':l.mo==='EUR'?'€':esc(l.mo)):'';
  var arrow=l._d>0?' <span class="up" title="La cuota subió desde la lectura anterior de esta página">▲</span>':(l._d<0?' <span class="dn" title="La cuota bajó desde la lectura anterior de esta página">▼</span>':'');
  var sub=(l.ly?'contra '+l.lo+' · ':'')+(l.cm?'('+nf(l.cm*100,1)+' %) ':'')+(lim?'<br>'+esc(lim):'');
  var nt=(CAS[l.b]&&CAS[l.b].nt)?'<span class="xtag" title="'+esc(CAS[l.b].nt)+'">ℹ</span>':'';
  return '<div class="sbt-leg"><div class="cs"><b>'+(u?'<a href="'+esc(u)+'" target="_blank" rel="noopener noreferrer" title="Abrir el evento en '+esc(c)+' (otra pestaña)">'+esc(c)+'</a>':esc(c))+'</b>'+(u?' <a class="xgo" href="'+esc(u)+'" target="_blank" rel="noopener noreferrer" title="Abrir el evento en '+esc(c)+'">↗</a>':'')+nt+'<small>'+(ICON[r.d]||'')+' '+esc(SPN[r.d]||r.d)+'</small></div>'
   +'<div class="fh">'+esc(fecha(r.i)).replace(' ','<br>')+'</div>'
   +'<div class="xev"><b>'+esc(l.n)+'</b><small>'+esc(l.x)+'</small></div>'
   +'<div class="mk">'+esc(main)+(minor?'<small>'+esc(minor)+'</small>':'')+'</div>'
   +'<div class="od">'+String(l.o)+arrow+(sub?'<small>'+sub+'</small>':'')+'</div>'
   +'<button class="ar" type="button" data-act="calc" aria-label="Calculadora">›</button></div>';}
function pfHTML(r){
  if(MID){return '<div class="pf'+(r.ev<0?' neg':'')+'" title="Valor esperado: lo que ganas de media por cada unidad apostada si las probabilidades justas de la fuente son correctas">'+pct(r.ev)+'</div>'
     +'<div class="s2 pos" title="Si el resultado cae en el medio ganas las dos patas: beneficio / probabilidad">'+nf(r.me,1)+' % / '+nf(r.pm*100,1)+' %</div>'
     +'<div class="s2 '+(r.fu<0?'neg':'pos')+'" title="Si cae fuera del medio ganas una pata y pierdes la otra: resultado / probabilidad">'+nf(r.fu,1)+' % / '+nf((1-r.pm)*100,1)+' %</div>';}
  return '<div class="pf">'+pct(r.pf)+'</div>';}
function iconos(){return '<div class="sbt-ic"><button type="button" data-act="calc" title="Calculadora">🧮</button><button type="button" data-act="hide" title="Ocultar esta apuesta">🗑</button>'
  +'<button type="button" data-act="pin" title="Fijar arriba, aunque desaparezca">📌</button>'
  +'<details><summary title="Más">⋮</summary><div class="menu"><button type="button" data-act="hidecasa">Quitar las casas de esta apuesta del filtro</button><button type="button" data-act="hideev">Ocultar este evento</button><button type="button" data-act="copy">Copiar resumen</button></div></details></div>';}
function flags(r){var h='';r._f.forEach(function(f){if(FLAGS[f])h+='<span title="'+esc(FLAGS[f][1])+'">⚠ '+FLAGS[f][0]+'</span>';});
  if(PERU.length&&r.l.every(function(l){return PERU.indexOf(l.b)>=0;}))h+='<span class="g" title="Todas las patas están en tus casas (Perú, Jokerbet, Betara)">🇵🇪 tus casas</span>';
  if(MID&&r.z)h+='<span class="i" title="Zona en la que ganas las dos patas">medio: '+esc(r.z)+'</span>';
  if(r.l.some(function(l){return l.ly;}))h+='<span class="i" title="Hay una pata «contra» en un exchange: lo que desembolsas es la responsabilidad">contra en exchange</span>';
  if(r._cad)h+='<span title="Ya no aparece en la fuente">caducada</span>';
  return h?'<div class="sbt-fl">'+h+'</div>':'';}
function calcHTML(r){var od=oddsInicial(r);
  var rows=r.l.map(function(l,j){return '<tr><td><b>'+esc(casaN(l.b))+'</b>'+(l.ly?' <small>(contra)</small>':'')+'</td><td class="n"><input type="text" inputmode="decimal" class="o" data-j="'+j+'" value="'+String(od[j])+'" aria-label="Tu cuota"></td>'
    +'<td class="n st" data-j="'+j+'"></td></tr>';}).join('');
  return '<div class="bk"><label>Total a repartir <input type="number" class="bn" min="1" step="10" value="'+BANCA.banca+'"></label><label>Moneda <input type="text" class="mn" maxlength="4" value="'+esc(BANCA.moneda)+'" style="width:60px"></label></div>'
   +'<table><thead><tr><th>Casa</th><th class="n">Tu cuota</th><th class="n">Apostar</th></tr></thead><tbody>'+rows+'</tbody></table><div class="xres"></div>';}
function blkHTML(r){
  var n=EVC[r._k]||1;
  return '<div class="sbt-blk'+(FIJAS[r.id]?' fij':'')+(r._cad?' cad':'')+'" data-id="'+esc(r.id)+'"><div class="sbt-pf">'+pfHTML(r)+'<div class="ag" title="Creada hace / última lectura hace">'+dur(GEN-(r.cr||GEN))+' / '+dur(GEN-(r.u||GEN))+'</div>'+iconos()+'</div>'
   +'<div class="sbt-legs">'+flags(r)+r.l.map(function(l){return legHTML(r,l);}).join('')+'</div>'
   +(n>1?'<div class="sbt-foot"><a data-act="ev">'+n+' '+NOUN+' para este evento</a></div>':'')
   +'<div class="sbt-calc'+(ABIERTAS[r.id]?' on':'')+'">'+(ABIERTAS[r.id]?calcHTML(r):'')+'</div></div>';}

function fillCalc(c,r){
  if(!r)return;var ins=$$('input.o',c),od=ins.map(function(i,j){var v=parseFloat(String(i.value).replace(',','.'));return v>1?v:oddsInicial(r)[j];});
  var x=calc(r,od);
  $$('.st',c).forEach(function(td){var j=+td.dataset.j,l=r.l[j],cap=x.cap[j];
    td.textContent=l.ly?BANCA.moneda+' '+money(cap/(od[j]-1))+' contra (resp. '+BANCA.moneda+' '+money(cap)+')':BANCA.moneda+' '+money(cap);});
  var res=$('.xres',c);
  if(MID&&!r.ok){res.className='xres';res.innerHTML='Compuesta (línea entera con reembolso): el valor esperado de la fuente es <b>'+pct(r.ev)+'</b>. Aquí no reparto la apuesta; revisa las reglas de cada casa.';}
  else if(MID){res.className='xres'+(x.ev<0?' no':'');
    res.innerHTML='Si cae en el medio ('+nf(r.pm*100,1)+' %): <b>'+(x.me>=0?'+':'')+BANCA.moneda+' '+money(x.me*BANCA.banca)+'</b> ('+pct(x.me*100,1)+')<br>Si cae fuera: <b>'+(x.fu>=0?'+':'')+BANCA.moneda+' '+money(x.fu*BANCA.banca)+'</b> ('+pct(x.fu*100,1)+')<br>Valor esperado: <b>'+pct(x.ev*100)+'</b> <small>(supone que las probabilidades justas de la fuente son correctas)</small>';}
  else if(!r.ok){res.className='xres';res.innerHTML='Compuesta: el beneficio ('+pct(r.pf)+') lo calcula la fuente con reembolsos parciales; aquí no reparto la apuesta.';}
  else if(x.pct<=0){res.className='xres no';res.textContent='Con tus cuotas ya no hay apuesta segura ('+pct(x.pct*100)+'). No la juegues.';}
  else{res.className='xres';res.innerHTML='Beneficio garantizado <b>'+pct(x.pct*100)+'</b>: apostando '+BANCA.moneda+' '+money(BANCA.banca)+' recuperas '+BANCA.moneda+' '+money(x.ret)+' (ganancia '+BANCA.moneda+' '+money(x.gan)+').';}}

// ---------- filtros UI
function chipsCasas(){var cnt={};R.forEach(function(r){if(!visible(r)||!pasa(r,'casas'))return;var seen={};r.l.forEach(function(l){seen[l.b]=1;});Object.keys(seen).forEach(function(b){cnt[b]=(cnt[b]||0)+1;});});
  var ids=Object.keys(CAS).sort(function(a,b){return (cnt[b]||0)-(cnt[a]||0)||casaN(a).localeCompare(casaN(b));});
  var sameP=S.casas&&PERU.length&&S.casas.length===PERU.length&&PERU.every(function(c){return S.casas.indexOf(c)>=0;});
  return '<button type="button" data-pre="peru" class="'+(sameP?'on':'')+'" title="Apuesta Total, Bet4, BetWarrior, Rushbet, Jokerbet, Retabet y Betara (Totogaming)">🇵🇪 Mis casas Perú</button>'
   +'<button type="button" data-pre="jb" title="Al menos una pata en Jokerbet o Betara (Totogaming) y beneficio de 1 % o más">🎯 Jokerbet/Betara ≥ 1 %</button>'
   +'<button type="button" data-pre="mis">Mis casas guardadas</button><button type="button" data-pre="todas" class="'+(!S.casas?'on':'')+'">Todas</button>'
   +'<span style="font-size:.78rem;color:var(--mt,#6b7280);display:block;margin:4px 0">Doradobet (y su plataforma VirtualSoft) no está en la fuente de datos: no hay cuotas automáticas. Usa la pestaña «🏠 Mi casa (Doradobet)»: escribes su cuota y te dice si tiene ventaja.</span>'
   +ids.map(function(b){var on=S.casas&&S.casas.indexOf(b)>=0,n=cnt[b]||0;return '<button type="button" data-b="'+esc(b)+'" class="'+(on?'on':'')+(n?'':' off')+'">'+esc(casaN(b))+(CAS[b].s?' ★':'')+' <i>'+n+'</i></button>';}).join('');}
function chipsDeps(){var cnt={};R.forEach(function(r){if(visible(r)&&pasa(r,'deps'))cnt[r.d]=(cnt[r.d]||0)+1;});
  return Object.keys(DEP).sort(function(a,b){return (cnt[b]||0)-(cnt[a]||0);}).map(function(d){var on=S.deps&&S.deps.indexOf(d)>=0;return '<button type="button" data-d="'+esc(d)+'" class="'+(on?'on':'')+((cnt[d]||0)?'':' off')+'">'+(ICON[d]||'')+' '+esc(DEP[d])+' <i>'+(cnt[d]||0)+'</i></button>';}).join('');}
function nFiltros(){var n=0;if(S.casas)n++;if(S.deps)n++;if(S.bmin!==''||S.bmax!=='')n++;if(S.patas)n++;if(S.cat!=='todos')n++;if(S.simple)n++;if(S.noesp)n++;if(S.nolay)n++;if(S.fresh)n++;if(S.vent)n++;if(S.q)n++;if(S.pmmin)n++;if(S.fumax)n++;return n;}

var PG=[];
function render(){
  var L=lista(),total=L.length,pages=Math.max(1,Math.ceil(total/PAGE));if(pag>=pages)pag=pages-1;if(pag<0)pag=0;
  var nf_=nFiltros(),b=q('.fbtn .xnb');b.style.display=nf_?'':'none';b.textContent=nf_;
  q('.noc').textContent=OCULTAS.length?OCULTAS.length:'';
  q('.titulo').innerHTML='Se han encontrado '+total.toLocaleString('es-PE')+' '+NOUN+'<small>'+(total<R.length?'de '+R.length+' en total · ':'')+'lectura '+haceMin(GEN)+(Date.now()-GEN>30*60000?' · probablemente caducada':'')+'</small>';
  qq('.pg-prev').forEach(function(x){x.disabled=pag<=0;});qq('.pg-next').forEach(function(x){x.disabled=pag>=pages-1;});
  q('.casas').innerHTML=chipsCasas();q('.deps').innerHTML=chipsDeps();
  PG=L.slice(pag*PAGE,pag*PAGE+PAGE);
  q('.tabla').innerHTML=PG.length?PG.map(blkHTML).join(''):'<div class="sbt-vacio"><b>Ninguna apuesta cumple estos filtros.</b><br>'+(R.length?'Prueba con «Restablecer filtros» o con «Al menos una pata» en vez de «Todas las patas en esas casas».':'La fuente no devolvió '+NOUN+' en esta lectura. Es normal: aparecen y desaparecen en minutos.')+(D.prueba&&!MID&&S.bmin!==''&&+S.bmin>=1?'<br><br><b>Ojo:</b> con el token gratuito de SureBet el máximo que entrega es 0,98 %; por encima de 1 % hace falta un plan de pago (se activa con el secreto SUREBET_API_TOKEN, sin tocar nada más).':'')+'</div>';
  $$('.sbt-blk',q('.tabla')).forEach(function(bk,i){var r=PG[i];if(ABIERTAS[r.id])fillCalc($('.sbt-calc',bk),r);});
  qq('.xseg').forEach(function(sg){var id=sg.dataset.s;$$('button',sg).forEach(function(x){x.classList.toggle('on',String(S[id])===x.dataset.v);});});
  q('.play').textContent=S.auto?'Auto: sí':'Auto: no';q('.play').title=S.auto?'Pausar la actualización automática':'Reanudar la actualización automática';
}
function cargarUI(){q('.q').value=S.q;q('.orden').value=S.orden;q('.bmin').value=S.bmin;q('.bmax').value=S.bmax;q('.fresh').value=S.fresh;q('.vent').value=S.vent;
  var e=q('.simple');if(e)e.checked=!!S.simple;q('.noesp').checked=!!S.noesp;q('.nolay').checked=!!S.nolay;
  if(MID){q('.pmmin').value=S.pmmin;q('.pmminv').textContent=S.pmmin+' %';q('.fumax').value=S.fumax;}}
function cambio(){pag=0;guardar();render();}
function reset(){S=Object.assign({},DEF,{auto:S.auto});cargarUI();cambio();}

root.addEventListener('click',function(ev){var t=ev.target;if(!t.closest)return;
  var pr=t.closest('button[data-pre]');if(pr){var p=pr.dataset.pre;
    if(p==='jb'){S.casas=['jokerbet','totogaming'].filter(function(c){return CAS[c];});if(!S.casas.length)S.casas=['jokerbet','totogaming'];S.modo='alguna';S.bmin=1;S.bmax='';q('.bmin').value=1;q('.bmax').value='';cambio();return;}
    if(p==='peru')S.casas=PERU.length?PERU.slice():null;else if(p==='todas')S.casas=null;
    else{var m=lsGet('scout.vb.miscasas',null);if(m&&m.length){S.casas=m.filter(function(x){return CAS[x];});if(!S.casas.length)S.casas=null;}else{alert('Aún no guardaste «Mis casas»: elige tus casas y pulsa «Guardar como mis casas».');return;}}
    cambio();return;}
  var bb=t.closest('.casas button[data-b]');if(bb){var b=bb.dataset.b;if(!S.casas)S.casas=[b];else{var i=S.casas.indexOf(b);if(i>=0)S.casas.splice(i,1);else S.casas.push(b);if(!S.casas.length)S.casas=null;}cambio();return;}
  var bd=t.closest('.deps button[data-d]');if(bd){var d=bd.dataset.d;if(!S.deps)S.deps=[d];else{var j=S.deps.indexOf(d);if(j>=0)S.deps.splice(j,1);else S.deps.push(d);if(!S.deps.length)S.deps=null;}cambio();return;}
  var sg=t.closest('.xseg button');if(sg){var id=sg.parentNode.dataset.s;S[id]=sg.dataset.v;cambio();return;}
  var a=t.closest('[data-act]');if(!a)return;var act=a.dataset.act,bk=a.closest('.sbt-blk');
  if(!bk)return;var r=PG[$$('.sbt-blk',q('.tabla')).indexOf(bk)];if(!r)return;
  if(act==='ev'){S.q=r.h;q('.q').value=S.q;cambio();return;}
  if(act==='calc'){ABIERTAS[r.id]=!ABIERTAS[r.id];var c=$('.sbt-calc',bk);c.classList.toggle('on',!!ABIERTAS[r.id]);if(ABIERTAS[r.id]){c.innerHTML=calcHTML(r);fillCalc(c,r);}return;}
  if(act==='hide'){OCULTAS.push(r.id);cambio();return;}
  if(act==='hidecasa'){var base=S.casas||Object.keys(CAS);S.casas=base.filter(function(x){return !r.l.some(function(l){return l.b===x;});});if(!S.casas.length)S.casas=null;cambio();return;}
  if(act==='hideev'){R.forEach(function(x){if(x._k===r._k)OCULTAS.push(x.id);});cambio();return;}
  if(act==='pin'){if(FIJAS[r.id])delete FIJAS[r.id];else{var cp=JSON.parse(JSON.stringify(r));FIJAS[r.id]={r:cp,ts:Date.now()};var ks=Object.keys(FIJAS);if(ks.length>20)delete FIJAS[ks[0]];}guardar();render();return;}
  if(act==='copy'){var tx=(r.h+' – '+r.a+' · '+fecha(r.i)+' · '+(MID?'EV '+pct(r.ev):pct(r.pf))+'\n'+r.l.map(function(l){return casaN(l.b)+' · '+l.m+' @ '+l.o;}).join('\n'));
    try{navigator.clipboard.writeText(tx);a.textContent='✓ Copiado';}catch(e){prompt('Copia:',tx);}return;}
});
root.addEventListener('input',function(ev){var t=ev.target;var c=t.closest&&t.closest('.sbt-calc');if(!c)return;var bk=c.closest('.sbt-blk'),r=PG[$$('.sbt-blk',q('.tabla')).indexOf(bk)];
  if(t.classList.contains('bn')){var v=parseFloat(t.value);if(v>0){BANCA.banca=v;lsSet('scout.sb.banca',BANCA);}}
  else if(t.classList.contains('mn')){BANCA.moneda=(t.value||'S/').slice(0,4);lsSet('scout.sb.banca',BANCA);}
  fillCalc(c,r);});
function on(sel,ev,fn){var e=q(sel);if(e)e.addEventListener(ev,fn);}
on('.q','input',function(){S.q=this.value;cambio();});
on('.orden','change',function(){S.orden=this.value;cambio();});
on('.bmin','change',function(){S.bmin=this.value;cambio();});on('.bmax','change',function(){S.bmax=this.value;cambio();});
on('.fresh','change',function(){S.fresh=+this.value;cambio();});on('.vent','change',function(){S.vent=+this.value;cambio();});
on('.simple','change',function(){S.simple=this.checked?1:0;cambio();});on('.noesp','change',function(){S.noesp=this.checked?1:0;cambio();});on('.nolay','change',function(){S.nolay=this.checked?1:0;cambio();});
if(MID){on('.pmmin','input',function(){S.pmmin=+this.value;q('.pmminv').textContent=S.pmmin+' %';cambio();});on('.fumax','change',function(){S.fumax=+this.value;cambio();});}
on('.reset','click',reset);
on('.fbtn','click',function(){var p=q('.fp'),a=!p.classList.contains('on');p.classList.toggle('on',a);this.classList.toggle('on',a);lsSet('scout.'+k+'.fabierto',a);});
on('.guardar','click',function(){if(!S.casas){alert('Primero elige tus casas y luego guarda.');return;}lsSet('scout.vb.miscasas',S.casas);var b=this;b.textContent='✓ Guardadas';setTimeout(function(){b.textContent='Guardar como mis casas';},1800);});
on('.clear','click',function(){if(!OCULTAS.length)return;OCULTAS=[];cambio();});
on('.play','click',function(){S.auto=S.auto?0:1;guardar();render();});
qq('.pg-prev').forEach(function(x){x.addEventListener('click',function(){if(pag>0){pag--;render();root.scrollIntoView();}});});
qq('.pg-next').forEach(function(x){x.addEventListener('click',function(){pag++;render();root.scrollIntoView();});});
on('.th-pf','click',function(){S.orden=S.orden==='pf_d'?'pf_a':'pf_d';q('.orden').value=S.orden;cambio();});
on('.th-f','click',function(){S.orden=S.orden==='f_a'?'f_d':'f_a';q('.orden').value=S.orden;cambio();});
document.addEventListener('scout-dom',function(){DOM=lsGet('scout.dominios',{});render();});
if(lsGet('scout.'+k+'.fabierto',false)){q('.fp').classList.add('on');q('.fbtn').classList.add('on');}
cargarUI();render();

// recarga automática: el proceso rápido regenera el JSON cada ~10 min; la página lo consulta cada minuto mientras la pestaña esté a la vista
var archivo=MID?'middles.json':'surebets.json';
function recargar(){var p=document.getElementById('p-'+(MID?'middles':'surebets'));if(!S.auto||!p||!p.classList.contains('on')||document.hidden)return;
  if(!/^https?:$/.test(location.protocol))return;
  fetch(archivo+'?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(d){
    if(d&&d.r&&d.gen&&d.gen>GEN){cargar(d);render();}}).catch(function(){});}
setInterval(recargar,60000);
document.addEventListener('visibilitychange',function(){if(!document.hidden)recargar();});
document.addEventListener('click',function(e){if(e.target.dataset&&e.target.dataset.tab===(MID?'middles':'surebets'))setTimeout(recargar,50);});
}
iniciar('sb');iniciar('md');
})();
"""

_ORDEN_SB = ('<option value="pf_d">Mayor beneficio</option><option value="pf_a">Menor beneficio</option><option value="f_a">Más próximas</option>'
             '<option value="f_d">Más lejanas</option><option value="fresco">Lectura más reciente</option>')
_ORDEN_MD = ('<option value="pf_d">Mayor valor esperado</option><option value="pf_a">Menor valor esperado</option><option value="f_a">Más próximas</option>'
             '<option value="f_d">Más lejanas</option><option value="fresco">Lectura más reciente</option>')


def panel_html(web, tipo="surebets"):
    """Cuerpo del panel. `web` es el dict de surebets_feed.para_web(tipo) (o None)."""
    mid = tipo == "middles"
    k = "md" if mid else "sb"
    web = web or {"gen": 0, "prueba": True, "vivo": False, "tipo": tipo, "casas": {}, "deportes": {}, "r": []}
    datos = json.dumps(web, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    prueba = ("<div class='sbt-av w'><b>Modo prueba:</b> con el token público de SureBet entran pocas apuestas y con márgenes pequeños. "
              "Un plan de pago entrega más volumen; el panel funciona igual.</div>") if web.get("prueba") else ""
    benef = "Valor esperado (EV)" if mid else "Beneficio"
    if mid:
        info = """<li>Una <b>apuesta al medio</b> son dos apuestas con líneas que se solapan en casas distintas (por ejemplo «más de 2,5» y «menos de 3,5»). Si el resultado cae en el <b>medio</b> ganas las dos; si cae fuera ganas una y pierdes la otra.</li>
<li>La cifra grande es el <b>valor esperado (EV)</b>: lo que ganas de media por unidad apostada si las probabilidades justas de la fuente son correctas. Debajo: «resultado si cae en el medio / probabilidad» y «resultado si cae fuera / probabilidad». Las apuestas se reparten para que, fuera del medio, cobres lo mismo gane la pata que gane.</li>
<li><b>No es dinero seguro:</b> un EV pequeño puede perderse muchas veces seguidas. Mira siempre la pérdida de «fuera del medio» antes de apostar. Las patas «contra» de exchanges (Betfair, Smarkets) se pagan con responsabilidad, no con la apuesta.</li>"""
    else:
        info = """<li>Una <b>apuesta segura</b> son dos o tres apuestas en casas distintas que, juntas, garantizan ganancia sea cual sea el resultado. En la calculadora (🧮) escribes <b>tu cuota real</b> y se recalcula el reparto.</li>
<li><b>Duran minutos.</b> La mayoría son cuotas viejas o errores que la casa corrige. Mira «creada / última lectura»: si pasa de 10–15 min, probablemente ya no existe.</li>
<li><b>Riesgos reales:</b> que una pata cambie antes de apostar la otra, límites bajos, mercados que cada casa liquida con reglas distintas (⚠ especial / periodos) y que las casas limiten cuentas que hacen arbitraje. «Compuesta» = incluye líneas con reembolso parcial: el beneficio lo calcula la fuente y aquí no se reparte la apuesta.</li>"""
    sel_pm = ("""<div><label>Probabilidad mínima del medio <span class="pmminv" style="float:right">0 %</span></label><input type="range" class="pmmin" min="0" max="90" step="5" value="0"></div>
<div><label>Pérdida máxima fuera del medio</label><select class="fumax"><option value="0">Cualquiera</option><option value="1">Hasta −1 %</option><option value="5">Hasta −5 %</option><option value="10">Hasta −10 %</option><option value="25">Hasta −25 %</option></select></div>""") if mid else ""
    sel_patas = "" if mid else """<div><label>Número de patas</label><span class="xseg" data-s="patas"><button type="button" data-v="">Todas</button><button type="button" data-v="2">2</button><button type="button" data-v="3">3 o más</button></span></div>"""
    chk_simple = "" if mid else """<label class="ck"><input type="checkbox" class="simple"> Solo con reparto simple (sin «compuestas»)</label>"""
    return f"""<div class="sbt" id="{k}">
<div class="sbt-bar">
  <button class="tb fbtn" type="button" title="Filtros">☰ Filtros <span class="xnb" style="display:none"></span></button>
  <button class="tb clear" type="button" title="Mostrar de nuevo las apuestas ocultadas con la papelera">🗑 <span class="noc"></span></button>
  <button class="tb play" type="button">Auto: sí</button>
  <input class="q" type="search" placeholder="Buscar equipo, liga, casa o mercado…" aria-label="Buscar">
  <span class="sp"></span>
  <select class="orden" aria-label="Ordenar">{_ORDEN_MD if mid else _ORDEN_SB}</select>
  <button class="tb reset" type="button">Restablecer filtros</button>
</div>
<div class="sbt-fp fp">
  <h4>Casas de apuestas <small style="text-transform:none;letter-spacing:0">toca una para ver solo esa; toca más para sumar</small></h4>
  <div class="xchx casas"></div>
  <div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:8px;align-items:center"><span class="xseg" data-s="modo"><button type="button" data-v="todas">Todas las patas en esas casas</button><button type="button" data-v="alguna">Al menos una pata</button></span>
  <button class="tb guardar" type="button">Guardar como mis casas</button></div>
  <h4>Deporte</h4><div class="xchx deps"></div>
  <h4>Mercado</h4><span class="xseg" data-s="cat"><button type="button" data-v="todos">Todos</button><button type="button" data-v="principal">Solo principales (1X2, totales, hándicap)</button></span>
  <div class="g">
    <div><label>{benef} (mín – máx, %)</label><div class="two"><input type="number" class="bmin" step="0.1" placeholder="mín"><input type="number" class="bmax" step="0.1" placeholder="máx"></div></div>
    {sel_patas}{sel_pm}
    <div><label>Lectura de la fuente</label><select class="fresh"><option value="0">Cualquiera</option><option value="5">Menos de 5 min</option><option value="15">Menos de 15 min</option><option value="30">Menos de 30 min</option></select></div>
    <div><label>Empieza en</label><select class="vent"><option value="0">Cualquier momento</option><option value="3">Próximas 3 h</option><option value="12">Próximas 12 h</option><option value="24">Próximas 24 h</option><option value="72">Próximos 3 días</option></select></div>
    <div><label>Calidad del cálculo</label>{chk_simple}
      <label class="ck"><input type="checkbox" class="noesp"> Ocultar mercados especiales (corners, tarjetas…)</label>
      <label class="ck"><input type="checkbox" class="nolay"> Ocultar patas «contra» de exchanges</label></div>
  </div>
</div>
<div class="sbt-av w"><b>Solo prematch.</b> Lo <b>en vivo</b> no está disponible: la fuente (SureBet) no lo entrega; probé todas las opciones de su API y solo devuelve partidos que no han empezado.</div>
{prueba}
<div class="sbt-av"><details><summary>Cómo leer esta tabla</summary><ul>{info}
<li>Toca el nombre de la casa o ↗ para abrir el evento en esa casa; 🧮 abre la calculadora; 🗑 oculta; 📌 fija arriba aunque desaparezca; ⋮ más opciones. La flecha ▲▼ junto a la cuota marca cambios desde la lectura anterior de esta página.</li>
<li>Los datos se recargan solos cada minuto (botón «Auto» para pausar), pero la fuente se actualiza cada ~10 min. Confirma siempre las cuotas y las reglas en cada casa.</li></ul></details></div>
<div class="sbt-h"><h2 class="titulo"></h2><div class="sbt-pag"><button class="pg-prev" type="button">« anteriores</button><button class="pg-next" type="button">siguientes »</button></div></div>
<div class="sbt-th"><span class="th-pf">▼ {benef}</span><span>Casa de apuestas</span><span class="th-f">▲▼ fecha</span><span>Evento</span><span>Mercado</span><span class="r">Cuota</span><span></span></div>
<div class="tabla"></div>
<div class="sbt-pie"><div class="sbt-pag"><button class="pg-prev" type="button">« anteriores</button><button class="pg-next" type="button">siguientes »</button></div></div>
<script id="{k}-datos" type="application/json">{datos}</script>
</div>"""
