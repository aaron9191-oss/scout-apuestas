"""
valuebets_ui.py
---------------
Explorador interactivo de valuebets (HTML + CSS + JS puro, sin librerías ni servidores).
Los datos van incrustados en la propia página; todo el filtrado ocurre en el navegador.

Funciones: filtros por casa (con presets Perú / Sharps / Mis casas), deporte, tipo de mercado, EV, cuota, probabilidad,
tamaño del grupo de comparación, confirmación entre referencias, calidad y hora de inicio; búsqueda; varios órdenes;
vista por lista o por partido; "misma apuesta en otras casas"; calculadora con tu cuota y apuesta sugerida (Kelly
fraccionado con tope); exportación a CSV; enlace con tus filtros; recuerda tus ajustes en el navegador.
"""
import json

CSS_VB = r"""
.vb{--g:#0b6e4f}
.vb-hero{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0 8px}
.vb-stat{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:12px 14px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.vb-stat span{display:block;color:var(--mut);font-size:.76rem;text-transform:uppercase;letter-spacing:.04em}
.vb-stat strong{display:block;font-size:1.55rem;line-height:1.2;margin-top:2px}.vb-stat small{color:var(--mut)}
.vb-stat.hi strong{color:var(--ac)}
.vb-note{border:1px solid var(--bd);background:var(--card);border-radius:12px;padding:8px 14px;margin:8px 0;font-size:.9rem}
.vb-note summary{font-weight:600}.vb-note ul{margin:6px 0 4px;padding-left:20px}.vb-note li{margin:3px 0}
.vb-fbar{position:sticky;top:0;z-index:20;background:var(--bg);padding:10px 0 8px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;border-bottom:1px solid var(--bd)}
.vb-fbar input[type=search]{flex:1 1 220px;min-width:160px}
.vb input,.vb select,.vb button.bt{background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:10px;padding:8px 11px;font:inherit;font-size:.92rem}
.vb button.bt{cursor:pointer;font-weight:600}.vb button.bt:hover{border-color:var(--ac)}.vb button.bt.pri{background:var(--ac);color:#fff;border-color:var(--ac)}
.vb button.bt .nb{display:inline-block;min-width:18px;text-align:center;background:var(--ac);color:#fff;border-radius:9px;font-size:.75rem;padding:0 5px;margin-left:4px}
.vb-fpanel{display:none;background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:12px 14px;margin:10px 0}
.vb-fpanel.on{display:block}
.fg{margin:0 0 12px}.fg>label,.fg>.fl{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:.78rem;font-weight:700;color:var(--mut);text-transform:uppercase;letter-spacing:.04em;margin-bottom:6px}
.fg .fl small{font-weight:400;text-transform:none;letter-spacing:0}
.chx{display:flex;flex-wrap:wrap;gap:6px}
.chx button{background:var(--bg);color:var(--tx);border:1px solid var(--bd);border-radius:999px;padding:4px 11px;font:inherit;font-size:.85rem;cursor:pointer;display:inline-flex;gap:6px;align-items:center}
.chx button i{font-style:normal;color:var(--mut);font-size:.76rem}
.chx button.on{background:var(--acbg);border-color:var(--ac);color:var(--ac);font-weight:600}.chx button.on i{color:var(--ac)}
.chx button.pre{border-style:dashed}.chx button.off{opacity:.45}
.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px 18px}
.fgrid label{display:block;font-size:.78rem;font-weight:700;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
.fgrid input[type=range]{width:100%;padding:0;accent-color:var(--ac)}.fgrid .two{display:flex;gap:6px}.fgrid .two input{width:50%}
.fgrid select,.fgrid input[type=number]{width:100%;margin-top:4px}.rv{float:right;color:var(--tx);text-transform:none;font-weight:700}
.seg{display:inline-flex;border:1px solid var(--bd);border-radius:10px;overflow:hidden}
.seg button{background:var(--card);color:var(--tx);border:0;padding:7px 12px;font:inherit;font-size:.88rem;cursor:pointer}.seg button.on{background:var(--ac);color:#fff;font-weight:600}
.vb-tool{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin:12px 0 6px}
.vb-cnt{color:var(--mut);font-size:.9rem}
.vr{display:grid;grid-template-columns:78px minmax(0,1.6fr) minmax(0,1.2fr) 150px 130px 36px;grid-template-areas:"ev main mkt casa num x";gap:4px 12px;align-items:center;
  background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:10px 12px;margin:8px 0;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.vr:hover{border-color:var(--ac)}.vr.open{border-color:var(--ac);box-shadow:0 2px 10px rgba(0,0,0,.08)}
.vr-ev{grid-area:ev;text-align:center}.vr-main{grid-area:main;min-width:0}.vr-mkt{grid-area:mkt;font-weight:600;font-size:.92rem}
.vr-casa{grid-area:casa}.vr-num{grid-area:num;text-align:right}.vr-x{grid-area:x}
.vr-evt{font-weight:700;overflow:hidden;text-overflow:ellipsis}.vr-sub{color:var(--mut);font-size:.8rem;margin-top:1px}
.ev{display:inline-block;font-weight:800;font-size:1.05rem;border-radius:9px;padding:2px 9px;background:var(--acbg);color:var(--ac)}
.ev.e3{background:var(--ac);color:#fff}.ev.e0{background:var(--bg);color:var(--mut);border:1px solid var(--bd)}.ev.ng{background:var(--badbg);color:var(--bad)}
.gr{display:inline-block;margin-top:4px;font-weight:800;font-size:.78rem;border-radius:6px;padding:0 7px;border:1px solid var(--bd);cursor:help}
.gA{background:#0b6e4f;color:#fff;border-color:#0b6e4f}.gB{background:var(--acbg);color:var(--ac);border-color:var(--ac)}
.gC{background:var(--warnbg);color:var(--warn);border-color:var(--warn)}.gD{color:var(--mut)}
.casa{display:inline-block;font-weight:700;background:var(--bg);border:1px solid var(--bd);border-radius:8px;padding:1px 9px;font-size:.88rem}
.casa.pe{border-color:var(--ac);color:var(--ac)}.sh{color:#b7791f;margin-left:4px;cursor:help}
.go{color:var(--ac);text-decoration:none;font-weight:700}.go.ic{margin-left:6px;padding:0 5px;border:1px solid var(--ac);border-radius:6px;font-size:.8rem}.go.ic:hover,.go.btn:hover{background:var(--acbg)}
.go.btn{display:inline-block;padding:7px 14px;border:1px solid var(--ac);border-radius:9px;font-size:.95rem}
.odd{font-weight:800;font-size:1.3rem;line-height:1.1}.vr-num small{color:var(--mut);display:block;font-size:.76rem}
.vr-x button{width:34px;height:34px;border-radius:50%;border:1px solid var(--bd);background:var(--bg);color:var(--tx);cursor:pointer;font-size:1rem;line-height:1}
.vr.open .vr-x button{transform:rotate(180deg)}
.dots{letter-spacing:2px;color:var(--ac);font-size:.8rem}.dots s{text-decoration:none;color:var(--bd)}
.vr-det{grid-column:1/-1;border-top:1px dashed var(--bd);margin-top:8px;padding-top:10px;display:none}.vr.open .vr-det{display:block}
.det{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px 22px}
.det h4{margin:0 0 6px;font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;color:var(--mut)}
.det p{margin:4px 0;font-size:.9rem}.det ul{margin:4px 0;padding-left:18px;font-size:.9rem}
.det .calc{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.det .calc input{width:104px}
.det .big{font-size:1.05rem;font-weight:800}.det .si{color:var(--ac)}.det .no{color:var(--bad)}
.otras{width:100%;font-size:.86rem}.otras td,.otras th{padding:3px 6px}
.vg{display:flex;justify-content:space-between;gap:10px;align-items:baseline;margin:16px 0 4px;padding:0 2px}
.vg h3{margin:0;font-size:1.02rem}.vg span{color:var(--mut);font-size:.84rem}
.cxb{display:inline-block;font-size:.74rem;font-weight:700;border-radius:6px;padding:0 6px;margin-left:6px;border:1px solid var(--bd);cursor:help;white-space:nowrap}
.cxF{background:var(--acbg);color:var(--ac);border-color:var(--ac)}.cxC{background:var(--badbg);color:var(--bad);border-color:var(--bad)}.cxN{color:var(--mut)}
.mv{font-size:.76rem;font-weight:700;margin-left:6px;white-space:nowrap}.mv.up{color:var(--ac)}.mv.dn{color:var(--bad)}
.cxd .frm{font-family:ui-monospace,Menlo,Consolas,monospace;letter-spacing:2px;font-weight:700}.cxd li{margin:5px 0}
.cxd .w{color:var(--ac)}.cxd .l{color:var(--bad)}.cxd .e{color:var(--mut)}.cxd .nw a{color:inherit}
.vb-mas{display:block;margin:14px auto}
.vb-vacio{text-align:center;color:var(--mut);padding:36px 12px;border:1px dashed var(--bd);border-radius:14px;margin:12px 0}
.vb-banca{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:8px 14px;margin:14px 0}
.vb-banca .fgrid{margin-top:8px}
.warn-t{color:var(--warn)}
@media(max-width:820px){
  .vb-hero{grid-template-columns:repeat(3,1fr);gap:6px}.vb-stat{padding:8px 9px}.vb-stat strong{font-size:1.15rem}.vb-stat span{font-size:.64rem}.vb-stat small{display:none}
  .vr{grid-template-columns:62px minmax(0,1fr) 36px;grid-template-areas:"ev main x" "ev mkt mkt" "casa num num";row-gap:6px}
  .vr-num{text-align:left;display:flex;align-items:baseline;gap:10px;justify-content:flex-end}.vr-num small{display:inline}
  .vb-fbar{top:0}
}
@media print{.vb-fbar,.vb-fpanel,.vr-x{display:none}}
"""

