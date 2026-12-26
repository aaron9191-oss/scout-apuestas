# -*- coding: utf-8 -*-
"""
sesgos_humanos.py
-----------------
Mide con historia real (football-data.co.uk, 8 ligas, 7 temporadas, cuotas de Pinnacle) si los factores «humanos»
(momento, suerte acumulada, presión de la tabla, shocks emocionales, fatiga, parones) dejan huella MEDIBLE frente al mercado.

Para cada señal y cada resultado (gana / empata / pierde el equipo señalado) compara:
    frecuencia REAL  vs  probabilidad del mercado (Pinnacle de apertura, sin margen)
y lo mismo para más de 2,5 goles. Una señal solo se marca «confirmada» si:
    · es significativa en toda la muestra con corrección por pruebas múltiples (Bonferroni),
    · y mantiene el mismo signo y |z| > 1,5 en la mitad de PRUEBA (temporadas recientes) que no se usó para descubrirla.
Todo lo demás se muestra como «sin evidencia»: el mercado ya lo tenía en el precio (o el efecto es demasiado pequeño para medirlo).

Se ejecuta a mano o desde GitHub Actions:   python sesgos_humanos.py        (usa data/historico, lo mismo que backtest.py)
Escribe data/sesgos_humanos.json (lo muestra la web, pestaña «Factor humano»).
"""
import glob
import json
import math
import os
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from storage_and_logger import DATA_DIR, guardar_json_atomico

LIGAS = ["E0", "E1", "SP1", "D1", "I1", "F1", "N1", "P1"]
TEMPS = ["1920", "2021", "2122", "2223", "2324", "2425", "2526"]
CARPETA = os.path.join(DATA_DIR, "historico")
SALIDA = os.path.join(DATA_DIR, "sesgos_humanos.json")
TEST_DESDE = "2425"          # mitad de prueba: temporadas que no se usan para descubrir
NOMBRE_LIGA = {"E0": "Premier League", "E1": "Championship", "SP1": "LaLiga", "D1": "Bundesliga", "I1": "Serie A",
               "F1": "Ligue 1", "N1": "Eredivisie", "P1": "Primeira Liga"}

