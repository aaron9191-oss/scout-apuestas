"""
main.py
-------
Punto de entrada.

  Corrida única:      python main.py
  Bucle automático:   python main.py --loop --intervalo-minutos 60
  Otras opciones:     --dias 2  --ligas eng.1,per.1  --offline  --verbose  --config otra.json

  Versión web:        python main.py --web          (genera docs/index.html para GitHub Pages)

Flujo de cada corrida:
  scraper -> noticias del mundo (+ Gemini opcional) -> context_engine -> value_calculator -> filtro de selección ->
  consola (fichas completas) + reporte_partidos.csv/.json + historial persistente.
Cualquier error de un partido o de una corrida se registra en logs/errores.log
y el programa continúa.
"""
import argparse
import os
import sys
import textwrap
import time
import traceback
from datetime import datetime, timezone

from config import BASE_DIR, cargar_config
from context_engine import ContextEngine, explicar_seleccion
from gemini_news import Gemini
from noticias_global import NoticiasGlobal
from notificador import Telegram
from seguimiento import Seguimiento
from scraper import Scraper, SourceTracker, parse_fecha
from sitio_web import generar_sitio
from storage_and_logger import cargar_json, HistoryStore, exportar_reporte, get_logger, nivel_consola
from simulador import Simulador
import cuotas_pinnacle
import cuotas_promedio
from surebet_api import actualizar as actualizar_surebet
import surebets_feed
from contexto_valuebets import resumen_partido
import factor_humano
from analisis_partido import construir_analisis
import aprendizaje
from predicciones import Predicciones
from disponibilidad import Disponibilidad
import comportamiento
import eventos
import senales_medidas
import mercados
from value_calculator import RESULTADOS, calcular_valor, doble_oportunidad, seleccionar

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

REPORTE_CSV = os.path.join(BASE_DIR, "reporte_partidos.csv")
REPORTE_JSON = os.path.join(BASE_DIR, "reporte_partidos.json")
DIAS_ES = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
ANCHO = 100

AVISOS_MODO = {
    "en_vivo": "Datos en vivo de fuentes públicas.",
    "respaldo_cache": "MODO RESPALDO: sin acceso a las fuentes; se usa la última extracción guardada (datos posiblemente desactualizados).",
    "respaldo_demo": "MODO RESPALDO DEMO: sin red ni caché. Partidos, resultados y cuotas FICTICIOS solo para probar el programa. NO apostar con esto.",
    "sin_datos": "Sin datos: todas las fuentes fallaron y el respaldo está desactivado.",
}


def configurar_consola():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def zona(cfg):
    try:
        return ZoneInfo(cfg.get("zona_horaria", "America/Lima")) if ZoneInfo else timezone.utc
    except Exception:  # noqa: BLE001  (Windows sin tzdata)
        return timezone.utc


def fecha_local(iso_utc, tz):
    dt = parse_fecha(iso_utc)
    if not dt:
        return "?"
    loc = dt.astimezone(tz)
    return f"{DIAS_ES[loc.weekday()]} {loc.strftime('%d/%m/%Y %H:%M')}"


def noticias_de_ficha(m, maximo=6):
    """Titulares de búsqueda mundial que se leyeron para este partido (los más relevantes primero)."""
    arts = [a for a in (m.get("contexto", {}).get("noticias") or []) if a.get("para")]
    arts = [a for a in arts if not a.get("analizada_ia") or a.get("relevante")]
    arts.sort(key=lambda a: (bool(a.get("etiquetas")), a.get("fecha") or ""), reverse=True)
    return [{"equipo": a["para"], "titular": a.get("titular"), "resumen_es": a.get("resumen_es", ""), "fuente": a.get("fuente"),
             "url": a.get("url"), "fecha": a.get("fecha"), "etiquetas": a.get("etiquetas", []), "idioma": a.get("idioma")}
            for a in arts[:maximo]]


VEREDICTO_SIM = {"confirma": "confirma el valor", "sin_valor": "probabilidad parecida pero sin valor tras el margen",
                 "difiere": "difiere del ajuste por contexto"}