JS_VB = r"""
(function(){
'use strict';
var node=document.getElementById('vb-datos'); if(!node) return;
var D; try{D=JSON.parse(node.textContent);}catch(e){return;}
var R=D.r||[], CAS=D.casas||{}, DEP=D.deportes||{};
function $(s,r){return (r||document).querySelector(s);} function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
var DOM=lsGet('scout.dominios',{});
function url(r){var w=r&&r.w;if(!(typeof w==='string'&&/^https?:\/\//i.test(w)))return '';
  var h=DOM[r.b];if(h){h=String(h).replace(/^https?:\/\//i,'').replace(/[\/?#].*$/,'').trim();if(/^[a-z0-9.-]+$/i.test(h)){try{var x=new URL(w);x.hostname=h;return x.toString();}catch(e){}}}
  return w;}
function goA(r,txt,cls){var u=url(r);return u?'<a class="'+(cls||'go')+'" href="'+esc(u)+'" target="_blank" rel="noopener noreferrer" title="Abrir este evento en '+esc((CAS[r.b]||{n:r.b}).n)+' (se abre en otra pestaña)">'+txt+'</a>':'';}
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function lsGet(k,d){try{var v=localStorage.getItem(k);return v?JSON.parse(v):d;}catch(e){return d;}}
function lsSet(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
function norm(s){return String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
var ICON={Football:'⚽',Basketball:'🏀',Tennis:'🎾',Hockey:'🏒',Volleyball:'🏐',Handball:'🤾',TableTennis:'🏓',AmericanFootball:'🏈'};
var DEF={cx:'',tend:'',nobs:1,casas:null,deps:null,vars:null,cat:'todos',ev:0,cmin:'',cmax:'',pmin:0,gmin:0,kmin:1,smin:0,vent:0,q:'',orden:'rec',vista:'lista'};
var PAGE=60, shown=PAGE, OPEN={}, NOW=Date.now();
var PERU=Object.keys(CAS).filter(function(c){return CAS[c].pe;}), SHARPS=Object.keys(CAS).filter(function(c){return CAS[c].s;});

// ---------- estado (URL > navegador > defecto)
function fromURL(){try{var m=/[?&]f=([^&#]+)/.exec(location.search);if(m)return JSON.parse(decodeURIComponent(escape(atob(decodeURIComponent(m[1])))));}catch(e){}return {};}
var S=Object.assign({},DEF,lsGet('scout.vb.estado',{}),fromURL());
['casas','deps','vars'].forEach(function(k){if(S[k]){var ok=k==='casas'?CAS:(k==='deps'?DEP:null);
  if(ok)S[k]=S[k].filter(function(x){return ok[x];}); if(!S[k]||!S[k].length)S[k]=null;}});
var BANCA=Object.assign({banca:1000,moneda:'S/',kelly:0.25},lsGet('scout.vb.banca',{}));
function guardar(){lsSet('scout.vb.estado',S);
  var delta={};Object.keys(DEF).forEach(function(k){if(JSON.stringify(S[k])!==JSON.stringify(DEF[k]))delta[k]=S[k];});
  try{var q=Object.keys(delta).length?'?f='+encodeURIComponent(btoa(unescape(encodeURIComponent(JSON.stringify(delta))))):'';
    history.replaceState(null,'',location.pathname+q+location.hash);}catch(e){}}

// ---------- cálculos por apuesta
function efec(o,c){return 1+(o-1)*(1-(c||0));}
R.forEach(function(r,i){r._i=i;r._c=(r.cx!=null&&r.cx>=0)?(D.ctx||[])[r.cx]:null;r._ev0=(r.q0*efec(r.o0,r.c)-1)*100;r._ev=(r.q*efec(r.o,r.c)-1)*100;r._fair=1/r.q;r._g=r.s>=7?'A':(r.s>=5?'B':(r.s>=3?'C':'D'));
  r._mv=r._ev-r._ev0;r._x=norm([r.h,r.a,r.t,r.m,(CAS[r.b]||{}).n||r.b,DEP[r.d]||r.d].join(' '));r._k=r.h+'|'+r.a+'|'+r.i+'|'+r.m;});
var POR={};R.forEach(function(r){(POR[r._k]=POR[r._k]||[]).push(r);});
var GTXT={A:'Muy fiable: grupo de comparación grande, confirmada por las 3 referencias, mercado principal.',B:'Fiable: buena base de comparación.',C:'Fiabilidad media: pocos datos o mercado secundario.',D:'Poco fiable: grupo pequeño, mercado exótico o cuota muy alta.'};

function pasa(r,omit){
  if(omit!=='casas'&&S.casas&&S.casas.indexOf(r.b)<0)return false;
  if(omit!=='deps'&&S.deps&&S.deps.indexOf(r.d)<0)return false;
  if(omit!=='vars'&&S.vars&&S.vars.indexOf(r.v)<0)return false;
  if(r.i<=NOW)return false;
  if(S.cat==='principal'&&!r.p)return false; if(S.cat==='secundario'&&r.p)return false;
  if(r._ev<S.ev)return false;
  if(S.cmin!==''&&r.o<+S.cmin)return false; if(S.cmax!==''&&r.o>+S.cmax)return false;
  if(r.q*100<S.pmin||r.g<S.gmin||r.k<S.kmin||r.s<S.smin||r.n<S.nobs)return false;
  if(S.cx){var v=r.cv||'-';
    if(S.cx==='datos'&&'FCN'.indexOf(v)<0)return false; if(S.cx==='favor'&&v!=='F')return false;
    if(S.cx==='nocontra'&&v==='C')return false; if(S.cx==='contra'&&v!=='C')return false;}
  if(S.tend){var m=r.n>=2?r._mv:0;
    if(S.tend==='sube'&&!(m>=0.5))return false; if(S.tend==='nobaja'&&m<=-0.5)return false; if(S.tend==='baja'&&!(m<=-0.5))return false;}
  if(S.vent&&(r.i-NOW)>S.vent*36e5)return false;
  if(S.q){var t=norm(S.q).split(/\s+/);for(var j=0;j<t.length;j++){if(t[j]&&r._x.indexOf(t[j])<0)return false;}}
  return true;}
function cr(r){return r.cv==='F'?1:(r.cv==='C'?-1:0);}
var ORD={rec:function(a,b){return (b.s-a.s)||(cr(b)-cr(a))||(b._ev-a._ev);},ctx:function(a,b){return (cr(b)-cr(a))||(b.s-a.s)||(b._ev-a._ev);},ev:function(a,b){return b._ev-a._ev;},fecha:function(a,b){return a.i-b.i||b._ev-a._ev;},
  cuota:function(a,b){return b.o-a.o;},prob:function(a,b){return b.q-a.q;},grupo:function(a,b){return b.g-a.g;},calidad:function(a,b){return (b.s-a.s)||(b.k-a.k);}};

// ---------- formato
function f2(x){return x.toFixed(2);} function f1(x){return x.toFixed(1);}
function sg(x,d){return (x>=0?'+':'')+x.toFixed(d==null?1:d);}
function fecha(ms){try{return new Date(ms).toLocaleString('es',{weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});}catch(e){return new Date(ms).toISOString();}}
function rel(ms){var d=ms-Date.now();if(d<=0)return 'ya empezó';var m=Math.round(d/6e4);if(m<60)return 'en '+m+' min';var h=Math.floor(m/60);
  return h<48?'en '+h+' h '+(m%60)+' min':'en '+Math.round(h/24)+' días';}
function hace(ms){var m=Math.max(0,Math.round((Date.now()-ms)/6e4));if(m<60)return m+' min';var h=Math.floor(m/60);return h<48?h+' h':Math.round(h/24)+' días';}
function evCls(e){return e>=4?'e3':(e>=0.5?'':(e>=0?'e0':'ng'));}
function dots(k){var n=D.pasadas_config||3,s='';for(var i=0;i<n;i++)s+=i<k?'●':'<s>●</s>';return '<span class="dots" title="Confirmada por '+k+' de '+n+' referencias distintas de casas">'+s+'</span>';}

// ---------- apuesta sugerida (Kelly fraccionado con tope del 3 %)
function stake(r,cuota){var o=efec(cuota||r.o,r.c),p=r.q,f=(p*o-1)/(o-1);if(!(f>0))return 0;var fr=Math.min(f*BANCA.kelly,0.03);return BANCA.banca*fr;}
function money(x){return BANCA.moneda+' '+x.toFixed(x>=100?0:2);}

// ---------- vistas
var CXT={F:['🌦 a favor','El contexto del partido respalda esta apuesta.'],C:['⚠ en contra','El contexto del partido contradice esta apuesta.'],N:['contexto neutro','El contexto no inclina la balanza.']};
function chipsHTML(r){
  var h='';
  if(r.cv&&CXT[r.cv])h+='<span class="cxb cx'+r.cv+'" title="'+esc(CXT[r.cv][1]+' '+(r.cn||''))+'">'+CXT[r.cv][0]+'</span>';
  if(r.n>=2&&Math.abs(r._mv)>=0.5)h+='<span class="mv '+(r._mv>0?'up':'dn')+'" title="EV al verla por primera vez: '+sg(r._ev0)+'%. Ahora: '+sg(r._ev)+'%.">'+(r._mv>0?'▲':'▼')+' '+sg(r._mv)+' pp</span>';
  return h;}
function rowHTML(r){
  var c=CAS[r.b]||{n:r.b},open=OPEN[r._i];
  return '<article class="vr'+(open?' open':'')+'" data-i="'+r._i+'">'
   +'<div class="vr-ev"><span class="ev '+evCls(r._ev)+'">'+sg(r._ev)+'%</span><br><span class="gr g'+r._g+'" title="'+esc(GTXT[r._g])+'">'+r._g+'</span></div>'
   +'<div class="vr-main"><div class="vr-evt">'+esc(r.h)+' – '+esc(r.a)+'</div><div class="vr-sub">'+(ICON[r.d]||'')+' '+esc(r.t)+' · '+esc(fecha(r.i))+' · <span class="cd" data-i2="'+r.i+'">'+rel(r.i)+'</span>'+chipsHTML(r)+'</div></div>'
   +'<div class="vr-mkt">'+esc(r.m)+(r.p?'':' <span class="tag">secundario</span>')+'</div>'
   +'<div class="vr-casa"><span class="casa'+(c.pe?' pe':'')+'">'+esc(c.n)+'</span>'+goA(r,'↗','go ic')+(c.s?'<span class="sh" title="Casa de referencia (sharp): sus cuotas suelen ser las más precisas del mercado">★</span>':'')+'<br>'+dots(r.k)+'</div>'
   +'<div class="vr-num"><span class="odd">'+f2(r.o)+'</span><small>justa '+f2(r._fair)+' · '+f1(r.q*100)+'%</small></div>'
   +'<div class="vr-x"><button type="button" aria-expanded="'+(open?'true':'false')+'" aria-label="Detalles">▾</button></div>'
   +'<div class="vr-det">'+(open?detHTML(r):'')+'</div></article>';}

function detHTML(r){
  var otras=(POR[r._k]||[]).filter(function(x){return x!==r;}).sort(function(a,b){return b._ev-a._ev;}).slice(0,8);
  var tab=otras.length?'<table class="otras"><thead><tr><th>Casa</th><th class="n">Cuota</th><th class="n">EV</th></tr></thead><tbody>'+otras.map(function(x){
    return '<tr><td>'+esc((CAS[x.b]||{n:x.b}).n)+' '+goA(x,'↗','go ic')+'</td><td class="n">'+f2(x.o)+'</td><td class="n">'+sg(x._ev)+'%</td></tr>';}).join('')+'</tbody></table>':'<p class="nota">Ninguna otra casa marca valor en esta misma apuesta.</p>';
  var dq=(r.q-r.q0)*100,tend=r.n<2?'primera lectura':(Math.abs(dq)<0.3?'estable':(dq>0?'la probabilidad justa subió '+f1(dq)+' pp (la señal se fortaleció)':'la probabilidad justa bajó '+f1(-dq)+' pp (la señal se debilitó)'));
  return '<div class="det"><div>'+(url(r)?'<p>'+goA(r,'Ir al evento en '+esc((CAS[r.b]||{n:r.b}).n)+' ↗','go btn')+'</p>'+((CAS[r.b]||{}).nt?'<p class="nota">ℹ '+esc(CAS[r.b].nt)+'</p>':''):'<p class="nota">Esta casa no entregó enlace directo: búscalo en su sitio.</p>')+'<h4>Cálculo</h4>'
   +'<p>Cuota ofrecida <b>'+f2(r.o)+'</b> · cuota justa <b>'+f2(r._fair)+'</b> · prob. justa <b>'+f1(r.q*100)+'%</b>'+(r.c?' · comisión '+f1(r.c*100)+'%':'')+'</p>'
   +'<p>EV = '+f1(r.q*100)+'% × '+f2(efec(r.o,r.c))+' − 1 = <b>'+sg(r._ev,2)+'%</b></p>'
   +'<h4 style="margin-top:12px">Tu cuota real</h4><div class="calc"><input type="text" inputmode="decimal" class="calc-in" placeholder="ej. '+f2(r.o)+'" aria-label="Tu cuota"><span class="big res"></span></div>'
   +'<p class="big stk">Apuesta sugerida: '+(stake(r)>0?money(stake(r)):'no apostar')+'</p><p class="nota">Kelly 1/'+Math.round(1/BANCA.kelly)+' con tope del 3 % de tu banca ('+money(BANCA.banca)+'). Es una guía, no una orden.</p></div>'
   +'<div><h4>Qué tan fiable es</h4><ul><li>Calidad <b>'+r._g+'</b> ('+r.s+'/9). '+esc(GTXT[r._g])+'</li><li>Comparada con <b>'+r.g+'</b> cuotas de otras casas.</li>'
   +'<li>Confirmada por <b>'+r.k+' de '+(D.pasadas_config||3)+'</b> referencias distintas.</li><li>Vista por primera vez hace '+hace(r.f)+' (cuota '+f2(r.o0)+', prob. '+f1(r.q0*100)+'%); '+tend+'.</li>'
   +'<li>'+(r.p?'Mercado principal.':'Mercado secundario: límites de apuesta bajos y sin validación propia.')+'</li></ul></div>'
   +'<div><h4>Misma apuesta en otras casas</h4>'+tab+'</div>'+ctxDet(r)+'</div>';}
function formaHTML(f){if(!f||!f.r)return '<span class="e">sin datos</span>';return '<span class="frm">'+f.r.split('').map(function(x){return '<span class="'+(x==='G'?'w':(x==='P'?'l':'e'))+'">'+x+'</span>';}).join('')+'</span>';}
function ctxDet(r){
  var c=r._c;
  if(!c)return '<div class="cxd"><h4>Contexto del partido</h4><p class="nota">'+esc(r.cn||'Sin datos de contexto: esta valuebet se juzga solo por cuotas.')+'</p></div>';
  var fo=c.fo||{},cl=c.cl,li=[];
  if(cl)li.push('Clima en '+esc(cl.ci||'la sede')+': '+(cl.t!=null?Math.round(cl.t)+' °C':'—')+(cl.hu!=null?', humedad '+Math.round(cl.hu)+'%':'')+(cl.ll!=null?', lluvia '+cl.ll+' mm':'')+'.');
  else li.push('Clima: sin pronóstico para esta sede.');
  li.push('Forma (G ganó, E empató, P perdió; más reciente primero):<br>'+esc(c.h)+' '+formaHTML(fo.local)+(fo.local&&fo.local.d!=null?' · descansó '+fo.local.d+' d':'')+'<br>'+esc(c.a)+' '+formaHTML(fo.visitante)+(fo.visitante&&fo.visitante.d!=null?' · descansó '+fo.visitante.d+' d':''));
  var ba=c.ba||{},al=c.al||{};
  function bajasTxt(k,nom){var b=ba[k];if(!b)return '';if(!b.l.length)return '<li><b>'+esc(nom)+'</b>: sin bajas relevantes según FPL.</li>';
    return '<li><b>Bajas '+esc(nom)+'</b> ('+b.n+'): '+b.l.map(function(x){return esc(x.n)+' ('+x.p+', '+x.s+(x.c!=null&&x.s==='duda'?' '+x.c+'%':'')+')';}).join(', ')+'.</li>';}
  var bt=bajasTxt('l',c.h)+bajasTxt('v',c.a);
  if(bt)li.push('<ul style="margin:2px 0 0;padding-left:16px">'+bt+'</ul>');
  else if(c.lg&&/inglaterra|england|premier/i.test(c.lg+''))li.push('Bajas: sin datos de FPL para este equipo.');
  else li.push('Bajas y lesiones: no hay fuente gratuita para esta liga (solo Premier League).');
  function onceTxt(k,nom){var a=al[k];if(!a)return '';var rot=a.c==null?'':(a.c>=4?' <span class="l">· rotación: '+a.c+' cambios vs su once anterior</span>':' · '+a.c+' cambios vs su once anterior');
    return esc(nom)+': '+esc(a.f||'formación n/d')+rot;}
  var ot=[onceTxt('l',c.h),onceTxt('v',c.a)].filter(Boolean);
  li.push(ot.length?'Once confirmado → '+ot.join(' | '):'Alineaciones: aún no confirmadas (salen ~1 h antes del partido).');
  var fx=(c.fx||[]).slice(0,4).map(function(x){return '<li><b>'+esc(x.n)+'</b> ('+esc(x.eq)+'): '+esc(x.x)+'</li>';}).join('');
  var nw=(c.nw||[]).map(function(n){return '<li class="nw">'+esc(n.eq)+': '+(n.u?'<a href="'+esc(n.u)+'" target="_blank" rel="noopener">'+esc(n.t)+'</a>':esc(n.t))+'</li>';}).join('');
  return '<div class="cxd"><h4>Contexto del partido <span class="cxb cx'+(r.cv||'N')+'">'+((CXT[r.cv]||CXT.N)[0])+'</span></h4><p>'+esc(r.cn||'')+'</p><ul>'+li.map(function(x){return '<li>'+x+'</li>';}).join('')+'</ul>'
   +(fx?'<h4 style="margin-top:10px">Factores activos</h4><ul>'+fx+'</ul>':'')+(nw?'<h4 style="margin-top:10px">Noticias leídas</h4><ul>'+nw+'</ul>':'')
   +'<p class="nota">Datos del '+c.cp+'% de las fuentes. Aviso: el backtest no pudo demostrar que el contexto mejore las predicciones; úsalo para descartar apuestas dudosas.</p></div>';}

function chip(g,id,label,cnt,on,extra){return '<button type="button" data-g="'+g+'" data-v="'+esc(id)+'" class="'+(on?'on':'')+(cnt===0?' off':'')+(extra||'')+'">'+esc(label)+(cnt!=null?' <i>'+cnt+'</i>':'')+'</button>';}
function renderChips(){
  function cuenta(key,omit,fn){var m={};R.forEach(function(r){if(pasa(r,omit)){var k=fn(r);m[k]=(m[k]||0)+1;}});return m;}
  var cc=cuenta('casas','casas',function(r){return r.b;}),cd=cuenta('deps','deps',function(r){return r.d;}),cv=cuenta('vars','vars',function(r){return r.v;});
  var ids=Object.keys(CAS).sort(function(a,b){return (cc[b]||0)-(cc[a]||0);});
  var pres='<button type="button" class="pre'+(S.casas&&PERU.length&&sameSet(S.casas,PERU)?' on':'')+'" data-pre="peru" title="Apuesta Total, Bet4, BetWarrior, Rushbet, Jokerbet, Retabet y Betara (Totogaming)">🇵🇪 Perú + Jokerbet + Betara</button>'
   +'<button type="button" class="pre'+(S.casas&&sameSet(S.casas,SHARPS)?' on':'')+'" data-pre="sharp">★ Sharps</button>'
   +'<button type="button" class="pre" data-pre="mis">Mis casas</button><button type="button" class="pre'+(!S.casas?' on':'')+'" data-pre="todas">Todas</button>'
   +'<span style="font-size:.78rem;color:var(--mt,#6b7280);display:block;margin:4px 0">Doradobet (y su plataforma VirtualSoft) no está en la fuente de datos: no hay cuotas automáticas. Usa la pestaña «🏠 Mi casa (Doradobet)»: escribes su cuota y te dice si tiene ventaja.</span>';
  $('#vb-casas').innerHTML=pres+ids.map(function(c){return chip('casas',c,CAS[c].n+(CAS[c].s?' ★':''),cc[c]||0,!S.casas||S.casas.indexOf(c)>-1);}).join('');
  $('#vb-deps').innerHTML=Object.keys(DEP).sort(function(a,b){return (cd[b]||0)-(cd[a]||0);}).map(function(d){return chip('deps',d,(ICON[d]||'')+' '+DEP[d],cd[d]||0,!S.deps||S.deps.indexOf(d)>-1);}).join('');
  var vs=Object.keys(cv).sort(function(a,b){return cv[b]-cv[a];}).slice(0,12);
  var allv={};R.forEach(function(r){allv[r.v]=(allv[r.v]||0)+1;});
  var vk=Object.keys(allv).sort(function(a,b){return allv[b]-allv[a];}).slice(0,12);
  $('#vb-vars').innerHTML=vk.map(function(v){return chip('vars',v,v||'Otros',cv[v]||0,!S.vars||S.vars.indexOf(v)>-1);}).join('');}
function sameSet(a,b){return a.length===b.length&&a.every(function(x){return b.indexOf(x)>-1;});}

function stats(L){
  var n=L.length,mx=n?Math.max.apply(null,L.map(function(r){return r._ev;})):0,av=n?L.reduce(function(s,r){return s+r._ev;},0)/n:0;
  var cas={},par={},a=0;L.forEach(function(r){cas[r.b]=1;par[r._k.split('|').slice(0,3).join('|')]=1;if(r._g==='A')a++;});
  function c(t,v,s,h){return '<div class="vb-stat'+(h?' hi':'')+'"><span>'+t+'</span><strong>'+v+'</strong>'+(s?'<small>'+s+'</small>':'')+'</div>';}
  $('#vb-hero').innerHTML=c('Valuebets',n,'de '+R.filter(function(r){return r.i>NOW;}).length+' vigentes')+c('Mejor EV',n?sg(mx)+'%':'—','teórico, según el consenso',true)
   +c('EV medio',n?sg(av)+'%':'—','')+c('Partidos',Object.keys(par).length,Object.keys(cas).length+' casas')+c('Calidad A',a,'las más fiables',a>0)
   +c('Contexto a favor',L.filter(function(r){return r.cv==='F';}).length,'de '+L.filter(function(r){return 'FCN'.indexOf(r.cv||'-')>-1;}).length+' con datos');}

function render(){
  NOW=Date.now();var L=R.filter(function(r){return pasa(r);}).sort(ORD[S.orden]||ORD.rec);
  renderChips();stats(L);
  var nf=0;Object.keys(DEF).forEach(function(k){if(k!=='orden'&&k!=='vista'&&JSON.stringify(S[k])!==JSON.stringify(DEF[k]))nf++;});
  $('#vb-nf').textContent=nf?nf:'';$('#vb-nf').style.display=nf?'':'none';
  $('#vb-cnt').textContent=L.length+' valuebets que cumplen tus filtros'+(L.length>shown?' · mostrando '+Math.min(shown,L.length):'');
  var box=$('#vb-lista'),h='';
  if(!L.length){h='<div class="vb-vacio"><b>Ninguna valuebet cumple estos filtros.</b><br>Prueba a bajar el EV mínimo, ampliar las casas o restablecer.<br><br><button class="bt pri" type="button" id="vb-reset2">Restablecer filtros</button></div>';}
  else if(S.vista==='partido'){
    var g={},ord=[];L.slice(0,shown).forEach(function(r){var k=r.h+'|'+r.a+'|'+r.i;if(!g[k]){g[k]=[];ord.push(k);}g[k].push(r);});
    ord.forEach(function(k){var a=g[k],best=Math.max.apply(null,a.map(function(r){return r._ev;}));
      h+='<div class="vg"><h3>'+(ICON[a[0].d]||'')+' '+esc(a[0].h)+' – '+esc(a[0].a)+'</h3><span>'+esc(fecha(a[0].i))+' · '+a.length+' valuebets · mejor '+sg(best)+'%</span></div>'+a.map(rowHTML).join('');});}
  else{h=L.slice(0,shown).map(rowHTML).join('');}
  box.innerHTML=h;
  $('#vb-mas').style.display=L.length>shown?'':'none';
  $$('.seg button',$('#vb-vista')).forEach(function(b){b.classList.toggle('on',b.dataset.v===S.vista);});
  $$('.seg button',$('#vb-cat')).forEach(function(b){b.classList.toggle('on',b.dataset.v===S.cat);});
  $('#vb-orden').value=S.orden;
  var rb=$('#vb-reset2');if(rb)rb.addEventListener('click',reset);
  window._vbL=L;}

function cambio(){shown=PAGE;guardar();render();}
function reset(){var o=S.orden,v=S.vista;S=Object.assign({},DEF,{orden:o,vista:v});syncInputs();cambio();}
function syncInputs(){$('#vb-q').value=S.q;$('#vb-ev').value=S.ev;$('#vb-evv').textContent=sg(+S.ev,1)+'%';$('#vb-pmin').value=S.pmin;$('#vb-pminv').textContent=S.pmin+'%';
  $('#vb-cmin').value=S.cmin;$('#vb-cmax').value=S.cmax;$('#vb-gmin').value=S.gmin;$('#vb-kmin').value=S.kmin;$('#vb-smin').value=S.smin;$('#vb-vent').value=S.vent;$('#vb-cx').value=S.cx;$('#vb-tend').value=S.tend;$('#vb-nobs').value=S.nobs;}

// ---------- eventos
function alternar(key,id){
  var tot=key==='casas'?Object.keys(CAS):(key==='deps'?Object.keys(DEP):null);
  if(!S[key]){S[key]=[id];}                       // con "todas" activas, un clic deja SOLO esa
  else{var i=S[key].indexOf(id);if(i>-1)S[key].splice(i,1);else S[key].push(id);}
  if(tot&&S[key]&&S[key].length===tot.length)S[key]=null; if(S[key]&&!S[key].length)S[key]=null;}
document.addEventListener('click',function(ev){
  var t=ev.target;if(!t.closest)return;
  var ch=t.closest('.chx button[data-g]');if(ch){alternar(ch.dataset.g,ch.dataset.v);cambio();return;}
  var pr=t.closest('button[data-pre]');if(pr){var p=pr.dataset.pre;
    if(p==='peru')S.casas=PERU.length?PERU.slice():null;else if(p==='sharp')S.casas=SHARPS.slice();else if(p==='todas')S.casas=null;
    else{var m=lsGet('scout.vb.miscasas',null);if(m&&m.length){S.casas=m.filter(function(x){return CAS[x];});if(!S.casas.length)S.casas=null;}else{alert('Aún no guardaste "Mis casas": elige tus casas y pulsa "Guardar como mis casas".');return;}}
    cambio();return;}
  var sgm=t.closest('.seg button');if(sgm){var par=sgm.parentNode.id;if(par==='vb-vista')S.vista=sgm.dataset.v;else if(par==='vb-cat')S.cat=sgm.dataset.v;cambio();return;}
  var x=t.closest('.vr');if(x&&!t.closest('.vr-det')&&!t.closest('a')){var i=+x.dataset.i;OPEN[i]=!OPEN[i];x.classList.toggle('open',OPEN[i]);var b=$('.vr-x button',x);if(b)b.setAttribute('aria-expanded',OPEN[i]?'true':'false');
    $('.vr-det',x).innerHTML=OPEN[i]?detHTML(R[i]):'';}
});
function on(id,evn,fn){var e=$(id);if(e)e.addEventListener(evn,fn);}
on('#vb-q','input',function(){S.q=this.value;cambio();});
on('#vb-orden','change',function(){S.orden=this.value;cambio();});
on('#vb-ev','input',function(){S.ev=+this.value;$('#vb-evv').textContent=sg(S.ev,1)+'%';cambio();});
on('#vb-pmin','input',function(){S.pmin=+this.value;$('#vb-pminv').textContent=S.pmin+'%';cambio();});
on('#vb-cmin','input',function(){S.cmin=this.value===''?'':+this.value;cambio();});
on('#vb-cmax','input',function(){S.cmax=this.value===''?'':+this.value;cambio();});
on('#vb-gmin','change',function(){S.gmin=+this.value;cambio();});on('#vb-kmin','change',function(){S.kmin=+this.value;cambio();});
on('#vb-smin','change',function(){S.smin=+this.value;cambio();});on('#vb-vent','change',function(){S.vent=+this.value;cambio();});
on('#vb-cx','change',function(){S.cx=this.value;cambio();});on('#vb-tend','change',function(){S.tend=this.value;cambio();});on('#vb-nobs','change',function(){S.nobs=+this.value;cambio();});
on('#vb-reset','click',reset);
on('#vb-mas','click',function(){shown+=PAGE;render();});
on('#vb-filtros-btn','click',function(){var p=$('#vb-fpanel'),a=!p.classList.contains('on');p.classList.toggle('on',a);lsSet('scout.vb.fabierto',a);});
on('#vb-guardar','click',function(){if(!S.casas){alert('Primero elige tus casas (toca una o varias) y luego guarda.');return;}lsSet('scout.vb.miscasas',S.casas);this.textContent='✓ Guardadas';var b=this;setTimeout(function(){b.textContent='Guardar como mis casas';},1800);});
on('#vb-csv','click',function(){var L=window._vbL||[];var rows=[['inicio_utc','deporte','torneo','local','visita','mercado','casa','cuota','prob_justa_pct','cuota_justa','ev_pct','cuotas_comparadas','referencias_confirman','calidad','contexto','nota_contexto','cambio_ev_pp','lecturas','enlace']];
  L.forEach(function(r){rows.push([new Date(r.i).toISOString(),DEP[r.d]||r.d,r.t,r.h,r.a,r.m,(CAS[r.b]||{}).n||r.b,r.o,(r.q*100).toFixed(2),r._fair.toFixed(3),r._ev.toFixed(2),r.g,r.k,r._g,({F:'a favor',C:'en contra',N:'neutro'})[r.cv]||'sin datos',r.cn||'',r._mv.toFixed(2),r.n,url(r)]);});
  var csv=rows.map(function(a){return a.map(function(v){v=String(v);return /[",\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}).join(',');}).join('\n');
  var a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['﻿'+csv],{type:'text/csv;charset=utf-8'}));a.download='valuebets.csv';document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);});
on('#vb-link','click',function(){var b=this;try{navigator.clipboard.writeText(location.href).then(function(){b.textContent='✓ Enlace copiado';setTimeout(function(){b.textContent='Copiar enlace con mis filtros';},1800);});}catch(e){prompt('Copia este enlace:',location.href);}});
// dominios de mis casas
(function(){var box=$('#vb-dom');if(!box)return;
  var ids=Object.keys(CAS).filter(function(c){return CAS[c].pe||CAS[c].s||['betano','bet365','betsson','1xbet','22bet'].indexOf(c)>=0;});
  box.innerHTML=ids.map(function(c){return '<div><label for="dom-'+esc(c)+'">'+esc(CAS[c].n)+'</label><input type="text" id="dom-'+esc(c)+'" data-b="'+esc(c)+'" placeholder="dominio, ej. '+(c==='jokerbet'?'www.jokerbet.pe':'miweb.com')+'" value="'+esc(DOM[c]||'')+'"></div>';}).join('');
  box.addEventListener('change',function(ev){var t=ev.target;if(!t.dataset||!t.dataset.b)return;var v=t.value.trim();if(v)DOM[t.dataset.b]=v;else delete DOM[t.dataset.b];lsSet('scout.dominios',DOM);document.dispatchEvent(new Event('scout-dom'));});
  document.addEventListener('scout-dom',function(){DOM=lsGet('scout.dominios',{});render();});
})();
// calculadora de cuota propia
document.addEventListener('input',function(ev){var t=ev.target;if(!t.classList||!t.classList.contains('calc-in'))return;
  var art=t.closest('.vr'),r=R[+art.dataset.i],o=parseFloat(t.value.replace(',','.')),res=$('.res',art),sk=$('.stk',art);
  if(!(o>1)){res.textContent='';res.className='big res';sk.textContent='Apuesta sugerida: '+(stake(r)>0?money(stake(r)):'no apostar');return;}
  var e=(r.q*efec(o,r.c)-1)*100;res.textContent='EV con tu cuota: '+sg(e,1)+'% '+(e>=3?'· hay valor':(e>0?'· valor mínimo':'· sin valor, no la juegues'));res.className='big res '+(e>=1?'si':'no');
  sk.textContent='Apuesta sugerida: '+(stake(r,o)>0?money(stake(r,o)):'no apostar');});
// banca
function bancaUI(){$('#vb-banca').value=BANCA.banca;$('#vb-moneda').value=BANCA.moneda;$('#vb-kelly').value=BANCA.kelly;}
['#vb-banca','#vb-moneda','#vb-kelly'].forEach(function(id){on(id,'change',function(){BANCA.banca=Math.max(1,+$('#vb-banca').value||1000);BANCA.moneda=$('#vb-moneda').value||'S/';BANCA.kelly=+$('#vb-kelly').value||0.25;lsSet('scout.vb.banca',BANCA);render();});});

// ---------- arranque
(function init(){
  var a=lsGet('scout.vb.fabierto',window.innerWidth>=900);$('#vb-fpanel').classList.toggle('on',a);
  syncInputs();bancaUI();
  var h=$('#vb-fresh'),g=D.gen;if(h&&g){var m=(Date.now()-g)/6e4;h.textContent='Datos de SureBet de hace '+(m<90?Math.round(m)+' min':Math.round(m/60*10)/10+' h')+' · se actualizan cada hora';h.className=m>200?'chip warn':'chip ok';}
  render();
  setInterval(function(){var ae=document.activeElement;if(ae&&ae.matches&&ae.matches('input,select,textarea'))return;render();},60000);
})();
})();
"""