# código: (categoría, nombre, explicación humana de la hipótesis)
SENALES = {
    "momento_alto": ("Momento", "Venir en racha (forma ponderada alta)", "El equipo viene ganando: confianza, ritmo, afición a favor."),
    "momento_bajo": ("Momento", "Venir en mala racha (forma ponderada baja)", "Dudas, críticas, presión de la hinchada."),
    "suerte_alta": ("Sesgo de recencia", "Rindió por encima de lo esperado (suerte acumulada)", "Ganó más de lo que el mercado esperaba: ¿el mercado lo sobrevalora ahora?"),
    "suerte_baja": ("Sesgo de recencia", "Rindió por debajo de lo esperado (mala suerte acumulada)", "Perdió más de lo esperado: ¿el mercado lo castiga de más (regresión a la media)?"),
    "shock_positivo": ("Impacto emocional", "Sorpresa enorme a favor en el último partido", "Ganó siendo claro underdog: euforia o relajación."),
    "shock_negativo": ("Impacto emocional", "Sorpresa enorme en contra en el último partido", "Perdió siendo claro favorito: golpe anímico o reacción de orgullo."),
    "goleada_favor": ("Impacto emocional", "Venía de ganar por 3+ goles", "Euforia; ¿se relaja o sube la confianza?"),
    "goleada_contra": ("Impacto emocional", "Venía de perder por 3+ goles", "Vestuario golpeado o reacción de orgullo."),
    "roja_previa": ("Impacto emocional", "Expulsión propia en el partido anterior", "Sanciones, dudas tácticas, tensión."),
    "invicto_largo": ("Momento", "8+ partidos sin perder", "Racha larga: ¿presión por no romperla o inercia?"),
    "derrotas_3": ("Momento", "3+ derrotas seguidas", "Crisis: ¿rebote por presión o hundimiento?"),
    "poco_descanso": ("Fatiga", "3 días o menos de descanso", "Piernas cargadas / rotaciones."),
    "paron_largo": ("Fatiga", "10+ días sin jugar", "Falta de ritmo o frescura."),
    "congestion_3en8d": ("Fatiga", "Tercer partido en 8 días (calendario apretado)", "Acumulación de partidos: piernas cargadas y rotaciones."),
    "descanso_desventaja": ("Fatiga", "Descansó 2,5+ días menos que su rival", "Llega con menos recuperación que el otro equipo."),
    "descanso_ventaja": ("Fatiga", "Descansó 2,5+ días más que su rival", "Llega más fresco que el otro equipo."),
    "sequia_goles": ("Impacto emocional", "No marcó en sus 2 partidos anteriores", "Sequía goleadora: ansiedad ante el arco o regresión."),
    "solidez_defensiva": ("Momento", "Portería a cero en sus 3 partidos anteriores", "Bloque seguro y confiado; ¿el mercado lo valora?"),
    "festivo": ("Fatiga", "Partido en fiestas (20-dic a 3-ene)", "Calendario cargado, viajes familiares, rotaciones."),
    "entre_semana": ("Fatiga", "Partido martes a jueves", "Menos descanso y público distinto que en fin de semana."),
    "presion_descenso": ("Presión", "En zona de descenso (60%+ de temporada jugada)", "Miedo a caer: urgencia máxima, tensión."),
    "nada_en_juego": ("Presión", "Sin nada en juego (zona media, 75%+ jugada)", "Motivación baja; ¿se relaja el equipo?"),
    "pelea_titulo": ("Presión", "Peleando el título (a 4 pts del líder, 60%+ jugada)", "Presión por ganar cada partido."),
    "fuera_encadenado": ("Viaje", "Visitante que también jugó fuera su partido anterior", "Viajes seguidos: menos días en casa, desgaste y rutina rota."),
    "tres_fuera": ("Viaje", "Visitante con 3 partidos seguidos fuera de casa", "Gira larga: cansancio de viaje y concentraciones."),
    "viernes": ("Calendario", "Partido en viernes", "Horario distinto y menos descanso que el fin de semana."),
    "lunes": ("Calendario", "Partido en lunes", "Cierre de jornada, a veces tras un fin de semana largo de viaje."),
    "hora_temprana": ("Calendario", "Partido que empieza antes de las 13:00 (hora del Reino Unido)", "Madrugada para el visitante y para quien viaja el mismo día."),
    "hora_noche": ("Calendario", "Partido que empieza desde las 19:00 (hora del Reino Unido)", "Más público y mayor tensión; el visitante llega tras viajar."),
    "fin_temporada": ("Presión", "Últimas 4-5 jornadas de la temporada", "Motivación dispar: unos se juegan todo y otros ya no."),
    "inicio_temporada": ("Calendario", "Primeras 3 jornadas del equipo en la temporada", "Equipos aún sin ritmo, fichajes nuevos y cuotas basadas en la temporada pasada."),
}


def bajar():
    os.makedirs(CARPETA, exist_ok=True)
    for t in TEMPS:
        for lg in LIGAS:
            f = os.path.join(CARPETA, f"{lg}_{t}.csv")
            if os.path.exists(f) and os.path.getsize(f) > 5000:
                continue
            subprocess.run(["curl", "-sL", "-m", "30", "--compressed", "-o", f,
                            f"https://football-data.co.uk/mmz4281/{t}/{lg}.csv"], check=False)


def cargar():
    dfs = []
    for f in sorted(glob.glob(os.path.join(CARPETA, "*.csv"))):
        try:
            d = pd.read_csv(f, encoding="utf-8-sig", on_bad_lines="skip")
        except Exception:  # noqa: BLE001
            continue
        base = os.path.basename(f)
        d["liga"], d["temp"] = base.split("_")[0], base.split("_")[1][:4]
        dfs.append(d)
    df = pd.concat(dfs, ignore_index=True)
    df = df.rename(columns={"P>2.5": "PO25", "P<2.5": "PU25"})
    num = ["PSH", "PSD", "PSA", "FTHG", "FTAG", "HR", "AR", "PO25", "PU25", "MaxH", "MaxD", "MaxA"]
    for c in num:
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
    df = df.dropna(subset=["Date", "PSH", "PSD", "PSA", "FTHG", "FTAG"]).copy()
    df = df[(df["PSH"] > 1) & (df["PSD"] > 1) & (df["PSA"] > 1)].copy()
    df["HR"] = df["HR"].fillna(0)
    df["AR"] = df["AR"].fillna(0)
    return df.sort_values("Date").reset_index(drop=True)


def _hora(t):
    """Hora (0-23) de un texto «HH:MM» de football-data; None si no hay."""
    try:
        return int(str(t).split(":")[0])
    except Exception:  # noqa: BLE001
        return None


