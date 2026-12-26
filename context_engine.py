"""
context_engine.py
-----------------
Motor de reglas de contexto previo al partido. Evalúa 30 contextos agrupados en
6 categorías (rachas, calendario, tabla, localía/entorno, plantel/noticias y
enfrentamiento/estilos), cada uno con peso configurable en config.json.

Cada contexto activado produce:
  * deltas en "puntos" para los tres resultados (local / empate / visitante),
  * una intensidad 0–1 (qué tan fuerte es la señal),
  * una explicación en lenguaje natural del POR QUÉ se activó en ese partido.

La suma de deltas por resultado es el Context Score. Los datos faltantes no
detienen el motor: la regla simplemente no se activa y baja la "completitud",
que a su vez reduce cuánto se ajustan las probabilidades.

Datos manuales: en data/contextos_manuales.json puedes cargar lo que sepas y la
fuente no publique (lesiones, técnico nuevo, problemas de pagos, sanciones...).
"""
import os
import re

import aprendizaje

from config import COMPETICIONES_IMPORTANTES
from scraper import ALIAS, ciudad_info, clave_equipo, distancia_km, normalizar, parse_fecha, similitud
from storage_and_logger import DATA_DIR, cargar_json, get_logger, guardar_json_atomico

MANUALES_PATH = os.path.join(DATA_DIR, "contextos_manuales.json")
RESULTADOS = ("local", "empate", "visitante")

CATALOGO = {
    # código: (nombre, categoría, efecto por defecto para datos manuales)
    "rebote_presion": ("Rebote por presión tras mala racha", "Rachas y ánimo", "favorece"),
    "vestuario_golpeado": ("Vestuario golpeado / crisis tras mala racha", "Rachas y ánimo", "perjudica"),
    "desgaste_racha_invicta": ("Desconexión o desgaste tras racha invicta larga", "Rachas y ánimo", "incertidumbre"),
    "euforia_relajacion": ("Euforia o relajación tras victoria épica", "Rachas y ánimo", "incertidumbre"),
    "reaccion_goleada": ("Reacción tras goleada en contra", "Rachas y ánimo", "favorece"),
    "dinamica_empates": ("Dinámica de empates", "Rachas y ánimo", "empate"),
    "desgaste_entre_semana": ("Desgaste por partido entre semana / copa / internacional", "Calendario y descanso", "perjudica"),
    "resaca_clasico": ("Resaca post-clásico o partido clave", "Calendario y descanso", "perjudica"),
    "partido_trampa": ("Partido trampa / posible rotación", "Calendario y descanso", "perjudica"),
    "desgaste_prorroga": ("Desgaste por prórroga o penales", "Calendario y descanso", "perjudica"),
    "paron_largo": ("Parón largo sin competencia", "Calendario y descanso", "incertidumbre"),
    "inicio_torneo": ("Inicio de torneo / primeras fechas", "Calendario y descanso", "incertidumbre"),
    "urgencia_descenso": ("Urgencia por descenso o permanencia", "Tabla y motivación", "no_perder"),
    "sin_nada_en_juego": ("Sin nada en juego en la tabla", "Tabla y motivación", "perjudica"),
    "objetivo_cumplido": ("Objetivo cumplido antes de tiempo", "Tabla y motivación", "perjudica"),
    "pelea_titulo_clasificacion": ("Pelea directa por título o clasificación", "Tabla y motivación", "favorece"),
    "duelo_desigual_motivacion": ("Duelo desigual de motivación", "Tabla y motivación", "no_perder"),
    "localia_publico": ("Localía fuerte con respaldo del público", "Localía y entorno", "favorece"),
    "viaje_largo": ("Viaje largo o pesado de visita", "Localía y entorno", "perjudica"),
    "altura_clima": ("Altura, calor extremo o humedad", "Localía y entorno", "perjudica"),
    "condiciones_cancha": ("Condiciones de cancha o superficie", "Localía y entorno", "favorece"),
    "ambiente_hostil_sancion": ("Ambiente hostil, sanción o estadio sin público", "Localía y entorno", "perjudica"),
    "tecnico_nuevo": ("Efecto técnico nuevo", "Plantel y noticias", "favorece"),
    "tecnico_cuerda_floja": ("Técnico en la cuerda floja", "Plantel y noticias", "perjudica"),
    "regreso_figura": ("Regreso de figura clave", "Plantel y noticias", "favorece"),
    "baja_sensible": ("Baja sensible o múltiples ausencias", "Plantel y noticias", "perjudica"),
    "congestion_calendario": ("Calendario apretado (tercer partido en 8 días)", "Calendario y descanso", "perjudica"),
    "descanso_relativo": ("Descanso distinto al del rival", "Calendario y descanso", "perjudica"),
    "sequia_goleadora": ("Sequía goleadora (2 partidos sin marcar)", "Rachas y ánimo", "perjudica"),
    "solidez_defensiva": ("Bloque sólido (3 porterías a cero seguidas)", "Rachas y ánimo", "favorece"),
    "calendario_festivo": ("Época de fiestas (20-dic a 3-ene)", "Calendario y descanso", "incertidumbre"),
    "presion_externa": ("Presión externa de hinchada o directiva", "Plantel y noticias", "favorece"),
    "semana_convulsionada": ("Semana convulsionada en el club", "Plantel y noticias", "perjudica"),
    "historial_paternidad": ("Historial reciente / paternidad", "Enfrentamiento y estilos", "favorece"),
    "choque_estilos": ("Choque de estilos", "Enfrentamiento y estilos", "favorece"),
    "revancha_directa": ("Revancha directa", "Enfrentamiento y estilos", "favorece"),
}

GENERICOS = {"real", "atletico", "sporting", "deportivo", "union", "manchester", "united", "city", "athletic",
             "racing", "borussia", "olympique", "stade", "nacional", "independiente", "universidad", "america",
             "inter", "saint", "albion", "wanderers", "rovers", "county", "town", "sport", "club", "san"}

PLANTILLA_MANUALES = {
    "_instrucciones": (
        "Agrega aquí contextos que conozcas y la fuente no publique. Clave = nombre del equipo "
        "(como aparece en el reporte). 'regla' debe ser uno de los códigos de la lista '_reglas_validas'. "
        "'intensidad' entre 0 y 1 (opcional, por defecto 1). 'hasta' (opcional, AAAA-MM-DD) desactiva el dato "
        "después de esa fecha. 'efecto' (opcional): favorece | perjudica | no_perder | incertidumbre | empate."
    ),
    "_reglas_validas": sorted(CATALOGO.keys()),
    "_ejemplo": {
        "Alianza Lima": [
            {"regla": "baja_sensible", "detalle": "Sin su goleador titular por lesión", "intensidad": 0.8, "hasta": "2026-12-31"},
            {"regla": "urgencia_descenso", "detalle": "Pelea la permanencia en la tabla acumulada"},
        ]
    },
    "equipos": {},
}


def _deltas(efecto, lado, x):
    otro = "visitante" if lado == "local" else "local"
    if efecto == "favorece":
        return {lado: x, otro: -x, "empate": 0.0}
    if efecto == "perjudica":
        return {lado: -x, otro: 0.7 * x, "empate": 0.3 * x}
    if efecto == "no_perder":
        return {lado: 0.6 * x, "empate": 0.4 * x, otro: -x}
    if efecto == "incertidumbre":
        return {lado: -x, "empate": 0.6 * x, otro: 0.4 * x}
    if efecto == "empate":
        return {"empate": x, "local": -x / 2, "visitante": -x / 2}
    return {r: 0.0 for r in RESULTADOS}


CAP_CATEGORIA = 20.0


def calcular_scores(acts):
    """Puntaje por resultado. Dentro de cada categoría los efectos se suman con rendimientos decrecientes (tanh): varias reglas de la
    misma familia suelen medir lo mismo desde ángulos distintos y sumarlas linealmente contaría la misma idea dos o tres veces."""
    import math
    por_cat = {}
    for a in acts:
        if a.get("cubierta"):
            continue
        d = por_cat.setdefault(a["categoria"], {r: 0.0 for r in RESULTADOS})
        for r in RESULTADOS:
            d[r] += a["deltas"].get(r, 0.0)
    return {r: round(sum(CAP_CATEGORIA * math.tanh(d[r] / CAP_CATEGORIA) for d in por_cat.values()), 2) for r in RESULTADOS}


