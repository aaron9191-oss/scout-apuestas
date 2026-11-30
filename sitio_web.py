"""
sitio_web.py
------------
Genera la página web estática (docs/index.html + docs/datos.json) con los partidos seleccionados.
Es HTML puro, sin servidores ni dependencias: GitHub Pages solo la publica.
"""
import html
import json
import os
from datetime import datetime, timezone

from config import BASE_DIR
from storage_and_logger import HIST_JSON, cargar_json

E = html.escape
ETIQ_ES = {
    "tecnico_nuevo": "Técnico nuevo", "tecnico_cuerda_floja": "Técnico en duda", "regreso_figura": "Vuelve una figura",
    "baja_sensible": "Baja sensible", "semana_convulsionada": "Club en crisis", "sin_publico": "Sin público",
}
RES_ES = {"local": "Local", "empate": "Empate", "visitante": "Visitante"}

CSS = """
:root{--bg:#f4f6f8;--card:#fff;--tx:#14202b;--mut:#5d6b78;--bd:#dde3e9;--ac:#0b6e4f;--acbg:#e3f4ed;--bad:#b3261e;--badbg:#fbe9e7;--warn:#8a5a00;--warnbg:#fff3d6}
@media(prefers-color-scheme:dark){:root{--bg:#10161c;--card:#18212a;--tx:#e8eef3;--mut:#9aa9b6;--bd:#2a3744;--ac:#4cc79b;--acbg:#12372b;--bad:#ff8a80;--badbg:#3a1f1c;--warn:#ffc857;--warnbg:#3a2f12}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header,main,footer{max-width:980px;margin:0 auto;padding:0 16px}header{padding-top:24px}
h1{font-size:1.6rem;margin:0 0 4px}.sub{color:var(--mut);margin:0 0 14px}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.chip{background:var(--card);border:1px solid var(--bd);border-radius:999px;padding:4px 12px;font-size:.88rem}
.chip.ok{background:var(--acbg);border-color:var(--ac);color:var(--ac)}.chip.warn{background:var(--warnbg);border-color:var(--warn);color:var(--warn)}
.aviso{border-radius:10px;padding:10px 14px;margin:10px 0;background:var(--warnbg);color:var(--warn);border:1px solid var(--warn)}
.card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:18px;margin:16px 0}
.card h2{font-size:1.25rem;margin:0}.meta{color:var(--mut);font-size:.9rem;margin:2px 0 12px}
.pick{display:flex;flex-wrap:wrap;align-items:center;gap:10px;background:var(--acbg);border-radius:10px;padding:10px 14px;margin:8px 0 14px}
.pick b{font-size:1.1rem;color:var(--ac)}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin:8px 0 14px}
.kpi{border:1px solid var(--bd);border-radius:10px;padding:8px 10px}.kpi span{display:block;color:var(--mut);font-size:.78rem}.kpi strong{font-size:1.08rem}
table{width:100%;border-collapse:collapse;font-size:.92rem}th,td{padding:6px 8px;text-align:left;border-bottom:1px solid var(--bd)}th{color:var(--mut);font-weight:600}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
h3{font-size:1rem;margin:16px 0 6px}.por p{margin:6px 0}.ctx{list-style:none;padding:0;margin:0}.ctx li{padding:6px 0;border-bottom:1px solid var(--bd);font-size:.93rem}
.p{color:var(--ac);font-weight:700}.m{color:var(--bad);font-weight:700}.tag{display:inline-block;font-size:.74rem;border:1px solid var(--bd);border-radius:6px;padding:0 6px;margin-left:6px;color:var(--mut)}
.news{font-size:.9rem;margin:4px 0;padding-left:18px}.news a{color:var(--ac)}details{margin:12px 0}summary{cursor:pointer;color:var(--mut)}
.vacio{text-align:center;padding:36px 16px;color:var(--mut)}footer{color:var(--mut);font-size:.82rem;padding-bottom:40px}
"""

JS = """
(function(){
  var GEN=document.body.dataset.gen, SEG=parseInt(document.body.dataset.refresco||"600",10), VIEJA=parseFloat(document.body.dataset.vieja||"8");
  function edad(){var el=document.getElementById('edad');if(!el||!GEN)return;var h=(Date.now()-new Date(GEN).getTime())/36e5;
    var t=h<1?Math.max(1,Math.round(h*60))+' min':(h<48?h.toFixed(1).replace('.0','')+' h':Math.round(h/24)+' días');
    el.textContent='hace '+t;el.parentNode.className='chip '+(h>VIEJA?'warn':'ok');}
  edad();setInterval(edad,60000);
  setInterval(function(){fetch('datos.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
    if(d.generado&&d.generado!==GEN)location.reload();}).catch(function(){});},SEG*1000);
})();
"""