def justas(h, d, a):
    """Probabilidades sin margen (método de potencia, igual que la app)."""
    p = np.array([1 / h, 1 / d, 1 / a])
    if p.sum() <= 1:
        return p / p.sum()
    lo, hi = 1.0, 6.0
    for _ in range(40):
        k = (lo + hi) / 2
        if (p ** k).sum() > 1:
            lo = k
        else:
            hi = k
    q = p ** ((lo + hi) / 2)
    return q / q.sum()


def pts(gf, gc):
    return 3 if gf > gc else (1 if gf == gc else 0)


def construir_filas(df):
    """Una fila por (partido, equipo) con sus señales calculadas SOLO con información previa al partido."""
    hist = defaultdict(list)           # (liga, equipo) -> [(fecha, gf, gc, pts, esperados, roja_propia)]
    tabla = {}                         # (liga, temp) -> {equipo: [pts, pj]}
    pj_total = {}
    for (lg, tp), g in df.groupby(["liga", "temp"]):
        equipos = set(g["HomeTeam"]) | set(g["AwayTeam"])
        pj_total[(lg, tp)] = 2 * (len(equipos) - 1)
    filas, filas_ou = [], []
    for r in df.itertuples(index=False):
        pr = justas(r.PSH, r.PSD, r.PSA)
        key = (r.liga, r.temp)
        tb = tabla.setdefault(key, defaultdict(lambda: [0, 0]))
        total = pj_total[key]
        lideres = sorted((v[0] for v in tb.values()), reverse=True) if tb else []
        n_eq = len(tb)
        for lado in (0, 1):  # 0 local, 1 visitante
            eq = r.HomeTeam if lado == 0 else r.AwayTeam
            gf, gc = (r.FTHG, r.FTAG) if lado == 0 else (r.FTAG, r.FTHG)
            h = [x for x in hist[(r.liga, eq)] if x[0] < r.Date]
            riv = r.AwayTeam if lado == 0 else r.HomeTeam
            hr_ = [x for x in hist[(r.liga, riv)] if x[0] < r.Date]
            sen = {}
            mes_dia = (r.Date.month, r.Date.day)
            sen["festivo"] = mes_dia >= (12, 20) or mes_dia <= (1, 3)
            sen["entre_semana"] = r.Date.weekday() in (1, 2, 3)
            sen["viernes"] = r.Date.weekday() == 4
            sen["lunes"] = r.Date.weekday() == 0
            hh = _hora(getattr(r, "Time", None))
            if hh is not None:
                sen["hora_temprana"] = hh < 13
                sen["hora_noche"] = hh >= 19
            sen["inicio_temporada"] = tb[eq][1] <= 2
            if lado == 1 and len(h) >= 2:
                sen["fuera_encadenado"] = not h[-1][6]
                sen["tres_fuera"] = (not h[-1][6]) and (not h[-2][6])
            if len(h) >= 6:
                u8 = h[-8:]
                w = np.array([0.8 ** i for i in range(len(u8) - 1, -1, -1)])
                forma = float((w * np.array([x[3] for x in u8])).sum() / w.sum())
                u6 = h[-6:]
                suerte = float(np.mean([x[3] - x[4] for x in u6]))
                ult = h[-1]
                sen["_forma"], sen["_suerte"] = forma, suerte
                sen["shock_positivo"] = (ult[3] - ult[4]) >= 1.5
                sen["shock_negativo"] = (ult[3] - ult[4]) <= -1.5
                sen["goleada_favor"] = ult[1] - ult[2] >= 3
                sen["goleada_contra"] = ult[2] - ult[1] >= 3
                sen["roja_previa"] = ult[5] > 0
                ri = 0
                for x in reversed(h):
                    if x[1] >= x[2]:
                        ri += 1
                    else:
                        break
                rd = 0
                for x in reversed(h):
                    if x[1] < x[2]:
                        rd += 1
                    else:
                        break
                sen["invicto_largo"] = ri >= 8
                sen["derrotas_3"] = rd >= 3
                dias = (r.Date - ult[0]).total_seconds() / 86400.0
                sen["poco_descanso"] = dias <= 3.5
                sen["paron_largo"] = dias >= 10
                sen["congestion_3en8d"] = (r.Date - h[-2][0]).days <= 8   # tercer partido en 8 días
                if hr_:
                    d_r = (r.Date - hr_[-1][0]).total_seconds() / 86400.0
                    sen["descanso_desventaja"] = (dias - d_r) <= -2.5 and dias <= 14 and d_r <= 14
                    sen["descanso_ventaja"] = (dias - d_r) >= 2.5 and dias <= 14 and d_r <= 14
                sen["sequia_goles"] = h[-1][1] == 0 and h[-2][1] == 0
                sen["solidez_defensiva"] = h[-1][2] == 0 and h[-2][2] == 0 and h[-3][2] == 0
            pj = tb[eq][1]
            if lideres and n_eq >= 10 and pj >= 8:
                prog = pj / total if total else 0
                orden = sorted(tb.items(), key=lambda kv: -kv[1][0])
                rank = [i for i, (e, _) in enumerate(orden) if e == eq][0] + 1
                zona_desc = 3 if n_eq >= 18 else 2
                pts_eq = tb[eq][0]
                lider = orden[0][1][0]
                sen["fin_temporada"] = prog >= 0.88
                if prog >= 0.6:
                    sen["presion_descenso"] = rank > n_eq - zona_desc - 1
                    sen["pelea_titulo"] = rank <= 2 and lider - pts_eq <= 4
                if prog >= 0.75:
                    p_seg = orden[min(n_eq - zona_desc - 1, n_eq - 1)][1][0]
                    p_eur = orden[min(3, n_eq - 1)][1][0]
                    sen["nada_en_juego"] = (p_eur - pts_eq >= 6) and (pts_eq - p_seg >= 6)
            p_eq = pr[0] if lado == 0 else pr[2]
            p_emp = pr[1]
            p_rival = pr[2] if lado == 0 else pr[0]
            res = pts(gf, gc)
            fila = {"liga": r.liga, "temp": r.temp, "lado": lado, "res": res, "pm": (p_eq, p_emp, p_rival),
                    "odd_max": (r.MaxH if lado == 0 else r.MaxA) if not math.isnan(r.MaxH if lado == 0 else r.MaxA) else None, "sen": sen}
            filas.append(fila)
        # goles totales vs mercado
        if not (math.isnan(r.PO25) or math.isnan(r.PU25)) and r.PO25 > 1 and r.PU25 > 1:
            io, iu = 1 / r.PO25, 1 / r.PU25
            filas_ou.append({"temp": r.temp, "over": 1 if (r.FTHG + r.FTAG) > 2.5 else 0, "p": io / (io + iu), "idx": len(filas) - 2})
        # actualizar estado DESPUÉS del partido
        esp_l = pr[0] * 3 + pr[1]
        esp_v = pr[2] * 3 + pr[1]
        hist[(r.liga, r.HomeTeam)].append((r.Date, int(r.FTHG), int(r.FTAG), pts(r.FTHG, r.FTAG), esp_l, int(r.HR), True))
        hist[(r.liga, r.AwayTeam)].append((r.Date, int(r.FTAG), int(r.FTHG), pts(r.FTAG, r.FTHG), esp_v, int(r.AR), False))
        tb[r.HomeTeam][0] += pts(r.FTHG, r.FTAG)
        tb[r.HomeTeam][1] += 1
        tb[r.AwayTeam][0] += pts(r.FTAG, r.FTHG)
        tb[r.AwayTeam][1] += 1
    return filas, filas_ou


