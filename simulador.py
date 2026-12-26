"""
simulador.py
------------
Simulación Monte Carlo de cada partido seleccionado.

Qué hace (en cristiano):
  1. Parte de la probabilidad "justa" del mercado (cuotas sin margen) y calibra los goles esperados de
     cada equipo para que, SIN contextos, el simulador reproduzca ese mercado (punto de partida honesto).
  2. Genera muchos "mundos" posibles del partido. En cada mundo cambian, de forma aleatoria:
       · la forma real de cada equipo (el mercado nunca la conoce con exactitud),
       · cuáles de los contextos activados son reales y cuánto pesan (una noticia de prensa es menos
         fiable que un dato de tabla),
       · el ritmo general del partido (partidos abiertos o trabados),
       · el clima (calor/lluvia reducen el ritmo).
  3. Dentro de cada mundo se juegan muchos partidos minuto a minuto (9 tramos de 10'): el que pierde
     arriesga más, el que gana se guarda, hay expulsiones, el final suele ser más abierto.
  4. Resume: probabilidades 1X2 con rango (p10–p90), marcadores más probables, over/under 2.5, ambos
     marcan, goles esperados y la ROBUSTEZ: en qué porcentaje de los mundos la selección sigue teniendo
     valor con la cuota de referencia.

Importante: la simulación NO inventa información que no esté en los datos. Recombina el mercado y los
contextos con incertidumbre. Su aporte es medir qué tan frágil o sólida es la ventaja y estimar mercados de
goles. Los mercados de goles (over/under, ambos marcan) no tienen cuota de referencia en esta app: son
orientativos.
"""
import hashlib
import math

import numpy as np

RESULTADOS = ("local", "empate", "visitante")

# Tramos de 10 minutos: el final suele ser más abierto (se normaliza para no cambiar el total de goles).
_PESO_TRAMO = np.array([0.86, 0.92, 0.98, 1.00, 1.00, 1.02, 1.04, 1.08, 1.18])
_PESO_TRAMO = _PESO_TRAMO / _PESO_TRAMO.mean()
NTRAMOS = len(_PESO_TRAMO)

# Qué tan creíble es cada tipo de fuente de un contexto (probabilidad de que sea realmente "cierto" y relevante)
_FIABILIDAD = {"datos": 0.90, "tabla": 0.90, "noticias": 0.65, "ia": 0.65, "manual": 0.75}

DEFECTO = {
    "activo": True,
    "mundos": 120,                 # escenarios distintos por partido
    "partidos_por_mundo": 250,     # partidos jugados en cada escenario (30.000 por defecto)
    "sensibilidad_contexto": 0.005,  # cuánto mueve cada punto de Context Score el cociente de goles esperados
    "efecto_empate_en_ritmo": 0.35,  # contextos que empujan al empate también "traban" el partido
    "sigma_forma": 0.10,           # incertidumbre sobre la fuerza real de cada equipo
    "sigma_ritmo": 0.12,           # variabilidad del ritmo general del partido
    "prob_roja_equipo": 0.07,      # probabilidad de expulsión por equipo y partido
    "efecto_marcador": 0.12,       # cuánto más ataca el que pierde (por gol de diferencia, máx. 2)
    "pilotos_calibracion": 12,
    "usar_como_filtro": False,     # si True, descarta selecciones frágiles (ver abajo)
    "robustez_minima_pct": 55.0,   # % mínimo de escenarios con valor para considerar "robusta"
    "tolerancia_acuerdo_pp": 3.0,  # diferencia máx. entre simulación y ajuste por contexto para decir "coinciden"
}


def _semilla(clave, extra=0):
    h = hashlib.md5(f"{clave}|{extra}".encode("utf-8")).hexdigest()
    return int(h[:12], 16)


def _fiabilidad(fuente):
    f = (fuente or "").lower()
    if any(x in f for x in ("gemini", "ia", "noticia", "prensa", "gdelt", "news")):
        return _FIABILIDAD["noticias"]
    if "manual" in f:
        return _FIABILIDAD["manual"]
    if "tabla" in f or "clasific" in f:
        return _FIABILIDAD["tabla"]
    return _FIABILIDAD["datos"]