def panel_html(web):
    """Cuerpo del panel 'Valuebets'. `web` es el dict de SureBet.para_web() (o None si no hay datos)."""
    if not web or not web.get("r"):
        return ("<div class='card vacio'><h2>Sin valuebets en esta actualización</h2><p>La conexión con SureBet no devolvió datos. "
                "La próxima actualización (cada hora) lo reintenta sola.</p></div>")
    datos = json.dumps(web, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    prueba = ("<div class='aviso'><b>Modo prueba:</b> SureBet solo entrega valuebets con sobrevaloración de 0 % a 5 % y con un minuto de retraso. "
              "Es suficiente para medir si sus señales baten al mercado (pestaña <b>Fiabilidad</b>) antes de pagar el plan de API.</div>") if web.get("prueba") else ""
    return f"""<div class="vb" id="vb">
{prueba}
<div class="vb-hero" id="vb-hero"></div>
<details class="vb-note"><summary>Cómo leer esta lista (30 segundos)</summary><ul>
<li><b>EV</b> es la ventaja <i>teórica</i>: cuánto paga la casa por encima de la cuota "justa" que sale del consenso de otras casas. No es una garantía: el backtest propio muestra que el mercado es muy eficiente.</li>
<li><b>Calidad A–D</b> mide la <i>fiabilidad de la señal</i>, no la rentabilidad: tamaño del grupo comparado, cuántas referencias independientes la confirman (●●●), mercado principal y cuota razonable.</li>
<li><b>Peru / ★</b>: las casas de Perú van resaltadas y ★ marca las casas "sharp" (Pinnacle, Betfair…), cuyas cuotas son la mejor referencia del mercado.</li>
<li><b>Contexto 🌦 / ⚠</b>: para partidos de fútbol de las ligas que analizamos, se cruza la apuesta con clima, forma reciente, descanso, motivación y noticias. «A favor» la respalda, «en contra» la contradice; en las demás no hay datos. <b>▲ ▼</b> muestra si la señal se fortalece o se debilita desde que se vio por primera vez.</li>
<li><b>↗</b> abre el evento directamente en la casa (otra pestaña). Los enlaces vienen de la fuente de datos sin parámetros de afiliado; si la casa te pide entrar a tu cuenta o usa otro dominio en tu país, localiza el partido manualmente.</li>
<li>Toca una fila para ver el cálculo, apuesta sugerida y la misma apuesta en otras casas. <b>Confirma siempre la cuota real en tu casa</b>: cambia en segundos y los mercados secundarios tienen límites bajos.</li>
<li>La pestaña <b>Fiabilidad</b> mide con datos reales (CLV) si estas señales baten al cierre del mercado. Mientras no lo demuestre, trátalas como información, no como dinero seguro.</li></ul></details>
<div class="vb-fbar">
  <input type="search" id="vb-q" placeholder="Buscar equipo, liga, casa o mercado…" aria-label="Buscar">
  <select id="vb-orden" aria-label="Ordenar"><option value="rec">Recomendado (calidad y EV)</option><option value="ev">Mayor EV</option><option value="fecha">Más próximos</option><option value="cuota">Mayor cuota</option><option value="prob">Mayor probabilidad</option><option value="grupo">Más cuotas comparadas</option><option value="calidad">Mayor calidad</option><option value="ctx">Contexto a favor primero</option></select>
  <button class="bt" type="button" id="vb-filtros-btn">⚙ Filtros <span class="nb" id="vb-nf" style="display:none"></span></button>
  <button class="bt" type="button" id="vb-reset">Restablecer</button>
</div>
<div class="vb-fpanel" id="vb-fpanel">
  <div class="fg"><div class="fl">Casas de apuestas <small>toca una para ver solo esa; toca más para sumar</small></div><div class="chx" id="vb-casas"></div>
    <div style="margin-top:8px"><button class="bt" type="button" id="vb-guardar">Guardar como mis casas</button></div></div>
  <div class="fg"><div class="fl">Deporte</div><div class="chx" id="vb-deps"></div></div>
  <div class="fg"><div class="fl">Tipo de mercado</div>
    <div class="seg" id="vb-cat"><button type="button" data-v="todos">Todos</button><button type="button" data-v="principal">Principales (1X2, totales, hándicap)</button><button type="button" data-v="secundario">Secundarios</button></div>
    <div class="chx" id="vb-vars" style="margin-top:8px"></div></div>
  <div class="fgrid">
    <div><label for="vb-ev">EV mínimo <span class="rv" id="vb-evv">0%</span></label><input type="range" id="vb-ev" min="0" max="5" step="0.25" value="0"></div>
    <div><label for="vb-pmin">Probabilidad mínima <span class="rv" id="vb-pminv">0%</span></label><input type="range" id="vb-pmin" min="0" max="90" step="5" value="0"></div>
    <div><label>Cuota (mín – máx)</label><div class="two"><input type="number" id="vb-cmin" step="0.05" min="1" placeholder="mín"><input type="number" id="vb-cmax" step="0.5" min="1" placeholder="máx"></div></div>
    <div><label for="vb-smin">Calidad mínima</label><select id="vb-smin"><option value="0">Cualquiera (A–D)</option><option value="3">C o mejor</option><option value="5">B o mejor</option><option value="7">Solo A</option></select></div>
    <div><label for="vb-kmin">Referencias que la confirman</label><select id="vb-kmin"><option value="1">Cualquiera</option><option value="2">2 o más</option><option value="3">Las 3</option></select></div>
    <div><label for="vb-gmin">Cuotas comparadas</label><select id="vb-gmin"><option value="0">Cualquiera</option><option value="20">20 o más</option><option value="50">50 o más</option><option value="100">100 o más</option></select></div>
    <div><label for="vb-cx">Contexto del partido</label><select id="vb-cx"><option value="">Cualquiera</option><option value="datos">Solo con datos de contexto</option><option value="favor">A favor</option><option value="nocontra">A favor o neutro (descarta en contra)</option><option value="contra">En contra</option></select></div>
    <div><label for="vb-tend">Movimiento desde que se vio</label><select id="vb-tend"><option value="">Cualquiera</option><option value="sube">Señal fortaleciéndose</option><option value="nobaja">No se debilita</option><option value="baja">Debilitándose</option></select></div>
    <div><label for="vb-nobs">Lecturas mínimas (persistencia)</label><select id="vb-nobs"><option value="1">Cualquiera</option><option value="2">2 o más</option><option value="3">3 o más</option><option value="6">6 o más</option></select></div>
    <div><label for="vb-vent">Empieza en</label><select id="vb-vent"><option value="0">Cualquier momento</option><option value="3">Próximas 3 h</option><option value="12">Próximas 12 h</option><option value="24">Próximas 24 h</option><option value="72">Próximos 3 días</option></select></div>
  </div>
</div>
<div class="vb-tool"><span class="vb-cnt" id="vb-cnt"></span>
  <span style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><span class="chip" id="vb-fresh"></span>
  <span class="seg" id="vb-vista"><button type="button" data-v="lista">Lista</button><button type="button" data-v="partido">Por partido</button></span>
  <button class="bt" type="button" id="vb-csv">⬇ CSV</button><button class="bt" type="button" id="vb-link">Copiar enlace con mis filtros</button></span></div>
<div id="vb-lista"></div>
<button class="bt vb-mas" type="button" id="vb-mas">Mostrar más</button>
<details class="vb-banca"><summary>Mi banca y apuesta sugerida</summary><div class="fgrid">
  <div><label for="vb-banca">Banca total</label><input type="number" id="vb-banca" min="1" step="10"></div>
  <div><label for="vb-moneda">Moneda</label><input type="text" id="vb-moneda" maxlength="4"></div>
  <div><label for="vb-kelly">Fracción de Kelly</label><select id="vb-kelly"><option value="0.125">1/8 (prudente)</option><option value="0.25">1/4 (recomendada)</option><option value="0.5">1/2 (agresiva)</option></select></div>
</div><p class="nota">Se guarda solo en tu navegador. La apuesta sugerida usa el criterio de Kelly fraccionado con tope del 3 % de la banca por apuesta; con EV teórico pequeño y mucha incertidumbre, apostar menos casi siempre es mejor.</p></details>
<details class="vb-banca"><summary>Dominio de mis casas (para los enlaces ↗)</summary>
  <p class="nota">Los enlaces vienen con el dominio que usa la fuente de datos. Si tu casa usa otro dominio (por ejemplo otro dominio de Pinnacle o de Betara), escríbelo aquí y todos los enlaces ↗ lo usarán. Solo se cambia el dominio: si tu casa usa otra ruta, puede abrir la portada en vez del partido. <b>Escríbelo tú a mano y solo si estás seguro de que es el sitio oficial</b>: al probar <i>pinnacle.pe</i> vi que redirige por una cadena de afiliados a un sitio no verificado con una falsa verificación «no soy un robot», así que no lo uso por defecto.</p>
  <div class="fgrid" id="vb-dom"></div></details>
<script id="vb-datos" type="application/json">{datos}</script>
</div>"""