def calcular_confianza(sim, valor):
    """Nunca 'alta': esa etiqueta exige que el Seguimiento acumule CLV positivo con muestra suficiente."""
    if not sim:
        return {"nivel": "baja", "motivo": "Sin simulación: no se pudo medir la robustez de la ventaja."}
    s = sim["seleccion"]
    if s["nivel"] == "robusta" and s["veredicto"] == "confirma":
        base = "valida" if valor.get("modelo_validado_activo") else "no validada"
        return {"nivel": "media", "motivo": f"La ventaja resiste la incertidumbre ({s['robustez_pct']:.0f}% de escenarios) y la simulación la confirma. "
                                            f"Señales de contexto: {base} por backtest; aún sin historial propio suficiente."}
    return {"nivel": "baja", "motivo": f"Robustez {s['robustez_pct']:.0f}% y veredicto «{s['veredicto']}»: la ventaja es fina frente al margen de la casa."}


CONDUCTA = None  # se arma una vez por corrida (ver ejecutar_ciclo)


def _mercados_de(m, sim, valor=None):
    """Córners, tarjetas, faltas, tiros, goles y hándicaps esperados (mercados.py). Nunca detiene el análisis."""
    try:
        gs = None
        if sim and sim.get("goles_esperados"):
            gs = (sim["goles_esperados"]["local"], sim["goles_esperados"]["visitante"])
        out = mercados.proyectar(m, gs)
        if out is not None and sim and sim.get("matriz_goles"):
            out["j"] = sim["matriz_goles"]
        if out is not None:
            try:
                out["sg"] = mercados.senales(m, out, gs, valor)
            except Exception:  # noqa: BLE001
                out["sg"] = None
        return out
    except Exception:  # noqa: BLE001
        return None


def anotar_analisis(lista, m, evaluacion, valor, perf, tr, tz, log, **kw):
    """Agrega el análisis completo del partido (con o sin cuotas, seleccionado o no) para la pestaña «Análisis de partidos»."""
    try:
        estadio = m.get("estadio") or {}
        lista.append(construir_analisis(
            m, evaluacion, valor, perf, tr=tr, fecha_txt=fecha_local(m["kickoff_utc"], tz) + " (Lima)",
            estadio_txt=", ".join(x for x in (estadio.get("nombre"), estadio.get("ciudad")) if x),
            noticias=noticias_de_ficha(m), beh=(CONDUCTA.de(m) if CONDUCTA else None), mk=_mercados_de(m, kw.get("sim"), valor), **kw))
        try:
            lista[-1]["prom"] = cuotas_promedio.filas(m, valor)
        except Exception:  # noqa: BLE001
            log.exception("Cuotas promedio de %s", m.get("id"))
    except Exception:  # noqa: BLE001
        log.exception("No se pudo armar el análisis completo de %s", m.get("id"))


def construir_ficha(m, evaluacion, valor, seleccion, modo, tz):
    nombres = {"local": m["local"]["nombre"], "empate": "Empate", "visitante": m["visitante"]["nombre"]}
    etiqueta = {"local": f"1 – Gana {nombres['local']}", "empate": "X – Empate", "visitante": f"2 – Gana {nombres['visitante']}"}
    r = valor["resultados"][seleccion]
    mercado = f"1X2: {etiqueta[seleccion]} @ {r['cuota']:.2f}"
    estadio = m.get("estadio") or {}
    contextos = []
    for a in sorted(evaluacion["activaciones"], key=lambda a: -abs(a["deltas"].get(seleccion, 0))):
        impacto = a["deltas"].get(seleccion, 0)
        contextos.append({"codigo": a["codigo"], "nombre": a["nombre"], "categoria": a["categoria"],
                          "equipo": a["equipo"], "lado": a["lado"], "impacto_seleccion": impacto,
                          "a_favor": impacto > 0, "intensidad": a["intensidad"], "fuente": a["fuente"],
                          "explicacion": a["explicacion"]})
    return {
        "alerta_id": f"{m['id']}|{seleccion}",
        "partido_id": m["id"],
        "liga": m["liga_nombre"], "liga_codigo": m["liga_codigo"],
        "fecha_hora_local": fecha_local(m["kickoff_utc"], tz), "kickoff_utc": m["kickoff_utc"],
        "local": nombres["local"], "visitante": nombres["visitante"],
        "estadio": ", ".join(x for x in (estadio.get("nombre"), estadio.get("ciudad")) if x),
        "cuotas": {k: valor["resultados"][k]["cuota"] for k in RESULTADOS},
        "fuente_cuotas": valor["fuente"], "overround_pct": valor["overround_pct"],
        "probabilidades": {k: {"implicita": valor["resultados"][k]["p_implicita"], "justa": valor["resultados"][k]["p_justa"],
                               "ajustada": valor["resultados"][k]["p_ajustada"]} for k in RESULTADOS},
        "seleccion": seleccion, "mercado_sugerido": mercado,
        "cuota_seleccion": r["cuota"], "cuota_justa": r["cuota_justa"], "edge_pp": r["edge_pp"], "ev_pct": r["ev_pct"],
        "kelly_pct": r["kelly_pct"],
        "alternativa_conservadora": doble_oportunidad(valor, seleccion, nombres),
        "context_score": evaluacion["scores"], "context_score_seleccion": evaluacion["scores"][seleccion],
        "completitud_datos_pct": round(evaluacion["completitud"] * 100, 1),
        "datos_disponibles": evaluacion["detalle_datos"],
        "contextos_activados": contextos,
        "por_que": explicar_seleccion(m, evaluacion, valor, seleccion, mercado),
        "noticias": noticias_de_ficha(m),
        "modo_datos": modo, "origen": m.get("origen", modo),
    }


