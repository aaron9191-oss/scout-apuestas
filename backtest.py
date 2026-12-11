"""
backtest.py
-----------
Validación con historia real (football-data.co.uk: 8 ligas, 7 temporadas, cuotas de Pinnacle).
Se ejecuta a mano:   python backtest.py        (tarda 1–2 min; necesita pandas, numpy y scipy)

Qué responde:
  1. ¿Cómo de bueno es el mercado? (log-loss / Brier del cierre y la apertura de Pinnacle) = el listón.
  2. ¿Las señales de contexto medibles mejoran la predicción SOBRE la cuota de apertura de Pinnacle,
     fuera de muestra (walk-forward por temporadas)? ¿Cuánto, y con qué incertidumbre (bootstrap)?
  3. ¿Qué factor de escala conviene aplicar al ajuste? (0 = no aporta, usar solo el mercado.)
  4. ¿El simulador de goles está calibrado en más/menos 2,5 frente a Pinnacle?
Escribe data/modelo_validado.json (lo lee la app) y data/informe_validacion.json (lo muestra la web).
"""
import glob
import json
import os
import subprocess
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.optimize import minimize

import modelo_validado as mv
from storage_and_logger import DATA_DIR, guardar_json_atomico

LIGAS = ["E0", "E1", "SP1", "D1", "I1", "F1", "N1", "P1"]
TEMPS = ["1920", "2021", "2122", "2223", "2324", "2425", "2526"]
CARPETA = os.path.join(DATA_DIR, "historico")
NOMBRE_LIGA = {"E0": "Premier League", "E1": "Championship", "SP1": "LaLiga", "D1": "Bundesliga", "I1": "Serie A",
               "F1": "Ligue 1", "N1": "Eredivisie", "P1": "Primeira Liga"}


def bajar():
    os.makedirs(CARPETA, exist_ok=True)
    for t in TEMPS:
        for lg in LIGAS:
            f = os.path.join(CARPETA, f"{lg}_{t}.csv")
            if os.path.exists(f) and os.path.getsize(f) > 5000:
                continue
            subprocess.run(["curl", "-sL", "-m", "30", "--compressed", "-o", f,
                            f"https://www.football-data.co.uk/mmz4281/{t}/{lg}.csv"], check=False)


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
    num = ["PSH", "PSD", "PSA", "PSCH", "PSCD", "PSCA", "FTHG", "FTAG", "P>2.5", "P<2.5", "PC>2.5", "PC<2.5"]
    for c in num:
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
    df = df.dropna(subset=["Date", "FTR", "PSH", "PSD", "PSA", "PSCH", "PSCD", "PSCA", "FTHG", "FTAG"]).copy()
    return df.sort_values("Date").reset_index(drop=True)


def justas_potencia(o):
    p = 1.0 / o
    out = np.zeros_like(p)
    for i, r in enumerate(p):
        if r.sum() <= 1:
            out[i] = r / r.sum()
            continue
        lo, hi = 1.0, 6.0
        for _ in range(40):
            k = (lo + hi) / 2
            if (r ** k).sum() > 1:
                lo = k
            else:
                hi = k
        q = r ** ((lo + hi) / 2)
        out[i] = q / q.sum()
    return out


def logloss(p, y):
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-9, 1))


def brier(p, y):
    return ((p - np.eye(p.shape[1])[y]) ** 2).sum(1)


def construir_vectores(df):
    hist = defaultdict(list)
    X, ok = [], []
    for r in df.itertuples(index=False):
        f = r.Date
        rl = mv.rasgos_equipo(hist[(r.liga, r.HomeTeam)], f)
        rv = mv.rasgos_equipo(hist[(r.liga, r.AwayTeam)], f)
        x = mv.vector(rl, rv)
        ok.append(x is not None)
        X.append(x if x is not None else [0.0] * len(mv.NOMBRES))
        hist[(r.liga, r.HomeTeam)].append((f, int(r.FTHG), int(r.FTAG)))
        hist[(r.liga, r.AwayTeam)].append((f, int(r.FTAG), int(r.FTHG)))
    return np.array(X, dtype=float), np.array(ok)


def ajustar_modelo(logp, X, y, lam):
    """Regresión multinomial con offset (log p del mercado) y penalización L2. Devuelve B (3 x J)."""
    n, J = X.shape
    Y = np.eye(3)[y]

    def f(w):
        B = w.reshape(3, J)
        z = logp + X @ B.T
        z -= z.max(1, keepdims=True)
        e = np.exp(z)
        p = e / e.sum(1, keepdims=True)
        nll = -np.log(np.clip((p * Y).sum(1), 1e-12, 1)).sum() + 0.5 * lam * (B ** 2).sum()
        g = ((p - Y).T @ X + lam * B).ravel()
        return nll, g

    r = minimize(f, np.zeros(3 * J), jac=True, method="L-BFGS-B")
    return r.x.reshape(3, J)