def _norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class Simulador:
    def __init__(self, cfg, log=None):
        c = dict(DEFECTO)
        c.update((cfg or {}).get("simulacion", {}) or {})
        self.c = c
        self.log = log
        self.activo = bool(c["activo"])

    # ------------------------------------------------------------------ núcleo
    def _jugar(self, rng, M, K, lam_h, lam_a, ajuste_ln, ritmo_mult, tendencia_empate, usar_mundos=True, detalle=False):
        """Simula M mundos x K partidos. lam_* = goles esperados base (escalares).
        ajuste_ln, ritmo_mult, tendencia_empate: arrays (M,) con el efecto de contextos/clima por mundo."""
        c = self.c
        s_f, s_r = float(c["sigma_forma"]), float(c["sigma_ritmo"])
        if usar_mundos:
            e_h, e_a, e_r = rng.standard_normal(M), rng.standard_normal(M), rng.standard_normal(M)
        else:
            e_h = e_a = e_r = np.zeros(M)
        ln_h = math.log(lam_h) + s_f * e_h - 0.5 * s_f ** 2 + 0.5 * ajuste_ln
        ln_a = math.log(lam_a) + s_f * e_a - 0.5 * s_f ** 2 - 0.5 * ajuste_ln
        ritmo = np.exp(s_r * e_r - 0.5 * s_r ** 2) * ritmo_mult * np.exp(-float(c["efecto_empate_en_ritmo"]) * tendencia_empate)
        lh = (np.exp(ln_h) * ritmo)[:, None]        # (M,1)
        la = (np.exp(ln_a) * ritmo)[:, None]
        gh = np.zeros((M, K), dtype=np.int16)
        ga = np.zeros((M, K), dtype=np.int16)
        roja_h = np.zeros((M, K), dtype=bool)
        roja_a = np.zeros((M, K), dtype=bool)
        iba_perdiendo_h = np.zeros((M, K), dtype=bool)
        iba_perdiendo_a = np.zeros((M, K), dtype=bool)
        p_roja = float(c["prob_roja_equipo"]) / NTRAMOS
        k_m = float(c["efecto_marcador"])
        for t in range(NTRAMOS):
            dif = (gh - ga).astype(np.float64)
            # el que pierde ataca más; el que gana se cuida (máx. 2 goles de diferencia cuentan)
            def_h = np.clip(-dif, -2, 2)
            def_a = np.clip(dif, -2, 2)
            mod_h = np.where(def_h > 0, 1 + k_m * def_h, 1 + 0.5 * k_m * def_h)
            mod_a = np.where(def_a > 0, 1 + k_m * def_a, 1 + 0.5 * k_m * def_a)
            roja_h |= rng.random((M, K)) < p_roja
            roja_a |= rng.random((M, K)) < p_roja
            mod_h = mod_h * np.where(roja_h, 0.72, 1.0) * np.where(roja_a, 1.22, 1.0)
            mod_a = mod_a * np.where(roja_a, 0.72, 1.0) * np.where(roja_h, 1.22, 1.0)
            w = _PESO_TRAMO[t] / NTRAMOS
            gh += rng.poisson(lh * w * mod_h).astype(np.int16)
            ga += rng.poisson(la * w * mod_a).astype(np.int16)
            if detalle:
                iba_perdiendo_h |= (gh < ga)
                iba_perdiendo_a |= (ga < gh)
        if detalle:
            return gh, ga, roja_h | roja_a, iba_perdiendo_h, iba_perdiendo_a
        return gh, ga

    @staticmethod
    def _probs(gh, ga):
        return np.array([(gh > ga).mean(), (gh == ga).mean(), (gh < ga).mean()])

    def _calibrar(self, clave, objetivo):
        """Encuentra los goles esperados base para que el simulador SIN contextos reproduzca el mercado justo."""
        c = self.c
        M, K = 80, 400
        pH, pD, pA = objetivo["local"], objetivo["empate"], objetivo["visitante"]
        # punto de partida analítico simple: total ~2.6 goles repartidos según la fuerza relativa
        total = 2.6
        fuerza = max(0.05, min(0.95, (pH + 0.5 * pD)))
        lam_h, lam_a = total * fuerza, total * (1 - fuerza)
        ceros = np.zeros(M)
        unos = np.ones(M)
        x_h, x_a = math.log(lam_h), math.log(lam_a)
        mejor, mejor_err = (x_h, x_a), 9.9
        for _ in range(int(c["pilotos_calibracion"])):
            rng = np.random.default_rng(_semilla(clave, "cal"))
            gh, ga = self._jugar(rng, M, K, math.exp(x_h), math.exp(x_a), ceros, unos, ceros)
            p = self._probs(gh, ga)
            err = max(abs(p[0] - pH), abs(p[1] - pD), abs(p[2] - pA))
            if err < mejor_err:
                mejor, mejor_err = (x_h, x_a), err
            if err < 0.004:
                break
            # la diferencia de goles esperados se ajusta con el cociente local/visitante y el total con el empate
            ddif = math.log(max(pH, 1e-4) / max(p[0], 1e-4)) - math.log(max(pA, 1e-4) / max(p[2], 1e-4))
            dsum = -math.log(max(pD, 1e-4) / max(p[1], 1e-4))
            x_h = max(math.log(0.15), min(math.log(3.6), x_h + 0.5 * (0.30 * ddif) + 0.5 * (0.6 * dsum)))
            x_a = max(math.log(0.15), min(math.log(3.6), x_a - 0.5 * (0.30 * ddif) + 0.5 * (0.6 * dsum)))
        return math.exp(mejor[0]), math.exp(mejor[1]), float(mejor_err)

    # ------------------------------------------------------------------ contextos -> parámetros por mundo
    def _efectos_contextos(self, rng, M, activaciones, factor_completitud):
        """Cada contexto se 'cumple' o no en cada mundo (según la fiabilidad de su fuente) y pesa distinto."""
        kappa = float(self.c["sensibilidad_contexto"]) * float(factor_completitud)
        neto = np.zeros(M)   # empuje a favor del local (positivo) o visitante (negativo)
        empate = np.zeros(M)
        for a in activaciones:
            d = a.get("deltas", {})
            r = _fiabilidad(a.get("fuente"))
            real = (rng.random(M) < r) / r                   # media 1 (no sesga el efecto medio)
            intensidad = rng.lognormal(mean=-0.02, sigma=0.20, size=M)
            f = real * intensidad
            neto += f * (float(d.get("local", 0.0)) - float(d.get("visitante", 0.0)))
            empate += f * float(d.get("empate", 0.0))
        return kappa * neto, empate / 100.0

    @staticmethod
    def _clima(m):
        """Calor y lluvia reducen el ritmo (efecto sobre el total de goles, no sobre quién gana)."""
        clima = ((m.get("contexto") or {}).get("clima")) or {}
        mult, notas = 1.0, []
        t, mm = clima.get("temperatura"), clima.get("lluvia_mm")
        if t is not None and t >= 30:
            mult *= 0.96
            notas.append(f"calor de {t:.0f} °C reduce el ritmo")
        if mm is not None and mm >= 2.0:
            mult *= max(0.90, 1.0 - 0.012 * min(mm, 8))
            notas.append(f"lluvia ({mm:.1f} mm) frena el juego")
        return mult, notas


    def _res_mercado(self, clave, nombre, mascara, K, cuota=None, nota=None):
        """mascara: bool (M,K) del evento. Devuelve probabilidad media, rango p10-p90 y, con cuota, EV y robustez."""
        pw = mascara.mean(axis=1)
        p = float(pw.mean())
        sd = math.sqrt(max(float(pw.var(ddof=1)) - p * (1 - p) / K, 0.0))
        out = {"clave": clave, "nombre": nombre, "prob_pct": round(p * 100, 1),
               "p10": round(max(0.0, p - 1.2816 * sd) * 100, 1), "p90": round(min(1.0, p + 1.2816 * sd) * 100, 1),
               "cuota_justa": round(1.0 / p, 2) if p > 0.005 else None, "cuota_ref": None, "ev_pct": None, "robustez_pct": None}
        if cuota:
            out["cuota_ref"] = round(float(cuota), 3)
            out["ev_pct"] = round((p * cuota - 1.0) * 100, 1)
            out["robustez_pct"] = round(_norm_cdf((p - 1.0 / cuota) / max(sd, 0.006)) * 100, 0)
        if nota:
            out["nota"] = nota
        return out

    def _mercados(self, m, gh, ga, K):
        tot = gh + ga
        ref = m.get("mercados") or {}
        t, h = ref.get("total") or {}, ref.get("handicap") or {}
        lista = [self._res_mercado("dc_1x", "Doble oportunidad 1X (local o empate)", gh >= ga, K),
                 self._res_mercado("dc_x2", "Doble oportunidad X2 (empate o visitante)", ga >= gh, K),
                 self._res_mercado("dc_12", "Doble oportunidad 12 (sin empate)", gh != ga, K)]
        for linea in (1.5, 2.5, 3.5):
            cm = cn = None
            if t and abs(float(t["linea"]) - linea) < 1e-9:
                cm, cn = t["mas"], t["menos"]
            lista.append(self._res_mercado(f"mas_{linea}", f"Más de {str(linea).replace('.', ',')} goles", tot > linea, K, cm))
            lista.append(self._res_mercado(f"menos_{linea}", f"Menos de {str(linea).replace('.', ',')} goles", tot < linea, K, cn))
        lista.append(self._res_mercado("btts_si", "Ambos equipos marcan: sí", (gh > 0) & (ga > 0), K))
        lista.append(self._res_mercado("btts_no", "Ambos equipos marcan: no", (gh == 0) | (ga == 0), K))
        if h and abs(float(h["linea_local"]) * 2 - round(float(h["linea_local"]) * 2)) < 1e-9 and abs(float(h["linea_local"]) % 1) == 0.5:
            L = float(h["linea_local"])
            sg = lambda v: f"{v:+g}".replace(".", ",")
            lista.append(self._res_mercado("ah_local", f"Hándicap local {sg(L)}", (gh + L) > ga, K, h["local"]))
            lista.append(self._res_mercado("ah_visita", f"Hándicap visitante {sg(-L)}", (ga - L) > gh, K, h["visitante"]))
        # probabilidad del propio mercado (sin margen) para comparar con la simulación
        def par(a, b):
            ia, ib = next((x for x in lista if x["clave"] == a), None), next((x for x in lista if x["clave"] == b), None)
            if ia and ib and ia.get("cuota_ref") and ib.get("cuota_ref"):
                za, zb = 1 / ia["cuota_ref"], 1 / ib["cuota_ref"]
                ia["prob_mercado_pct"], ib["prob_mercado_pct"] = round(za / (za + zb) * 100, 1), round(zb / (za + zb) * 100, 1)
        for ln in (1.5, 2.5, 3.5):
            par(f"mas_{ln}", f"menos_{ln}")
        par("ah_local", "ah_visita")
        return lista

    # ------------------------------------------------------------------ API pública
    def simular(self, m, evaluacion, valor, seleccion):
        """Devuelve un dict con el resultado de la simulación o None si no se pudo."""
        if not self.activo:
            return None
        c = self.c
        justas = {r: valor["resultados"][r]["p_justa"] / 100.0 for r in RESULTADOS}
        clave = str(m.get("id"))
        lam_h, lam_a, err_cal = self._calibrar(clave, justas)
        M, K = int(c["mundos"]), int(c["partidos_por_mundo"])
        rng = np.random.default_rng(_semilla(clave, "sim"))
        ajuste, tend = self._efectos_contextos(rng, M, evaluacion.get("activaciones", []), valor.get("factor_completitud", 1.0))
        mult_clima, notas_clima = self._clima(m)
        ritmo_mult = np.full(M, mult_clima)
        gh, ga, hubo_roja, perd_h, perd_a = self._jugar(rng, M, K, lam_h, lam_a, ajuste, ritmo_mult, tend, detalle=True)

        # --- 1X2 por mundo y global
        pw = np.stack([(gh > ga).mean(axis=1), (gh == ga).mean(axis=1), (gh < ga).mean(axis=1)], axis=1)   # (M,3)
        media = pw.mean(axis=0)
        ruido_bin = media * (1 - media) / K
        sd_real = np.sqrt(np.maximum(pw.var(axis=0, ddof=1) - ruido_bin, 0.0))
        z = 1.2816
        probs = {}
        for i, r in enumerate(RESULTADOS):
            probs[r] = {"media": round(float(media[i]) * 100, 2),
                        "p10": round(max(0.0, float(media[i]) - z * sd_real[i]) * 100, 2),
                        "p90": round(min(1.0, float(media[i]) + z * sd_real[i]) * 100, 2)}

        # --- valor y robustez de la selección
        cuota = float(valor["resultados"][seleccion]["cuota"])
        p_sel, sd_sel = float(media[RESULTADOS.index(seleccion)]), float(sd_real[RESULTADOS.index(seleccion)])
        umbral = 1.0 / cuota
        sd_eff = max(sd_sel, 0.006)
        robustez = _norm_cdf((p_sel - umbral) / sd_eff) * 100.0
        ev_sim = (p_sel * cuota - 1.0) * 100.0
        p_aj = valor["resultados"][seleccion]["p_ajustada"]
        dif_pp = (p_sel * 100.0) - p_aj
        cerca = abs(dif_pp) <= float(c["tolerancia_acuerdo_pp"])
        acuerdo = cerca and ev_sim > 0
        veredicto = "confirma" if acuerdo else ("sin_valor" if cerca else "difiere")

        # --- mercados de goles y marcadores
        tot = (gh + ga).astype(np.int16)
        over25 = float((tot >= 3).mean()) * 100.0
        btts = float(((gh > 0) & (ga > 0)).mean()) * 100.0
        cod = np.minimum(gh, 9).astype(np.int32) * 10 + np.minimum(ga, 9).astype(np.int32)
        cuenta = np.bincount(cod.ravel(), minlength=100)
        top = np.argsort(-cuenta)[:5]
        total_n = float(cuenta.sum())
        marcadores = [{"marcador": f"{int(t) // 10}-{int(t) % 10}", "pct": round(float(cuenta[t]) / total_n * 100, 1)} for t in top if cuenta[t] > 0]
        goles_local, goles_visita = float(gh.mean()), float(ga.mean())
        _cm = np.bincount((np.minimum(gh, 7).astype(np.int32) * 8 + np.minimum(ga, 7).astype(np.int32)).ravel(), minlength=64).astype(float)
        matriz_goles = [int(round(x)) for x in (_cm / _cm.sum() * 10000)]
        dist_goles = [round(float((tot == k).mean()) * 100, 1) for k in range(5)] + [round(float((tot >= 5).mean()) * 100, 1)]
        # remontadas: el equipo seleccionado pierde en algún momento y termina ganando
        if seleccion == "local":
            remonta = float((perd_h & (gh > ga)).mean()) * 100.0
        elif seleccion == "visitante":
            remonta = float((perd_a & (ga > gh)).mean()) * 100.0
        else:
            remonta = None

        # --- tabla de mercados del partido (con rango y, si hay cuota de referencia, EV y robustez)
        mercados = self._mercados(m, gh, ga, K)
        nivel = "robusta" if robustez >= 70 else ("moderada" if robustez >= float(c["robustez_minima_pct"]) else "fragil")
        return {
            "n_simulaciones": int(M * K), "mundos": M,
            "probabilidades": probs,
            "goles_esperados": {"local": round(goles_local, 2), "visitante": round(goles_visita, 2), "total": round(goles_local + goles_visita, 2)},
            "over_2_5_pct": round(over25, 1), "under_2_5_pct": round(100 - over25, 1), "ambos_marcan_pct": round(btts, 1),
            "matriz_goles": matriz_goles,                    # P(local=i, visitante=j) en 1/10000, i,j = 0..7 (7 = 7 o más), fila = local
            "distribucion_goles_pct": dist_goles,          # 0,1,2,3,4,5+
            "marcadores_probables": marcadores,
            "expulsion_pct": round(float(hubo_roja.mean()) * 100, 1),
            "remontada_pct": None if remonta is None else round(remonta, 1),
            "seleccion": {"resultado": seleccion, "prob_pct": round(p_sel * 100, 2), "ev_pct": round(ev_sim, 2),
                          "robustez_pct": round(robustez, 1), "nivel": nivel,
                          "cuota_equilibrio": round(cuota, 3), "p_minima_pct": round(umbral * 100, 2),
                          "dif_vs_ajuste_pp": round(dif_pp, 2), "acuerdo": bool(acuerdo), "veredicto": veredicto},
            "mercados": mercados,
            "notas_clima": notas_clima,
            "calibracion_err_pp": round(float(err_cal) * 100, 2),
        }

    def pasa_filtro(self, sim):
        """True si la selección puede mostrarse. Solo filtra si 'usar_como_filtro' está activo."""
        if not sim or not self.c.get("usar_como_filtro"):
            return True
        s = sim["seleccion"]
        return s["robustez_pct"] >= float(self.c["robustez_minima_pct"]) and s["ev_pct"] > 0
