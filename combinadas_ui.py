# -*- coding: utf-8 -*-
"""
combinadas_ui.py — pestaña «🎰 Combinadas».

Genera combinadas a la medida: eliges los partidos, cuánto apuestas y qué quieres (una cuota total, o cuánto ganar), y el número de selecciones.
La página busca, entre todas las selecciones de los partidos elegidos (una por partido, para que no se correlacionen), las combinaciones cuya cuota total
se acerque a lo que pides y que tengan la MAYOR probabilidad conjunta según el modelo (programación dinámica; todo corre en tu navegador).

Cuotas:
  * publicadas: promedio y mejor cuota de 1X2, más/menos y hándicap (cuotas_promedio.py), y Pinnacle si hay clave de The Odds API;
  * derivadas de esos promedios: doble oportunidad, sin empate, otras líneas de goles y ambos anotan (quedan «condicionadas»);
  * aproximadas: el resto de mercados no tiene cuota automática; se estima como 1 ÷ probabilidad del modelo × (1 − margen típico de la casa).
    Son solo una guía: cada selección tiene un recuadro para escribir la cuota real de tu casa y la combinada se recalcula.
Límites honestos: la probabilidad conjunta es el producto (partidos distintos → independientes); una combinada multiplica el margen de la casa, por eso casi
nunca tiene valor; las probabilidades de los mercados sin validar (goles por simulación, ambos anotan, estadísticas) son orientativas.
"""
import json
from html import escape as E

CSS_CB = """
#cb .cb-nota{font-size:.86rem;color:var(--mut);margin:4px 0 10px}
#cb .cb-ctl{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:8px 0}
#cb .cb-ctl label{display:block;font-size:.82rem;font-weight:600;margin-bottom:3px}
#cb input[type=number],#cb select,#cb input[type=text]{width:100%;box-sizing:border-box;font:inherit;padding:7px 9px;border:1px solid var(--bd);border-radius:9px;background:var(--card);color:inherit}
#cb .cb-chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
#cb .cb-chips button,#cb .cb-pm button{font:inherit;font-size:.84rem;padding:5px 10px;border:1px solid var(--bd);border-radius:999px;background:var(--card);color:inherit;cursor:pointer}
#cb .cb-chips button.on{background:var(--acbg);border-color:var(--ac);font-weight:700}
#cb .cb-go{font:inherit;font-weight:700;padding:10px 18px;border:1px solid var(--ac);background:var(--ac);color:#fff;border-radius:11px;cursor:pointer;margin:8px 0}
#cb .cb-pm{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:6px 0}
#cb .cb-fl{margin:4px 0}#cb .cb-fl>b{font-size:.82rem}#cb .cb-pl .cb-gh{font-weight:700;font-size:.84rem;margin:6px 0 2px;color:var(--ac)}
#cb .cb-pl{max-height:230px;overflow:auto;border:1px solid var(--bd);border-radius:10px;padding:6px 10px;margin:6px 0}
#cb .cb-pl label{display:flex;gap:8px;align-items:center;font-weight:400;font-size:.86rem;padding:2px 0;margin:0}
#cb .cb-pl label input{width:auto}
#cb .cb-c{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:12px 14px;margin:12px 0}
#cb .cb-c h4{margin:0 0 6px;font-size:1.02rem}
#cb .cb-sum{display:flex;gap:14px;flex-wrap:wrap;font-size:.9rem;margin:4px 0 8px}
#cb .cb-sum b{font-size:1.05rem}
#cb table{border-collapse:collapse;width:100%;font-size:.86rem}
#cb th,#cb td{padding:4px 7px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:middle}
#cb td.n,#cb th.n{text-align:right;font-variant-numeric:tabular-nums}
#cb input.cb-o[type=text]{width:62px;min-width:62px;padding:4px 6px}
#cb .cb-c{overflow-x:auto}
#cb .cb-ap{color:var(--mut);font-size:.78rem}
#cb .cb-ev.pos{color:var(--ac);font-weight:700}#cb .cb-ev.neg{color:var(--bad);font-weight:700}
#cb .cb-sec{margin:14px 0 4px;font-size:1.02rem;font-weight:700}#cb .cb-sec small{font-weight:400;color:var(--mut)}#cb .cb-ok{border-color:var(--ac);box-shadow:0 0 0 1px var(--ac) inset}#cb .cb-st{font-weight:700}#cb .cb-st.pos{color:var(--ac)}#cb .cb-st.neg{color:var(--bad)}
#cb .cb-warn{background:var(--acbg);border:1px solid var(--ac);border-radius:10px;padding:8px 12px;font-size:.88rem;margin:8px 0}
"""