def aplicar(logp, X, B, esc):
    z = logp + esc * (X @ B.T)
    z -= z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def bootstrap_ic(dif, n=2000, seed=7):
    rng = np.random.default_rng(seed)
    m = len(dif)
    medias = [dif[rng.integers(0, m, m)].mean() for _ in range(n)]
    return float(np.percentile(medias, 2.5)), float(np.percentile(medias, 97.5))


def main():
    bajar()
    df = cargar()
    print(f"{len(df)} partidos con cuotas de Pinnacle")
    y = df.FTR.map({"H": 0, "D": 1, "A": 2}).values
    p_ap = justas_potencia(df[["PSH", "PSD", "PSA"]].values)
    p_ci = justas_potencia(df[["PSCH", "PSCD", "PSCA"]].values)
    X, ok = construir_vectores(df)
    logp = np.log(p_ap)
    temporadas = list(df.temp.values)
    informe = {"generado": pd.Timestamp.now().strftime("%Y-%m-%d"), "partidos": int(len(df)),
               "ligas": {NOMBRE_LIGA[k]: int((df.liga == k).sum()) for k in LIGAS if (df.liga == k).any()},
               "temporadas": f"{min(temporadas)}-{max(temporadas)}"}
    informe["mercado"] = {
        "cierre_logloss": round(float(logloss(p_ci, y).mean()), 4), "cierre_brier": round(float(brier(p_ci, y).mean()), 4),
        "apertura_logloss": round(float(logloss(p_ap, y).mean()), 4), "apertura_brier": round(float(brier(p_ap, y).mean()), 4),
        "margen_medio_pct": round(float(((1 / df[["PSCH", "PSCD", "PSCA"]].values).sum(1) - 1).mean() * 100), 2),
    }

    # ---- walk-forward por temporada: entrenar con temporadas anteriores, evaluar en la siguiente
    test_temps = TEMPS[3:]
    lam = 400.0
    deltas = np.zeros(len(df))
    B_oos = np.zeros((len(df), 3, X.shape[1]))
    usado = np.zeros(len(df), dtype=bool)
    for t in test_temps:
        te = (df.temp == t).values & ok
        tr = (df.temp < t).values & ok
        if te.sum() < 200 or tr.sum() < 2000:
            continue
        B = ajustar_modelo(logp[tr], X[tr], y[tr], lam)
        B_oos[te] = B
        usado |= te
    idx = np.where(usado)[0]
    mejor_esc, mejor_ll, curva = 0.0, None, []
    base_ll = logloss(p_ap[idx], y[idx])
    for esc in [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0]:
        z = logp[idx] + esc * np.einsum("nj,nkj->nk", X[idx], B_oos[idx])
        z -= z.max(1, keepdims=True)
        e = np.exp(z)
        pn = e / e.sum(1, keepdims=True)
        ll = logloss(pn, y[idx])
        curva.append({"escala": esc, "logloss": round(float(ll.mean()), 5), "mejora_vs_apertura": round(float((base_ll - ll).mean()), 5)})
        if mejor_ll is None or ll.mean() < mejor_ll:
            mejor_ll, mejor_esc, mejor_dif = ll.mean(), esc, base_ll - ll
    lo, hi = bootstrap_ic(mejor_dif)
    informe["walk_forward"] = {
        "partidos_evaluados": int(len(idx)), "temporadas_test": test_temps,
        "logloss_apertura": round(float(base_ll.mean()), 5), "logloss_cierre_mismos": round(float(logloss(p_ci[idx], y[idx]).mean()), 5),
        "mejor_escala": mejor_esc, "logloss_modelo": round(float(mejor_ll), 5),
        "mejora_media": round(float(mejor_dif.mean()), 5), "ic95": [round(lo, 5), round(hi, 5)], "curva_escala": curva,
        "significativo": bool(lo > 0),
    }
    # decisión: solo se aplica si la mejora es estadísticamente distinta de cero
    esc_final = mejor_esc if lo > 0 else 0.0

    # ---- ajuste final con todas las temporadas y aporte individual de cada señal (ablación fuera de muestra)
    B_final = ajustar_modelo(logp[ok], X[ok], y[ok], lam)
    ablacion = []
    for j, nombre in enumerate(mv.NOMBRES):
        Xj = X.copy()
        z_all = []
        for t in test_temps:
            te = (df.temp == t).values & ok
            tr = (df.temp < t).values & ok
            if te.sum() < 200 or tr.sum() < 2000:
                continue
            cols = [c for c in range(X.shape[1]) if c == j]
            Bj = ajustar_modelo(logp[tr], X[tr][:, cols], y[tr], lam)
            z = logp[te] + X[te][:, cols] @ Bj.T
            z -= z.max(1, keepdims=True)
            e = np.exp(z)
            z_all.append((np.where(te)[0], logloss(e / e.sum(1, keepdims=True), y[te])))
        if not z_all:
            continue
        ii = np.concatenate([a for a, _ in z_all])
        ll = np.concatenate([b for _, b in z_all])
        d = logloss(p_ap[ii], y[ii]) - ll
        l_, h_ = bootstrap_ic(d, n=800)
        ablacion.append({"senal": nombre, "mejora_logloss": round(float(d.mean()), 6), "ic95": [round(l_, 6), round(h_, 6)],
                         "aporta": bool(l_ > 0), "frecuencia_pct": round(float((X[ok][:, j] != 0).mean() * 100), 1)})
    informe["senales"] = ablacion

    # ---- ¿se puede ganar apostando con el modelo? (cuota de APERTURA, EV según modelo >= umbral)
    cuo = df[["PSH", "PSD", "PSA"]].values
    z = logp[idx] + esc_final * np.einsum("nj,nkj->nk", X[idx], B_oos[idx])
    z -= z.max(1, keepdims=True)
    pm = np.exp(z)
    pm /= pm.sum(1, keepdims=True)
    ev = pm * cuo[idx] - 1
    sel = ev.max(1) >= 0.03
    k = ev.argmax(1)
    gan = (k == y[idx]) * cuo[idx][np.arange(len(idx)), k] - 1
    cierre_c = df[["PSCH", "PSCD", "PSCA"]].values[idx]
    clv = cuo[idx][np.arange(len(idx)), k] / cierre_c[np.arange(len(idx)), k] - 1
    informe["apuestas_simuladas"] = {
        "criterio": "EV del modelo ≥ 3 % sobre cuota de apertura de Pinnacle",
        "n": int(sel.sum()), "roi_pct": round(float(gan[sel].mean() * 100), 2) if sel.any() else None,
        "clv_medio_pct": round(float(clv[sel].mean() * 100), 2) if sel.any() else None,
        "roi_ciego_pct": round(float(((np.eye(3)[y[idx]] * cuo[idx]) - 1).mean() * 100), 2),
    }

    # ---- sesgo favorito-longshot en el cierre (por resultado)
    sesgo = []
    oh = np.eye(3)[y]
    for k_, nom in enumerate(["Local", "Empate", "Visita"]):
        for a, b in [(0, .15), (.15, .25), (.25, .35), (.35, .5), (.5, .65), (.65, 1.0)]:
            m = (p_ci[:, k_] >= a) & (p_ci[:, k_] < b)
            if m.sum() > 200:
                sesgo.append({"resultado": nom, "tramo": f"{int(a*100)}-{int(b*100)}%", "n": int(m.sum()),
                              "prob_mercado_pct": round(float(p_ci[m, k_].mean() * 100), 1), "frecuencia_real_pct": round(float(oh[m, k_].mean() * 100), 1)})
    informe["calibracion_cierre"] = sesgo

    # ---- totales: tasa real de over 2.5 vs Pinnacle (calibración del mercado de goles)
    t = df.dropna(subset=["P>2.5", "P<2.5"])
    if len(t):
        po = (1 / t["PC>2.5"].fillna(t["P>2.5"])) / ((1 / t["PC>2.5"].fillna(t["P>2.5"])) + (1 / t["PC<2.5"].fillna(t["P<2.5"])))
        real = ((t.FTHG + t.FTAG) >= 3).astype(float)
        informe["totales"] = {"partidos": int(len(t)), "over25_real_pct": round(float(real.mean() * 100), 2),
                              "over25_mercado_pct": round(float(po.mean() * 100), 2),
                              "brier_mercado": round(float(((po - real) ** 2).mean()), 4)}

    modelo = {"nombres": mv.NOMBRES, "coef": B_final.round(5).tolist(), "escala": float(esc_final),
              "lambda_l2": lam, "generado": informe["generado"], "partidos_entrenamiento": int(ok.sum()),
              "mejora_logloss_fuera_de_muestra": informe["walk_forward"]["mejora_media"], "significativo": informe["walk_forward"]["significativo"]}
    os.makedirs(DATA_DIR, exist_ok=True)
    guardar_json_atomico(os.path.join(DATA_DIR, "modelo_validado.json"), modelo)
    guardar_json_atomico(os.path.join(DATA_DIR, "informe_validacion.json"), informe)
    print(json.dumps({k: informe[k] for k in ("mercado", "walk_forward", "apuestas_simuladas")}, indent=1, ensure_ascii=False)[:3500])
    print("\nSEÑALES (aporte fuera de muestra):")
    for a in ablacion:
        print(f"  {a['senal']:26s} {a['mejora_logloss']:+.6f}  IC95 {a['ic95']}  {'APORTA' if a['aporta'] else 'no aporta'}")


if __name__ == "__main__":
    sys.exit(main())