def _num(x, dec=2, signo=False):
    try:
        return f"{float(x):+.{dec}f}" if signo else f"{float(x):.{dec}f}"
    except (TypeError, ValueError):
        return "–"


def _url_segura(u):
    return u if isinstance(u, str) and u.startswith(("http://", "https://")) else ""


def _ficha_html(i, f):
    sel = f["seleccion"]
    etiq = {"local": "1", "empate": "X", "visitante": "2"}
    c = f["cuotas"]
    filas = ""
    for k in ("local", "empate", "visitante"):
        p = f["probabilidades"][k]
        marca = " ◄" if k == sel else ""
        filas += (f"<tr><td>{etiq[k]} · {E(RES_ES[k])}{marca}</td><td class='n'>{_num(c[k])}</td><td class='n'>{_num(p['implicita'],1)}%</td>"
                  f"<td class='n'>{_num(p['justa'],1)}%</td><td class='n'>{_num(p['ajustada'],1)}%</td></tr>")
    ctx = ""
    for x in f.get("contextos_activados", []):
        imp = x.get("impacto_seleccion") or 0
        cls, sg = ("p", "+") if imp > 0 else (("m", "−") if imp < 0 else ("", "·"))
        ctx += (f"<li><span class='{cls}'>[{sg}]</span> <b>{E(x['nombre'])}</b> — {E(str(x['equipo']))} "
                f"<span class='tag'>impacto {_num(imp,1,True)}</span><span class='tag'>{E(str(x.get('fuente','')))}</span></li>")
    por = "".join(f"<p>{E(l)}</p>" for l in f.get("por_que", "").split("\n") if l.strip())
    noticias = ""
    for n in f.get("noticias", []):
        txt = n.get("resumen_es") or n.get("titular") or ""
        et = "".join(f"<span class='tag'>{E(ETIQ_ES.get(t, t))}</span>" for t in n.get("etiquetas", []))
        u = _url_segura(n.get("url"))
        enlace = f"<a href='{E(u)}' target='_blank' rel='noopener noreferrer'>{E(txt)}</a>" if u else E(txt)
        noticias += f"<li>{enlace} <span class='tag'>{E(str(n.get('fuente','')))}</span>{et}</li>"
    bloque_noticias = (f"<h3>Noticias que se leyeron (de todo el mundo)</h3><ul class='news'>{noticias}</ul>" if noticias else "")
    return f"""
<article class="card">
  <h2>#{i} · {E(f['local'])} vs {E(f['visitante'])}</h2>
  <div class="meta">{E(f['liga'])} · {E(f['fecha_hora_local'])}{(' · ' + E(f['estadio'])) if f.get('estadio') else ''}</div>
  <div class="pick"><b>{E(f['mercado_sugerido'])}</b><span>cuota justa {_num(f['cuota_justa'])}</span></div>
  <div class="grid">
    <div class="kpi"><span>Edge</span><strong>{_num(f['edge_pp'],1,True)} pp</strong></div>
    <div class="kpi"><span>Valor esperado (EV)</span><strong>{_num(f['ev_pct'],1,True)}%</strong></div>
    <div class="kpi"><span>Kelly 1/4 (referencial)</span><strong>{_num(f['kelly_pct'],1)}% del bank</strong></div>
    <div class="kpi"><span>Margen de la casa</span><strong>{_num(f['overround_pct'],1)}%</strong></div>
    <div class="kpi"><span>Datos completos</span><strong>{_num(f['completitud_datos_pct'],0)}%</strong></div>
  </div>
  <table><thead><tr><th>Resultado</th><th class="n">Cuota</th><th class="n">Implícita</th><th class="n">Justa</th><th class="n">Ajustada</th></tr></thead><tbody>{filas}</tbody></table>
  <div class="meta" style="margin-top:6px">Cuotas de referencia: {E(str(f['fuente_cuotas']))}. Context Score → 1: {_num(f['context_score']['local'],1,True)} · X: {_num(f['context_score']['empate'],1,True)} · 2: {_num(f['context_score']['visitante'],1,True)}</div>
  <h3>¿Por qué fue elegido?</h3><div class="por">{por}</div>
  <p><b>Alternativa conservadora:</b> {E(f['alternativa_conservadora'])}</p>
  <h3>Contextos activados</h3><ul class="ctx">{ctx}</ul>
  {bloque_noticias}
</article>"""