def cuantiles_umbral(filas):
    f = np.array([x["sen"]["_forma"] for x in filas if "_forma" in x["sen"]])
    s = np.array([x["sen"]["_suerte"] for x in filas if "_suerte" in x["sen"]])
    return np.quantile(f, [0.2, 0.8]), np.quantile(s, [0.2, 0.8])


def activar_cuantiles(filas):
    (f_lo, f_hi), (s_lo, s_hi) = cuantiles_umbral(filas)
    for x in filas:
        s = x["sen"]
        if "_forma" in s:
            s["momento_alto"] = s["_forma"] >= f_hi
            s["momento_bajo"] = s["_forma"] <= f_lo
            s["suerte_alta"] = s["_suerte"] >= s_hi
            s["suerte_baja"] = s["_suerte"] <= s_lo


def z_dif(y, p):
    d = y - p
    n = len(d)
    if n < 30:
        return float(d.mean()) if n else 0.0, 0.0, n
    se = d.std(ddof=1) / math.sqrt(n)
    return float(d.mean()), (float(d.mean()) / se if se > 0 else 0.0), n


def pvalor(z):
    return math.erfc(abs(z) / math.sqrt(2))


def analizar(filas):
    res = []
    pruebas = len(SENALES) * 3
    for cod, (cat, nombre, hip) in SENALES.items():
        sub = [x for x in filas if x["sen"].get(cod)]
        if len(sub) < 80:
            res.append({"codigo": cod, "categoria": cat, "nombre": nombre, "hipotesis": hip, "n": len(sub), "veredicto": "muestra_insuficiente"})
            continue
        P = np.array([x["pm"] for x in sub])                      # gana, empata, pierde (equipo señalado)
        Y = np.array([[x["res"] == 3, x["res"] == 1, x["res"] == 0] for x in sub], dtype=float)
        test = np.array([x["temp"] >= TEST_DESDE for x in sub])
        out = {"codigo": cod, "categoria": cat, "nombre": nombre, "hipotesis": hip, "n": len(sub), "n_prueba": int(test.sum()), "resultados": {}}
        mejor = None
        for k, nom in enumerate(("gana", "empata", "pierde")):
            dif, z, n = z_dif(Y[:, k], P[:, k])
            dif_t, z_t, n_t = z_dif(Y[test, k], P[test, k]) if test.sum() >= 60 else (0.0, 0.0, int(test.sum()))
            padj = min(1.0, pvalor(z) * pruebas)
            conf = padj < 0.05 and np.sign(dif) == np.sign(dif_t) and abs(z_t) > 1.5 and test.sum() >= 60
            out["resultados"][nom] = {"real_pct": round(100 * Y[:, k].mean(), 2), "mercado_pct": round(100 * P[:, k].mean(), 2),
                                      "dif_pp": round(100 * dif, 2), "z": round(z, 2), "p_ajustado": round(padj, 4),
                                      "dif_prueba_pp": round(100 * dif_t, 2), "z_prueba": round(z_t, 2), "confirmada": bool(conf)}
            if mejor is None or abs(z) > abs(mejor[1]):
                mejor = (nom, z)
        # ROI de apostar al equipo señalado con la mejor cuota del mercado (Max)
        om = np.array([x["odd_max"] if x["odd_max"] else np.nan for x in sub], dtype=float)
        ganado = np.array([x["res"] == 3 for x in sub], dtype=float)
        ok = ~np.isnan(om)
        if ok.sum() >= 80:
            ret = np.where(ganado[ok] == 1, om[ok] - 1, -1.0)
            se = ret.std(ddof=1) / math.sqrt(len(ret))
            out["roi_ganar_mejor_cuota_pct"] = {"roi": round(100 * ret.mean(), 2), "ic95": [round(100 * (ret.mean() - 1.96 * se), 2), round(100 * (ret.mean() + 1.96 * se), 2)], "n": int(ok.sum())}
        out["confirmada"] = any(v["confirmada"] for v in out["resultados"].values())
        # «en observación»: significativa por sí sola (|z|>2) y con el mismo signo (|z|>1,5) en las temporadas de prueba,
        # pero sin sobrevivir la corrección por pruebas múltiples: puede ser azar. Se vigila, no se apuesta por ella.
        obs = [k for k, v in out["resultados"].items() if abs(v["z"]) > 2 and np.sign(v["dif_pp"]) == np.sign(v["dif_prueba_pp"]) and abs(v["z_prueba"]) > 1.5]
        out["en_observacion"] = bool(obs) and not out["confirmada"]
        out["resultados_observados"] = obs
        out["veredicto"] = "confirmada" if out["confirmada"] else ("en_observacion" if out["en_observacion"] else "sin_evidencia")
        out["mayor_desvio"] = {"resultado": mejor[0], "z": round(mejor[1], 2)}
        res.append(out)
    return res