JS_CB = r"""
(function(){
  var root=document.getElementById('cb');if(!root)return;
  var D=JSON.parse(document.getElementById('cb-data').textContent),KEY='cb_v2';
  var FAMS=[['1x2','Resultado 1X2'],['dc','Doble oportunidad'],['goles','Goles'],['btts','Ambos anotan'],['corners','Córners'],['tarjetas','Tarjetas'],['faltas','Faltas'],['tiros','Tiros'],['ah','Hándicap'],['dnb','Sin empate']];
  var S={stake:10,modo:'cuota',val:5,nmin:2,nmax:4,pmin:55,margen:5,evp:1,evc:3,real:false,sola:false,cuo:'prom',fams:{},lig:{},dia:{},hor:{},otr:{},off:{},q:''};
  FAMS.forEach(function(f){S.fams[f[0]]=f[0]!=='faltas'});
  try{var g=JSON.parse(localStorage.getItem(KEY)||'null');if(g&&typeof g==='object'){for(var k in g)if(['off','lig','dia','hor','otr','q'].indexOf(k)<0)S[k]=g[k]}}catch(e){}
  function guardar(){try{var c={};for(var k in S)if(['off','lig','dia','hor','otr','q'].indexOf(k)<0)c[k]=S[k];localStorage.setItem(KEY,JSON.stringify(c))}catch(e){}}
  function $(s){return root.querySelector(s)}
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
  function f1(x,d){return (+x).toFixed(d==null?1:d).replace('.',',')}
  function money(x){return (+x).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g,' ').replace('.',',')}
  var ahora=Date.now(),H5=5*3600000;
  var partidos=D.filter(function(m){return !m.k||Date.parse(m.k)>ahora}).sort(function(a,b){return (a.k||'').localeCompare(b.k||'')});
  function lima(m){return m.k?new Date(Date.parse(m.k)-H5):null}
  function diaKey(m){var d=lima(m);return d?d.toISOString().slice(0,10):'?'}
  var hoyK=new Date(ahora-H5).toISOString().slice(0,10);
  function diaEt(k){if(k==='?')return 'Sin fecha';var d=new Date(k+'T12:00:00Z'),dif=Math.round((Date.parse(k+'T00:00:00Z')-Date.parse(hoyK+'T00:00:00Z'))/864e5);
    return (dif===0?'Hoy':dif===1?'Mañana':'')+(dif<2?' · ':'')+d.toLocaleDateString('es-PE',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'})}
  function franja(m){var d=lima(m);if(!d)return '?';var h=d.getUTCHours();return h<12?'Mañana (antes de 12:00)':(h<18?'Tarde (12–18)':'Noche (desde 18:00)')}
  function cuo(x){return S.cuo==='max'&&x[7]?x[7]:x[3]}
  function conValor(m){return m.s.some(function(x){return x[4]===1&&x[3]&&(x[2]*cuo(x)-1)*100>=S.evp})}
  function conSel(m){return m.s.some(function(x){return x[6]})}

  // ---- controles numéricos
  var ids={stake:'cb-stake',val:'cb-val',nmin:'cb-nmin',nmax:'cb-nmax',pmin:'cb-pmin',margen:'cb-margen',evp:'cb-evp',evc:'cb-evc'};
  Object.keys(ids).forEach(function(k){var e=document.getElementById(ids[k]);e.value=S[k];e.addEventListener('input',function(){var v=parseFloat(String(e.value).replace(',','.'));S[k]=isNaN(v)?0:v;guardar();if(k==='evp')otros()})});
  var mo=$('#cb-modo');mo.value=S.modo;mo.addEventListener('change',function(){S.modo=mo.value;guardar();etqVal()});
  function etqVal(){$('#cb-vl').textContent={cuota:'Cuota total que quiero',ganar:'Quiero ganar (ganancia neta)',cobrar:'Quiero cobrar (en total)'}[S.modo]}etqVal();
  $('#cb-perfil').addEventListener('change',function(e){var v=e.target.value;if(v!==''){document.getElementById('cb-pmin').value=S.pmin=+v;guardar()}});
  var cq=document.getElementById('cb-cuo');cq.value=S.cuo;cq.addEventListener('change',function(){S.cuo=cq.value;guardar();lista()});
  var rl=document.getElementById('cb-real');rl.checked=!!S.real;rl.addEventListener('change',function(){S.real=rl.checked;guardar()});
  var sl=document.getElementById('cb-sola');sl.checked=!!S.sola;sl.addEventListener('change',function(){S.sola=sl.checked;guardar()});
  function chips(){$('#cb-fams').innerHTML=FAMS.map(function(f){return "<button type='button' data-f='"+f[0]+"' class='"+(S.fams[f[0]]?'on':'')+"'>"+f[1]+"</button>"}).join('')}chips();
  $('#cb-fams').addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;S.fams[b.dataset.f]=!S.fams[b.dataset.f];guardar();chips()});

  // ---- filtros de partidos: liga, día, franja horaria y otros (activos = solo esos; ninguno activo = todos)
  function cuenta(f){var o={};partidos.forEach(function(m){var k=f(m);o[k]=(o[k]||0)+1});return o}
  function pinta(el,obj,est,fmt){var ks=Object.keys(obj).sort(fmt&&fmt.sort||undefined);el.innerHTML=ks.map(function(k){return "<button type='button' data-k='"+esc(k)+"' class='"+(est[k]?'on':'')+"'>"+esc(fmt&&fmt.et?fmt.et(k):k)+" ("+obj[k]+")</button>"}).join('')}
  function ligas(){pinta($('#cb-ligas'),cuenta(function(m){return m.l||'Otra'}),S.lig)}
  function dias(){pinta($('#cb-dias'),cuenta(diaKey),S.dia,{et:diaEt})}
  function horas(){var o=cuenta(franja),ord=['Mañana (antes de 12:00)','Tarde (12–18)','Noche (desde 18:00)','?'];pinta($('#cb-horas'),o,S.hor,{sort:function(a,b){return ord.indexOf(a)-ord.indexOf(b)}})}
  function otros(){var nv=partidos.filter(conValor).length,ns=partidos.filter(conSel).length,o={};
    $('#cb-otros').innerHTML=[['valor','Con alguna selección de valor ('+nv+')'],['sel','En «Selecciones» ('+ns+')']].map(function(x){return "<button type='button' data-k='"+x[0]+"' class='"+(S.otr[x[0]]?'on':'')+"'>"+x[1]+"</button>"}).join('')}
  function tog(obj,k){obj[k]=!obj[k];if(!obj[k])delete obj[k];lista()}
  $('#cb-ligas').addEventListener('click',function(e){var b=e.target.closest('button');if(b){tog(S.lig,b.dataset.k)}});
  $('#cb-dias').addEventListener('click',function(e){var b=e.target.closest('button');if(b){tog(S.dia,b.dataset.k)}});
  $('#cb-horas').addEventListener('click',function(e){var b=e.target.closest('button');if(b){tog(S.hor,b.dataset.k)}});
  $('#cb-otros').addEventListener('click',function(e){var b=e.target.closest('button');if(b){tog(S.otr,b.dataset.k)}});
  function visible(m){var q=S.q.toLowerCase();
    if(Object.keys(S.lig).length&&!S.lig[m.l||'Otra'])return false;
    if(Object.keys(S.dia).length&&!S.dia[diaKey(m)])return false;
    if(Object.keys(S.hor).length&&!S.hor[franja(m)])return false;
    if(S.otr.valor&&!conValor(m))return false;
    if(S.otr.sel&&!conSel(m))return false;
    return !q||(m.h+' '+m.a).toLowerCase().indexOf(q)>=0}
  function elegido(m){return visible(m)&&!S.off[m.id]}
  function lista(){ligas();dias();horas();otros();
    var vis=partidos.filter(visible),grupos={};vis.forEach(function(m){var k=(m.l||'Otra')+' · '+diaEt(diaKey(m));(grupos[k]=grupos[k]||[]).push(m)});
    $('#cb-pl').innerHTML=Object.keys(grupos).map(function(k){return "<div class='cb-gh'>"+esc(k)+"</div>"+grupos[k].map(function(m){
      var f=m.k?lima(m).toLocaleTimeString('es-PE',{hour:'2-digit',minute:'2-digit',timeZone:'UTC'}):'';
      return "<label><input type='checkbox' data-id='"+esc(m.id)+"' "+(S.off[m.id]?'':'checked')+"> <span>"+esc(m.h)+" vs "+esc(m.a)+" <span class='cb-ap'>· "+f+(conSel(m)?' · ⭐ en Selecciones':(conValor(m)?' · con valor':''))+"</span></span></label>"}).join('')}).join('')||"<span class='cb-ap'>Ningún partido con estos filtros.</span>";
    $('#cb-np').textContent='— '+partidos.filter(elegido).length+' elegidos de '+partidos.length}
  $('#cb-pl').addEventListener('change',function(e){if(e.target.dataset.id){if(e.target.checked)delete S.off[e.target.dataset.id];else S.off[e.target.dataset.id]=1;lista()}});
  $('#cb-bq').addEventListener('input',function(e){S.q=e.target.value;lista()});
  $('#cb-limpiar').addEventListener('click',function(){S.lig={};S.dia={};S.hor={};S.otr={};S.q='';$('#cb-bq').value='';lista()});
  $('#cb-vis').addEventListener('click',function(){partidos.filter(visible).forEach(function(m){delete S.off[m.id]});lista()});
  $('#cb-nov').addEventListener('click',function(){partidos.filter(visible).forEach(function(m){S.off[m.id]=1});lista()});
  lista();

  // ---- búsqueda (una selección por partido; programación dinámica sobre el logaritmo de la cuota)
  function legs(m,modo){   // modo: 'A' solo patas con valor real · 'B' valor real + sin cuota real · 'C' todas
    var out=[];m.s.forEach(function(x){
      var fam=x[0],p=x[2],o=cuo(x),real=x[4]===1?1:0,der=x[4]===2?1:0,sel=x[6]?1:0;
      if(!S.fams[fam]||p<S.pmin/100||p>.985)return;
      if(S.real&&!real)return;
      var ev=real&&o?(p*o-1)*100:null;
      if(!o||!(real||der))o=Math.max(1.01,(1/p)*(1-S.margen/100));
      if(o<1.06)return;
      var valor=real&&ev!==null&&ev>=S.evp;
      if(modo==='A'&&!valor)return;
      if(modo==='B'&&!(valor||!real))return;
      out.push({nom:x[1],fam:fam,p:p,o:o,real:real,ev:ev,valor:valor,der:der,mx:x[7]||0,cm:x[8]||'',sel:sel,src:x[5]||''})});
    out.sort(function(a,b){return b.p-a.p});return out.slice(0,16)}
  function dp(M,cuota,nmin,nmax,tolLo,tolHi){
    var T=Math.log(cuota),lo=Math.log(cuota*tolLo),hi=Math.log(cuota*tolHi),B=.015,t=[];
    for(var c=0;c<=nmax;c++)t.push({});t[0][0]={lo:0,lp:0,pk:[]};
    M.forEach(function(x,mi){for(var c=nmax-1;c>=0;c--){var cur=t[c],ks=Object.keys(cur);
      for(var a=0;a<ks.length;a++){var st=cur[ks[a]];
        for(var li=0;li<x.c.length;li++){var l=x.c[li],nlo=st.lo+Math.log(l.o);if(nlo>hi)continue;var b=Math.round(nlo/B),nlp=st.lp+Math.log(l.p),u=t[c+1][b];
          if(!u||nlp>u.lp)t[c+1][b]={lo:nlo,lp:nlp,pk:st.pk.concat([[mi,li]])}}}}});
    var res=[];
    for(var n=nmin;n<=nmax;n++)Object.keys(t[n]).forEach(function(k){var s=t[n][k];if(s.lo>=lo&&s.lo<=hi)res.push({n:n,lp:s.lp,lo:s.lo,pk:s.pk,d:Math.abs(s.lo-T)})});
    return res}
  function armar(modo,M0,cuota,nmin,nmax,tol){
    var M=M0.map(function(m){return {m:m,c:legs(m,modo)}}).filter(function(x){return x.c.length});
    if(M.length<nmin)return [];
    return dp(M,cuota,nmin,nmax,tol[0],tol[1]).map(function(r){return {n:r.n,lp:r.lp,legs:r.pk.map(function(q){return {m:M[q[0]].m,l:M[q[0]].c[q[1]]}})}})}
  function clave(r){return r.legs.map(function(g){return g.m.id+':'+g.l.nom}).sort().join('|')}
  function evR(r){var pj=1,o=1;r.legs.forEach(function(g){pj*=g.l.p;o*=g.l.o});return {pj:pj,o:o,ev:(pj*o-1)*100}}
  function estado(r){var e=evR(r),tod=r.legs.every(function(g){return g.l.real}),val=r.legs.every(function(g){return g.l.valor}),apr=r.legs.every(function(g){return g.l.valor||!g.l.real});
    if(tod&&val&&e.ev>=S.evc)return 'A';
    if(apr&&r.legs.some(function(g){return !g.l.real}))return 'B';
    return 'C'}
  function buscar(){
    var stake=S.stake>0?S.stake:10,cuota=S.modo==='cuota'?S.val:(S.modo==='ganar'?(S.val+stake)/stake:S.val/stake);
    if(!(cuota>1.05))return {err:'Escribe una cuota total mayor que 1,05 (o un objetivo que la implique).'};
    var nmin=Math.max(1,Math.round(S.nmin)||2),nmax=Math.max(nmin,Math.min(12,Math.round(S.nmax)||nmin)),M0=partidos.filter(elegido);
    if(M0.length<nmin)return {err:'Hay '+M0.length+' partido(s) elegido(s); hacen falta al menos '+nmin+'. Cambia los filtros de partidos.'};
    var nVal=0,mVal=0;M0.forEach(function(m){var k=legs(m,'A').length;nVal+=k;if(k)mVal++});
    var vistos={},A=[],Bq=[],Cq=[],ancho=false;
    function acum(lst){lst.forEach(function(r){var k=clave(r);if(vistos[k])return;vistos[k]=1;var e=estado(r);r.st=e;(e==='A'?A:(e==='B'?Bq:Cq)).push(r)})}
    acum(armar('A',M0,cuota,nmin,nmax,[.9,1.12]));
    if(!A.length){acum(armar('A',M0,cuota,nmin,nmax,[.65,1.5]));if(!A.length)acum(armar('A',M0,cuota,nmin,nmax,[1.05/cuota,4]));ancho=A.length>0;}
    if(!S.sola){acum(armar('B',M0,cuota,nmin,nmax,[.9,1.12]));acum(armar('C',M0,cuota,nmin,nmax,[.9,1.12]))}
    function top(lst,n,f){var porN={},fin=[],rest=[];lst.sort(f);lst.forEach(function(r){if(!porN[r.n]){porN[r.n]=1;fin.push(r)}else rest.push(r)});fin.sort(f);return fin.concat(rest).slice(0,n)}
    A=top(A,5,function(a,b){return evR(b).ev-evR(a).ev});Bq=top(Bq,4,function(a,b){return b.lp-a.lp});Cq=top(Cq,3,function(a,b){return b.lp-a.lp});
    var sug=0;if(!A.length&&S.cuo==='prom'){S.cuo='max';M0.forEach(function(m){sug+=legs(m,'A').length});S.cuo='prom'}
    return {sug:sug,cuota:cuota,stake:stake,A:A,B:Bq,C:Cq,ancho:ancho,nVal:nVal,mVal:mVal,nM:M0.length}}

  // ---- dibujo y recálculo
  function tarjeta(r,i,stake,tit){
    var rows=r.legs.map(function(g){var l=g.l,min=(1+S.evp/100)/l.p,est=l.real?(l.valor?"<span class='cb-st pos'>✔ valor "+(l.ev>=0?'+':'')+f1(l.ev,1)+" %</span>":"<span class='cb-st neg'>sin valor "+f1(l.ev,1)+" %</span>"):"<span class='cb-ap'>≈ aproximada · paga al menos "+f1(min,2)+"</span>";
      return "<tr data-p='"+l.p+"' data-min='"+min.toFixed(3)+"'><td>"+esc(g.m.h)+" vs "+esc(g.m.a)+"<div class='cb-ap'>"+esc(g.m.l)+(l.sel?" · ⭐ en Selecciones":"")+"</div></td><td><b>"+esc(l.nom)+"</b></td><td class='n'>"+f1(l.p*100,1)+" %</td>"
      +"<td class='n'><input class='cb-o' data-real='"+l.real+"' type='text' inputmode='decimal' value='"+f1(l.o,2)+"'></td><td class='cb-est'>"+est+"<div class='cb-ap'>"+(l.real?(S.cuo==='max'&&l.mx?'mejor cuota'+(l.cm?': '+esc(l.cm):' publicada'):esc(l.src)+(l.mx>l.o?' · la mejor paga '+f1(l.mx,2)+(l.cm?' ('+esc(l.cm)+')':''):'')):(l.der?esc(l.src):'estimada con el modelo'))+"</div></td></tr>"}).join('');
    return "<div class='cb-c"+(r.st==='A'?' cb-ok':'')+"' data-st='"+stake+"'><h4>"+tit+" "+(i+1)+" · "+r.n+" selecciones</h4><div class='cb-sum'></div><div class='cb-ver'></div>"
      +"<table><thead><tr><th>Partido</th><th>Selección</th><th class='n'>Prob. modelo</th><th class='n'>Cuota</th><th>Valor</th></tr></thead><tbody>"+rows+"</tbody></table></div>"}
  function recalc(c){var st=parseFloat(c.dataset.st),tot=1,pj=1,val=true,tod=true;
    c.querySelectorAll('tbody tr').forEach(function(tr){var inp=tr.querySelector('.cb-o'),o=parseFloat(String(inp.value).replace(',','.'));if(!(o>1))o=1;var p=parseFloat(tr.dataset.p);tot*=o;pj*=p;
      var real=inp.dataset.real==='1',ev=(p*o-1)*100,cell=tr.querySelector('.cb-est');
      if(!real){tod=false;cell.firstChild.innerHTML="≈ aproximada · paga al menos "+f1(parseFloat(tr.dataset.min),2)}
      else{cell.firstChild.className='cb-st '+(ev>=S.evp?'pos':'neg');cell.firstChild.textContent=(ev>=S.evp?'✔ valor ':'sin valor ')+(ev>=0?'+':'')+f1(ev,1)+' %';if(ev<S.evp)val=false}});
    var ev=(pj*tot-1)*100,pago=st*tot,ap=tod&&val&&ev>=S.evc;
    c.classList.toggle('cb-ok',ap);
    c.querySelector('.cb-sum').innerHTML="<span>Cuota total <b>"+f1(tot,2)+"</b></span><span>Prob. conjunta <b>"+f1(pj*100,1)+" %</b> <span class='cb-ap'>(1 de cada "+f1(1/pj,0)+")</span></span>"
      +"<span>Apostando "+money(st)+": cobras <b>"+money(pago)+"</b> (ganas "+money(pago-st)+")</span><span>Cuota justa <b>"+f1(1/pj,2)+"</b></span><span class='cb-ev "+(tod&&ev>=S.evc?'pos':(ev<0?'neg':''))+"'>EV "+(ev>=0?'+':'')+f1(ev,1)+" %</span>";
    c.querySelector('.cb-ver').innerHTML=ap?"<div class='cb-warn'><b>✅ APROBADA</b>: todas las selecciones tienen cuota real con valor (EV ≥ "+f1(S.evp,1)+" %) y la combinada rinde EV "+f1(ev,1)+" % (mínimo "+f1(S.evc,1)+" %) con las probabilidades del modelo.</div>"
      :(tod?"<p class='cb-ap'>❌ No aprobada: "+(val?'el EV conjunto ('+f1(ev,1)+' %) no llega al mínimo de '+f1(S.evc,1)+' %':'hay selecciones sin valor')+".</p>"
      :"<p class='cb-ap'>🟡 Condicionada: faltan cuotas reales. Escribe la de tu casa en cada recuadro: queda aprobada si todas tienen valor y el EV conjunto llega a "+f1(S.evc,1)+" %.</p>")}
  function seccion(t,sub,lst,tit,stake){return lst.length?"<div class='cb-sec'>"+t+" <small>"+sub+"</small></div>"+lst.map(function(r,i){return tarjeta(r,i,stake,tit)}).join(''):''}
  function pintar(R){var out=$('#cb-out');
    if(R.err){out.innerHTML="<div class='cb-warn'>"+esc(R.err)+"</div>";return}
    var h="<p class='cb-nota'>Objetivo: cuota total ≈ <b>"+f1(R.cuota,2)+"</b> apostando <b>"+money(R.stake)+"</b>. Entre los "+R.nM+" partidos elegidos hay <b>"+R.nVal+"</b> selección(es) con valor real (EV ≥ "+f1(S.evp,1)+" %) en <b>"+R.mVal+"</b> partido(s).</p>";
    h+=seccion('✅ Aprobadas','todas las selecciones con cuota real y valor, y EV conjunto ≥ '+f1(S.evc,1)+' % según el modelo con contexto'+(R.ancho?' · (ninguna aprobada llega justo a la cuota que pediste: estas son las que hay)':''),R.A,'Aprobada',R.stake);
    if(!R.A.length)h+="<div class='cb-warn'><b>Ninguna combinada queda aprobada</b> con tus filtros y objetivo. Es lo normal: el margen de la casa se multiplica en cada selección y pocas patas tienen valor real. Abajo van las más cercanas, sin aprobación."+(S.sola?" Desmarca «solo aprobadas» para verlas.":"")+"</div>";
    h+=seccion('🟡 Condicionadas','tienen alguna selección sin cuota real; se aprueban si tu casa paga lo indicado',R.B,'Condicionada',R.stake);
    h+=seccion('Sin aprobación','las más probables cerca de tu objetivo; cuota real sin valor',R.C,'Combinada',R.stake);
    if(R.sug)h="<div class='cb-warn'>Con la cuota promedio no hay combinadas aprobadas, pero con la <b>mejor cuota publicada</b> hay "+R.sug+" selección(es) con valor. <button type='button' class='cb-usa'>Usar la mejor cuota</button></div>"+h;
    out.innerHTML=h;var us=out.querySelector('.cb-usa');if(us)us.addEventListener('click',function(){S.cuo=cq.value='max';guardar();lista();pintar(buscar())});out.querySelectorAll('.cb-c').forEach(recalc)}
  $('#cb-go').addEventListener('click',function(){guardar();pintar(buscar())});
  root.addEventListener('input',function(e){if(e.target.classList.contains('cb-o')){e.target.dataset.real='1';recalc(e.target.closest('.cb-c'))}});
})();
"""


