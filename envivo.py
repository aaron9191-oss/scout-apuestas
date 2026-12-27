# -*- coding: utf-8 -*-
"""
envivo.py — pestaña «🔴 En vivo».

El navegador (no el servidor) consulta ESPN cada ~30 s mientras la pestaña está abierta: marcador, minuto y estadísticas del partido
(tiros, tiros a puerta, córners, faltas, tarjetas, posesión). Con eso recalcula, partido por partido:
  * 1X2, más/menos de goles, ambos anotan y próximo gol: se parte de los goles esperados ANTES del partido (los mismos del análisis),
    se reparten por los minutos que quedan y se suma al marcador actual (Poisson).
  * Córners, tarjetas, faltas, tiros y tiros a puerta: se mezcla lo esperado antes del partido con el ritmo que lleva el partido
    (gamma-Poisson; el peso del «antes» sale de la dispersión medida en la historia), y se proyecta el total final.
Cada línea trae su cuota justa; si escribes la cuota que ves en tu casa en vivo, la página calcula el EV al instante.

Qué guarda el servidor: data/pre_partidos.json con lo que el modelo esperaba de cada partido hasta 5 h después del inicio (para poder
analizarlo en vivo cuando ya no aparece como «próximo»). No hay cuotas en vivo automáticas: ninguna fuente pública gratuita las entrega.
"""
import json
import os
from datetime import datetime, timedelta, timezone

from config import BASE_DIR, LIGAS
from scraper import parse_fecha
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "pre_partidos.json")
STATS = ("corners", "tarjetas", "faltas", "tiros", "tiros_puerta")


def _ahora():
    return datetime.now(timezone.utc)


def _clave(i):
    return str(i).split(":")[-1]


def registrar(analisis):
    """Guarda lo que el modelo esperaba de cada partido que aún no empezó y limpia lo viejo. Devuelve el diccionario completo."""
    d = cargar_json(RUTA, None) or {}
    ahora = _ahora()
    for r in analisis or []:
        try:
            mk = r.get("mk") or {}
            s = mk.get("s") or {}
            ko = parse_fecha(r.get("ko"))
            if not s.get("goles") or not ko or ahora >= ko or not r.get("lc") or not str(r.get("id", "")).startswith("espn:"):
                continue
            gm = mk.get("gm") or {}
            e = {"id": _clave(r["id"]), "lc": r["lc"], "ko": r["ko"], "h": r["local"], "a": r["visitante"], "lg": r.get("liga") or "",
                 "g": [round(float(x), 3) for x in (gm.get("mc") or gm.get("mu") or s["goles"]["mu"])],      # goles esperados CON el contexto del partido
                 "g0": [round(float(x), 3) for x in (gm.get("mu") or s["goles"]["mu"])],                     # goles esperados que implica el mercado (sin contexto)
                 "gf": gm.get("f") or "simulación del partido"}
            cx = sorted((c for c in (r.get("ctx") or []) if c.get("d")), key=lambda c: -max(abs(v) for v in c["d"]))[:6]
            e["cx"] = [{"n": c["n"], "d": c["d"]} for c in cx if max(abs(v) for v in c["d"]) >= 0.3]
            for k in STATS:
                v = s.get(k)
                if v and v.get("mu"):
                    e[k] = {"mu": [round(float(x), 2) for x in v["mu"]], "k": round(float(v.get("k") or 0.0), 3)}
            pr = r.get("prob") or {}
            if pr:
                e["p3"] = {k: round(pr[k]["a"], 1) for k in ("local", "empate", "visitante") if k in pr}
            d[e["id"]] = e
        except Exception:  # noqa: BLE001
            continue
    for k in list(d):
        ko = parse_fecha(d[k].get("ko"))
        if not ko or ahora > ko + timedelta(hours=5):
            d.pop(k, None)
    try:
        guardar_json_atomico(RUTA, d)
    except Exception:  # noqa: BLE001
        pass
    return d