def analizar_goles(filas, filas_ou):
    """¿Las señales mueven los goles totales respecto al mercado de más/menos 2,5?"""
    salida = []
    pruebas = len(SENALES)
    por_partido = defaultdict(list)
    for fo in filas_ou:
        por_partido[fo["idx"]] = fo
    for cod, (cat, nombre, hip) in SENALES.items():
        ys, ps, ts = [], [], []
        for i, fo in por_partido.items():
            a, b = filas[i], filas[i + 1]
            if a["sen"].get(cod) or b["sen"].get(cod):
                ys.append(fo["over"])
                ps.append(fo["p"])
                ts.append(fo["temp"] >= TEST_DESDE)
        if len(ys) < 80:
            continue
        ys, ps, ts = np.array(ys, float), np.array(ps), np.array(ts)
        dif, z, n = z_dif(ys, ps)
        dif_t, z_t, _ = z_dif(ys[ts], ps[ts]) if ts.sum() >= 60 else (0.0, 0.0, 0)
        padj = min(1.0, pvalor(z) * pruebas)
        salida.append({"codigo": cod, "categoria": cat, "nombre": nombre, "n": int(n), "real_over_pct": round(100 * ys.mean(), 2),
                       "mercado_over_pct": round(100 * ps.mean(), 2), "dif_pp": round(100 * dif, 2), "z": round(z, 2), "p_ajustado": round(padj, 4),
                       "dif_prueba_pp": round(100 * dif_t, 2), "z_prueba": round(z_t, 2),
                       "confirmada": bool(padj < 0.05 and np.sign(dif) == np.sign(dif_t) and abs(z_t) > 1.5),
                       "en_observacion": bool(abs(z) > 2 and np.sign(dif) == np.sign(dif_t) and abs(z_t) > 1.5 and not (padj < 0.05))})
    return salida


