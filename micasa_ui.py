# -*- coding: utf-8 -*-
"""
micasa_ui.py — pestaña «Mi casa (Doradobet)».

Doradobet no está en ninguna fuente automática (ver README / aviso en Cuotas), así que esta pestaña hace lo contrario: tú miras la cuota en tu
casa, la escribes y la página te dice al instante si tiene ventaja frente a la probabilidad justa del partido. Funciona para cualquier casa
(el nombre es editable). Todo corre en tu navegador; lo que escribes solo se guarda en tu navegador (si éste lo permite).

Probabilidades usadas:
  * 1X2 y doble oportunidad: probabilidad justa del mercado de referencia (sin margen). Es la base más fiable.
  * Más/menos goles y ambos marcan: estimadas por la simulación del programa (NO validadas con backtest): se marcan como orientativas.
"""
import json
from html import escape as E

CSS_MC = """
.mc .mc-top{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:8px 0 12px}
.mc .mc-top input[type=text]{font:inherit;padding:8px 10px;border:1px solid var(--bd);border-radius:10px;background:var(--card);color:inherit;min-width:0}
.mc .mc-top .mc-q{flex:1;min-width:180px}
.mc .mc-nota{font-size:.86rem;color:var(--mut);margin:4px 0 10px}
.mc .mc-sum{background:var(--acbg);border:1px solid var(--ac);border-radius:12px;padding:10px 14px;margin:8px 0 14px}
.mc .mc-sum ul{margin:6px 0 0 18px;padding:0}
.mc .mc-m{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:10px 14px;margin:8px 0}
.mc .mc-m h4{margin:0 0 2px;font-size:1rem}.mc .mc-m small{color:var(--mut);font-weight:400}
.mc .mc-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-top:8px}
.mc .mc-c{border:1px solid var(--bd);border-radius:10px;padding:8px 10px}
.mc .mc-c label{display:block;font-size:.82rem;font-weight:600;margin-bottom:3px}
.mc .mc-c input{width:100%;box-sizing:border-box;font:inherit;padding:6px 8px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:inherit}
.mc .mc-c .mc-i{font-size:.78rem;color:var(--mut);margin-top:4px}
.mc .mc-c.si{border-color:var(--ac);background:var(--acbg)}.mc .mc-c.no input{border-color:var(--bad)}
.mc .mc-r{font-size:.84rem;margin-top:4px;font-weight:600}.mc .mc-r.pos{color:var(--ac)}.mc .mc-r.neg{color:var(--bad)}
.mc details.mc-o{margin-top:8px}.mc details.mc-o summary{cursor:pointer;font-size:.88rem;color:var(--ac);font-weight:600}
.mc .mc-ov{font-size:.8rem;color:var(--mut);margin-top:6px}
"""