def envolver(texto, sangria="   ", sangria_sig=None):
    return textwrap.fill(texto, width=ANCHO, initial_indent=sangria, subsequent_indent=sangria_sig or sangria)


def imprimir_ficha(i, f, repetida):
    print("═" * ANCHO)
    marca = "  (sin cambios desde la corrida anterior)" if repetida else "  [NUEVA]"
    print(f"#{i}  {f['local']} vs {f['visitante']}{marca}")
    print(f"   {f['liga']} · {f['fecha_hora_local']}" + (f" · {f['estadio']}" if f["estadio"] else ""))
    c = f["cuotas"]
    print(f"   Cuotas referenciales ({f['fuente_cuotas']}): 1={c['local']:.2f}  X={c['empate']:.2f}  2={c['visitante']:.2f}"
          f"   · margen de la casa {f['overround_pct']:.1f}%")
    print("   Probabilidades (implícita / justa sin margen / ajustada por contexto):")
    for k, et in (("local", "1"), ("empate", "X"), ("visitante", "2")):
        p = f["probabilidades"][k]
        print(f"      {et}: {p['implicita']:5.1f}% / {p['justa']:5.1f}% / {p['ajustada']:5.1f}%")
    cs = f["context_score"]
    print(f"   Context Score: 1 {cs['local']:+.1f} | X {cs['empate']:+.1f} | 2 {cs['visitante']:+.1f}"
          f"   (completitud de datos {f['completitud_datos_pct']:.0f}%)")
    print(f"   ► MERCADO SUGERIDO: {f['mercado_sugerido']}  (cuota justa {f['cuota_justa']:.2f})")
    print(f"     Edge {f['edge_pp']:+.1f} pp · EV {f['ev_pct']:+.1f}% · Kelly 1/4 referencial {f['kelly_pct']:.1f}% del bank")
    print(envolver("Alternativa conservadora: " + f["alternativa_conservadora"], "     ", "     "))
    sim = f.get("simulacion")
    if sim:
        s = sim["seleccion"]
        nivel = {"robusta": "ROBUSTA", "moderada": "MODERADA", "fragil": "FRÁGIL"}[s["nivel"]]
        pr = sim["probabilidades"]
        print(f"   Simulación ({sim['n_simulaciones']:,} partidos en {sim['mundos']} escenarios):".replace(",", "."))
        print(f"      1X2 simulado: 1 {pr['local']['media']:.1f}% [{pr['local']['p10']:.0f}-{pr['local']['p90']:.0f}] · "
              f"X {pr['empate']['media']:.1f}% · 2 {pr['visitante']['media']:.1f}% [{pr['visitante']['p10']:.0f}-{pr['visitante']['p90']:.0f}]")
        print(f"      Robustez de la selección: {s['robustez_pct']:.0f}% de los escenarios mantienen valor → {nivel} "
              f"(EV simulado {s['ev_pct']:+.1f}%, {VEREDICTO_SIM[s['veredicto']]}: {s['dif_vs_ajuste_pp']:+.1f} pp vs ajuste por contexto)")
        ge = sim["goles_esperados"]
        marc = ", ".join(f"{x['marcador']} ({x['pct']:.0f}%)" for x in sim["marcadores_probables"][:3])
        print(f"      Goles esperados {ge['local']:.2f}–{ge['visitante']:.2f} · Más de 2,5: {sim['over_2_5_pct']:.0f}% · "
              f"Ambos marcan: {sim['ambos_marcan_pct']:.0f}% · Marcadores: {marc}")
    print("   Contextos activados:")
    for ctx in f["contextos_activados"]:
        signo = "+" if ctx["a_favor"] else ("-" if ctx["impacto_seleccion"] < 0 else "·")
        print(f"     [{signo}] {ctx['nombre']} — {ctx['equipo']} (impacto {ctx['impacto_seleccion']:+.1f}, fuente: {ctx['fuente']})")
    print("   ¿Por qué fue elegido?")
    for linea in f["por_que"].split("\n"):
        print(envolver(linea, "     ", "       "))