class Escena:
    """Datos del partido vistos desde un lado (o desde el partido si lado=None)."""

    def __init__(self, m, lado, t, o, st, so, ctx, kick, probs):
        self.m, self.lado, self.t, self.o, self.st, self.so = m, lado, t, o, st, so
        self.ctx, self.kick, self.probs = ctx, kick, probs
        self.otro = None if lado is None else ("visitante" if lado == "local" else "local")


class ContextEngine:
    def __init__(self, cfg, logger=None):
        self.cfg = cfg
        self.u = cfg["umbrales"]
        self.reglas = cfg["reglas"]
        self.log = logger or get_logger("contexto")
        self.kw = {k: [normalizar(x) for x in v] for k, v in cfg.get("palabras_clave", {}).items()}
        self.clasicos = [(a, b) for a, b in cfg.get("clasicos", [])]
        self.sinteticos = [normalizar(s) for s in cfg.get("estadios_sinteticos", [])]
        self.manuales = self._cargar_manuales()
        self.reglas_lado = [
            self.r_rebote_presion, self.r_vestuario_golpeado, self.r_desgaste_racha_invicta,
            self.r_euforia_relajacion, self.r_reaccion_goleada, self.r_dinamica_empates,
            self.r_desgaste_entre_semana, self.r_resaca_clasico, self.r_partido_trampa,
            self.r_desgaste_prorroga, self.r_paron_largo, self.r_urgencia_descenso,
            self.r_sin_nada_en_juego, self.r_objetivo_cumplido, self.r_pelea_titulo_clasificacion,
            self.r_duelo_desigual_motivacion, self.r_localia_publico, self.r_viaje_largo,
            self.r_altura_clima, self.r_condiciones_cancha, self.r_sin_publico,
            self.r_tecnico_nuevo, self.r_tecnico_cuerda_floja, self.r_regreso_figura,
            self.r_baja_sensible, self.r_presion_externa, self.r_congestion_calendario, self.r_descanso_relativo, self.r_sequia_goleadora, self.r_solidez_defensiva, self.r_calendario_festivo, self.r_semana_convulsionada, self.r_historial_paternidad,
            self.r_choque_estilos, self.r_revancha_directa,
        ]
        self.reglas_partido = [
            self.p_inicio_torneo, self.p_lluvia, self.p_clasico_hostil, self.p_h2h_empates, self.p_estilos_cerrados,
        ]

    # =================================================================== API
    def evaluar(self, m):
        kick = parse_fecha(m["kickoff_utc"])
        ctx = m.get("contexto") or {}
        loc = ctx.get("local") or {"nombre": m["local"]["nombre"], "recientes": [], "proximos": []}
        vis = ctx.get("visitante") or {"nombre": m["visitante"]["nombre"], "recientes": [], "proximos": []}
        st_l, st_v = self._stats(loc, kick), self._stats(vis, kick)
        probs = self._probs_mercado(m.get("cuotas"))
        acts = []
        for lado in ("local", "visitante"):
            e = Escena(m, lado, loc if lado == "local" else vis, vis if lado == "local" else loc,
                       st_l if lado == "local" else st_v, st_v if lado == "local" else st_l, ctx, kick, probs)
            for regla in self.reglas_lado:
                self._ejecutar(regla, e, acts)
        e = Escena(m, None, loc, vis, st_l, st_v, ctx, kick, probs)
        for regla in self.reglas_partido:
            self._ejecutar(regla, e, acts)
        acts = self._aplicar_manuales(m, loc, vis, kick, acts)
        scores = calcular_scores(acts)
        completitud, detalle = self._completitud(m, ctx, st_l, st_v)
        def _forma(st):
            return {"n": st["n"], "r": "".join(st["res"][:5]), "d": round(st["dias"], 1) if st.get("dias") is not None else None,
                    "gf": round(st["gf6"], 2), "gc": round(st["gc6"], 2)}
        return {"activaciones": acts, "scores": scores, "completitud": completitud, "detalle_datos": detalle,
                "forma": {"local": _forma(st_l), "visitante": _forma(st_v)}}

    # ============================================================ utilidades
    def _ejecutar(self, regla, e, acts):
        try:
            res = regla(e)
        except Exception:  # noqa: BLE001
            self.log.exception("Regla %s falló en %s vs %s", regla.__name__, e.m["local"]["nombre"], e.m["visitante"]["nombre"])
            return
        if res:
            acts.extend(r for r in (res if isinstance(res, list) else [res]) if r)

    def _peso(self, codigo):
        r = self.reglas.get(codigo, {})
        return float(r.get("peso", 0)) * aprendizaje.mult(codigo) if r.get("activa", True) else 0.0   # ×peso aprendido (aprendizaje.py)

    def _act(self, codigo, e, intensidad, texto, efecto=None, fuente="datos", lado=None, deltas=None):
        peso = self._peso(codigo)
        intensidad = max(0.0, min(1.0, float(intensidad)))
        if peso <= 0 or intensidad <= 0:
            return None
        nombre, categoria, efecto_def = CATALOGO[codigo]
        lado = lado or e.lado
        x = round(peso * intensidad, 2)
        if deltas:
            d = {r: deltas.get(r, 0.0) * x for r in RESULTADOS}
        else:
            d = _deltas(efecto or efecto_def, lado or "local", x)
        if lado in ("local", "visitante"):
            equipo = e.m[lado]["nombre"]
        else:
            equipo = "Ambos"
        return {"codigo": codigo, "nombre": nombre, "categoria": categoria, "lado": lado or "partido",
                "equipo": equipo, "intensidad": round(intensidad, 2), "peso": peso,
                "deltas": {r: round(v, 2) for r, v in d.items()}, "explicacion": texto, "fuente": fuente}

    @staticmethod
    def _probs_mercado(cuotas):
        try:
            imp = {r: 1.0 / float(cuotas[r]) for r in RESULTADOS}
        except (TypeError, KeyError, ValueError, ZeroDivisionError):
            return None
        s = sum(imp.values())
        return {r: v / s for r, v in imp.items()}

    def _stats(self, team, kick):
        rec = []
        for r in team.get("recientes") or []:
            f = parse_fecha(r.get("fecha"))
            if f and kick and f < kick:
                rec.append((f, r))
        rec.sort(key=lambda x: x[0], reverse=True)
        fechas = [f for f, _ in rec]
        rec = [r for _, r in rec]
        res = [r["resultado"] for r in rec]

        def inicial(cond):
            n = 0
            for x in res:
                if cond(x):
                    n += 1
                else:
                    break
            return n

        ult6 = rec[:6]
        prox = []
        for p in team.get("proximos") or []:
            f = parse_fecha(p.get("fecha"))
            if f and kick and f > kick:
                prox.append((f, p))
        prox.sort(key=lambda x: x[0])
        return {
            "n": len(rec), "rec": rec, "res": res,
            "racha_derrotas": inicial(lambda x: x == "P"), "racha_invicta": inicial(lambda x: x != "P"),
            "racha_empates": inicial(lambda x: x == "E"),
            "ultimo": rec[0] if rec else None,
            "dias": (kick - fechas[0]).total_seconds() / 86400 if rec and kick else None,
            "gf6": sum(r["gf"] for r in ult6) / len(ult6) if ult6 else 0.0,
            "gc6": sum(r["gc"] for r in ult6) / len(ult6) if ult6 else 0.0,
            "local5": [r for r in rec if r.get("condicion") == "L"][:5],
            "visita5": [r for r in rec if r.get("condicion") == "V"][:5],
            "tabla": team.get("tabla"),
            "proximos": [(f, p) for f, p in prox],
        }

    @staticmethod
    def _fmt(recs, n=5):
        partes = []
        for r in recs[:n]:
            cond = "L" if r.get("condicion") == "L" else "V"
            partes.append(f"{r['gf']}-{r['gc']} vs {r['rival']} ({cond})")
        return ", ".join(partes)

    def _es_clasico(self, a, b):
        if not a or not b:
            return False
        for x, y in self.clasicos:
            if (similitud(a, x) >= 0.85 and similitud(b, y) >= 0.85) or (similitud(a, y) >= 0.85 and similitud(b, x) >= 0.85):
                return True
        return False

    @staticmethod
    def _es_importante(ev):
        if ev.get("importante") or ev.get("competicion") in COMPETICIONES_IMPORTANTES:
            return True
        nombre = normalizar(ev.get("nombre_competicion"))
        return any(k in nombre for k in ("champions", "libertadores", "sudamericana", "europa league",
                                         "conference", "final", "club world cup", "mundial de clubes"))

    @staticmethod
    def _progreso(tb):
        try:
            return float(tb["jugados"]) / float(tb["partidos_totales"])
        except (TypeError, KeyError, ZeroDivisionError):
            return 0.0

    def _en_pelea(self, tb):
        if not tb or not 0.3 <= self._progreso(tb) < 1.0:
            return None
        pos, pts = tb["posicion"], tb["puntos"]
        if pos <= 3 and tb["pts_lider"] - pts <= 3 and not (pos == 1 and pts - tb["pts_segundo"] > 6):
            return "el título"
        nc, linea = tb.get("n_clasificacion"), tb.get("pts_linea_clasif")
        if nc and linea is not None and abs(pts - linea) <= 3 and nc - 2 <= pos <= nc + 3:
            return "la clasificación"
        return None

    def _urgido(self, tb):
        if not tb:
            return None
        nd = tb.get("n_descenso") or 0
        if nd and float(self.u["progreso_minimo_urgencia"]) <= self._progreso(tb) < 1.0:
            en_zona = tb["posicion"] > tb["total_equipos"] - nd
            margen = tb["puntos"] - (tb.get("pts_primero_descenso") or 0)
            if en_zona or margen <= float(self.u["puntos_margen_urgencia"]):
                return "pelea por salvarse del descenso"
        pelea = self._en_pelea(tb)
        return f"pelea por {pelea}" if pelea else None

    # -------------------------------------------------------------- noticias
    def _menciona(self, texto, nombre):
        k = clave_equipo(nombre)
        if not k:
            return False
        variantes = {k} | {corto for corto, largo in ALIAS.items() if largo == k}
        if any(re.search(r"\b" + re.escape(v) + r"\b", texto) for v in variantes if len(v) >= 3):
            return True
        fuertes = [t for t in k.split() if len(t) >= 5 and t not in GENERICOS]
        return any(re.search(r"\b" + re.escape(t) + r"\b", texto) for t in fuertes)

    def _noticias_equipo(self, e, nombre):
        """Titulares recientes cuyo protagonista es el equipo.
        - Titulares ya leídos por IA (Gemini): se confía en su relevancia y etiquetas.
        - Titulares de búsqueda mundial sin IA: se sabe a qué equipo pertenecen ("para"); se descartan los que
          nombran también al rival (previas).
        - Titulares de ESPN: deben mencionar al equipo y no al rival."""
        salida = []
        limite0 = int(self.u["dias_noticias"])
        otro = e.m["visitante"]["nombre"] if similitud(nombre, e.m["local"]["nombre"]) >= 0.85 else e.m["local"]["nombre"]
        for art in e.ctx.get("noticias") or []:
            f = parse_fecha(art.get("fecha"))
            limite = 40 if art.get("evento") else limite0   # episodios (protestas, cambio de técnico) pesan más de 10 días
            if f and e.kick and (e.kick - f).days > limite:
                continue
            titular = normalizar(art.get("titular"))
            if not titular:
                continue
            para = art.get("para")
            if para:
                if similitud(para, nombre) < 0.85:
                    continue
                if art.get("analizada_ia"):
                    if not art.get("relevante"):
                        continue
                elif self._menciona(titular, otro):
                    continue
            elif not self._menciona(titular, nombre) or self._menciona(titular, otro):
                continue
            salida.append((titular, art))
        return salida

    def _hay_kw(self, texto, codigo):
        return any(re.search(r"\b" + re.escape(k), texto) for k in self.kw.get(codigo, []))

    @staticmethod
    def _mostrar(art):
        base = art.get("resumen_es") or art.get("titular") or ""
        fuente = art.get("fuente")
        return f"{base} [{fuente}]" if fuente and art.get("para") else base

    def _titulares(self, e, codigo, excluir=()):
        out = []
        for texto, art in self._noticias_equipo(e, e.t["nombre"]):
            if art.get("analizada_ia"):
                etiquetas = art.get("etiquetas") or []
                if codigo in etiquetas and not any(x in etiquetas for x in excluir):
                    out.append(self._mostrar(art))
                continue
            if any(self._hay_kw(texto, x) for x in excluir):
                continue
            if self._hay_kw(texto, codigo):
                out.append(self._mostrar(art))
        return out

    @staticmethod
    def _cita(titulares):
        extra = f" (y {len(titulares) - 1} titular(es) más en la misma línea)" if len(titulares) > 1 else ""
        return f"«{titulares[0][:140]}»{extra}"

    # ======================================================================
    # 1. RACHAS Y ESTADO DE ÁNIMO
    # ======================================================================
    def r_rebote_presion(self, e):
        n, th = e.st["racha_derrotas"], int(self.u["racha_derrotas"])
        if e.lado != "local" or n < th:
            return None
        racha = e.st["rec"][:n]
        gc = sum(r["gc"] for r in racha) / n
        if gc >= 2.5:
            return None
        txt = (f"{e.t['nombre']} llega con {n} derrotas consecutivas ({self._fmt(racha, n)}) y ahora juega en casa. "
               f"La presión de su hinchada y la urgencia por cortar la racha suelen traducirse en un arranque intenso y "
               f"en jugadores que se juegan el puesto; como no han sido goleadas (recibe {gc:.1f} goles por partido en "
               f"ese tramo), el equipo no luce desarmado y suele reaccionar.")
        return self._act("rebote_presion", e, min(1.0, 0.55 + 0.15 * (n - th)), txt)

    def r_vestuario_golpeado(self, e):
        n, th = e.st["racha_derrotas"], int(self.u["racha_derrotas"])
        if n < th:
            return None
        racha = e.st["rec"][:n]
        gc = sum(r["gc"] for r in racha) / n
        crisis = self._titulares(e, "semana_convulsionada") + self._titulares(e, "tecnico_cuerda_floja")
        if not (e.lado == "visitante" or n >= th + 1 or gc >= 2.0 or crisis):
            return None
        inten = 0.5 + 0.1 * (n - th) + (0.2 if gc >= 2.0 else 0) + (0.2 if crisis else 0)
        txt = (f"{e.t['nombre']} encadena {n} derrotas ({self._fmt(racha, n)}) recibiendo {gc:.1f} goles por partido"
               + (", y ahora le toca de visitante, sin el empuje de su gente" if e.lado == "visitante" else "")
               + ". Es el patrón típico de un vestuario golpeado: pierde confianza, se desordena tras el primer golpe "
                 "y le cuesta remontar.")
        if crisis:
            txt += f" Las noticias de la semana refuerzan la señal: {self._cita(crisis)}."
        return self._act("vestuario_golpeado", e, inten, txt)

    def r_desgaste_racha_invicta(self, e):
        n, th = e.st["racha_invicta"], int(self.u["racha_invicta"])
        if n < th:
            return None
        motivo = self._urgido(e.so["tabla"]) or ("es un clásico" if self._es_clasico(e.t["nombre"], e.o["nombre"]) else None)
        inten = min(1.0, 0.45 + 0.05 * (n - th) + (0.2 if motivo else 0))
        txt = (f"{e.t['nombre']} suma {n} partidos sin perder. Rachas tan largas suelen traer exceso de confianza y "
               f"desgaste acumulado, y el rival suele encarar el partido como una final para cortarla")
        txt += f", más aún porque {e.o['nombre']} {motivo}." if motivo else "."
        return self._act("desgaste_racha_invicta", e, inten, txt)

    def r_euforia_relajacion(self, e):
        u, dias = e.st["ultimo"], e.st["dias"]
        if not u or u["resultado"] != "G" or dias is None or dias > 7:
            return None
        dif, total = u["gf"] - u["gc"], u["gf"] + u["gc"]
        rpos = u.get("rival_posicion")
        epica = None
        if u.get("prorroga"):
            epica = "después de alargue o penales"
        elif dif == 1 and rpos and rpos <= 4:
            epica = f"por la mínima ante un rival de la parte alta ({rpos}° en la tabla)"
        elif dif == 1 and total >= 5:
            epica = "en un partido de ida y vuelta muy desgastante"
        elif dif == 1 and self._es_clasico(e.t["nombre"], u["rival"]):
            epica = "en un clásico"
        if not epica:
            return None
        txt = (f"{e.t['nombre']} viene de ganar {u['gf']}-{u['gc']} a {u['rival']} {epica}, hace {dias:.0f} días. "
               f"Tras triunfos emocionalmente exigentes es frecuente una baja de tensión competitiva en el partido "
               f"siguiente: el equipo sale más relajado y concede más de lo habitual.")
        return self._act("euforia_relajacion", e, 1.0 if u.get("prorroga") else 0.6, txt)

    def r_reaccion_goleada(self, e):
        u, dias = e.st["ultimo"], e.st["dias"]
        if not u or dias is None or dias > 10 or u["gc"] - u["gf"] < int(self.u["goleada_dif"]):
            return None
        tb = e.st["tabla"]
        calidad = (tb and tb["posicion"] <= tb["total_equipos"] / 2) or e.st["gf6"] >= 1.5
        base = f"{e.t['nombre']} viene de caer {u['gf']}-{u['gc']} ante {u['rival']} hace {dias:.0f} días. "
        if calidad:
            nivel = (f"{tb['posicion']}° en la tabla" if tb and tb["posicion"] <= tb["total_equipos"] / 2
                     else f"{e.st['gf6']:.1f} goles a favor por partido")
            txt = base + (f"Con un plantel de su nivel ({nivel}), lo habitual es que salga con rabia a lavarse la cara "
                          "y con el técnico exigiendo una reacción inmediata.")
            return self._act("reaccion_goleada", e, 0.5, txt, efecto="favorece")
        txt = base + ("Con un plantel corto de recursos, una goleada así suele dejar secuelas: inseguridad defensiva "
                      "y miedo a exponerse, por lo que se espera un equipo golpeado atrás.")
        return self._act("reaccion_goleada", e, 0.6, txt, efecto="perjudica")

    def r_dinamica_empates(self, e):
        racha, th = e.st["racha_empates"], int(self.u["racha_empates"])
        e5 = e.st["res"][:5].count("E")
        if racha < th and e5 < 3:
            return None
        empates = [r for r in e.st["rec"][:5] if r["resultado"] == "E"]
        detalle = f"encadena {racha} empates seguidos" if racha >= th else f"empató {e5} de sus últimos 5 partidos"
        txt = (f"{e.t['nombre']} {detalle} ({self._fmt(empates, 5)}). Es un equipo que vive partidos cerrados y trabados, "
               f"con poca diferencia en el marcador; esa tendencia empuja la probabilidad del empate.")
        return self._act("dinamica_empates", e, min(1.0, 0.45 + 0.15 * max(racha - th, e5 - 3, 0)), txt)

    # ======================================================================
    # 2. CALENDARIO, DESCANSO Y PARTIDOS GRANDES
    # ======================================================================
    def r_desgaste_entre_semana(self, e):
        dt, do = e.st["dias"], e.so["dias"]
        if dt is None or do is None or dt > float(self.u["dias_cansancio"]) or do - dt < float(self.u["ventaja_descanso_dias"]):
            return None
        u = e.st["ultimo"]
        otra = u.get("competicion") not in (e.m["liga_codigo"],) and not str(u.get("competicion", "")).startswith("fd:")
        inten = 0.55 + (0.2 if otra else 0) + (0.15 if u.get("condicion") == "V" else 0)
        comp = u.get("nombre_competicion") or "partido anterior"
        txt = (f"{e.t['nombre']} jugó hace solo {dt:.1f} días ({comp}, {'de local' if u.get('condicion') == 'L' else 'de visita'} "
               f"ante {u['rival']}) mientras {e.o['nombre']} llega con {do:.1f} días de descanso. Esa diferencia de "
               f"recuperación suele pesar en intensidad y en el último tercio del partido.")
        return self._act("desgaste_entre_semana", e, inten, txt)

    def r_resaca_clasico(self, e):
        u, dias = e.st["ultimo"], e.st["dias"]
        if not u or dias is None or dias > float(self.u["dias_resaca"]):
            return None
        tb = e.st["tabla"]
        if self._es_clasico(e.t["nombre"], u["rival"]):
            tipo, inten = "un clásico de máxima rivalidad", 0.65
        elif u.get("rival_posicion") and u["rival_posicion"] <= 3 and tb and tb["posicion"] <= 5:
            tipo, inten = f"un partido clave por la parte alta ante el {u['rival_posicion']}° de la tabla", 0.45
        else:
            return None
        txt = (f"{e.t['nombre']} viene de disputar {tipo} ({u['gf']}-{u['gc']} vs {u['rival']}) hace {dias:.0f} días. "
               f"Ese tipo de partido deja un desgaste físico y emocional alto, y el siguiente compromiso suele jugarse "
               f"con menos chispa.")
        return self._act("resaca_clasico", e, inten, txt)

    def r_partido_trampa(self, e):
        limite = float(self.u["dias_trampa"])
        for fecha, p in e.st["proximos"]:
            d = (fecha - e.kick).total_seconds() / 86400
            if d > limite:
                break
            if self._es_importante(p):
                desc = f"{p.get('nombre_competicion')} ante {p['rival']}"
            elif self._es_clasico(e.t["nombre"], p["rival"]):
                desc = f"el clásico ante {p['rival']}"
            elif p.get("rival_posicion") and p["rival_posicion"] <= 3:
                desc = f"el duelo ante {p['rival']} ({p['rival_posicion']}° de la tabla)"
            else:
                continue
            tb_o = e.so["tabla"]
            rival_menor = bool(tb_o and tb_o["posicion"] > tb_o["total_equipos"] / 2)
            txt = (f"{e.t['nombre']} tiene en {d:.1f} días un compromiso de mayor peso: {desc}. Es habitual que el "
                   f"técnico dosifique minutos o rote titulares, y que el plantel tenga la cabeza en ese partido"
                   + (f", más aún frente a un rival de la mitad baja como {e.o['nombre']} ({tb_o['posicion']}°)." if rival_menor else "."))
            return self._act("partido_trampa", e, 0.6 + (0.25 if rival_menor else 0), txt)
        return None

    def r_desgaste_prorroga(self, e):
        u, dias = e.st["ultimo"], e.st["dias"]
        if not u or not u.get("prorroga") or dias is None or dias > float(self.u["dias_prorroga"]):
            return None
        txt = (f"{e.t['nombre']} necesitó tiempo extra o penales en su último partido ({u.get('nombre_competicion') or 'copa'}, "
               f"{u['gf']}-{u['gc']} vs {u['rival']}) hace {dias:.1f} días: son hasta 30 minutos adicionales de carga "
               f"física que se notan en piernas y en la capacidad de presión.")
        return self._act("desgaste_prorroga", e, 0.7 + (0.2 if dias <= 3 else 0), txt)

    def r_paron_largo(self, e):
        dt, do = e.st["dias"], e.so["dias"]
        umbral = float(self.u["dias_paron"])
        if dt is None or dt < umbral or (do is not None and do >= umbral):
            return None
        mala = e.st["res"][:3].count("P") >= 2
        if mala:
            txt = (f"{e.t['nombre']} no compite hace {dt:.0f} días y venía de un mal momento ({self._fmt(e.st['rec'], 3)}). "
                   f"El parón le sirvió para recuperar lesionados y corregir, lo que suele cortar la inercia negativa.")
            return self._act("paron_largo", e, 0.45, txt, efecto="favorece")
        txt = (f"{e.t['nombre']} no juega hace {dt:.0f} días, mientras {e.o['nombre']} compitió hace "
               f"{(do or 0):.0f}. Un parón largo corta el ritmo competitivo y los primeros minutos suelen costar.")
        return self._act("paron_largo", e, 0.5, txt, efecto="incertidumbre")

    def p_inicio_torneo(self, e):
        jugados = [tb["jugados"] for tb in (e.st["tabla"], e.so["tabla"]) if tb]
        if not jugados or max(jugados) > int(self.u["fechas_inicio"]) or e.m.get("es_copa"):
            return None
        fecha = int(max(jugados)) + 1
        txt = (f"Se juega la fecha {fecha} del torneo: con tan pocas jornadas los equipos aún no tienen el rodaje fino, "
               f"pesa más el orden táctico que la jerarquía y suelen aparecer más sorpresas y empates.")
        if e.probs:
            fav = "local" if e.probs["local"] >= e.probs["visitante"] else "visitante"
            return self._act("inicio_torneo", e, 0.6, txt, efecto="incertidumbre", lado=fav)
        return self._act("inicio_torneo", e, 0.6, txt, efecto="empate", lado="partido")

    # ======================================================================
    # 3. TABLA, URGENCIA Y MOTIVACIÓN
    # ======================================================================
    def r_urgencia_descenso(self, e):
        tb = e.st["tabla"]
        if not tb or not tb.get("n_descenso"):
            return None
        prog = self._progreso(tb)
        if not float(self.u["progreso_minimo_urgencia"]) <= prog < 1.0:
            return None
        pos, n, nd = tb["posicion"], tb["total_equipos"], tb["n_descenso"]
        en_zona = pos > n - nd
        margen = tb["puntos"] - (tb.get("pts_primero_descenso") or 0)
        if not en_zona and margen > float(self.u["puntos_margen_urgencia"]):
            return None
        if en_zona:
            estado = "está en zona de descenso"
        elif margen <= 0:
            estado = "está igualado en puntos con la zona de descenso"
        else:
            estado = f"está a solo {margen:.0f} punto(s) de la zona de descenso"
        txt = (f"{e.t['nombre']} {estado} ({pos}° de {n}, {tb['puntos']:.0f} pts) con el {prog * 100:.0f}% del torneo "
               f"jugado. Cada punto vale oro: equipos así suelen jugar con máxima entrega y priorizan no perder.")
        return self._act("urgencia_descenso", e, min(1.0, 0.55 + 0.45 * prog), txt)

    def r_sin_nada_en_juego(self, e):
        tb = e.st["tabla"]
        if not tb or self._progreso(tb) < float(self.u["progreso_sin_nada"]):
            return None
        rem = tb["partidos_totales"] - tb["jugados"]
        if rem <= 0:
            return None
        nd, nc, linea = tb.get("n_descenso") or 0, tb.get("n_clasificacion") or 0, tb.get("pts_linea_clasif")
        salvado = (not nd) or (tb["puntos"] - (tb.get("pts_primero_descenso") or 0) > 3 * rem)
        fuera = nc and linea is not None and tb["posicion"] > nc and (linea - tb["puntos"]) > 3 * rem * 0.6
        if not (salvado and fuera):
            return None
        urg = self._urgido(e.so["tabla"])
        txt = (f"{e.t['nombre']} ({tb['posicion']}°, {tb['puntos']:.0f} pts) ya no corre riesgo de descenso y está "
               f"prácticamente fuera de la pelea por clasificar a falta de {rem:.0f} fechas. Sin objetivos en la tabla "
               f"baja la tensión competitiva" + (f", mientras {e.o['nombre']} {urg}." if urg else "."))
        return self._act("sin_nada_en_juego", e, 0.55 + (0.35 if urg else 0), txt)

    def r_objetivo_cumplido(self, e):
        tb = e.st["tabla"]
        if not tb:
            return None
        rem = tb["partidos_totales"] - tb["jugados"]
        if rem <= 0 or rem > tb["partidos_totales"] * 0.5:
            return None
        pts = tb["puntos"]
        logro = None
        if tb["posicion"] == 1 and pts - tb["pts_segundo"] > 3 * rem:
            logro = "ya es campeón matemático"
        else:
            nc, fuera = tb.get("n_clasificacion") or 0, tb.get("pts_fuera_clasif")
            if nc and tb["posicion"] <= nc and fuera is not None and pts - fuera > 3 * rem and tb["pts_lider"] - pts > 3 * rem:
                logro = "ya aseguró matemáticamente su clasificación y no puede alcanzar el título"
        if not logro:
            return None
        txt = (f"{e.t['nombre']} {logro} ({tb['posicion']}°, {pts:.0f} pts, quedan {rem:.0f} fechas). Con el objetivo "
               f"cumplido es común la rotación y una baja de tensión competitiva.")
        return self._act("objetivo_cumplido", e, 0.8, txt)

    def r_pelea_titulo_clasificacion(self, e):
        pelea = self._en_pelea(e.st["tabla"])
        if not pelea:
            return None
        tb = e.st["tabla"]
        pelea_rival = self._en_pelea(e.so["tabla"])
        if pelea_rival:
            if e.lado != "local":
                return None
            tbo = e.so["tabla"]
            txt = (f"Duelo directo de alta tensión: {e.t['nombre']} ({tb['posicion']}°, {tb['puntos']:.0f} pts) pelea por "
                   f"{pelea} y {e.o['nombre']} ({tbo['posicion']}°, {tbo['puntos']:.0f} pts) por {pelea_rival}. "
                   f"Con tanto en juego para ambos, suelen ser partidos cerrados y de pocas concesiones.")
            return self._act("pelea_titulo_clasificacion", e, 0.45, txt, efecto="empate", lado="partido")
        txt = (f"{e.t['nombre']} ({tb['posicion']}°, {tb['puntos']:.0f} pts) pelea por {pelea} con el "
               f"{self._progreso(tb) * 100:.0f}% del torneo jugado, mientras su rival no está en esa pelea. La presión por "
               f"el resultado es alta, pero suele traducirse en mayor concentración y en un once sin rotaciones.")
        return self._act("pelea_titulo_clasificacion", e, 0.5, txt, efecto="favorece")

    def r_duelo_desigual_motivacion(self, e):
        if not e.probs:
            return None
        pt, po = e.probs[e.lado], e.probs[e.otro]
        if not (po >= 0.55 and pt <= 0.27):
            return None
        motivos = []
        if self._es_clasico(e.t["nombre"], e.o["nombre"]):
            motivos.append("es un clásico")
        tbt, tbo = e.st["tabla"], e.so["tabla"]
        if tbt and tbo and tbt["posicion"] - tbo["posicion"] >= 8:
            motivos.append(f"lo separan {tbt['posicion'] - tbo['posicion']} puestos en la tabla")
        if e.lado == "local":
            motivos.append("juega en casa ante su gente")
        for fecha, p in e.so["proximos"]:
            if (fecha - e.kick).days <= int(self.u["dias_trampa"]) and self._es_importante(p):
                motivos.append(f"{e.o['nombre']} tiene la cabeza en {p.get('nombre_competicion')}")
                break
        if len(motivos) < 2:
            return None
        txt = (f"Para {e.t['nombre']} este es 'el partido del año': {', '.join(motivos)}. Para {e.o['nombre']}, gran "
               f"favorito (probabilidad de mercado {po * 100:.0f}%), puede ser un trámite. Ese desnivel de motivación "
               f"suele achicar diferencias y hace más probable que el modesto no pierda.")
        return self._act("duelo_desigual_motivacion", e, min(0.8, 0.5 + 0.1 * (len(motivos) - 2)), txt)

    # ======================================================================
    # 4. LOCALÍA, VIAJES Y ENTORNO
    # ======================================================================
    def r_localia_publico(self, e):
        if e.lado != "local" or e.m.get("neutral"):
            return None
        loc = e.st["local5"]
        if len(loc) < 3:
            return None
        g = sum(1 for r in loc if r["resultado"] == "G")
        wr = g / len(loc)
        if wr < 0.6:
            return None
        vis = e.so["visita5"]
        gv = sum(1 for r in vis if r["resultado"] == "G")
        visita_floja = len(vis) >= 3 and gv / len(vis) <= 0.2
        txt = (f"{e.t['nombre']} ganó {g} de sus últimos {len(loc)} partidos como local ({self._fmt(loc, 5)}), una localía "
               f"por encima de lo normal" + (f", y {e.o['nombre']} solo ganó {gv} de sus últimos {len(vis)} de visita" if visita_floja else "")
               + ". El respaldo de su público y la familiaridad con el escenario son un plus real.")
        return self._act("localia_publico", e, min(1.0, (wr - 0.5) * 2 + (0.25 if visita_floja else 0)), txt)

    def r_viaje_largo(self, e):
        if e.lado != "visitante":
            return None
        base, sede = e.t.get("ciudad_base"), e.ctx.get("ciudad_partido") or (e.m.get("estadio") or {}).get("ciudad")
        cb, cs = ciudad_info(base), ciudad_info(sede)
        if not cb or not cs:
            return None
        km = distancia_km(cb, cs)
        umbral = float(self.u["km_viaje_largo"])
        if km < umbral:
            return None
        km_txt = f"{km:,.0f}".replace(",", ".")
        txt = (f"{e.t['nombre']} debe trasladarse unos {km_txt} km desde {base} hasta {sede}. Un viaje así altera rutina, "
               f"descanso y alimentación, y suele restar frescura al visitante.")
        return self._act("viaje_largo", e, min(1.0, 0.35 + (km - umbral) / 2500), txt)

    def r_altura_clima(self, e):
        if e.lado != "visitante":
            return None
        sede = e.ctx.get("ciudad_partido") or (e.m.get("estadio") or {}).get("ciudad")
        cs, cb = ciudad_info(sede), ciudad_info(e.t.get("ciudad_base"))
        clima = e.ctx.get("clima") or {}
        partes, inten = [], 0.0
        if cs and cb and cs[2] >= float(self.u["altura_minima"]) and cb[2] < float(self.u["altura_base_baja"]):
            dif = cs[2] - cb[2]
            inten = min(1.0, 0.4 + dif / 3000)
            partes.append(f"juega a {cs[2]:.0f} m s. n. m. en {sede} viniendo de {e.t.get('ciudad_base')} ({cb[2]:.0f} m): "
                          f"{dif:.0f} m de diferencia que se sienten en el oxígeno, la recuperación entre esfuerzos y el vuelo de la pelota")
        temp, hum = clima.get("temperatura"), clima.get("humedad")
        if temp is not None and cb:
            calor = temp >= float(self.u["temp_calor"]) or (hum is not None and temp >= float(self.u["temp_humedo"]) and hum >= float(self.u["humedad_alta"]))
            no_habituado = cb[2] >= 1500 or abs(cb[0]) >= 40 or (cs and abs(cb[0]) > abs(cs[0]) + 8)
            if calor and no_habituado:
                inten = min(1.0, inten + 0.5 if inten else 0.5)
                partes.append(f"se pronostican {temp:.0f} °C" + (f" con {hum:.0f}% de humedad" if hum is not None else "")
                              + ", condiciones a las que no está habituado")
        if not partes:
            return None
        txt = f"{e.t['nombre']} " + "; además, ".join(partes) + ". El local está adaptado y suele imponer ritmo en los segundos tiempos."
        return self._act("altura_clima", e, inten, txt)

    def r_condiciones_cancha(self, e):
        if e.lado != "local":
            return None
        est = e.m.get("estadio") or {}
        nombre = normalizar(est.get("nombre"))
        sintetico = est.get("cesped_natural") is False or (nombre and any(s and s in nombre for s in self.sinteticos))
        if not sintetico:
            return None
        txt = (f"{e.t['nombre']} juega en césped sintético ({est.get('nombre') or 'su estadio'}): la pelota pica y corre "
               f"distinto; el local entrena ahí a diario y el visitante suele tardar en adaptarse.")
        return self._act("condiciones_cancha", e, 0.55, txt, efecto="favorece")

    def p_lluvia(self, e):
        clima = e.ctx.get("clima") or {}
        mm = clima.get("lluvia_mm")
        if mm is None or mm < float(self.u["lluvia_mm"]):
            return None
        txt = (f"Se pronostican {mm:.1f} mm de lluvia en {clima.get('ciudad') or 'la sede'} alrededor del inicio: cancha "
               f"pesada que frena el juego asociado y favorece partidos trabados, lo que tiende a nivelar fuerzas.")
        if e.probs:
            fav = "local" if e.probs["local"] >= e.probs["visitante"] else "visitante"
            return self._act("condiciones_cancha", e, min(1.0, 0.4 + mm / 20), txt, efecto="incertidumbre", lado=fav)
        return self._act("condiciones_cancha", e, min(1.0, 0.4 + mm / 20), txt, efecto="empate", lado="partido")

    def p_clasico_hostil(self, e):
        loc, vis = e.m["local"]["nombre"], e.m["visitante"]["nombre"]
        if not self._es_clasico(loc, vis):
            return None
        txt = (f"{loc} vs {vis} es un clásico de máxima rivalidad: ambiente hostil para el visitante, mucha fricción y "
               f"tensión. Estos partidos suelen ser más cerrados de lo que dicen los papeles.")
        return self._act("ambiente_hostil_sancion", e, 0.6, txt, lado="partido",
                         deltas={"local": 0.4, "empate": 0.6, "visitante": -1.0})

    def r_sin_publico(self, e):
        if e.lado != "local":
            return None
        tit = self._titulares(e, "sin_publico")
        if not tit:
            return None
        txt = (f"Señal de noticias (heurística) sobre {e.t['nombre']}: {self._cita(tit)}. Si juega sin su público o con "
               f"sanción al estadio, pierde buena parte de la ventaja de local.")
        return self._act("ambiente_hostil_sancion", e, 0.7, txt, efecto="perjudica", fuente="noticias")

    # ======================================================================
    # 5. PLANTEL, TÉCNICOS Y NOTICIAS (titulares de la semana + datos manuales)
    # ======================================================================
    def _entrenadores(self):
        if not hasattr(self, "_ent_cache"):
            try:
                import comportamiento
                self._ent_cache = comportamiento.cargar_json(comportamiento.RUTA_ENT, por_defecto={}) or {}
            except Exception:  # noqa: BLE001
                self._ent_cache = {}
        return self._ent_cache

    def r_tecnico_nuevo(self, e):
        tit = [t for t in self._titulares(e, "tecnico_nuevo")
               if re.search(r"\b(manager|head coach|coach|boss|entrenador|tecnico|técnico|trainer|allenatore)\b", t.lower())
               and not re.search(r"\b(director|ceo|chief|executive|chairman|president|owner|scout|academy|goalkeeping coach|women|womens|femenino|feminas|u21|u23|u19|youth)\b", t.lower())]
        # si Wikidata dice que el técnico lleva años en el cargo, un titular de «nombramiento» casi seguro es de otro equipo (femenino, juvenil…)
        _ent0 = self._entrenadores().get(e.t["nombre"]) or {}
        try:
            import comportamiento as _cp
            _d0 = _cp.dias_en_cargo(_ent0) if _ent0.get("desde") else None
        except Exception:  # noqa: BLE001
            _d0 = None
        if isinstance(_d0, int) and _d0 > 700:
            tit = []
        if tit:
            txt = (f"Señal de noticias (heurística) sobre {e.t['nombre']}: {self._cita(tit)}. Un cambio de entrenador suele "
                   f"traer impulso anímico inmediato: jugadores que buscan ganarse un lugar y un plan más simple y enfocado.")
            return self._act("tecnico_nuevo", e, 0.6, txt, fuente="noticias")
        # sin titular reciente: se usa la fecha de inicio del técnico según Wikidata (puede estar desactualizada)
        ent = self._entrenadores().get(e.t["nombre"])
        d = None
        if ent and ent.get("coach"):
            try:
                import comportamiento
                d = comportamiento.dias_en_cargo(ent)
            except Exception:  # noqa: BLE001
                d = None
        if isinstance(d, int) and 0 <= d <= 60:
            txt = (f"{ent['coach']} lleva unos {d} días como técnico de {e.t['nombre']} (dato de Wikidata, puede estar desactualizado). "
                   f"Un técnico recién llegado suele traer impulso anímico y un plan simple; el efecto se diluye en las primeras semanas.")
            return self._act("tecnico_nuevo", e, max(0.3, 0.75 - d / 110.0), txt, fuente="Wikidata")
        return None

    # ---- factores humanos medidos en sesgos_humanos.py (ver data/sesgos_humanos.json para su nivel de evidencia)
    def _sv(self, e):
        import factor_humano
        return factor_humano._senales_vivas(e.m, e.lado, e.st.get("dias"))[0]

    def r_congestion_calendario(self, e):
        if "congestion_3en8d" not in self._sv(e):
            return None
        d = e.st.get("dias")
        txt = (f"{e.t['nombre']} juega su tercer partido en 8 días (el último hace {d:.0f}): acumulación de minutos, rotaciones y "
               f"menos tiempo de recuperación. Ojo: en la historia el mercado ya suele descontar este desgaste.")
        return self._act("congestion_calendario", e, 0.5, txt)

    def r_descanso_relativo(self, e):
        s = self._sv(e)
        dt, do = e.st.get("dias"), e.so.get("dias")
        if "descanso_desventaja" in s and dt is not None and do is not None:
            txt = (f"{e.t['nombre']} descansó {dt:.0f} días y {e.o['nombre']} {do:.0f}: llega con menos recuperación. "
                   f"En 19 mil partidos el mercado castiga de más a quien descansa menos (el equipo cansado rinde mejor de lo que el precio dice).")
            return self._act("descanso_relativo", e, min(1.0, 0.4 + 0.1 * (do - dt)), txt)
        if "descanso_ventaja" in s and dt is not None and do is not None:
            txt = (f"{e.t['nombre']} descansó {dt:.0f} días frente a {do:.0f} de {e.o['nombre']}: llega más fresco. "
                   f"En la historia el mercado suele sobrevalorar al que descansa más.")
            return self._act("descanso_relativo", e, min(1.0, 0.4 + 0.1 * (dt - do)), txt, efecto="favorece")
        return None

    def r_sequia_goleadora(self, e):
        if "sequia_goles" not in self._sv(e):
            return None
        txt = (f"{e.t['nombre']} no marcó en sus 2 últimos partidos ({self._fmt(e.st['rec'], 2)}). La ansiedad frente al arco puede "
               f"bloquear al equipo; también puede ser solo mala puntería que se corrige sola.")
        return self._act("sequia_goleadora", e, 0.45, txt)

    def r_solidez_defensiva(self, e):
        if "solidez_defensiva" not in self._sv(e):
            return None
        txt = (f"{e.t['nombre']} dejó su arco en cero en los 3 partidos anteriores ({self._fmt(e.st['rec'], 3)}): bloque ordenado y confiado. "
               f"Es un hábito defensivo, pero el mercado ya conoce la solidez del equipo.")
        return self._act("solidez_defensiva", e, 0.4, txt)

    def r_calendario_festivo(self, e):
        if "festivo" not in self._sv(e):
            return None
        txt = ("Partido en plena época de fiestas: calendario cargado, viajes y rotaciones. Añade incertidumbre más que una ventaja para un lado. "
               "Medido en 983 partidos de 8 ligas (20-dic a 3-ene) frente al resto de cada temporada: sin diferencia en victorias locales, empates, goles, ambos anotan "
               "ni más de 2,5; tampoco frente a la cuota de Pinnacle. Navidad (25-26 dic), fin de año y Semana Santa tampoco se separan del azar, "
               "y el rendimiento de un equipo en fiestas no se repite de un año a otro.")
        return self._act("calendario_festivo", e, 0.3, txt)

    def r_presion_externa(self, e):
        tit = self._titulares(e, "presion_externa")
        if not tit:
            return None
        txt = (f"Episodio externo sobre {e.t['nombre']}: {self._cita(tit)}. La presión directa de la hinchada o la directiva (protestas, "
               f"acoso, ultimátums) a veces provoca una reacción de orgullo y unión del grupo, y otras veces distrae y desgasta. "
               f"Aquí se asume la reacción (hipótesis del proyecto, SIN respaldo estadístico: no hay historial de este tipo de noticias).")
        return self._act("presion_externa", e, 0.6, txt, fuente="noticias")

    def r_tecnico_cuerda_floja(self, e):
        tit = self._titulares(e, "tecnico_cuerda_floja")
        if not tit:
            return None
        txt = (f"Señal de noticias (heurística) sobre {e.t['nombre']}: {self._cita(tit)}. Con el técnico en la cuerda floja "
               f"el ambiente se tensa y el rendimiento suele volverse irregular.")
        return self._act("tecnico_cuerda_floja", e, 0.45 + (0.25 if e.st["racha_derrotas"] >= 2 else 0), txt, fuente="noticias")

    def r_regreso_figura(self, e):
        tit = self._titulares(e, "regreso_figura")
        if not tit:
            return None
        txt = (f"Señal de noticias (heurística) sobre {e.t['nombre']}: {self._cita(tit)}. El regreso de un jugador "
               f"determinante eleva el techo del equipo y suele levantar el ánimo del grupo.")
        return self._act("regreso_figura", e, 0.5, txt, fuente="noticias")

    def r_baja_sensible(self, e):
        tit = self._titulares(e, "baja_sensible", excluir=("regreso_figura",))
        if not tit:
            return None
        txt = (f"Señal de noticias (heurística) sobre {e.t['nombre']}: {self._cita(tit)}. Las bajas sensibles (goleador, "
               f"armador, arquero titular) o varias ausencias juntas obligan a improvisar y restan jerarquía.")
        return self._act("baja_sensible", e, min(1.0, 0.5 + 0.2 * (len(tit) - 1)), txt, fuente="noticias")

    def r_semana_convulsionada(self, e):
        tit = self._titulares(e, "semana_convulsionada", excluir=("presion_externa",))
        if not tit:
            return None
        txt = (f"Señal de noticias (heurística) sobre {e.t['nombre']}: {self._cita(tit)}. Problemas dirigenciales, de "
               f"pagos o de disciplina suelen sacar el foco del plantel justo antes del partido.")
        return self._act("semana_convulsionada", e, 0.6, txt, fuente="noticias")

    # ======================================================================
    # 6. ENFRENTAMIENTO DIRECTO Y ESTILOS
    # ======================================================================
    def _h2h_perspectiva(self, e, n=6):
        """Lista de (goles_t, goles_o, h2h) desde la perspectiva de e.t."""
        out = []
        tid, tnom = e.t.get("id"), e.t["nombre"]
        for h in (e.ctx.get("h2h") or [])[:n]:
            if tid and h.get("local_id"):
                es_local = h["local_id"] == tid
            else:
                es_local = similitud(h.get("local"), tnom) >= similitud(h.get("visitante"), tnom)
            gt, go = (h["goles_local"], h["goles_visitante"]) if es_local else (h["goles_visitante"], h["goles_local"])
            out.append((gt, go, h))
        return out

    def r_historial_paternidad(self, e):
        hp = self._h2h_perspectiva(e)
        n = len(hp)
        if n < int(self.u["h2h_minimo"]):
            return None
        g = sum(1 for gt, go, _ in hp if gt > go)
        p = sum(1 for gt, go, _ in hp if gt < go)
        if g / n < 0.7 or p > 0:
            return None
        detalle = ", ".join(f"{h['local']} {h['goles_local']}-{h['goles_visitante']} {h['visitante']}" for _, _, h in hp[:4])
        txt = (f"En los últimos {n} cruces directos {e.t['nombre']} ganó {g}, empató {n - g} y no perdió ninguno "
               f"({detalle}). Esa 'paternidad' suele tener un componente psicológico que pesa en el rival.")
        return self._act("historial_paternidad", e, min(0.8, 0.45 + 0.1 * (n - 4)), txt)

    def p_h2h_empates(self, e):
        hp = self._h2h_perspectiva(Escena(e.m, "local", e.t, e.o, e.st, e.so, e.ctx, e.kick, e.probs))
        n = len(hp)
        if n < int(self.u["h2h_minimo"]):
            return None
        emp = sum(1 for gt, go, _ in hp if gt == go)
        if emp / n < 0.5:
            return None
        detalle = ", ".join(f"{h['local']} {h['goles_local']}-{h['goles_visitante']} {h['visitante']}" for _, _, h in hp[:4])
        txt = (f"{emp} de los últimos {n} cruces directos terminaron empatados ({detalle}): es un enfrentamiento que "
               f"históricamente se bloquea.")
        return self._act("historial_paternidad", e, 0.5, txt, efecto="empate", lado="partido")

    def r_choque_estilos(self, e):
        if e.st["n"] < 4 or e.so["n"] < 4:
            return None
        if e.st["gf6"] < 1.8 or e.so["gc6"] < 1.6:
            return None
        txt = (f"{e.t['nombre']} promedia {e.st['gf6']:.1f} goles a favor en sus últimos partidos y {e.o['nombre']} recibe "
               f"{e.so['gc6']:.1f} por encuentro: un equipo con vocación ofensiva y transiciones rápidas frente a una "
               f"defensa que concede espacios, un cruce de estilos que lo potencia.")
        return self._act("choque_estilos", e, min(1.0, 0.4 + (e.st["gf6"] - 1.8) + (e.so["gc6"] - 1.6)), txt)

    def p_estilos_cerrados(self, e):
        if e.st["n"] < 4 or e.so["n"] < 4:
            return None
        if max(e.st["gf6"], e.so["gf6"], e.st["gc6"], e.so["gc6"]) > 1.0:
            return None
        txt = (f"Ambos equipos son de bloque bajo y pocos goles ({e.m['local']['nombre']}: {e.st['gf6']:.1f} a favor / "
               f"{e.st['gc6']:.1f} en contra; {e.m['visitante']['nombre']}: {e.so['gf6']:.1f} / {e.so['gc6']:.1f} por "
               f"partido). Dos estilos que se anulan suelen producir partidos trabados y de marcador corto.")
        return self._act("choque_estilos", e, 0.5, txt, efecto="empate", lado="partido")

    def r_revancha_directa(self, e):
        hp = self._h2h_perspectiva(e, n=1)
        if not hp:
            return None
        gt, go, h = hp[0]
        f = parse_fecha(h.get("fecha"))
        if not f or (e.kick - f).days > int(self.u["dias_revancha"]) or gt >= go:
            return None
        copa = h.get("prorroga") or any(k in normalizar(h.get("competicion")) for k in ("copa", "cup", "pokal", "coppa", "coupe"))
        if go - gt < 2 and not copa:
            return None
        txt = (f"El último cruce fue hace {(e.kick - f).days} días y {e.t['nombre']} perdió {gt}-{go}"
               + (" en una eliminación de copa" if copa else "") + ". Hay cuenta pendiente: los partidos de revancha "
               "suelen jugarse con un plus de motivación y concentración.")
        return self._act("revancha_directa", e, 0.45, txt)

    # ======================================================================
    # Datos manuales y completitud
    # ======================================================================
    def _cargar_manuales(self):
        datos = cargar_json(MANUALES_PATH)
        if datos is None:
            try:
                guardar_json_atomico(MANUALES_PATH, PLANTILLA_MANUALES)
            except OSError:
                pass
            return {}
        return (datos or {}).get("equipos") or {}

    def _aplicar_manuales(self, m, loc, vis, kick, acts):
        if not self.manuales:
            return acts
        for lado, team in (("local", loc), ("visitante", vis)):
            for nombre, items in self.manuales.items():
                if similitud(nombre, team["nombre"]) < 0.85 or not isinstance(items, list):
                    continue
                for it in items:
                    codigo = (it or {}).get("regla")
                    if codigo not in CATALOGO:
                        self.log.warning("Contexto manual con regla desconocida '%s' para %s", codigo, nombre)
                        continue
                    hasta = parse_fecha(f"{it['hasta']}T23:59:59+00:00") if it.get("hasta") else None
                    if hasta and kick and kick > hasta:
                        continue
                    e = Escena(m, lado, team, vis if lado == "local" else loc, None, None, {}, kick, None)
                    txt = f"Dato cargado manualmente para {team['nombre']}: {it.get('detalle') or CATALOGO[codigo][0]}."
                    act = self._act(codigo, e, float(it.get("intensidad", 1.0)), txt, efecto=it.get("efecto"), fuente="manual")
                    if act:
                        acts = [a for a in acts if not (a["codigo"] == codigo and a["lado"] == lado and a["fuente"] != "datos")]
                        acts.append(act)
        return acts

    def _completitud(self, m, ctx, st_l, st_v):
        loc, vis = ctx.get("local") or {}, ctx.get("visitante") or {}
        sede = ctx.get("ciudad_partido") or (m.get("estadio") or {}).get("ciudad")
        flags = {
            "forma_local": st_l["n"] >= 3, "forma_visitante": st_v["n"] >= 3,
            "descanso": st_l["dias"] is not None and st_v["dias"] is not None,
            "h2h": len(ctx.get("h2h") or []) >= 2,
            "noticias": bool(ctx.get("noticias")),
            "clima": ctx.get("clima") is not None,
            "sede_geolocalizada": ciudad_info(sede) is not None,
            "ciudad_base_visitante": ciudad_info(vis.get("ciudad_base")) is not None,
        }
        if not m.get("es_copa"):
            flags["tabla_local"] = bool(loc.get("tabla"))
            flags["tabla_visitante"] = bool(vis.get("tabla"))
        return round(sum(flags.values()) / len(flags), 3), flags