JS_MC = r"""
(function(){
  var root=document.getElementById('mc');if(!root)return;
  var D=JSON.parse(document.getElementById('mc-data').textContent);
  var KEY='mc_v1',S={casa:'Doradobet',q:'',v:{}};
  try{var g=localStorage.getItem(KEY);if(g){var o=JSON.parse(g);if(o&&typeof o==='object'){S.casa=o.casa||S.casa;S.v=o.v||{};}}}catch(e){}
  function guardar(){try{localStorage.setItem(KEY,JSON.stringify({casa:S.casa,v:S.v}));}catch(e){}}
  function num(x){var n=parseFloat(String(x).replace(',','.'));return isFinite(n)&&n>1?n:null;}
  function f1(x){return (Math.round(x*10)/10).toFixed(1).replace('.',',');}
  function f2(x){return x.toFixed(2).replace('.',',');}
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  var MARGEN=3; // ventaja mínima (%) para llamarla «con valor»
  function celda(mid,k,etq,p,orient,pa){
    var val=S.v[mid+'|'+k]||'',c=num(val),cls='mc-c',res='';
    var justa=100/p,minima=justa*(1+MARGEN/100);
    var info='Cuota justa '+f2(justa)+' · te conviene desde <b>'+f2(minima)+'</b>'+(orient?' <i>(orientativa)</i>':'');
    if(c){
      var ev=(p/100*c-1)*100;
      if(ev>=40){cls+=' no';res='<div class="mc-r neg">⚠️ +'+f1(ev)+' % es demasiado bueno: revisa que la cuota esté bien escrita (¿o el partido cambió?).</div>';}
      else if(ev>=MARGEN){cls+=' si';res='<div class="mc-r pos">✅ Con valor: '+(ev>0?'+':'')+f1(ev)+' %</div>';}
      else if(ev>0){res='<div class="mc-r">🟡 Ventaja mínima: +'+f1(ev)+' %</div>';}
      else{cls+=' no';res='<div class="mc-r neg">❌ Sin valor: '+f1(ev)+' %</div>';}
      if(pa!=null){var eva=(pa/100*c-1)*100;res+='<div class="mc-i">Con el contexto del programa: '+(eva>0?'+':'')+f1(eva)+' %</div>';}
    }
    return '<div class="'+cls+'"><label>'+esc(etq)+' <small>'+f1(p)+' %</small></label><input type="text" inputmode="decimal" placeholder="cuota" data-k="'+esc(mid+'|'+k)+'" value="'+esc(val)+'">'+res+'<div class="mc-i">'+info+'</div></div>';
  }
  function ovr(m){var s=0,n=0;['1','X','2'].forEach(function(k){var c=num(S.v[m.id+'|'+k]);if(c){s+=1/c;n++;}});return n===3?(s-1)*100:null;}
  function tarjeta(m){
    var h='<div class="mc-m" data-id="'+esc(m.id)+'"><h4>'+esc(m.h)+' – '+esc(m.a)+' <small>· '+esc(m.f)+' · '+esc(m.l)+'</small></h4><div class="mc-g">';
    h+=celda(m.id,'1',m.h,m.p[0],false,m.pa?m.pa[0]:null)+celda(m.id,'X','Empate',m.p[1],false,m.pa?m.pa[1]:null)+celda(m.id,'2',m.a,m.p[2],false,m.pa?m.pa[2]:null)+'</div>';
    var o=ovr(m);if(o!==null)h+='<div class="mc-ov">Margen de '+esc(S.casa)+' en este 1X2: <b>'+f1(o)+' %</b> (mientras más bajo, mejores cuotas).</div>';
    if(m.x&&m.x.length){h+='<details class="mc-o"'+(m.x.some(function(x){return S.v[m.id+'|'+x[0]];})?' open':'')+'><summary>Otros mercados (doble oportunidad, goles, ambos marcan)</summary><div class="mc-g">'+m.x.map(function(x){return celda(m.id,x[0],x[1],x[2],x[3],null);}).join('')+'</div></details>';}
    return h+'</div>';
  }
  function resumen(){
    var L=[];D.forEach(function(m){
      var all=[['1',m.h,m.p[0],false],['X','Empate',m.p[1],false],['2',m.a,m.p[2],false]].concat((m.x||[]).map(function(x){return [x[0],x[1],x[2],x[3]];}));
      all.forEach(function(a){var c=num(S.v[m.id+'|'+a[0]]);if(!c)return;var ev=(a[2]/100*c-1)*100;if(ev>=MARGEN&&ev<40)L.push({ev:ev,t:m.h+' – '+m.a+': '+a[1]+' a '+f2(c),o:a[3]});});});
    L.sort(function(a,b){return b.ev-a.ev;});
    if(!L.length)return '<div class="mc-sum"><b>Aquí aparecerán tus mejores cuotas.</b> Abre tu casa, escribe la cuota de un partido y te digo si tiene ventaja.</div>';
    return '<div class="mc-sum"><b>🎯 Cuotas con valor en '+esc(S.casa)+' ('+L.length+')</b><ul>'+L.slice(0,8).map(function(x){return '<li>'+esc(x.t)+' → <b>+'+f1(x.ev)+' %</b>'+(x.o?' <i>(orientativa)</i>':'')+'</li>';}).join('')+'</ul></div>';
  }
  function pintar(act){
    var q=S.q.trim().toLowerCase(),lista=D.filter(function(m){return !q||(m.h+' '+m.a+' '+m.l).toLowerCase().indexOf(q)>=0;});
    root.querySelector('#mc-sum').innerHTML=resumen();
    root.querySelector('#mc-lista').innerHTML=lista.length?lista.map(tarjeta).join(''):'<p class="mc-nota">No hay partidos con esa búsqueda.</p>';
    if(act){var el=root.querySelector('input[data-k="'+act.replace(/"/g,'\\"')+'"]');if(el){el.focus();var n=el.value.length;try{el.setSelectionRange(n,n);}catch(e){}}}
  }
  root.querySelector('#mc-casa').value=S.casa;
  root.querySelector('#mc-casa').addEventListener('input',function(e){S.casa=e.target.value||'tu casa';guardar();root.querySelector('#mc-sum').innerHTML=resumen();});
  root.querySelector('#mc-q').addEventListener('input',function(e){S.q=e.target.value;pintar();});
  root.querySelector('#mc-lista').addEventListener('input',function(e){var k=e.target.getAttribute('data-k');if(!k)return;S.v[k]=e.target.value;if(!e.target.value)delete S.v[k];guardar();pintar(k);});
  root.querySelector('#mc-borrar').addEventListener('click',function(){S.v={};guardar();pintar();});
  pintar();
})();
"""