def imprimir_fuentes(tracker):
    print("─" * ANCHO)
    print("Traza de fuentes (ok = respondió · caché = servida desde disco · fallos):")
    for r in tracker.resumen():
        extra = f"  último error: {r['ultimo_error']}" if r["fallos"] and r["ultimo_error"] else ""
        print(f"   - {r['fuente']}: ok={r['ok']} caché={r['cache']} fallos={r['fallos']}{extra}")


def ejecutar_ciclo(cfg, args, log, store):
    inicio = time.time()
    tz = zona(cfg)
    tracker = SourceTracker()
    scraper = Scraper(cfg, tracker, get_logger("scraper"))
    ligas = [x.strip() for x in args.ligas.split(",")] if args.ligas else None
    dias = args.dias if args.dias is not None else (cfg.get("sitio", {}).get("dias_adelante") if args.web else None)
    partidos, modo = scraper.obtener_partidos(ligas=ligas, dias=dias, forzar_respaldo=args.offline)
    log.info("Corrida iniciada: %d partidos obtenidos (modo %s)", len(partidos), modo)

    estado_ia = "no se consultaron"
    if modo != "respaldo_demo" and not args.offline and not args.sin_noticias_mundo and cfg.get("noticias_global", {}).get("activo", True):
        try:
            gemini = Gemini(cfg, tracker, get_logger("gemini"))
            n = NoticiasGlobal(cfg, tracker, get_logger("noticias")).enriquecer(partidos, gemini)
            if gemini.disponible:
                estado_ia = f"mundiales + lectura con Gemini ({gemini.modelo})"
            elif gemini.clave:
                estado_ia = f"mundiales + palabras clave (Gemini no disponible: {gemini.motivo_apagado})"
            else:
                estado_ia = "mundiales + palabras clave (sin clave de Gemini)"
            log.info("Noticias mundiales: %d partidos enriquecidos. %s", n, estado_ia)
        except Exception:  # noqa: BLE001
            log.exception("Fallo general en noticias mundiales; se continúa con lo que hay")
            estado_ia = "solo ESPN (falló la búsqueda mundial)"
    elif modo == "respaldo_demo":
        estado_ia = "datos de demostración"

    # Eventos externos de cada club (protestas/acoso de hinchas, cambio de técnico): ventana de 35 días con memoria propia
    try:
        _nombres_ev = []   # primero los clubes de los partidos más próximos (los de más abajo se renuevan en corridas siguientes)
        for p_ in sorted(partidos, key=lambda q: q.get("kickoff_utc") or ""):
            for x in (p_["local"], p_["visitante"]):
                if x["nombre"] not in _nombres_ev:
                    _nombres_ev.append(x["nombre"])
        if modo == "en_vivo" and not args.offline and not args.sin_noticias_mundo:
            _ev = eventos.actualizar(_nombres_ev, get_logger("eventos"))
        else:
            _ev = {k: v.get("items", []) for k, v in (cargar_json(eventos.RUTA, por_defecto={}) or {}).items()}
        _n_ev = 0
        for p_ in partidos:
            extra = eventos.para_partido(_ev, p_["local"]["nombre"]) + eventos.para_partido(_ev, p_["visitante"]["nombre"])
            if extra:
                _n_ev += 1
                ctx_ = p_.setdefault("contexto", {})
                ya = {a.get("url") or a.get("titular") for a in ctx_.get("noticias") or []}
                ctx_["noticias"] = (ctx_.get("noticias") or []) + [a for a in extra if (a.get("url") or a["titular"]) not in ya]
        log.info("Eventos externos añadidos a %d partidos", _n_ev)
    except Exception:  # noqa: BLE001
        log.exception("Eventos externos no disponibles; se sigue sin ellos")

    motor = ContextEngine(cfg, get_logger("contexto"))
    simulador = Simulador(cfg, get_logger("simulador"))
    descartes_sim = 0
    fichas, sin_cuotas, descartes, cuotas_actuales, cercanos = [], 0, {}, {}, []
    ctx_partidos = []
    perfiles_humanos, analisis = [], []
    sesgos_h = factor_humano.cargar_sesgos()
    tr_h = factor_humano.tiers(sesgos_h)
    disp = Disponibilidad(get_logger("disponibilidad"))
    global CONDUCTA
    try:
        _p = cargar_json(os.path.join(BASE_DIR, "data", "predicciones.json"), por_defecto={}) or {}
        _ag = _p.get("agregado") or {}
        _ent = {}
        if modo == "en_vivo":
            _nombres = sorted({x["nombre"] for p_ in partidos for x in (p_["local"], p_["visitante"])})
            _ent = comportamiento.actualizar_entrenadores(_nombres, get_logger("comportamiento"))
        else:
            _ent = cargar_json(comportamiento.RUTA_ENT, por_defecto={}) or {}
        CONDUCTA = comportamiento.Conducta(_ag.get("disc"), _ag.get("disc_liga"), disp, _ent)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo preparar el módulo de conducta; se sigue sin él")
        CONDUCTA = None
    try:   # estadísticas de córners/tarjetas/faltas/tiros (se renuevan cada ~20 h)
        if modo == "en_vivo" and not args.offline:
            mercados.asegurar(get_logger("mercados"))
        else:
            mercados.cargar()
    except Exception:  # noqa: BLE001
        log.exception("Mercados sin datos nuevos; se usa lo último guardado")
    try:    # cuotas de Pinnacle de todos los mercados (solo si existe el secreto ODDS_API_KEY)
        if modo != "respaldo_demo" and not args.offline:
            res_pin = cuotas_pinnacle.enriquecer(cfg, get_logger("pinnacle"), partidos)
            if res_pin:
                log.info("Pinnacle: %s", res_pin)
    except Exception:  # noqa: BLE001
        log.exception("Pinnacle sin datos en esta corrida")
    for m in partidos:
        try:
            evaluacion = motor.evaluar(m)
            try:
                senales_medidas.integrar(m, evaluacion, sesgos_h)
            except Exception:  # noqa: BLE001
                log.exception("Señales medidas no disponibles para %s", m.get("id"))
            try:
                ctx_partidos.append(resumen_partido(m, evaluacion, evaluacion.get("forma"), {"local": disp.bajas_equipo(m["local"]["nombre"], m.get("liga_codigo")), "visitante": disp.bajas_equipo(m["visitante"]["nombre"], m.get("liga_codigo"))}))
            except Exception:  # noqa: BLE001
                log.exception("No se pudo resumir el contexto de %s", m.get("id"))
            valor = calcular_valor(m, evaluacion, cfg)
            perf = None
            try:
                perf = factor_humano.perfil(m, evaluacion, valor, sesgos_h)
                perfiles_humanos.append(perf)
            except Exception:  # noqa: BLE001
                log.exception("No se pudo construir el perfil humano de %s", m.get("id"))
            if valor is None:
                sin_cuotas += 1
                anotar_analisis(analisis, m, evaluacion, None, perf, tr_h, tz, log, seleccionado=False, motivo="sin cuotas 1X2 válidas")
                continue
            cuotas_actuales[m["id"]] = {k: valor["resultados"][k]["cuota"] for k in RESULTADOS}
            seleccion, motivo = seleccionar(valor, evaluacion, cfg)
            mejor_res = seleccion or max(RESULTADOS, key=lambda k: valor["resultados"][k]["ev_pct"])
            if seleccion is None:
                descartes[f"{m['local']['nombre']} vs {m['visitante']['nombre']}"] = motivo
                mejor = max(RESULTADOS, key=lambda k: valor["resultados"][k]["ev_pct"])
                rr = valor["resultados"][mejor]
                cercanos.append({"partido": f"{m['local']['nombre']} vs {m['visitante']['nombre']}", "liga": m["liga_nombre"],
                                 "fecha": fecha_local(m["kickoff_utc"], tz), "resultado": mejor, "cuota": rr["cuota"],
                                 "ev_pct": rr["ev_pct"], "edge_pp": rr["edge_pp"],
                                 "motivo": (f"cuota fuera de rango ({rr['cuota']:.2f})" if not (float(cfg['seleccion']['cuota_min']) <= rr['cuota'] <= float(cfg['seleccion']['cuota_max']))
                                            else f"EV {rr['ev_pct']:+.1f}% y edge {rr['edge_pp']:+.1f} pp, por debajo del mínimo (EV {cfg['seleccion']['ev_minimo_pct']}%) o con pocos contextos a favor")})
                try:
                    sim_a = simulador.simular(m, evaluacion, valor, mejor_res)
                except Exception:  # noqa: BLE001
                    log.exception("Fallo la simulación informativa de %s", m.get("id"))
                    sim_a = None
                anotar_analisis(analisis, m, evaluacion, valor, perf, tr_h, tz, log, seleccionado=False, motivo=motivo, sim=sim_a, mejor_res=mejor_res)
                continue
            ficha = construir_ficha(m, evaluacion, valor, seleccion, modo, tz)
            try:
                ficha["simulacion"] = simulador.simular(m, evaluacion, valor, seleccion)
            except Exception:  # noqa: BLE001
                log.exception("Fallo la simulación de %s vs %s; se muestra sin ella", m["local"]["nombre"], m["visitante"]["nombre"])
                ficha["simulacion"] = None
            ficha["confianza"] = calcular_confianza(ficha["simulacion"], valor)
            if not simulador.pasa_filtro(ficha["simulacion"]):
                descartes[f"{m['local']['nombre']} vs {m['visitante']['nombre']}"] = (
                    f"la simulación la considera frágil (robustez {ficha['simulacion']['seleccion']['robustez_pct']:.0f}%)")
                descartes_sim += 1
                anotar_analisis(analisis, m, evaluacion, valor, perf, tr_h, tz, log, seleccionado=False, motivo=descartes[f"{m['local']['nombre']} vs {m['visitante']['nombre']}"],
                                sim=ficha["simulacion"], ficha=ficha, mejor_res=seleccion)
                continue
            fichas.append(ficha)
            anotar_analisis(analisis, m, evaluacion, valor, perf, tr_h, tz, log, seleccionado=True, motivo="cumple todos los criterios",
                            sim=ficha["simulacion"], ficha=ficha, mejor_res=seleccion)
        except Exception:  # noqa: BLE001
            log.exception("Error analizando %s vs %s", m.get("local", {}).get("nombre"), m.get("visitante", {}).get("nombre"))
    for partido, motivo in descartes.items():
        log.debug("Descartado %s: %s", partido, motivo)

    fichas.sort(key=lambda f: (f["ev_pct"], f["context_score_seleccion"]), reverse=True)
    fichas = fichas[: int(cfg["seleccion"].get("max_selecciones", 25))]
    if modo == "respaldo_demo":
        nuevas, repetidas = [], []  # los datos DEMO no se guardan en el historial real
    else:
        nuevas, repetidas = store.registrar(fichas)
    ids_repetidas = {f["alerta_id"] for f in repetidas}

    # Libro de predicciones y autoaprendizaje: guarda lo que se pensó de cada partido, cierra los ya jugados y recalcula pesos y bloqueos
    pred_d = None
    try:
        pred = Predicciones(cfg, get_logger("predicciones"))
        if modo == "en_vivo":
            pred.registrar(analisis)
            pred.registrar_mk(analisis)
            cerradas = pred.resolver()
            aprendizaje.recalcular(pred.d)
            pred.guardar()
            log.info("Predicciones: %d pendientes, %d resueltas en esta corrida, %d en el libro", len(pred.d["pendientes"]), len(cerradas), len(pred.d["resueltas"]))
        pred_d = pred.d
    except Exception:  # noqa: BLE001
        log.exception("Fallo el libro de predicciones; se continúa sin él")

    # Valuebets de la API oficial de SureBet: historial con CLV y enlace con los partidos del scout
    sb_stats, sb_web = None, None
    if modo == "en_vivo":
        try:
            sb_stats, sb_web = actualizar_surebet(cfg, get_logger("surebet"), fichas, ctx_partidos)
        except Exception:  # noqa: BLE001
            log.exception("Fallo en la conexión con SureBet; se continúa sin ella")
    sb_arb, sb_mid = None, None
    if modo == "en_vivo" and (cfg.get("surebet") or {}).get("activo", True):
        try:
            sb_arb = surebets_feed.para_web("surebets", get_logger("surebets"))
        except Exception:  # noqa: BLE001
            log.exception("Fallo al leer surebets; se continúa sin ellas")
        try:
            sb_mid = surebets_feed.para_web("middles", get_logger("surebets"))
        except Exception:  # noqa: BLE001
            log.exception("Fallo al leer apuestas al medio; se continúa sin ellas")

    # Seguimiento de rendimiento (solo con datos reales en vivo) y avisos opcionales
    seg_stats, seg_hist = None, []
    if args.web or cfg.get("seguimiento", {}).get("activo", True):
        try:
            seg = Seguimiento(cfg, get_logger("seguimiento"))
            if modo == "en_vivo" and cfg.get("seguimiento", {}).get("activo", True):
                alertas_nuevas = seg.registrar(fichas)
                seg.actualizar_cuotas(cuotas_actuales)
                resueltas = seg.resolver()
                seg.guardar()
                aviso = Telegram(cfg, get_logger("telegram"))
                if aviso.activo:
                    aviso.avisar_nuevas(alertas_nuevas)
                    aviso.avisar_resueltas(resueltas)
                log.info("Seguimiento: %d alertas nuevas, %d resueltas", len(alertas_nuevas), len(resueltas))
            seg_stats, seg_hist = seg.estadisticas(), seg.historial()
        except Exception:  # noqa: BLE001
            log.exception("Fallo en el seguimiento de resultados; se continúa sin él")

    ahora = datetime.now(tz)
    print()
    print("█" * ANCHO)
    print(f" ANÁLISIS PREVIO DE PARTIDOS · {ahora.strftime('%d/%m/%Y %H:%M')} ({cfg.get('zona_horaria')})")
    print(f" {AVISOS_MODO.get(modo, modo)}")
    print(f" Noticias: {estado_ia}")
    con_cuotas = len(partidos) - sin_cuotas
    print(f" Partidos analizados: {len(partidos)} · con cuotas 1X2: {con_cuotas} · SELECCIONADOS: {len(fichas)}")
    print("█" * ANCHO)
    if not fichas:
        print("\n Ningún partido cumple hoy todos los criterios de valor y contexto. Esto es normal: el filtro es")
        print(" exigente a propósito. Ajusta 'seleccion' en config.json si quieres ver más candidatos.")
    for i, f in enumerate(fichas, 1):
        imprimir_ficha(i, f, f["alerta_id"] in ids_repetidas)
    imprimir_fuentes(tracker)

    meta = {"generado": ahora.isoformat(timespec="seconds"), "modo_datos": modo, "aviso": AVISOS_MODO.get(modo, modo),
            "partidos_analizados": len(partidos), "partidos_con_cuotas": con_cuotas, "seleccionados_total": len(fichas),
            "alertas_nuevas": len(nuevas), "fuentes": tracker.resumen(), "descartados": descartes, "noticias": estado_ia,
            "cercanos": sorted(cercanos, key=lambda c: -c["ev_pct"])[:8], "surebet": sb_stats}
    try:
        exportar_reporte(fichas, meta, REPORTE_CSV, REPORTE_JSON)
        print(f"Reportes: {REPORTE_CSV} · {REPORTE_JSON}")
    except OSError as exc:
        log.error("No se pudo exportar el reporte: %s", exc)
    if args.web:
        try:
            # Los datos DEMO nunca se publican como si fueran reales.
            publicar = [] if modo == "respaldo_demo" else fichas
            carpeta = generar_sitio(publicar, meta, cfg, estado_ia, seg_stats, seg_hist, sb_stats, sb_web, sb_arb, sb_mid,
                                   humano={"perfiles": [] if modo == "respaldo_demo" else perfiles_humanos, "sesgos": sesgos_h}, analisis=analisis, pred=pred_d, apr=aprendizaje.cargar())
            print(f"Página web generada en: {carpeta}/index.html")
        except Exception:  # noqa: BLE001
            log.exception("No se pudo generar la página web")
            print("No se pudo generar la página web; revisa logs/errores.log")
    print(f"Corrida terminada en {time.time() - inicio:.1f} s · {len(nuevas)} alertas nuevas guardadas en el historial.")
    print("Aviso: estimaciones heurísticas sobre cuotas referenciales; no garantizan resultados. Apuesta con responsabilidad.")
    log.info("Corrida terminada: %d seleccionados (%d nuevos), modo %s, %.1fs", len(fichas), len(nuevas), modo, time.time() - inicio)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Analizador previo de partidos con contexto y detección de valor (1X2).")
    p.add_argument("--loop", action="store_true", help="Ejecutar en bucle de forma periódica")
    p.add_argument("--intervalo-minutos", type=float, default=60.0, help="Minutos entre corridas en modo --loop (defecto 60)")
    p.add_argument("--dias", type=float, default=None, help="Ventana de días hacia adelante (defecto: config.json)")
    p.add_argument("--ligas", type=str, default=None, help="Códigos separados por coma, p. ej. eng.1,per.1")
    p.add_argument("--offline", action="store_true", help="Forzar modo respaldo (caché o demo) sin usar la red")
    p.add_argument("--web", action="store_true", help="Generar también la página web estática (carpeta docs/)")
    p.add_argument("--sin-noticias-mundo", action="store_true", help="No buscar noticias mundiales ni usar Gemini")
    p.add_argument("--verbose", action="store_true", help="Mostrar eventos informativos en consola")
    p.add_argument("--config", type=str, default=None, help="Ruta alternativa a config.json")
    return p.parse_args(argv)


