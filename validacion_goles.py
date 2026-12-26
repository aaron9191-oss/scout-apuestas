# -*- coding: utf-8 -*-
"""
validacion_goles.py — ¿Los mercados de goles derivados de las cuotas están bien calibrados?

Para cada partido histórico con cuotas de Pinnacle (1X2 y más/menos 2,5) se buscan los goles esperados de cada equipo que reproducen
esas cuotas (reparto de Poisson independiente) y con ellos se calculan «ambos anotan», más de 1,5, más de 3,5, local o empate,
local gana por 2+ y empate. Luego se compara con lo que ocurrió de verdad. Es la versión simple y medible de lo que hace la
simulación del partido: sirve para saber en qué mercados de goles se puede confiar y cuáles tienen un sesgo conocido.

Uso:  python validacion_goles.py          (escribe data/validacion_goles.json; ~2 min)
"""
import glob
import math
import os

import numpy as np

from storage_and_logger import DATA_DIR, guardar_json_atomico

SALIDA = os.path.join(DATA_DIR, "validacion_goles.json")
MERCADOS = ["ambos anotan", "más de 1,5", "más de 3,5", "local o empate", "local gana por 2+", "empate"]


def _devig(o):
    p = 1 / np.asarray(o, float)
    lo, hi = 1.0, 6.0
    for _ in range(40):
        k = (lo + hi) / 2
        if (p ** k).sum() > 1:
            lo = k
        else:
            hi = k
    q = p ** ((lo + hi) / 2)
    return q / q.sum()


def validar(muestra=8000, semilla=1):
    import pandas as pd
    from scipy.optimize import least_squares
    from scipy.stats import poisson
    dfs = []
    for f in sorted(glob.glob(os.path.join(DATA_DIR, "historico", "*.csv"))):
        try:
            dfs.append(pd.read_csv(f, encoding="utf-8-sig", on_bad_lines="skip"))
        except Exception:  # noqa: BLE001
            pass
    D = pd.concat(dfs, ignore_index=True, sort=False)
    for c in ("PSH", "PSD", "PSA", "P>2.5", "P<2.5", "FTHG", "FTAG"):
        D[c] = pd.to_numeric(D.get(c), errors="coerce")
    D = D.dropna(subset=["PSH", "PSD", "PSA", "P>2.5", "P<2.5", "FTHG", "FTAG"])
    D = D[(D.PSH > 1) & (D.PSD > 1) & (D.PSA > 1) & (D["P>2.5"] > 1) & (D["P<2.5"] > 1)].reset_index(drop=True)
    total = len(D)
    sub = D.sample(min(muestra, total), random_state=semilla)
    N = 10
    I = np.arange(N)
    ii, jj = np.meshgrid(I, I, indexing="ij")
    preds, reales = [], []
    for _, r in sub.iterrows():
        ph = _devig([r["PSH"], r["PSD"], r["PSA"]])
        q = _devig([r["P>2.5"], r["P<2.5"]])[0]
        tgt = np.array([ph[0], ph[1], ph[2], q])

        def prob4(x):
            P = np.outer(poisson.pmf(I, math.exp(x[0])), poisson.pmf(I, math.exp(x[1])))
            P /= P.sum()
            return np.array([P[ii > jj].sum(), P[ii == jj].sum(), P[ii < jj].sum(), P[(ii + jj) > 2.5].sum()])
        sol = least_squares(lambda x: prob4(x) - tgt, [0.2, 0.0], xtol=1e-6, ftol=1e-6)
        P = np.outer(poisson.pmf(I, math.exp(sol.x[0])), poisson.pmf(I, math.exp(sol.x[1])))
        P /= P.sum()
        preds.append([P[(ii > 0) & (jj > 0)].sum(), P[(ii + jj) > 1.5].sum(), P[(ii + jj) > 3.5].sum(), P[ii >= jj].sum(), P[ii - jj >= 2].sum(), P[ii == jj].sum()])
        h, a = r["FTHG"], r["FTAG"]
        reales.append([h > 0 and a > 0, h + a > 1.5, h + a > 3.5, h >= a, h - a >= 2, h == a])
    p, y = np.clip(np.array(preds), 1e-3, 1 - 1e-3), np.array(reales, float)
    out = {"n": int(len(sub)), "partidos_con_cuotas": int(total), "mercados": {}}
    for k, nm in enumerate(MERCADOS):
        pk, ok = p[:, k], y[:, k]
        ll = -(ok * np.log(pk) + (1 - ok) * np.log(1 - pk)).mean()
        b = ok.mean()
        lb = -(ok * np.log(b) + (1 - ok) * np.log(1 - b)).mean()
        bins = np.minimum((pk * 10).astype(int), 9)
        ece = sum(abs(pk[bins == i].mean() - ok[bins == i].mean()) * (bins == i).sum() for i in range(10) if (bins == i).sum() >= 20) / len(pk)
        out["mercados"][nm] = {"pred_pct": round(float(pk.mean()) * 100, 1), "real_pct": round(float(ok.mean()) * 100, 1),
                               "sesgo_pp": round(float(pk.mean() - ok.mean()) * 100, 1), "ece_pct": round(float(ece) * 100, 2),
                               "mejora_vs_tasa_base_pct": round((1 - ll / lb) * 100, 2)}
    guardar_json_atomico(SALIDA, out)
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(validar(), ensure_ascii=False, indent=1))
