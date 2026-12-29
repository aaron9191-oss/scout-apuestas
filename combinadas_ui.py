# -*- coding: utf-8 -*-
"""
combinadas_ui.py — pestaña «🎰 Combinadas».

Genera combinadas a la medida: eliges los partidos, cuánto apuestas y qué quieres (una cuota total, o cuánto ganar), y el número de selecciones.
La página busca, entre todas las selecciones de los partidos elegidos (una por partido, para que no se correlacionen), las combinaciones cuya cuota total
se acerque a lo que pides y que tengan la MAYOR probabilidad conjunta según el modelo (programación dinámica; todo corre en tu navegador).

Cuotas:
  * reales: 1X2 (cuota de la fuente), más/menos 2,5 (promedio de casas) y todo lo que Pinnacle publique si hay clave de The Odds API;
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
#cb .cb-o{width:78px;padding:3px 5px}
#cb .cb-ap{color:var(--mut);font-size:.78rem}
#cb .cb-ev.pos{color:var(--ac);font-weight:700}#cb .cb-ev.neg{color:var(--bad);font-weight:700}
#cb .cb-warn{background:var(--acbg);border:1px solid var(--ac);border-radius:10px;padding:8px 12px;font-size:.88rem;margin:8px 0}
"""

JS_CB = r"""
(function(){
  var root=document.getElementById('cb');if(!root)return;
  var D=JSON.parse(document.getElementById('cb-data').textContent),KEY='cb_v1';
  var FAMS=[['1x2','Resultado 1X2'],['dc','Doble oportunidad'],['goles','Goles'],['btts','Ambos anotan'],['corners','Córners'],['tarjetas','Tarjetas'],['faltas','Faltas'],['tiros','Tiros'],['ah','Hándicap'],['dnb','Sin empate']];
  var S={stake:10,modo:'cuota',val:5,nmin:2,nmax:4,pmin:55,margen:5,real:false,fams:{},sel:{},q:''};
  FAMS.forEach(function(f){S.fams[f[0]]=f[0]!=='faltas'});
  try{var g=JSON.parse(localStorage.getItem(KEY)||'null');if(g&&typeof g==='object'){for(var k in g)if(k!=='sel')S[k]=g[k]}}catch(e){}
  function guardar(){try{var c={};for(var k in S)if(k!=='sel')c[k]=S[k];localStorage.setItem(KEY,JSON.stringify(c))}catch(e){}}
  function $(s){return root.querySelector(s)}
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
  function f1(x,d){return (+x).toFixed(d==null?1:d).replace('.',',')}
  function money(x){return (+x).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g,' ').replace('.',',')}
  var ahora=Date.now(),partidos=D.filter(function(m){return !m.k||Date.parse(m.k)>ahora}).sort(function(a,b){return (a.k||'').localeCompare(b.k||'')});
  partidos.forEach(function(m){S.sel[m.id]=true});

  // ---- controles
  var ids={stake:'cb-stake',val:'cb-val',nmin:'cb-nmin',nmax:'cb-nmax',pmin:'cb-pmin',margen:'cb-margen'};
  Object.keys(ids).forEach(function(k){var e=document.getElementById(ids[k]);e.value=S[k];e.addEventListener('input',function(){S[k]=parseFloat(String(e.value).replace(',','.'))||0;guardar()})});
  var mo=$('#cb-modo');mo.value=S.modo;mo.addEventListener('change',function(){S.modo=mo.value;guardar();etqVal()});
  function etqVal(){$('#cb-vl').textContent={cuota:'Cuota total que quiero',ganar:'Quiero ganar (ganancia neta)',cobrar:'Quiero cobrar (en total)'}[S.modo]}etqVal();
  var pf=$('#cb-perfil');pf.addEventListener('change',function(){var v=pf.value;if(v!=='')document.getElementById('cb-pmin').value=S.pmin=+v;guardar()});
  var rl=document.getElementById('cb-real');rl.checked=!!S.real;rl.addEventListener('change',function(){S.real=rl.checked;guardar()});
  function chips(){$('#cb-fams').innerHTML=FAMS.map(function(f){return "<button type='button' data-f='"+f[0]+"' class='"+(S.fams[f[0]]?'on':'')+"'>"+f[1]+"</button>"}).join('')}chips();
  $('#cb-fams').addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;S.fams[b.dataset.f]=!S.fams[b.dataset.f];guardar();chips()});
  function lista(){var q=S.q.toLowerCase();$('#cb-pl').innerHTML=partidos.filter(function(m){return !q||(m.h+' '+m.a+' '+m.l).toLowerCase().indexOf(q)>=0}).map(function(m){
    var f=m.k?new Date(m.k).toLocaleString('es-PE',{timeZone:'America/Lima',weekday:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
    return "<label><input type='checkbox' data-id='"+esc(m.id)+"' "+(S.sel[m.id]?'checked':'')+"> <span>"+esc(m.h)+" vs "+esc(m.a)+" <span class='cb-ap'>· "+esc(m.l)+" · "+f+"</span></span></label>"}).join('')||"<span class='cb-ap'>Sin partidos.</span>";
    $('#cb-np').textContent=partidos.filter(function(m){return S.sel[m.id]}).length+' de '+partidos.length+' partidos elegidos'}lista();
  $('#cb-pl').addEventListener('change',function(e){if(e.target.dataset.id){S.sel[e.target.dataset.id]=e.target.checked;lista()}});
  $('#cb-bq').addEventListener('input',function(e){S.q=e.target.value;lista()});
  $('#cb-todos').addEventListener('click',function(){partidos.forEach(function(m){S.sel[m.id]=true});lista()});
  $('#cb-ninguno').addEventListener('click',function(){partidos.forEach(function(m){S.sel[m.id]=false});lista()});

  // ---- búsqueda
  function candidatos(m){
    var out=[];m.s.forEach(function(x){
      var fam=x[0],p=x[2],real=x[4]?1:0,o=x[3];
      if(!S.fams[fam]||p<S.pmin/100||p>.985)return;
      if(S.real&&!real)return;
      if(!real||!o)o=Math.max(1.01,(1/p)*(1-S.margen/100));
      if(o<1.06)return;
      out.push({nom:x[1],fam:fam,p:p,o:o,real:real,src:x[5]||''})});
    out.sort(function(a,b){return b.p-a.p});return out.slice(0,16)}
  function buscar(){
    var stake=S.stake>0?S.stake:10,obj=S.val;
    var cuota=S.modo==='cuota'?obj:(S.modo==='ganar'?(obj+stake)/stake:obj/stake);
    if(!(cuota>1.05))return {err:'Escribe una cuota total mayor que 1,05 (o un objetivo que la implique).'};
    var nmin=Math.max(1,Math.round(S.nmin)||2),nmax=Math.max(nmin,Math.min(12,Math.round(S.nmax)||nmin));
    var M=partidos.filter(function(m){return S.sel[m.id]}).map(function(m){return {m:m,c:candidatos(m)}}).filter(function(x){return x.c.length});
    if(M.length<nmin)return {err:'Con estos filtros solo hay '+M.length+' partido(s) con selecciones válidas; hacen falta al menos '+nmin+'. Baja la probabilidad mínima, activa más mercados o elige más partidos.'};
    var T=Math.log(cuota),lo=Math.log(cuota*.9),hi=Math.log(cuota*1.12),B=.015,dp=[];
    for(var c=0;c<=nmax;c++)dp.push({});dp[0][0]={lo:0,lp:0,pk:[]};
    M.forEach(function(x,mi){for(var c=nmax-1;c>=0;c--){var cur=dp[c],ks=Object.keys(cur);
      for(var a=0;a<ks.length;a++){var st=cur[ks[a]];
        for(var li=0;li<x.c.length;li++){var l=x.c[li],nlo=st.lo+Math.log(l.o);if(nlo>hi)continue;var b=Math.round(nlo/B),nlp=st.lp+Math.log(l.p),t=dp[c+1][b];
          if(!t||nlp>t.lp)dp[c+1][b]={lo:nlo,lp:nlp,pk:st.pk.concat([[mi,li]])}}}}});
    var res=[],vistos={};
    for(var n=nmin;n<=nmax;n++){var arr=[];Object.keys(dp[n]).forEach(function(k){var s=dp[n][k];if(s.lo>=lo&&s.lo<=hi)arr.push(s)});
      arr.sort(function(a,b){return b.lp-a.lp});
      arr.forEach(function(s){var key=s.pk.map(function(q){return q[0]+':'+q[1]}).join('|');if(vistos[key])return;vistos[key]=1;res.push({n:n,s:s,d:Math.abs(s.lo-T)})})}
    // variedad: lo mejor de cada número de selecciones primero, luego el resto por probabilidad
    var porN={};res.sort(function(a,b){return b.s.lp-a.s.lp});var fin=[],rest=[];
    res.forEach(function(r){if(!porN[r.n]){porN[r.n]=1;fin.push(r)}else rest.push(r)});fin.sort(function(a,b){return b.s.lp-a.s.lp});
    fin=fin.concat(rest).slice(0,7);
    if(!fin.length)return {err:'No encontré combinadas con cuota cerca de '+f1(cuota,2)+' con '+nmin+'–'+nmax+' selecciones. Prueba con otro número de selecciones, una probabilidad mínima menor o más partidos.'};
    return {cuota:cuota,stake:stake,res:fin.map(function(r){return {n:r.n,legs:r.s.pk.map(function(q){var x=M[q[0]],l=x.c[q[1]];return {m:x.m,l:l}})}})}}

  // ---- dibujo y recálculo
  function tarjeta(r,i,stake){
    var rows=r.legs.map(function(g,j){var l=g.l;return "<tr data-p='"+l.p+"'><td>"+esc(g.m.h)+" vs "+esc(g.m.a)+"<div class='cb-ap'>"+esc(g.m.l)+"</div></td><td><b>"+esc(l.nom)+"</b></td><td class='n'>"+f1(l.p*100,1)+" %</td>"
      +"<td class='n'><input class='cb-o' data-real='"+l.real+"' type='text' inputmode='decimal' value='"+f1(l.o,2)+"'></td><td class='cb-ap'>"+(l.real?'✔ cuota real · '+esc(l.src):'≈ aproximada · escribe la de tu casa')+"</td></tr>"}).join('');
    return "<div class='cb-c' data-st='"+stake+"'><h4>Combinada "+(i+1)+" · "+r.n+" selecciones</h4><div class='cb-sum'></div>"
      +"<table><thead><tr><th>Partido</th><th>Selección</th><th class='n'>Prob. modelo</th><th class='n'>Cuota</th><th></th></tr></thead><tbody>"+rows+"</tbody></table></div>"}
  function recalc(c){var st=parseFloat(c.dataset.st),tot=1,pj=1,todasReales=true;
    c.querySelectorAll('tbody tr').forEach(function(tr){var inp=tr.querySelector('.cb-o'),o=parseFloat(String(inp.value).replace(',','.'));if(!(o>1))o=1;tot*=o;pj*=parseFloat(tr.dataset.p);if(inp.dataset.real!=='1'&&!inp.dataset.edit)todasReales=false});
    var ev=(pj*tot-1)*100,pago=st*tot;
    c.querySelector('.cb-sum').innerHTML="<span>Cuota total <b>"+f1(tot,2)+"</b></span><span>Prob. conjunta <b>"+f1(pj*100,1)+" %</b> <span class='cb-ap'>(1 de cada "+f1(1/pj,0)+")</span></span>"
      +"<span>Apostando "+money(st)+": cobras <b>"+money(pago)+"</b> (ganas "+money(pago-st)+")</span><span>Cuota justa de la combinada <b>"+f1(1/pj,2)+"</b></span>"
      +"<span class='cb-ev "+(todasReales&&ev>=3?'pos':(ev<0?'neg':''))+"'>EV "+(ev>=0?'+':'')+f1(ev,1)+" %"+(todasReales?'':' (con cuotas aproximadas no es fiable)')+"</span>"}
  function pintar(R){var out=$('#cb-out');
    if(R.err){out.innerHTML="<div class='cb-warn'>"+esc(R.err)+"</div>";return}
    out.innerHTML="<p class='cb-nota'>Objetivo: cuota total ≈ <b>"+f1(R.cuota,2)+"</b> apostando <b>"+money(R.stake)+"</b>. Ordenadas de más a menos probables. Cambia cualquier cuota por la real de tu casa y la combinada se recalcula.</p>"+R.res.map(function(r,i){return tarjeta(r,i,R.stake)}).join('');
    out.querySelectorAll('.cb-c').forEach(recalc)}
  $('#cb-go').addEventListener('click',function(){guardar();pintar(buscar())});
  root.addEventListener('input',function(e){if(e.target.classList.contains('cb-o')){e.target.dataset.edit='1';e.target.dataset.real='1';recalc(e.target.closest('.cb-c'))}});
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
        for k, n in (("local", f"Gana {h}"), ("empate", "Empate"), ("visitante", f"Gana {a}")):
            if pa[k] > 0 and cu.get(k):
                out[n] = ["1x2", n, round(pa[k], 4), cu[k], 1, str(fu)[:40]]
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
<div><label>Margen típico de la casa (%) para cuotas aproximadas</label><input type='number' id='cb-margen' min='0' max='30' step='any'></div>
</div>
<label style='font-size:.88rem'><input type='checkbox' id='cb-real'> Solo cuotas reales (1X2, más/menos 2,5 y Pinnacle si hay clave)</label>
<div class='cb-chips' id='cb-fams'></div>
<details open><summary style='cursor:pointer;font-weight:600;color:var(--ac)'>Partidos <span id='cb-np' class='cb-ap'></span></summary>
<div class='cb-pm'><input type='text' id='cb-bq' placeholder='Buscar equipo o liga…' style='max-width:260px'><button type='button' id='cb-todos'>Todos</button><button type='button' id='cb-ninguno'>Ninguno</button></div>
<div class='cb-pl' id='cb-pl'></div></details>
<button type='button' class='cb-go' id='cb-go'>🎰 Generar combinadas</button>
<div id='cb-out'></div>
<p class='cb-nota'><b>Antes de apostar:</b> una combinada multiplica el margen de la casa en cada selección, así que casi nunca tiene valor aunque cada pata parezca segura; el «EV» solo es fiable con cuotas reales.
Los mercados sin cuota automática (ambos anotan, córners, tarjetas, faltas, tiros, doble oportunidad) usan una cuota aproximada: escribe la real de tu casa. La probabilidad conjunta es el producto de las individuales (partidos distintos).
Las probabilidades de goles por simulación y de estadísticas son orientativas. Una sola derrota pierde todo: apuesta solo lo que puedas perder.</p>
<script type='application/json' id='cb-data'>{blob}</script></div>"""