def panel_html(pre):
    """Contenedor + datos. Lo dibuja y actualiza JS_EV en el navegador."""
    ahora = _ahora()
    vig = {}
    for k, e in (pre or {}).items():
        ko = parse_fecha(e.get("ko"))
        if ko and ko - timedelta(hours=40) <= ahora <= ko + timedelta(hours=5):
            vig[k] = e
    datos = {"pre": vig, "ligas": list(LIGAS.keys())}
    js = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return ("<div id='ev'><h2 style='margin-bottom:4px'>🔴 Partidos en vivo</h2>"
            "<p class='ev-nota'>Las estadísticas se leen de ESPN en tu navegador cada 30 segundos mientras esta pestaña está abierta. "
            "Con el marcador, el minuto y el ritmo del partido se recalculan los mercados y su cuota justa. "
            "No hay cuotas en vivo automáticas: escribe la de tu casa para ver si tiene valor.</p>"
            "<div class='ev-top'><button type='button' class='ev-now'>↻ Actualizar ahora</button>"
            "<label><input type='checkbox' class='ev-auto' checked> Actualizar solo</label><span class='ev-est'></span></div>"
            "<div class='ev-list'><p class='ev-nota'>Cargando…</p></div></div>"
            f"<script type='application/json' id='ev-data'>{js}</script>")


CSS_EV = """
#ev .ev-nota{font-size:.88rem;color:var(--mut);margin:4px 0 10px}
#ev .ev-top{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:6px 0 12px}
#ev .ev-top button{font:inherit;padding:7px 12px;border:1px solid var(--ac);background:var(--acbg);border-radius:10px;color:inherit;cursor:pointer;font-weight:600}
#ev .ev-est{font-size:.82rem;color:var(--mut)}
#ev .ev-m{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:12px 14px;margin:12px 0}
#ev .ev-h{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline}
#ev .ev-h h3{margin:0;font-size:1.08rem}
#ev .ev-min{font-weight:700;color:var(--bad)}
#ev .ev-sc{font-size:1.5rem;font-weight:800;margin:2px 0}
#ev .ev-lec{background:var(--acbg);border:1px solid var(--ac);border-radius:10px;padding:8px 12px;margin:8px 0;font-size:.92rem}
#ev .ev-lec ul{margin:4px 0 0 18px;padding:0}
#ev table{border-collapse:collapse;width:100%;font-size:.88rem}
#ev th,#ev td{padding:4px 7px;border-bottom:1px solid var(--bd);text-align:left}
#ev td.n,#ev th.n{text-align:right;font-variant-numeric:tabular-nums}
#ev .ev-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-top:8px}
#ev h4{margin:10px 0 4px;font-size:.98rem}
#ev .ev-q{width:70px;font:inherit;padding:3px 5px;border:1px solid var(--bd);border-radius:6px;background:var(--card);color:inherit}
#ev .ev-r{font-weight:700}#ev .ev-r.pos{color:var(--ac)}#ev .ev-r.neg{color:var(--bad)}
#ev details{margin-top:8px}#ev summary{cursor:pointer;font-weight:600;color:var(--ac)}
#ev .ev-ev{font-size:.84rem;color:var(--mut);margin:6px 0 0}
#ev .ev-best{margin:10px 0}#ev .ev-best small{color:var(--mut);font-weight:400}#ev .ev-qb{width:86px;font:inherit;padding:3px 5px;border:1px solid var(--bd);border-radius:6px;background:var(--card);color:inherit;margin:1px 0}#ev .ev-rr{font-weight:700;font-size:.84rem}#ev .ev-rr.pos{color:var(--ac)}#ev .ev-rr.neg{color:var(--bad)}
#ev .ev-b{display:inline-block;padding:1px 7px;border-radius:999px;border:1px solid var(--bd);font-size:.78rem;margin-left:4px}
"""