def main(argv=None):
    configurar_consola()
    args = parse_args(argv)
    log = get_logger("main")
    nivel_consola(args.verbose)
    cfg = cargar_config(args.config)
    store = HistoryStore(max_registros=1500, compacto=True) if args.web else HistoryStore()

    if not args.loop:
        try:
            ejecutar_ciclo(cfg, args, log, store)
        except KeyboardInterrupt:
            print("\nInterrumpido por el usuario.")
        except Exception:  # noqa: BLE001
            log.critical("Fallo inesperado en la corrida:\n%s", traceback.format_exc())
            print("Ocurrió un error inesperado; revisa logs/errores.log")
            return 1
        return 0

    intervalo = max(1.0, float(args.intervalo_minutos)) * 60
    print(f"Modo automático: una corrida cada {args.intervalo_minutos:g} minutos. Ctrl+C para salir.")
    log.info("Bucle automático iniciado (intervalo %.0f s)", intervalo)
    try:
        while True:
            try:
                cfg = cargar_config(args.config)  # recarga cambios de config.json entre corridas
                ejecutar_ciclo(cfg, args, log, store)
            except KeyboardInterrupt:
                raise
            except Exception:  # noqa: BLE001
                log.error("La corrida falló y se reintentará en el próximo ciclo:\n%s", traceback.format_exc())
                print("La corrida falló (detalle en logs/errores.log); se reintenta en el próximo ciclo.")
            proxima = datetime.now(zona(cfg)).timestamp() + intervalo
            print(f"Próxima corrida: {datetime.fromtimestamp(proxima, zona(cfg)).strftime('%H:%M')} · Ctrl+C para salir")
            fin = time.time() + intervalo
            while time.time() < fin:
                time.sleep(min(1.0, fin - time.time()))
    except KeyboardInterrupt:
        print("\nBucle detenido por el usuario. Historial y logs guardados.")
        log.info("Bucle detenido por el usuario")
    return 0


if __name__ == "__main__":
    sys.exit(main())