def _sel(r):
    """Selecciones de un partido: [familia, nombre, prob (0-1), cuota o 0, ¿real?, fuente]."""
    h, a = r["local"], r["visitante"]
    out = {}
    pr = r.get("prob") or {}
    cu = r.get("cuotas") or {}
    if all(k in pr for k in ("local", "empate", "visitante")) and cu:
        pa = {k: (pr[k].get("a") or pr[k].get("j") or 0) / 100.0 for k in pr}
        pj = {k: (pr[k].get("j") or 0) / 100.0 for k in pr}
        fu = r.get("fuente") or "cuota 1X2"
        mj = r.get("mejor") or {}
        for k, n in (("local", f"Gana {h}"), ("empate", "Empate"), ("visitante", f"Gana {a}")):
            if pa[k] > 0 and cu.get(k):
                out[n] = ["1x2", n, round(pa[k], 4), cu[k], 1, str(fu)[:40], 1 if (r.get("v") == "seleccion" and mj.get("k") == k) else 0]
        for n, ks in (("Doble oportunidad: local o empate (1X)", ("local", "empate")), ("Doble oportunidad: empate o visitante (X2)", ("empate", "visitante")),
                      ("Doble oportunidad: local o visitante (12)", ("local", "visitante"))):
            p = sum(pa[k] for k in ks)
            if 0 < p < 1:
                out[n] = ["dc", n, round(p, 4), 0, 0, "aprox. de las cuotas 1X2"]
    orden = {"mas_1.5": "Más de 1,5 goles", "menos_1.5": "Menos de 1,5 goles", "mas_2.5": "Más de 2,5 goles", "menos_2.5": "Menos de 2,5 goles",
             "mas_3.5": "Más de 3,5 goles", "menos_3.5": "Menos de 3,5 goles", "btts_si": "Ambos anotan: Sí", "btts_no": "Ambos anotan: No"}
    for m in ((r.get("sim") or {}).get("mercados") or []):
        n = orden.get(m.get("clave"))
        if n and m.get("prob_pct"):
            out[n] = ["btts" if "Ambos" in n else "goles", n, round(m["prob_pct"] / 100.0, 4), 0, 0, "simulación"]
    mk = r.get("mk") or {}
    fam = {"ou25": "goles", "btts": "btts", "corners": "corners", "tarjetas": "tarjetas", "faltas": "faltas", "tiros": "tiros", "tiros_puerta": "tiros"}
    for x in mk.get("sg") or []:
        f = fam.get(x.get("f"))
        if not f or not x.get("p"):
            continue
        pre = x.get("precio") or {}
        out[x["nom"]] = [f, x["nom"], round(x["p"], 4), pre.get("o") or 0, 1 if pre.get("o") else 0, (pre.get("src") or "")[:30]]
    for x in mk.get("pc") or []:
        f = {"goles": "goles", "btts": "btts", "corners": "corners", "tarjetas": "tarjetas", "ah": "ah", "dnb": "dnb"}.get(x.get("f"))
        if f and x.get("o") and x.get("p"):
            out[x["nom"]] = [f, x["nom"], round(x["p"], 4), x["o"], 1, "Pinnacle"]
    pm = r.get("prom") or {}      # cuotas promedio del mercado: [.., cuota, 1 publicada | 2 derivada, fuente, ¿Selecciones?, mejor cuota, casa]
    for x in pm.get("x") or []:
        v = out.get(x["nom"])
        if v and v[5] == "Pinnacle":
            continue
        pub = x["t"] == "r"
        out[x["nom"]] = [x["f"], x["nom"], x["p"], x["o"], 1 if pub else 2, pm["src"] if pub else "calculada del promedio", v[6] if v and len(v) > 6 else 0,
                         x["mx"] if pub else 0, x["cm"] if pub else ""]
    return list(out.values())