def _historial_html(max_filas=25):
    hist = cargar_json(HIST_JSON, por_defecto=[]) or []
    if not isinstance(hist, list) or not hist:
        return ""
    ultimos = {}
    for r in hist:  # la versión más reciente de cada alerta
        ultimos[r.get("alerta_id")] = r
    filas = sorted(ultimos.values(), key=lambda r: r.get("registrado_en", ""), reverse=True)[:max_filas]
    cuerpo = "".join(
        f"<tr><td>{E(str(r.get('registrado_en',''))[:16].replace('T',' '))}</td><td>{E(str(r.get('local','')))} vs {E(str(r.get('visitante','')))}</td>"
        f"<td>{E(str(r.get('mercado_sugerido','')))}</td><td class='n'>{_num(r.get('ev_pct'),1,True)}%</td></tr>" for r in filas)
    return (f"<details><summary>Historial de selecciones anteriores ({len(ultimos)})</summary><table><thead><tr><th>Registrada (UTC)</th><th>Partido</th>"
            f"<th>Mercado</th><th class='n'>EV</th></tr></thead><tbody>{cuerpo}</tbody></table></details>")


def generar_sitio(fichas, meta, cfg, estado_ia):
    sitio = cfg.get("sitio", {})
    carpeta = os.path.join(BASE_DIR, sitio.get("carpeta", "docs"))
    os.makedirs(carpeta, exist_ok=True)
    generado_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    modo = meta.get("modo_datos")
    aviso = ""
    if modo != "en_vivo":
        aviso = f"<div class='aviso'><b>Atención:</b> {E(meta.get('aviso',''))}</div>"
    if not fichas and modo in ("respaldo_demo", "sin_datos"):
        cuerpo = ("<div class='card vacio'><h2>Sin datos reales en esta actualización</h2><p>Las fuentes no respondieron. "
                  "No se muestra nada para no inducir a error; la próxima actualización lo reintenta sola.</p></div>")
    elif fichas:
        cuerpo = "".join(_ficha_html(i, f) for i, f in enumerate(fichas, 1))
    else:
        cuerpo = ("<div class='card vacio'><h2>Hoy ningún partido cumple todos los criterios</h2><p>El filtro es exigente a propósito: "
                  "solo aparecen partidos con valor real (EV, edge y varios contextos a favor). Que no haya nada también es una respuesta.</p></div>")
    fuentes = "".join(
        f"<tr><td>{E(r['fuente'])}</td><td class='n'>{r['ok']}</td><td class='n'>{r['cache']}</td><td class='n'>{r['fallos']}</td></tr>"
        for r in meta.get("fuentes", []))
    html_doc = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(sitio.get('titulo','Scout de valor 1X2'))}</title><style>{CSS}</style></head>
<body data-gen="{generado_utc}" data-refresco="{int(sitio.get('refresco_segundos', 600))}" data-vieja="{sitio.get('alerta_vieja_horas', 8)}">
<header><h1>{E(sitio.get('titulo','Scout de valor 1X2'))}</h1>
<p class="sub">Solo se muestran los partidos seleccionados. Se actualiza solo desde internet; no depende de ninguna persona ni de Claude.</p>
<div class="bar">
  <span class="chip ok">Actualizado <b id="edad">…</b></span>
  <span class="chip">{E(meta.get('generado',''))[:16].replace('T',' ')} (hora de Lima)</span>
  <span class="chip">Analizados: {meta.get('partidos_analizados',0)} · con cuotas: {meta.get('partidos_con_cuotas',0)}</span>
  <span class="chip ok">Seleccionados: {len(fichas)}</span>
  <span class="chip">Noticias: {E(estado_ia)}</span>
</div>{aviso}</header>
<main>{cuerpo}{_historial_html()}
<details><summary>Fuentes consultadas en esta actualización</summary><table><thead><tr><th>Fuente</th><th class="n">ok</th><th class="n">caché</th><th class="n">fallos</th></tr></thead><tbody>{fuentes}</tbody></table></details>
</main>
<footer><p>Estimaciones heurísticas sobre cuotas referenciales; no garantizan resultados ni sustituyen tu criterio. Las cuotas de tu casa pueden ser distintas.
Juego responsable: apuesta solo dinero que puedas perder. Si el juego deja de ser un entretenimiento, busca ayuda.</p></footer>
<script>{JS}</script></body></html>"""
    with open(os.path.join(carpeta, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html_doc)
    with open(os.path.join(carpeta, "datos.json"), "w", encoding="utf-8") as fh:
        json.dump({"generado": generado_utc, "meta": meta, "seleccionados": fichas}, fh, ensure_ascii=False, indent=1)
    open(os.path.join(carpeta, ".nojekyll"), "w").close()
    return carpeta