# ===========================================================================
# Explicación final del POR QUÉ se eligió un partido
# ===========================================================================
def explicar_seleccion(m, evaluacion, valor, seleccion, mercado):
    acts = evaluacion["activaciones"]
    a_favor = sorted((a for a in acts if a["deltas"].get(seleccion, 0) > 0), key=lambda a: -a["deltas"][seleccion])
    en_contra = sorted((a for a in acts if a["deltas"].get(seleccion, 0) < 0), key=lambda a: a["deltas"][seleccion])
    r = valor["resultados"][seleccion]
    lineas = [f"Se eligió «{mercado}» porque {len(a_favor)} contexto(s) previo(s) empujan en esa dirección y, al cruzarlos "
              f"con la cuota referencial, aparece valor:"]
    for a in a_favor:
        lineas.append(f"• [{a['nombre']}] {a['explicacion']}")
    if en_contra:
        lineas.append("Contrapesos considerados (restan, pero no anulan la ventaja):")
        for a in en_contra:
            lineas.append(f"• [{a['nombre']}] {a['explicacion']}")
    cs = evaluacion["scores"][seleccion]
    lineas.append(
        f"Números: la cuota {r['cuota']:.2f} ({valor['fuente']}) implica {r['p_implicita']:.1f}% con margen y "
        f"{r['p_justa']:.1f}% sin margen (margen de la casa {valor['overround_pct']:.1f}%, método {valor['metodo']}). "
        f"Con un Context Score de {cs:+.1f} para este resultado, ponderado por una completitud de datos del "
        f"{evaluacion['completitud'] * 100:.0f}% y con tope de ajuste, la probabilidad estimada sube a "
        f"{r['p_ajustada']:.1f}% (cuota justa {r['cuota_justa']:.2f}). Edge {r['edge_pp']:+.1f} pp · "
        f"Valor esperado {r['ev_pct']:+.1f}% por unidad apostada.")
    return "\n".join(lineas)