def panel_html(analisis):
    datos = []
    for r in analisis or []:
        try:
            s = _sel(r)
        except Exception:  # noqa: BLE001
            continue
        if s:
            datos.append({"id": str(r["id"]), "h": r["local"], "a": r["visitante"], "l": r.get("liga", ""), "k": r.get("ko") or "", "s": s})
    datos.sort(key=lambda d: d["k"])
    if not datos:
        return "<div id='cb'><p class='cb-nota'>Todavía no hay partidos con probabilidades para armar combinadas.</p></div>"
    blob = json.dumps(datos[:150], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"""<div id='cb'>
<h2 style='margin-bottom:4px'>🎰 Generador de combinadas</h2>
<p class='cb-nota'>Dime cuánto apuestas y qué quieres (una cuota total, cuánto ganar o cuánto cobrar), cuántas selecciones y con qué partidos, y te armo las combinadas más probables que cumplan eso.
Usa una selección por partido (así no se correlacionan) y la probabilidad de cada una sale del modelo con el contexto del partido.</p>
<div class='cb-ctl'>
<div><label>Apuesta (tu moneda)</label><input type='number' id='cb-stake' min='0.1' step='any'></div>
<div><label>Quiero…</label><select id='cb-modo'><option value='cuota'>una cuota total</option><option value='ganar'>ganar (ganancia neta)</option><option value='cobrar'>cobrar (pago total)</option></select></div>
<div><label id='cb-vl'>Cuota total que quiero</label><input type='number' id='cb-val' min='1.1' step='any'></div>
<div><label>Selecciones: mínimo</label><input type='number' id='cb-nmin' min='1' max='12'></div>
<div><label>Selecciones: máximo</label><input type='number' id='cb-nmax' min='1' max='12'></div>
<div><label>Perfil</label><select id='cb-perfil'><option value=''>— a medida —</option><option value='72'>Seguro (≥ 72 % cada una)</option><option value='55'>Equilibrado (≥ 55 %)</option><option value='40'>Atrevido (≥ 40 %)</option></select></div>
<div><label>Probabilidad mínima por selección (%)</label><input type='number' id='cb-pmin' min='1' max='99'></div>
<div><label>Cuotas a usar</label><select id='cb-cuo'><option value='prom'>Promedio del mercado</option><option value='max'>Mejor cuota publicada</option></select></div>
<div><label>Margen típico de la casa (%) para cuotas aproximadas</label><input type='number' id='cb-margen' min='0' max='30' step='any'></div>
<div><label>Valor mínimo por selección: EV (%)</label><input type='number' id='cb-evp' step='any'></div>
<div><label>Valor mínimo de la combinada: EV (%)</label><input type='number' id='cb-evc' step='any'></div>
</div>
<label style='font-size:.88rem'><input type='checkbox' id='cb-sola'> Mostrar solo combinadas aprobadas</label> &nbsp;
<label style='font-size:.88rem'><input type='checkbox' id='cb-real'> Solo cuotas publicadas (1X2, más/menos goles y hándicap)</label>
<h4 style='margin:10px 0 2px'>Mercados</h4><div class='cb-chips' id='cb-fams'></div>
<h4 style='margin:10px 0 2px'>Partidos <span id='cb-np' class='cb-ap'></span></h4>
<div class='cb-fl'><b>Liga</b><div class='cb-chips' id='cb-ligas'></div></div>
<div class='cb-fl'><b>Día (hora de Lima)</b><div class='cb-chips' id='cb-dias'></div></div>
<div class='cb-fl'><b>Hora</b><div class='cb-chips' id='cb-horas'></div></div>
<div class='cb-fl'><b>Otros</b><div class='cb-chips' id='cb-otros'></div></div>
<div class='cb-pm'><input type='text' id='cb-bq' placeholder='Buscar equipo…' style='max-width:240px'><button type='button' id='cb-limpiar'>↺ Quitar filtros</button><button type='button' id='cb-vis'>Marcar los visibles</button><button type='button' id='cb-nov'>Desmarcar los visibles</button></div>
<div class='cb-pl' id='cb-pl'></div>
<button type='button' class='cb-go' id='cb-go'>🎰 Generar combinadas</button>
<div id='cb-out'></div>
<p class='cb-nota'><b>Antes de apostar:</b> una combinada multiplica el margen de la casa en cada selección, así que casi nunca tiene valor aunque cada pata parezca segura; el «EV» solo es fiable con cuotas reales.
Las cuotas promedio y las mejores cuotas salen de football-data.co.uk; si un partido no está ahí se usa la única casa que publica ESPN. Doble oportunidad, sin empate, ambos anotan y otras líneas de goles se calculan a partir de esos promedios. Córners, tarjetas, faltas y tiros no tienen promedio público: su cuota es una estimación. La mejor cuota puede ser de una casa que no opera en Perú, y cada selección puede ser de una casa distinta: para jugar la combinada, escribe las cuotas de TU casa. La probabilidad conjunta es el producto de las individuales (partidos distintos).
Las probabilidades de goles por simulación y de estadísticas son orientativas. Una sola derrota pierde todo: apuesta solo lo que puedas perder.</p>
<script type='application/json' id='cb-data'>{blob}</script></div>"""