def _pct(x):
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return None


def panel_html(analisis):
    datos = []
    for r in analisis or []:
        pr = r.get("prob")
        if not pr or not all(k in pr for k in ("local", "empate", "visitante")):
            continue
        p = [_pct(pr[k]["j"]) for k in ("local", "empate", "visitante")]
        if not all(p) or sum(p) < 90:
            continue
        pa = [_pct(pr[k].get("a")) for k in ("local", "empate", "visitante")]
        x = [["1X", "Local o empate (1X)", round(p[0] + p[1], 2), False], ["X2", "Empate o visitante (X2)", round(p[1] + p[2], 2), False],
             ["12", "Local o visitante (12)", round(p[0] + p[2], 2), False]]
        orden = {"mas_1.5": "Más de 1,5 goles", "menos_1.5": "Menos de 1,5 goles", "mas_2.5": "Más de 2,5 goles", "menos_2.5": "Menos de 2,5 goles",
                 "mas_3.5": "Más de 3,5 goles", "menos_3.5": "Menos de 3,5 goles", "btts_si": "Ambos marcan: sí", "btts_no": "Ambos marcan: no"}
        mk = {m["clave"]: m for m in ((r.get("sim") or {}).get("mercados") or [])}
        for k, nom in orden.items():
            if k in mk and mk[k].get("prob_pct"):
                x.append([k, nom, mk[k]["prob_pct"], True])
        datos.append({"id": str(r["id"]), "h": r["local"], "a": r["visitante"], "l": r.get("liga", ""), "f": r.get("fecha", ""), "k": r.get("ko") or "",
                      "p": p, "pa": pa if all(pa) else None, "x": x})
    datos.sort(key=lambda d: d["k"])
    datos = datos[:150]
    blob = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    if not datos:
        return "<div class='mc'><p class='mc-nota'>Todavía no hay partidos con cuotas de referencia para comparar.</p></div>"
    return f"""<div class='mc' id='mc'>
<h3 style='margin:4px 0'>🏠 Compara las cuotas de tu casa</h3>
<p class='mc-nota'>Doradobet no está en ninguna fuente automática, así que lo haces tú en 5 segundos: mira la cuota en tu casa, escríbela en el recuadro y te digo si tiene ventaja.
Bajo cada recuadro ves la <b>cuota mínima</b> a la que conviene apostar. Lo que escribes solo se guarda en tu navegador.</p>
<div class='mc-top'><label>Casa: <input type='text' id='mc-casa' maxlength='30' size='14'></label>
<input type='text' class='mc-q' id='mc-q' placeholder='Buscar equipo o liga…'><button type='button' id='mc-borrar' class='pre'>Borrar cuotas escritas</button></div>
<div id='mc-sum'></div><div id='mc-lista'></div>
<p class='mc-nota'>«Con valor» = la cuota paga al menos 3 % más de lo que debería según la probabilidad justa (sin margen de la casa) de las cuotas de referencia.
Los mercados de goles y «ambos marcan» vienen de la simulación del programa y <b>no están validados</b>: tómalos como orientación.
Una ventaja pequeña puede desaparecer por azar: apuesta poco y revisa la sección <i>Aciertos y errores</i>.</p>
<script type='application/json' id='mc-data'>{blob}</script></div>"""