JS_EV = r"""
(function(){
  var root=document.getElementById('ev');if(!root)return;
  var D=JSON.parse(document.getElementById('ev-data').textContent);
  var BASE='https://site.api.espn.com/apis/site/v2/sports/soccer/';
  var S={ult:0,busy:false,q:{},open:{}};
  var LST=root.querySelector('.ev-list'),EST=root.querySelector('.ev-est'),AUTO=root.querySelector('.ev-auto');
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
  function f1(x,d){return (+x).toFixed(d==null?1:d).replace('.',',')}
  function pc(x){return f1(x*100,1)+' %'}

  // ---------- modelo ----------
  function pois(l,n){var p=[],e=Math.exp(-l);p[0]=e;for(var k=1;k<n;k++)p[k]=p[k-1]*l/k;return p}
  // parte de los goles del partido que aún no se jugaron (1.er tiempo 45 %, 2.º 55 %); en el descuento queda un resto pequeño
  function restoG(t){if(t>=90)return .025;if(t<=0)return 1;if(t<45)return 1-.45*t/45;return Math.max(.025,.55*(90-t)/45)}
  function restoS(t){if(t>=90)return .025;if(t<=0)return 1;if(t<45)return 1-.46*t/45;return Math.max(.025,.54*(90-t)/45)}
  function minuto(est){
    var m=/(\d+)'?(?:\+(\d+))?/.exec(est.displayClock||'');var t=m?+m[1]:0,ex=m&&m[2]?+m[2]:0;
    var per=est.period||1,nom=(est.type&&est.type.name)||'';
    if(nom==='STATUS_HALFTIME')return {t:45,ex:0,txt:'Descanso'};
    if(per===1)return {t:Math.min(t,45),ex:ex,txt:t+"'"+(ex?'+'+ex:'')};
    if(per===2)return {t:Math.max(45,Math.min(t,90)),ex:ex,txt:t+"'"+(ex?'+'+ex:'')};
    return {t:Math.min(t,90),ex:ex,txt:(est.type&&est.type.shortDetail)||t+"'"};
  }
  function goles(lh,la,gh,ga){
    var N=14,ph=pois(lh,N),pa=pois(la,N),r={h:0,x:0,a:0,btts:0,tot:[],cs:[]},i,j,k;
    for(k=0;k<40;k++)r.tot[k]=0;
    for(i=0;i<N;i++)for(j=0;j<N;j++){var p=ph[i]*pa[j],fh=gh+i,fa=ga+j;
      if(fh>fa)r.h+=p;else if(fh===fa)r.x+=p;else r.a+=p;
      r.tot[fh+fa]+=p;if(fh>0&&fa>0)r.btts+=p;r.cs.push([fh+'-'+fa,p]);}
    r.cs.sort(function(a,b){return b[1]-a[1]});
    var lam=lh+la;r.sig=[lam>0?lh/lam*(1-Math.exp(-lam)):0,lam>0?la/lam*(1-Math.exp(-lam)):0,Math.exp(-lam)];
    return r}
  function mas(tot,L){var s=0;for(var k=0;k<tot.length;k++)if(k>L)s+=tot[k];return s}
  // binomial negativa: tamaño a, p -> P(X=j)
  function nbpmf(a,p,n){var o=[],q=Math.exp(a*Math.log(p));o[0]=q;for(var j=0;j<n-1;j++){q=q*(a+j)/(j+1)*(1-p);o[j+1]=q}return o}
  function stat(pre,cur,t){
    var mu=pre.mu[0]+pre.mu[1],k=pre.k||0,f0=k>1e-4?Math.min(25,1/(k*mu)):25,
        e=1-restoS(t),r=restoS(t),a=mu*f0+cur,b=f0+e,p=b/(b+r),pm=nbpmf(a,p,80),
        medio=r*a/b,ritmo=e>0.12?cur/(mu*e):null;
    return {mu:mu,cur:cur,medio:medio,proy:cur+medio,ritmo:ritmo,pm:pm,e:e}}
  function stat0(pre,cur,t){   // lo esperado antes del partido, sin mirar el ritmo: lo que haría un mercado «ciego» al desarrollo
    var mu=pre.mu[0]+pre.mu[1],k=pre.k||0,f0=k>1e-4?Math.min(25,1/(k*mu)):25,r=restoS(t);
    return {cur:cur,pm:nbpmf(mu*f0,f0/(f0+r),80)}}
  function pMasStat(s,L){var need=Math.floor(L)-s.cur+1;if(need<=0)return 1;var q=0;for(var j=need;j<s.pm.length;j++)q+=s.pm[j];return q}

  // ---------- lectura de ESPN ----------
  function nstat(eq,n){var v=0;(eq.statistics||[]).forEach(function(x){if(x.name===n)v=parseFloat(x.displayValue)||0});return v}
  function lado(box,ha){var r=null;(box.teams||[]).forEach(function(t){if(t.homeAway===ha)r=t});return r||{statistics:[]}}
  function get(u){return fetch(u,{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json()})}
  function cargar(){
    return Promise.all(D.ligas.map(function(lg){return get(BASE+lg+'/scoreboard').then(function(j){return {lg:lg,j:j}}).catch(function(){return null})})).then(function(rs){
      var vivos=[],okn=0;
      rs.forEach(function(x){if(!x)return;okn++;((x.j&&x.j.events)||[]).forEach(function(e){if(e.status&&e.status.type&&e.status.type.state==='in')vivos.push({lg:x.lg,e:e,liga:(x.j.leagues&&x.j.leagues[0]&&x.j.leagues[0].name)||x.lg})})});
      if(!okn)throw new Error('sin conexión con ESPN');
      return Promise.all(vivos.map(function(v){return get(BASE+v.lg+'/summary?event='+v.e.id).then(function(s){v.s=s;return v}).catch(function(){return v})}))})}

  // ---------- dibujo ----------
  var NOM={corners:'Córners',tarjetas:'Tarjetas',faltas:'Faltas',tiros:'Tiros',tiros_puerta:'Tiros a puerta'};
  var KEYST={corners:'wonCorners',faltas:'foulsCommitted',tiros:'totalShots',tiros_puerta:'shotsOnTarget'};
  function inp(key,p){var v=S.q[key]||'';return "<input class='ev-q' inputmode='decimal' placeholder='tu cuota' data-k='"+esc(key)+"' data-p='"+p.toFixed(5)+"' value='"+esc(v)+"'><span class='ev-r'></span>"}
  function filaP(nom,p,key){return "<tr><td>"+nom+"</td><td class='n'><b>"+pc(p)+"</b></td><td class='n'><b>"+f1(1/Math.max(p,.005),2)+"</b></td><td>"+inp(key,p)+"</td></tr>"}
  function tabla(cab,filas){return "<table><thead><tr><th>"+cab+"</th><th class='n'>Prob.</th><th class='n'>Cuota justa</th><th>Tu cuota</th></tr></thead><tbody>"+filas+"</tbody></table>"}

  function tarjeta(v){
    var e=v.e,c=e.competitions[0],H=null,A=null;c.competitors.forEach(function(x){if(x.homeAway==='home')H=x;else A=x});
    var mi=minuto(e.status),gh=+H.score||0,ga=+A.score||0,pre=D.pre[e.id],box=(v.s&&v.s.boxscore)||{},bh=lado(box,'home'),ba=lado(box,'away');
    var rh=nstat(bh,'redCards'),ra=nstat(ba,'redCards'),t=mi.t;
    var s={sh:[nstat(bh,'totalShots'),nstat(ba,'totalShots')],sot:[nstat(bh,'shotsOnTarget'),nstat(ba,'shotsOnTarget')],co:[nstat(bh,'wonCorners'),nstat(ba,'wonCorners')],
      fo:[nstat(bh,'foulsCommitted'),nstat(ba,'foulsCommitted')],yc:[nstat(bh,'yellowCards'),nstat(ba,'yellowCards')],rc:[rh,ra],po:[nstat(bh,'possessionPct'),nstat(ba,'possessionPct')],sv:[nstat(bh,'saves'),nstat(ba,'saves')]};
    var hn=H.team.displayName,an=A.team.displayName,out="<div class='ev-m'><div class='ev-h'><h3>"+esc(hn)+" vs "+esc(an)+"</h3><span class='ev-min'>🔴 "+esc(mi.txt)+"</span></div>"
      +"<div class='ev-sc'>"+gh+" – "+ga+" <span class='ev-b'>"+esc(v.liga)+"</span></div>";
    var lec=[];
    // estadísticas
    function fr(n,a){return "<tr><td class='n'><b>"+a[0]+"</b></td><td style='text-align:center'>"+n+"</td><td class='n'><b>"+a[1]+"</b></td></tr>"}
    var tabStats="<table><thead><tr><th class='n'>"+esc(hn)+"</th><th style='text-align:center'>Estadística</th><th class='n'>"+esc(an)+"</th></tr></thead><tbody>"
      +fr('Posesión %',[f1(s.po[0],0),f1(s.po[1],0)])+fr('Tiros',s.sh)+fr('Tiros a puerta',s.sot)+fr('Córners',s.co)+fr('Faltas',s.fo)+fr('Amarillas',s.yc)+fr('Rojas',s.rc)+fr('Paradas',s.sv)+"</tbody></table>";
    // eventos clave
    var ev=((v.s&&v.s.keyEvents)||[]).filter(function(k){var tx=(k.type&&k.type.text)||'';return /Goal|Card|Penalty/i.test(tx)&&!/Missed|Shootout/i.test(tx)}).slice(-6).reverse();
    var tabEv=ev.length?"<ul style='margin:4px 0 0 16px;padding:0;font-size:.86rem'>"+ev.map(function(k){return "<li>"+esc((k.clock&&k.clock.displayValue)||'')+" · "+esc(k.type.text)+" — "+esc((k.text||'').slice(0,90))+"</li>"}).join('')+"</ul>":"";
    if(!pre){
      return out+"<p class='ev-nota'>Este partido no estaba en el análisis previo del programa (liga sin estadísticas históricas o no se analizó), así que solo se muestran sus estadísticas en vivo.</p>"
        +"<div class='ev-g'><div>"+tabStats+"</div><div><h4>Últimos eventos</h4>"+(tabEv||"<p class='ev-nota'>Sin eventos aún.</p>")+"</div></div></div>"}
    // goles: se reparte lo esperado antes del partido por los minutos que quedan; las expulsiones cambian el ritmo (ajuste heurístico, no medido aquí)
    var fh=Math.pow(.75,rh)*Math.pow(1.15,ra),fa=Math.pow(.75,ra)*Math.pow(1.15,rh),r=restoG(t);
    var lh=pre.g[0]*r*fh,la=pre.g[1]*r*fa,G=goles(lh,la,gh,ga),g0=pre.g0||pre.g,B=goles(g0[0]*r*fh,g0[1]*r*fa,gh,ga);
    var pr=pre.p3?{h:pre.p3.local/100,x:pre.p3.empate/100,a:pre.p3.visitante/100}:null;
    // lectura rápida
    var fav=G.h>=G.a?['h',hn]:['a',an];
    lec.push("Con este marcador y minuto, el modelo da <b>"+pc(G.h)+"</b> a "+esc(hn)+", <b>"+pc(G.x)+"</b> al empate y <b>"+pc(G.a)+"</b> a "+esc(an)+(pr?" (antes del partido: "+pc(pr.h)+" · "+pc(pr.x)+" · "+pc(pr.a)+")":"")+".");
    lec.push("Goles: se esperan <b>"+f1(lh+la,2)+"</b> más en lo que queda; probabilidad de al menos un gol más: <b>"+pc(1-G.tot[gh+ga])+"</b> · ambos anotan: <b>"+pc(G.btts)+"</b>.");
    var ps={},ps0={};
    ['corners','tarjetas','faltas','tiros','tiros_puerta'].forEach(function(k){
      if(!pre[k])return;
      var cur=k==='tarjetas'?s.yc[0]+s.yc[1]+s.rc[0]+s.rc[1]:(k==='tiros_puerta'?s.sot[0]+s.sot[1]:(k==='tiros'?s.sh[0]+s.sh[1]:(k==='corners'?s.co[0]+s.co[1]:s.fo[0]+s.fo[1])));
      ps[k]=stat(pre[k],cur,t);ps0[k]=stat0(pre[k],cur,t);
      var x=ps[k];if(x.ritmo!=null&&(x.ritmo>=1.35||x.ritmo<=.65))lec.push(NOM[k]+": ritmo <b>"+(x.ritmo>=1.35?'alto':'bajo')+"</b> ("+f1(x.cur,0)+" vs "+f1(x.mu*x.e,1)+" esperados a esta hora) → proyección final "+f1(x.proy,1)+" (antes: "+f1(x.mu,1)+").");
    });
    // ---- mejores opciones: lo que el modelo (contexto + desarrollo) ve distinto del mercado «base» (goles esperados por el mercado, sin contexto; estadísticas sin mirar el ritmo)
    var id=e.id,C=[],base=gh+ga;
    function par(k,nA,pA,bA,nB,pB,bB){C.push({k:k+'a',nom:nA,p:pA,pb:bA,two:1});C.push({k:k+'b',nom:nB,p:pB,pb:bB,two:1})}
    C.push({k:'r1',nom:'Gana '+hn,p:G.h,pb:B.h});C.push({k:'rx',nom:'Empate',p:G.x,pb:B.x});C.push({k:'r2',nom:'Gana '+an,p:G.a,pb:B.a});
    for(var L2=base+.5;L2<=base+3.5;L2+=1)par('g'+L2,'Más de '+f1(L2,1)+' goles',mas(G.tot,L2),mas(B.tot,L2),'Menos de '+f1(L2,1)+' goles',1-mas(G.tot,L2),1-mas(B.tot,L2));
    par('bt','Ambos anotan: Sí',G.btts,B.btts,'Ambos anotan: No',1-G.btts,1-B.btts);
    C.push({k:'n1',nom:'Próximo gol: '+hn,p:G.sig[0],pb:B.sig[0]});C.push({k:'n2',nom:'Próximo gol: '+an,p:G.sig[1],pb:B.sig[1]});
    C.forEach(function(c){c.ev0=c.pb>0?c.p/c.pb*.97-1:-1});
    // estadísticas: no hay un «mercado base» que no mire el ritmo (las casas sí lo miran), así que no se calcula ventaja: se propone, por familia con ritmo
    // claramente distinto de lo esperado, el lado que marca el ritmo en la línea con ~70 % de probabilidad, y todo depende de la cuota que escribas.
    var cs=[];
    Object.keys(ps).forEach(function(k){var x=ps[k];if(x.ritmo==null||(x.ritmo<1.25&&x.ritmo>.75))return;var over=x.ritmo>1,mejor=null;
      for(var L3=Math.max(.5,Math.floor(x.proy-4)+.5),n3=0;n3<9;L3+=1,n3++){var p=pMasStat(x,L3);if(!over)p=1-p;if(p<.5||p>.92)continue;if(!mejor||Math.abs(p-.7)<Math.abs(mejor.p-.7))mejor={p:p,L:L3}}
      if(mejor)cs.push({k:k+'s',nom:NOM[k]+': '+(over?'más':'menos')+' de '+f1(mejor.L,1),p:mejor.p,pb:null,stat:1,rit:x.ritmo})});
    var gtop=C.filter(function(c){return c.p>.03&&c.p<.97&&c.p>c.pb}).sort(function(a,b){return b.ev0-a.ev0}).slice(0,5),nval=gtop.filter(function(c){return c.ev0>=.03}).length,top=gtop.concat(cs.slice(0,4)),hay=nval>0;
    function filaB(c){var ka=id+'|best|'+c.k,kb=id+'|best|'+c.k.slice(0,-1)+(c.k.slice(-1)==='a'?'b':'a');
      return "<tr><td><b>"+esc(c.nom)+"</b></td><td class='n'>"+pc(c.p)+"</td><td class='n'>"+(c.stat?'—':pc(c.pb))+"</td><td class='n'><b>"+(c.stat?'ritmo ×'+f1(c.rit,2):(c.p>=c.pb?'+':'')+f1((c.p-c.pb)*100,1)+' pp')+"</b></td>"
        +"<td class='n'><b>"+f1(1/c.p,2)+"</b></td><td class='n'>"+f1(1.03/c.p,2)+"</td>"
        +"<td><input class='ev-qb' inputmode='decimal' placeholder='Pinnacle' data-k='"+esc(ka)+"' data-p='"+c.p.toFixed(5)+"' value='"+esc(S.q[ka]||'')+"'>"
        +(c.two?" <input class='ev-qb' inputmode='decimal' placeholder='lado contrario' data-k='"+esc(kb)+"' value='"+esc(S.q[kb]||'')+"'>":"")+"</td><td class='ev-rr'></td></tr>"}
    var best="<div class='ev-best'><h4>🏆 Mejores opciones ahora <small>"+(hay?"el contexto da ventaja frente al mercado base en "+nval+" mercado(s) de goles":"en goles ninguna opción tiene ventaja clara frente al mercado base (lo normal: el mercado ya sabe casi todo)")+(cs.length?"; las filas de «ritmo» no tienen mercado de referencia: solo valen si la cuota de Pinnacle supera la justa":"")+"</small></h4>"
      +"<div class='sc'><table><thead><tr><th>Apuesta</th><th class='n'>Modelo</th><th class='n'>Mercado base</th><th class='n'>Diferencia / ritmo</th><th class='n'>Cuota justa de Claude</th><th class='n'>Paga al menos</th><th>Cuota Pinnacle en vivo</th><th>¿Valor?</th></tr></thead><tbody>"+top.map(filaB).join('')+"</tbody></table></div>"
      +"<p class='ev-nota'><b>Modelo</b> = goles esperados con el <b>contexto previo</b> del partido (ver abajo) + marcador, minuto y expulsiones; en córners, tarjetas, faltas y tiros también el <b>ritmo</b> que lleva el partido. <b>Mercado base</b> (solo goles) = lo que daría el mercado antes del partido (Pinnacle cuando hay cuotas; si no, el modelo) con el mismo marcador y minuto, pero sin el contexto. "
      +"No leo las cuotas en vivo de Pinnacle (no hay fuente pública autorizada): escribe la de Pinnacle en el recuadro (y, si quieres, la del lado contrario para ver lo que cree Pinnacle sin margen) y se marca «cuota de valor» si el EV con la probabilidad del modelo es +3 % o más. «Paga al menos» es la cuota mínima que haría falta.</p></div>";
    var cxl=(pre.cx||[]).map(function(c){return esc(c.n)+" <span class='ev-b'>"+(c.d[0]>=0?'+':'')+f1(c.d[0],1)+" / "+(c.d[1]>=0?'+':'')+f1(c.d[1],1)+" / "+(c.d[2]>=0?'+':'')+f1(c.d[2],1)+" pp</span>"}).join('<br>');
    var ctxb="<p class='ev-nota'><b>Goles esperados antes del partido:</b> mercado "+f1(g0[0],2)+" – "+f1(g0[1],2)+" → con contexto "+f1(pre.g[0],2)+" – "+f1(pre.g[1],2)+" ("+esc(pre.gf||'')+")."
      +(cxl?"<br><b>Contextos previos ya incluidos</b> (efecto en local / empate / visita):<br>"+cxl:"<br>Sin contextos relevantes para este partido.")+"</p>";
    if(rh||ra)lec.push("Hay expulsión: el ritmo de goles de cada equipo se ajustó con una regla aproximada (equipo con uno menos ×0,75, rival ×1,15); no está medida con datos históricos.");
    out+="<div class='ev-lec'><b>Lectura rápida</b><ul>"+lec.map(function(x){return "<li>"+x+"</li>"}).join('')+"</ul></div>"+best+ctxb;
    var gm=tabla('Resultado final',filaP('Gana '+esc(hn),G.h,id+'|1')+filaP('Empate',G.x,id+'|x')+filaP('Gana '+esc(an),G.a,id+'|2'));
    var lin='',base=gh+ga;
    for(var L=base+.5;L<=base+3.5;L+=1){lin+=filaP('Más de '+f1(L,1)+' goles',mas(G.tot,L),id+'|o'+L)+filaP('Menos de '+f1(L,1)+' goles',1-mas(G.tot,L),id+'|u'+L)}
    var gt=tabla('Goles totales',lin+filaP('Ambos anotan: Sí',G.btts,id+'|bs')+filaP('Ambos anotan: No',1-G.btts,id+'|bn')),
        sg=tabla('Próximo gol',filaP(esc(hn),G.sig[0],id+'|ng1')+filaP(esc(an),G.sig[1],id+'|ng2')+filaP('Ninguno más',G.sig[2],id+'|ng0')),
        cs="<p class='ev-nota'>Marcadores finales más probables: "+G.cs.slice(0,5).map(function(c){return c[0]+' ('+pc(c[1])+')'}).join(' · ')+"</p>";
    out+="<div class='ev-g'><div>"+gm+sg+cs+"</div><div>"+gt+"</div></div>";
    // estadísticas
    var det='';
    Object.keys(ps).forEach(function(k){
      var x=ps[k],rows='',lo=Math.max(.5,Math.floor(x.proy-3)+.5),n=0;
      for(var L=lo;n<7;L+=1,n++){var p=pMasStat(x,L);if(p<.01||p>.99)continue;rows+=filaP('Más de '+f1(L,1),p,id+'|'+k+'o'+L)+filaP('Menos de '+f1(L,1),1-p,id+'|'+k+'u'+L)}
      det+="<h4>"+NOM[k]+" <span class='ev-b'>van "+f1(x.cur,0)+" · proyección "+f1(x.proy,1)+" · antes "+f1(x.mu,1)+(x.ritmo!=null?" · ritmo ×"+f1(x.ritmo,2):"")+"</span></h4>"+(rows?tabla('Línea (total final)',rows):"<p class='ev-nota'>Sin líneas con probabilidad útil.</p>")});
    out+="<details"+(S.open[id]?" open":"")+" data-id='"+id+"'><summary>Córners, tarjetas, faltas y tiros en vivo</summary>"+det+"</details>";
    out+="<div class='ev-g'><div><h4>Estadísticas</h4>"+tabStats+"</div><div><h4>Últimos eventos</h4>"+(tabEv||"<p class='ev-nota'>Sin eventos aún.</p>")+"</div></div>";
    out+="<p class='ev-ev'>Cómo se calcula: goles esperados antes del partido × minutos que faltan (45 % / 55 % por tiempo) sumados al marcador; estadísticas = lo esperado antes mezclado con el ritmo actual, con el peso que da la dispersión histórica. Sin cuotas en vivo automáticas: la «cuota justa» es 1 ÷ probabilidad; conviene si tu casa paga más (con margen de seguridad +3 %).</p></div>";
    return out}

  function pintar(vivos){
    var h='';
    if(!vivos.length){
      var prox=Object.keys(D.pre).map(function(k){return D.pre[k]}).filter(function(e){return Date.parse(e.ko)>Date.now()-3600000}).sort(function(a,b){return Date.parse(a.ko)-Date.parse(b.ko)}).slice(0,10);
      h="<div class='ev-m'><b>Ahora no hay partidos en juego en las ligas del programa.</b>"+(prox.length?"<p class='ev-nota'>Próximos partidos analizados (hora de Lima):</p><ul>"+prox.map(function(e){return "<li>"+esc(e.h)+" vs "+esc(e.a)+" — "+new Date(e.ko).toLocaleString('es-PE',{timeZone:'America/Lima',weekday:'short',hour:'2-digit',minute:'2-digit'})+"</li>"}).join('')+"</ul>":"")+"</div>"}
    else h=vivos.map(tarjeta).join('');
    LST.innerHTML=h;evaluar()}
  function calcRow(tr){var ins=tr.querySelectorAll('.ev-qb'),a=ins[0],b=ins[1],r=tr.querySelector('.ev-rr');if(!a||!r)return;
    var oa=parseFloat(String(a.value).replace(',','.')),ob=b?parseFloat(String(b.value).replace(',','.')):NaN,p=parseFloat(a.dataset.p);
    if(!(oa>1)){r.textContent='';r.className='ev-rr';return}
    var ev=(p*oa-1)*100,t=(ev>=0?'+':'')+f1(ev,1)+' % ';
    if(ob>1){var pn=(1/oa)/((1/oa)+(1/ob));t="Pinnacle cree "+pc(pn)+" · modelo "+pc(p)+" · EV "+t}
    t+=ev>=3?'✅ CUOTA DE VALOR':(ev>=0?'≈ marginal':'❌ sin valor');
    r.textContent=t;r.className='ev-rr '+(ev>=3?'pos':(ev<0?'neg':''))}
  function evaluar(){root.querySelectorAll('.ev-q').forEach(calc);root.querySelectorAll('.ev-best tbody tr').forEach(calcRow)}
  function calc(i){var o=parseFloat(String(i.value).replace(',','.')),p=parseFloat(i.dataset.p),r=i.nextElementSibling;if(!r)return;
    if(!(o>1)){r.textContent='';r.className='ev-r';return}
    var ev=(p*o-1)*100;r.textContent=(ev>=0?' +':' ')+f1(ev,1)+' %'+(ev>=3?' ✅':(ev>=0?' ≈':' ❌'));r.className='ev-r '+(ev>=3?'pos':(ev<0?'neg':''))}
  root.addEventListener('input',function(e){var c=e.target.classList;if(c.contains('ev-q')){S.q[e.target.dataset.k]=e.target.value;calc(e.target)}else if(c.contains('ev-qb')){S.q[e.target.dataset.k]=e.target.value;calcRow(e.target.closest('tr'))}});
  root.addEventListener('toggle',function(e){if(e.target.tagName==='DETAILS'&&e.target.dataset.id)S.open[e.target.dataset.id]=e.target.open},true);

  function actualizar(){
    if(S.busy)return;S.busy=true;EST.textContent='actualizando…';
    cargar().then(function(v){S.ult=Date.now();
      if(!(document.activeElement&&document.activeElement.classList&&(document.activeElement.classList.contains('ev-q')||document.activeElement.classList.contains('ev-qb'))))pintar(v);
      EST.textContent='última lectura '+new Date().toLocaleTimeString('es-PE',{timeZone:'America/Lima'})+' (Lima) · '+v.length+' en juego'})
    .catch(function(er){EST.textContent='no se pudo leer ESPN ('+er.message+'); se reintenta'})
    .then(function(){S.busy=false})}
  root.querySelector('.ev-now').addEventListener('click',function(){S.ult=0;actualizar()});
  setInterval(function(){var p=root.closest('section');if(!p||!p.classList.contains('on')||document.hidden)return;
    if(Date.now()-S.ult>=(AUTO.checked?30000:3600000*24))actualizar()},2500);
})();
"""