def sesgo_favorito(df):
    """Sesgo favorito–longshot y del empate medido sobre Pinnacle de apertura: ¿se pagan igual todos los rangos de probabilidad?"""
    P, Y = [], []
    for r in df.itertuples(index=False):
        p = justas(r.PSH, r.PSD, r.PSA)
        y = [r.FTHG > r.FTAG, r.FTHG == r.FTAG, r.FTHG < r.FTAG]
        for k in range(3):
            P.append((p[k], k))
            Y.append(float(y[k]))
    P = np.array(P)
    Y = np.array(Y)
    filas = []
    for k, nom in ((0, "Local"), (1, "Empate"), (2, "Visitante")):
        for lo, hi in ((0, .15), (.15, .25), (.25, .35), (.35, .5), (.5, .65), (.65, .8), (.8, 1.01)):
            m = (P[:, 1] == k) & (P[:, 0] >= lo) & (P[:, 0] < hi)
            if m.sum() < 100:
                continue
            dif, z, n = z_dif(Y[m], P[m, 0])
            filas.append({"resultado": nom, "rango_pct": [int(lo * 100), int(min(hi, 1) * 100)], "n": int(n), "mercado_pct": round(100 * P[m, 0].mean(), 2),
                          "real_pct": round(100 * Y[m].mean(), 2), "dif_pp": round(100 * dif, 2), "z": round(z, 2)})
    return filas


def main():
    bajar()
    df = cargar()
    filas, filas_ou = construir_filas(df)
    activar_cuantiles(filas)
    res = analizar(filas)
    goles = analizar_goles(filas, filas_ou)
    sf = sesgo_favorito(df)
    informe = {"generado": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "partidos": int(len(df)), "ligas": [NOMBRE_LIGA[x] for x in LIGAS],
               "temporadas": f"{TEMPS[0]}-{TEMPS[-1]}", "temporadas_prueba": f"{TEST_DESDE}-{TEMPS[-1]}", "senales": res, "goles": goles, "calibracion": sf,
               "nota": ("Se compara la frecuencia real contra la probabilidad de Pinnacle (apertura, sin margen). «Confirmada» exige significancia con corrección por pruebas múltiples "
                        "y el mismo signo con |z|>1,5 en las temporadas de prueba, no usadas para descubrirla.")}
    guardar_json_atomico(SALIDA, informe)
    conf = [s for s in res if s.get("confirmada")] + [g for g in goles if g["confirmada"]]
    obs = [s for s in res if s.get("en_observacion")] + [g for g in goles if g.get("en_observacion")]
    print(f"{len(df)} partidos · {len(res)} señales · confirmadas: {len(conf)} · en observación: {len(obs)}")
    for s in res:
        if s.get("resultados"):
            m = s["mayor_desvio"]
            print(f"  {s['codigo']:<18} n={s['n']:<6} mayor desvío {m['resultado']:<7} z={m['z']:>5}  {s['veredicto']}")
    for g in goles:
        print(f"  [goles] {g['codigo']:<18} n={g['n']:<6} dif={g['dif_pp']:>5} pp z={g['z']:>5}  {'CONFIRMADA' if g['confirmada'] else ''}")


if __name__ == "__main__":
    main()
