# -*- coding: utf-8 -*-
"""
mercados.py — córners, tiros, tiros a puerta, faltas, tarjetas y goles (totales y hándicaps) a partir de la historia de football-data.

Modelo (deliberadamente simple y medible):
  esperado_local  = media_liga_local  × fuerza_a_favor(local)  × debilidad_en_contra(visitante)
  esperado_visita = media_liga_visita × fuerza_a_favor(visita) × debilidad_en_contra(local)
Las fuerzas son promedios con memoria decreciente (cada partido pesa 0,94 del siguiente) y encogidos hacia 1 (el prior pesa 4 partidos).
El TOTAL se reparte con binomial negativa (más dispersa que Poisson) y el hándicap con una normal sobre la diferencia, con la dispersión
MEDIDA en la propia historia (no supuesta).

Honestidad: cada mercado se prueba «hacia adelante» (sólo con partidos anteriores) y se compara con la media de la liga. No existen cuotas
históricas gratuitas de córners/tarjetas/tiros, así que NO se puede medir si hay ventaja frente a las casas; solo qué tan bien se predice.
Para goles sí hay cuotas de Pinnacle y se compara contra ellas.
"""
import glob
import math
import os
from datetime import datetime, timedelta, timezone

import numpy as np

from config import BASE_DIR
from scraper import similitud
from storage_and_logger import cargar_json, guardar_json_atomico

RUTA = os.path.join(BASE_DIR, "data", "mercados.json")
CARPETA = os.path.join(BASE_DIR, "data", "historico")
DIVS = {"eng.1": "E0", "eng.2": "E1", "esp.1": "SP1", "ger.1": "D1", "ita.1": "I1", "fra.1": "F1", "ned.1": "N1", "por.1": "P1"}
TEMPS = ["1920", "2122", "2223", "2324", "2425", "2526", "2627"]
STATS = {
    "goles": ("Goles", ("FTHG",), ("FTAG",)),
    "corners": ("Córners", ("HC",), ("AC",)),
    "tarjetas": ("Tarjetas (amarillas + rojas)", ("HY", "HR"), ("AY", "AR")),
    "faltas": ("Faltas", ("HF",), ("AF",)),
    "tiros": ("Tiros totales", ("HS",), ("AS",)),
    "tiros_puerta": ("Tiros a puerta", ("HST",), ("AST",)),
}
LINEA_BASE = {"goles": 2.5, "corners": 9.5, "tarjetas": 4.5, "faltas": 24.5, "tiros": 24.5, "tiros_puerta": 8.5}
DECAY, PRIOR = 0.94, 4.0
# Derbis y clásicos (nombres de football-data). Se miden en la historia: ver «ctx» en construir().
DERBIS = [("Real Madrid", "Ath Madrid"), ("Barcelona", "Espanol"), ("Ath Madrid", "Barcelona"), ("Real Madrid", "Barcelona"), ("Sevilla", "Betis"),
          ("Milan", "Inter"), ("Roma", "Lazio"), ("Juventus", "Torino"), ("Juventus", "Inter"), ("Man United", "Man City"), ("Liverpool", "Everton"),
          ("Arsenal", "Tottenham"), ("Chelsea", "Tottenham"), ("Chelsea", "Arsenal"), ("Chelsea", "Fulham"), ("West Ham", "Tottenham"),
          ("Newcastle", "Sunderland"), ("Dortmund", "Schalke 04"), ("Ajax", "Feyenoord"), ("Benfica", "Sp Lisbon"), ("Porto", "Benfica"),
          ("Porto", "Sp Lisbon"), ("Paris SG", "Marseille"), ("Lyon", "St Etienne"), ("Bayern Munich", "Dortmund"), ("Genoa", "Sampdoria"),
          ("Ath Bilbao", "Sociedad"), ("Valencia", "Villarreal"), ("Man United", "Liverpool"), ("Man City", "Liverpool"), ("Arsenal", "Man United")]
FLAGS = ("derbi", "fin_temporada", "noche", "temprano", "entre_semana")
ALPHA_CTX = 3.0        # |t| mínimo (conjunto de ~30 pruebas) para usar un factor de contexto
ENCOGE_CTX = 0.8       # se aplica solo el 80 % del efecto medido (maldición del ganador)
VENTANA_LIGA = 600
UA = "scout-apuestas/1.0 (https://github.com/aaron9191-oss/scout-apuestas; proyecto personal) python-requests"
_cache = {}


# ---------------------------------------------------------------- descarga y lectura
def _archivo(div, t):
    return os.path.join(CARPETA, f"{div}_{t}.csv")


def asegurar_datos(log=None):
    """Descarga lo que falte. La temporada en curso se renueva si el archivo tiene más de 20 h."""
    import requests
    os.makedirs(CARPETA, exist_ok=True)
    actual = TEMPS[-1]
    for t in TEMPS:
        for div in DIVS.values():
            f = _archivo(div, t)
            ok = os.path.exists(f) and os.path.getsize(f) > 5000
            if ok and (t != actual or (datetime.now().timestamp() - os.path.getmtime(f)) < 20 * 3600):
                continue
            try:
                r = requests.get(f"https://www.football-data.co.uk/mmz4281/{t}/{div}.csv", headers={"User-Agent": UA}, timeout=(8, 30))
                if r.status_code == 200 and len(r.content) > 5000:
                    with open(f, "wb") as fh:
                        fh.write(r.content)
            except requests.RequestException as e:  # noqa: PERF203
                if log:
                    log.warning("football-data %s %s: %s", div, t, str(e)[:60])


def _filas():
    import pandas as pd
    out = {}
    for div in DIVS.values():
        dfs = []
        for t in TEMPS:
            f = _archivo(div, t)
            if not os.path.exists(f):
                continue
            try:
                d = pd.read_csv(f, encoding="utf-8-sig", on_bad_lines="skip")
            except Exception:  # noqa: BLE001
                continue
            dfs.append(d)
        if not dfs:
            continue
        d = pd.concat(dfs, ignore_index=True, sort=False)
        d["Date"] = pd.to_datetime(d["Date"], dayfirst=True, errors="coerce")
        cols = ["FTHG", "FTAG", "HC", "AC", "HS", "AS", "HST", "AST", "HF", "AF", "HY", "AY", "HR", "AR", "P>2.5", "P<2.5", "PSH", "PSD", "PSA",
                "AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5"]
        for c in cols:
            d[c] = pd.to_numeric(d.get(c), errors="coerce")
        d = d.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HC", "AC", "HS", "AS", "HF", "AF", "HY", "AY"]).copy()
        d[["HR", "AR", "HST", "AST"]] = d[["HR", "AR", "HST", "AST"]].fillna(0)
        out[div] = d.sort_values("Date").reset_index(drop=True)
    return out


def _valor(r, cols):
    return float(sum(r[c] for c in cols))


# ---------------------------------------------------------------- distribuciones
def nb_pmf(mu, k, n=70):
    """Binomial negativa con media mu y varianza mu + k·mu² (k≈0 → Poisson)."""
    ks = np.arange(n)
    mu = max(mu, 1e-6)
    if k < 1e-4:
        lg = np.array([math.lgamma(i + 1) for i in ks])
        p = np.exp(ks * math.log(mu) - mu - lg)
    else:
        r = 1.0 / k
        pp = r / (r + mu)
        lg = np.array([math.lgamma(i + r) - math.lgamma(r) - math.lgamma(i + 1) for i in ks])
        p = np.exp(lg + r * math.log(pp) + ks * math.log(1 - pp))
    return p / p.sum()


def p_mas(mu, k, linea):
    p = nb_pmf(mu, k)
    return float(p[int(math.floor(linea)) + 1:].sum())


# ---------------------------------------------------------------- construcción y prueba hacia adelante
def _devig(o):
    """Probabilidades sin margen (método de potencia, igual que la app)."""
    p = 1.0 / np.asarray(o, float)
    lo, hi = 1.0, 6.0
    for _ in range(40):
        k = (lo + hi) / 2
        if (p ** k).sum() > 1:
            lo = k
        else:
            hi = k
    q = p ** ((lo + hi) / 2)
    return q / q.sum()


_I = np.arange(10)
_II, _JJ = np.meshgrid(_I, _I, indexing="ij")


def _mu_mercado(r):
    """Goles esperados (local, visita) que reproducen las cuotas 1X2 y más/menos 2,5 (Pinnacle; si no hay, promedio de casas). (nan, nan) si no hay cuotas."""
    from scipy.optimize import least_squares
    for a, b, c, o, u in (("PSH", "PSD", "PSA", "P>2.5", "P<2.5"), ("AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5")):
        v = [r.get(x) for x in (a, b, c, o, u)]
        if all(x == x and x is not None and x > 1 for x in v):
            ph, q = _devig(v[:3]), _devig(v[3:])[0]
            tgt = np.array([ph[0], ph[1], ph[2], q])

            def f(x):
                P = np.outer(_pois(math.exp(x[0])), _pois(math.exp(x[1])))
                P /= P.sum()
                return np.array([P[_II > _JJ].sum(), P[_II == _JJ].sum(), P[_II < _JJ].sum(), P[(_II + _JJ) > 2.5].sum()]) - tgt
            sol = least_squares(f, [0.2, 0.0], xtol=1e-5, ftol=1e-5)
            return math.exp(sol.x[0]), math.exp(sol.x[1])
    return float("nan"), float("nan")


def _pois(mu):
    k = _I
    return np.exp(k * math.log(max(mu, 1e-9)) - mu - np.array([math.lgamma(i + 1) for i in k]))


def _tasa_liga(r, linea):
    """Frecuencia con que el total (local + visita) superó la línea en los últimos VENTANA_LIGA partidos de la liga."""
    h, a = r["h"][-VENTANA_LIGA:], r["a"][-VENTANA_LIGA:]
    if len(h) < 60:
        return 0.5
    return float(np.mean(np.array(h) + np.array(a) > linea))


def _tasas_lineas(r):
    """{línea: frecuencia de superarla} para las líneas de media unidad alrededor del total típico de la liga."""
    h, a = np.array(r["h"][-VENTANA_LIGA:]), np.array(r["a"][-VENTANA_LIGA:])
    t = h + a
    c = math.floor(float(t.mean())) + 0.5
    return {f"{L:g}": round(float(np.mean(t > L)), 4) for L in np.arange(max(0.5, c - 4), c + 4.01, 1.0)}


def _tasa_btts(r):
    h, a = r["h"][-VENTANA_LIGA:], r["a"][-VENTANA_LIGA:]
    if len(h) < 60:
        return 0.5
    return float(np.mean((np.array(h) > 0) & (np.array(a) > 0)))


def _pendiente(pm, pb, o, pos):
    """¿Cuánto de la distancia entre la probabilidad del modelo y la tasa base de la liga es real? Pendiente de (resultado − base) sobre (modelo − base),
    ajustada con el 60 % más antiguo y vuelta a medir con el resto (con su estadístico t)."""
    pm, pb, o, pos = (np.asarray(x, float) for x in (pm, pb, o, pos))
    d, e = pm - pb, o - pb
    def sl(m):
        v = float(np.var(d[m]))
        return float(np.cov(e[m], d[m])[0, 1] / v) if v > 1e-9 and m.sum() > 50 else 0.0
    tr, te = pos < 0.6, pos >= 0.6
    w_all, w_tr, w_te = sl(np.ones(len(d), bool)), sl(tr), sl(te)
    v = float(np.var(d[te])) if te.sum() > 50 else 0.0
    se = math.sqrt(max(float(np.var(e[te] - w_te * d[te])), 1e-9) / max(te.sum() * v, 1e-9)) if v > 1e-9 else 1.0
    return {"w": round(float(np.clip(w_all, 0.0, 1.2)), 3), "w_tr": round(w_tr, 3), "w_oos": round(w_te, 3), "t_oos": round(w_te / se, 1), "n": int(len(d))}


def _ajuste_ctx(X, e):
    """Regresión conjunta del error relativo del modelo sobre las banderas de contexto. Devuelve {bandera: [coef, n, t]} de las que superan ALPHA_CTX."""
    out = {}
    A = np.column_stack([np.ones(len(e)), X])
    try:
        coef, *_ = np.linalg.lstsq(A, e, rcond=None)
        res = e - A @ coef
        cov = np.linalg.inv(A.T @ A) * float(res.var(ddof=A.shape[1]))
        for i, k in enumerate(FLAGS):
            nf = int(X[:, i].sum())
            t = float(coef[i + 1] / math.sqrt(max(cov[i + 1, i + 1], 1e-12)))
            if nf >= 80 and abs(t) >= ALPHA_CTX:
                out[k] = [round(float(coef[i + 1]), 4), nf, round(t, 1)]
    except Exception:  # noqa: BLE001
        pass
    return out


def _flags_fila(r):
    """Banderas de contexto de un partido histórico (mismas definiciones que _flags_vivo)."""
    d = r["Date"]
    try:
        hh = int(str(r.get("Time")).split(":")[0])
    except Exception:  # noqa: BLE001
        hh = None
    return {"derbi": frozenset((r["HomeTeam"], r["AwayTeam"])) in _DERBIS_SET,
            "fin_temporada": d.month == 5 or (d.month == 4 and d.day >= 22),
            "noche": hh is not None and hh >= 19, "temprano": hh is not None and hh < 13,
            "entre_semana": d.weekday() in (1, 2, 3)}


_DERBIS_SET = {frozenset(x) for x in DERBIS}


def construir(log=None):
    datos = _filas()
    if not datos:
        return None
    equipos, ligas, resid = {}, {}, {s: {"mu": [], "y": [], "base": [], "dif_mu": [], "dif_y": [], "fl": [], "pos": [], "mg": [], "mh": [], "ma": [], "yh": [], "ya": [], "ob": [], "bt": []} for s in STATS}
    pinn = []   # (p_modelo_over25, p_mercado_over25, resultado)
    for div, d in datos.items():
        reg = {s: {"h": [], "a": []} for s in STATS}      # últimos VENTANA_LIGA valores
        est = {}                                          # equipo -> {stat: [lista de (r_favor, r_contra)]}
        n_total = 0
        for _, r in d.iterrows():
            h, a = r["HomeTeam"], r["AwayTeam"]
            y = {s: (_valor(r, ch), _valor(r, ca)) for s, (_, ch, ca) in STATS.items()}
            listo = n_total >= 380 and L['goles'][0] is not None and len(est.get(h, {}).get("goles", [])) >= 5 and len(est.get(a, {}).get("goles", [])) >= 5
            L = {s: ((float(np.mean(reg[s]["h"][-VENTANA_LIGA:])), float(np.mean(reg[s]["a"][-VENTANA_LIGA:]))) if len(reg[s]["h"]) >= 60 else (None, None)) for s in STATS}
            if listo:
                fl = _flags_fila(r)
                try:
                    mg = _mu_mercado(r)
                except Exception:  # noqa: BLE001
                    mg = (float("nan"), float("nan"))
                for s in STATS:
                    Fh, Ah = _fuerzas(est[h][s]); Fa, Aa = _fuerzas(est[a][s])
                    mh, ma = L[s][0] * Fh * Aa, L[s][1] * Fa * Ah
                    tot = y[s][0] + y[s][1]
                    rs = resid[s]
                    rs["mu"].append(mh + ma); rs["y"].append(tot); rs["base"].append(L[s][0] + L[s][1])
                    rs["dif_mu"].append(mh - ma); rs["dif_y"].append(y[s][0] - y[s][1]); rs["fl"].append(fl); rs["pos"].append(n_total / max(len(d), 1))
                    rs["mg"].append(mg); rs["mh"].append(mh); rs["ma"].append(ma); rs["yh"].append(y[s][0]); rs["ya"].append(y[s][1])
                    rs["ob"].append(_tasa_liga(reg[s], LINEA_BASE[s])); rs["bt"].append(_tasa_btts(reg["goles"]) if s == "goles" else 0.0)
                    if s == "goles" and r.get("P>2.5", 0) > 1 and r.get("P<2.5", 0) > 1:
                        pm = 1 / r["P>2.5"] / (1 / r["P>2.5"] + 1 / r["P<2.5"])
                        pinn.append((mh + ma, float(pm), 1.0 if tot > 2.5 else 0.0))
            # actualizar estado con el partido jugado
            for s in STATS:
                if L[s][0] is not None:
                    est.setdefault(h, {}).setdefault(s, []).append((y[s][0] / max(L[s][0], 1e-6), y[s][1] / max(L[s][1], 1e-6)))
                    est.setdefault(a, {}).setdefault(s, []).append((y[s][1] / max(L[s][1], 1e-6), y[s][0] / max(L[s][0], 1e-6)))
                reg[s]["h"].append(y[s][0]); reg[s]["a"].append(y[s][1])
            n_total += 1
        ligas[div] = {"n": n_total, **{s: [round(float(np.mean(reg[s]["h"][-VENTANA_LIGA:])), 3), round(float(np.mean(reg[s]["a"][-VENTANA_LIGA:])), 3)] for s in STATS},
                      "ob": {**{s: round(_tasa_liga(reg[s], LINEA_BASE[s]), 4) for s in STATS}, "btts": round(_tasa_btts(reg["goles"]), 4)},
                      "lin": {s: _tasas_lineas(reg[s]) for s in STATS}}
        ult = {}
        for _, r in d.iterrows():
            ult[r["HomeTeam"]] = ult[r["AwayTeam"]] = r["Date"]
        for eq, ss in est.items():
            if len(ss.get("goles", [])) < 5:
                continue
            equipos[f"{div}|{eq}"] = {"n": len(ss["goles"]), "u": ult[eq].strftime("%Y-%m-%d"),
                                      **{s: [round(v, 4) for v in _fuerzas(ss[s])] for s in STATS}}
    meta = {}
    for s, rs in resid.items():
        if len(rs["y"]) < 500:
            continue
        mu0, y, base = np.array(rs["mu"]), np.array(rs["y"]), np.array(rs["base"])
        dmu0, dy = np.array(rs["dif_mu"]), np.array(rs["dif_y"])
        # calibración con dos números: cuánto del desvío del modelo respecto a la liga es real (total) y cuánto de la diferencia
        beta = float(np.clip(np.cov(y - base, mu0 - base)[0, 1] / max(np.var(mu0 - base), 1e-9), 0.0, 1.5))
        gamma = float(np.clip(np.cov(dy - dy.mean(), dmu0)[0, 1] / max(np.var(dmu0), 1e-9), 0.0, 1.5))
        mu = base + beta * (mu0 - base)
        dmu = dy.mean() + gamma * dmu0
        # los goles esperados que salen de las cuotas del partido (mejor información que la historia sola) entran como regresores (no en goles)
        reg, oos_reg = None, None
        MG = np.array(rs["mg"], float)
        ok = ~np.isnan(MG).any(axis=1)
        if s != "goles" and ok.sum() > 1500:
            mh_, ma_, yh_, ya_ = (np.array(rs[k_], float) for k_ in ("mh", "ma", "yh", "ya"))
            Xh = np.column_stack([np.ones(len(y)), mh_, ma_, MG[:, 0], MG[:, 1]])
            Xa = np.column_stack([np.ones(len(y)), ma_, mh_, MG[:, 1], MG[:, 0]])
            posr = np.array(rs["pos"])
            trr, ter = ok & (posr < 0.6), ok & (posr >= 0.6)
            if trr.sum() > 800 and ter.sum() > 400:
                ch_t = np.linalg.lstsq(Xh[trr], yh_[trr], rcond=None)[0]; ca_t = np.linalg.lstsq(Xa[trr], ya_[trr], rcond=None)[0]
                dm_, g_ = float(dy[trr].mean()), float(np.cov(dy[trr] - dy[trr].mean(), dmu0[trr])[0, 1] / max(np.var(dmu0[trr]), 1e-9))
                b_ = float(np.cov((y - base)[trr], (mu0 - base)[trr])[0, 1] / max(np.var((mu0 - base)[trr]), 1e-9))
                pb_t, pd_t = base[ter] + b_ * (mu0[ter] - base[ter]), dm_ + g_ * dmu0[ter]
                mae_b = float(np.mean(np.abs(yh_[ter] - (pb_t + pd_t) / 2)) + np.mean(np.abs(ya_[ter] - (pb_t - pd_t) / 2))) / 2
                mae_r = float(np.mean(np.abs(yh_[ter] - Xh[ter] @ ch_t)) + np.mean(np.abs(ya_[ter] - Xa[ter] @ ca_t))) / 2
                oos_reg = {"n": int(ter.sum()), "mae_base": round(mae_b, 4), "mae_reg": round(mae_r, 4), "mejora_pct": round((1 - mae_r / mae_b) * 100, 2)}
            ch = np.linalg.lstsq(Xh[ok], yh_[ok], rcond=None)[0]; ca = np.linalg.lstsq(Xa[ok], ya_[ok], rcond=None)[0]
            ph, pa = np.maximum(Xh @ ch, 0.05), np.maximum(Xa @ ca, 0.05)
            mu = np.where(ok, ph + pa, mu)
            dmu = np.where(ok, ph - pa, dmu)
            reg = {"h": [round(float(v), 5) for v in ch], "a": [round(float(v), 5) for v in ca]}
        # efecto de contexto (derbi, final de temporada, hora, entre semana) sobre lo que el modelo NO explica
        X = np.array([[1.0 if f[k_] else 0.0 for k_ in FLAGS] for f in rs["fl"]])
        pos = np.array(rs["pos"])
        ctx = _ajuste_ctx(X, (y - mu) / np.maximum(mu, 1e-6))
        ctx_oos = None
        tr, te = pos < 0.6, pos >= 0.6
        if tr.sum() > 800 and te.sum() > 400:       # prueba honesta: se ajusta con el 60 % más antiguo de cada liga y se evalúa con el resto
            c_tr = _ajuste_ctx(X[tr], ((y - mu) / np.maximum(mu, 1e-6))[tr])
            mu_te = mu[te] * np.array([1.0 + ENCOGE_CTX * sum(c_tr[k_][0] for k_ in c_tr if f[k_]) for f, t_ in zip(rs["fl"], te) if t_])
            ctx_oos = {"mae_sin": round(float(np.mean(np.abs(y[te] - mu[te]))), 4), "mae_con": round(float(np.mean(np.abs(y[te] - mu_te))), 4),
                       "factores": sorted(c_tr)}
        if ctx:
            mu = mu * np.array([1.0 + ENCOGE_CTX * sum(ctx[k_][0] for k_ in ctx if f[k_]) for f in rs["fl"]])
        k = max(0.0, float((np.var(y - mu) - mu.mean()) / np.mean(mu ** 2)))
        kb = max(0.0, float((np.var(y - base) - base.mean()) / np.mean(base ** 2)))
        sd_dif = float(np.std(dy - dmu))
        linea = LINEA_BASE[s]
        ll_m = ll_b = 0.0
        cal = {}
        pm_l, pb_l, o_l = [], np.array(rs["ob"], float), []
        for mi, bi, yi in zip(mu, base, y):
            pm, pb = min(max(p_mas(mi, k, linea), 0.01), 0.99), min(max(p_mas(bi, kb, linea), 0.01), 0.99)
            o = 1.0 if yi > linea else 0.0
            pm_l.append(pm); o_l.append(o)
            ll_m += -(o * math.log(pm) + (1 - o) * math.log(1 - pm)); ll_b += -(o * math.log(pb) + (1 - o) * math.log(1 - pb))
            b = min(int(pm * 10), 9)
            c = cal.setdefault(b, [0, 0.0, 0.0]); c[0] += 1; c[1] += pm; c[2] += o
        n = len(y)
        ece = sum(c[0] * abs(c[1] / c[0] - c[2] / c[0]) for c in cal.values() if c[0] >= 30) / n
        sg = _pendiente(pm_l, pb_l, o_l, rs["pos"])
        meta[s] = {"sg": sg, "n": n, "k": round(k, 4), "sd_dif": round(sd_dif, 3), "beta": round(beta, 3), "gamma": round(gamma, 3), "dif_media": round(float(dy.mean()), 3),
                   "mae_modelo": round(float(np.mean(np.abs(y - mu))), 3), "mae_liga": round(float(np.mean(np.abs(y - base))), 3), "linea": linea,
                   "ll_modelo": round(ll_m / n, 4), "ll_liga": round(ll_b / n, 4), "mejora_pct": round((1 - ll_m / ll_b) * 100, 2), "ece_pct": round(ece * 100, 2),
                   "sobre_pct": round(float((y > linea).mean()) * 100, 1),
                   "mejora_dif_pct": round((1 - float(np.var(dy - dmu) / np.var(dy))) * 100, 1), "ctx": ctx, "ctx_oos": ctx_oos, "reg": reg, "oos_reg": oos_reg}
    try:
        rg = resid["goles"]
        MG = np.array(rg["mg"], float)
        ok = ~np.isnan(MG).any(axis=1)
        if ok.sum() > 1500 and "goles" in meta:
            yh_, ya_ = np.array(rg["yh"], float)[ok], np.array(rg["ya"], float)[ok]
            mh_, ma_ = MG[ok, 0], MG[ok, 1]
            pos_ = np.array(rg["pos"])[ok]
            p_ou = np.array([p_mas(a_ + b_, 0.0, 2.5) for a_, b_ in zip(mh_, ma_)])
            p_bt = (1 - np.exp(-mh_)) * (1 - np.exp(-ma_))
            o_ou, o_bt = ((yh_ + ya_) > 2.5).astype(float), ((yh_ > 0) & (ya_ > 0)).astype(float)
            meta["goles"]["sg_ou"] = _pendiente(p_ou, np.array(rg["ob"], float)[ok], o_ou, pos_)
            meta["goles"]["sg_btts"] = {**_pendiente(p_bt, np.array(rg["bt"], float)[ok], o_bt, pos_), "sesgo": round(float(np.mean(o_bt - p_bt)), 4)}
    except Exception:  # noqa: BLE001
        pass
    if pinn:
        a = np.array(pinn)
        k = meta.get("goles", {}).get("k", 0.0)
        llm = llp = 0.0
        for mu, pm, o in a:
            pmod = min(max(p_mas(mu, 0.0, 2.5), 0.01), 0.99); pp = min(max(pm, 0.01), 0.99)
            llm += -(o * math.log(pmod) + (1 - o) * math.log(1 - pmod)); llp += -(o * math.log(pp) + (1 - o) * math.log(1 - pp))
        if "goles" in meta:
            meta["goles"]["vs_pinnacle"] = {"n": len(a), "ll_modelo": round(llm / len(a), 4), "ll_pinnacle": round(llp / len(a), 4),
                                            "mejora_pct": round((1 - llm / llp) * 100, 2)}
    out = {"generado": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), "temporadas": TEMPS, "ligas": ligas, "equipos": equipos, "meta": meta}
    guardar_json_atomico(RUTA, out)
    if log:
        log.info("Mercados: %d ligas, %d equipos, prueba %s", len(ligas), len(equipos), {s: m["mejora_pct"] for s, m in meta.items()})
    return out


def _fuerzas(lst):
    """(a favor, en contra) con memoria decreciente y encogimiento hacia 1."""
    if not lst:
        return 1.0, 1.0
    n = len(lst)
    w = DECAY ** np.arange(n - 1, -1, -1)
    a = np.array(lst)
    sw = w.sum()
    return float((w @ a[:, 0] + PRIOR) / (sw + PRIOR)), float((w @ a[:, 1] + PRIOR) / (sw + PRIOR))


# ---------------------------------------------------------------- uso en vivo
def cargar():
    if "d" not in _cache:
        _cache["d"] = cargar_json(RUTA, por_defecto=None)
    return _cache["d"]


def asegurar(log=None):
    """Reconstruye si el archivo tiene más de 20 h (o no existe)."""
    d = cargar_json(RUTA, por_defecto=None)
    try:
        viejo = d is None or (datetime.now(timezone.utc) - datetime.strptime(d["generado"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)) > timedelta(hours=20)
    except (KeyError, ValueError):
        viejo = True
    if viejo:
        try:
            asegurar_datos(log)
            construir(log)
        except Exception:  # noqa: BLE001
            if log:
                log.exception("No se pudo renovar mercados.json; se usa la versión anterior")
    _cache.pop("d", None)
    return cargar()


def _equipo(nombre, div, tabla, con_nombre=False):
    best, bs, bn = None, 0.0, None
    for k, v in tabla.items():
        d, eq = k.split("|", 1)
        if d != div:
            continue
        s = similitud(nombre, eq)
        if s > bs:
            best, bs, bn = v, s, eq
    if con_nombre:
        return (best, bn) if bs >= 0.8 else (None, None)
    return best if bs >= 0.8 else None


def _flags_vivo(m, nh, na):
    """Banderas de contexto de un partido por jugar (nh, na = nombres de football-data). Hora y día en hora del Reino Unido, como en la historia."""
    out = {k: False for k in FLAGS}
    out["derbi"] = frozenset((nh, na)) in _DERBIS_SET
    try:
        from zoneinfo import ZoneInfo
        from scraper import parse_fecha
        ko = parse_fecha(m.get("kickoff_utc"))
        if ko is not None:
            uk = ko.astimezone(ZoneInfo("Europe/London"))
            out["fin_temporada"] = uk.month == 5 or (uk.month == 4 and uk.day >= 22)
            out["noche"], out["temprano"] = uk.hour >= 19, uk.hour < 13
            out["entre_semana"] = uk.weekday() in (1, 2, 3)
    except Exception:  # noqa: BLE001
        pass
    return out


def proyectar(m, goles_sim=None):
    """Para un partido: esperados por mercado, dispersión y calidad medida. Devuelve None si no hay datos de la liga."""
    D = cargar()
    out = {"s": {}, "ref": (m.get("mercados") or None), "fuente": None}
    div = DIVS.get(m.get("liga_codigo"))
    if goles_sim:
        out["s"]["goles"] = {"mu": [round(goles_sim[0], 3), round(goles_sim[1], 3)], "k": 0.0, "sd": None, "n": None, "src": "simulacion"}
    if D and div and div in D.get("ligas", {}):
        h, a = m["local"]["nombre"], m["visitante"]["nombre"]
        (eh, nh), (ea, na) = _equipo(h, div, D["equipos"], True), _equipo(a, div, D["equipos"], True)
        if eh and ea:
            fl = _flags_vivo(m, nh, na)
            out["cx"] = {}
            L = D["ligas"][div]
            for s in STATS:
                Fh, Ah = eh[s]; Fa, Aa = ea[s]
                mh, ma = L[s][0] * Fh * Aa, L[s][1] * Fa * Ah
                me = (D.get("meta") or {}).get(s, {})
                if me and me.get("reg") and goles_sim and s != "goles":   # historia del equipo + goles esperados por las cuotas del partido
                    ch, ca = me["reg"]["h"], me["reg"]["a"]
                    gh, ga = goles_sim
                    mh, ma = (max(0.05, ch[0] + ch[1] * mh + ch[2] * ma + ch[3] * gh + ch[4] * ga),
                              max(0.05, ca[0] + ca[1] * ma + ca[2] * mh + ca[3] * ga + ca[4] * gh))
                    out["s_mercado"] = True
                elif me:   # calibración medida hacia adelante (ver construir)
                    base_t, tot, dif = L[s][0] + L[s][1], mh + ma, mh - ma
                    tot = base_t + me["beta"] * (tot - base_t)
                    dif = me["dif_media"] + me["gamma"] * dif
                    mh, ma = max(0.05, (tot + dif) / 2), max(0.05, (tot - dif) / 2)
                cx = (me.get("ctx") or {}) if s != "goles" else {}
                act = [k for k in cx if fl.get(k)]
                if act:
                    f = 1.0 + ENCOGE_CTX * sum(cx[k][0] for k in act)
                    mh, ma = mh * f, ma * f
                    out["cx"][s] = {k: round(ENCOGE_CTX * cx[k][0] * 100, 1) for k in act}
                if s == "goles" and "goles" in out["s"]:
                    out["s"]["goles"]["sd"] = me.get("sd_dif"); out["s"]["goles"]["n"] = min(eh["n"], ea["n"]); continue
                out["s"][s] = {"mu": [round(mh, 3), round(ma, 3)], "k": me.get("k", 0.1), "sd": me.get("sd_dif"), "n": min(eh["n"], ea["n"]), "src": "historia"}
            out["fuente"] = "football-data"
    return out if out["s"] else None


def _mu_cuotas(p1x2, total=None):
    """(μ local, μ visita) que reproducen 1X2 sin margen y, si se da, P(total > línea): total = (línea, p_más). None si falla."""
    try:
        from scipy.optimize import least_squares
        tgt = [p1x2[0], p1x2[1], p1x2[2]] + ([total[1]] if total else [])

        def f(x):
            P = np.outer(_pois(math.exp(x[0])), _pois(math.exp(x[1])))
            P /= P.sum()
            v = [P[_II > _JJ].sum(), P[_II == _JJ].sum(), P[_II < _JJ].sum()]
            if total:
                v.append(P[(_II + _JJ) > total[0]].sum())
            return np.array(v) - np.array(tgt)
        sol = least_squares(f, [0.2, 0.0], xtol=1e-5, ftol=1e-5)
        return math.exp(sol.x[0]), math.exp(sol.x[1])
    except Exception:  # noqa: BLE001
        return None


def _nv2(a, b):
    x, y = 1.0 / a, 1.0 / b
    return x / (x + y)


def senales(m, out, goles_sim=None, valor=None):
    """Qué mercado se inclina más, SIN mirar cuotas: para cada familia compara la probabilidad del modelo con la tasa de la liga y la reduce según lo que la historia
    confirmó (pendiente medida hacia adelante). Después, donde hay cuota de mercado (Pinnacle/promedio), calcula si conviene. Devuelve lista ordenada o None."""
    D = cargar()
    div = DIVS.get(m.get("liga_codigo"))
    if not D or not div or div not in D.get("ligas", {}) or not out or not out.get("s"):
        return None
    me = D.get("meta") or {}
    lg = D["ligas"][div]
    res = []

    def nombre_lado(mas, g, L):
        u = {"corners": "córners", "tarjetas": "tarjetas", "faltas": "faltas", "tiros": "tiros", "tiros_puerta": "tiros a puerta", "goles": "goles"}[g]
        return f"{'Más' if mas else 'Menos'} de {L:g} {u}".replace(".", ",")

    def item(f, nom, p, pb, w, t, fuente, precio=None, ln=None, mu_=None, mul=None):
        fi = max(0.25, min(1.0, t / 3.0))
        lado = "si" if nom.endswith("Sí") else ("no" if nom.endswith("No") else ("mas" if nom.startswith("Más") else "menos"))
        dp = (p - pb) * 100
        it = {"f": f, "lado": lado, "nom": nom, "p": round(p, 4), "pb": round(pb, 4), "dp": round(dp, 1), "w": round(w, 2), "t": round(t, 1), "fuente": fuente,
              "pr": round(abs(dp) * fi, 1), "justa": round(1 / max(p, 0.01), 2), "min": round(1.03 / max(p, 0.01), 2)}
        if ln is not None:
            it["L"] = ln
        if mu_ is not None:
            it["mu"], it["mul"] = round(mu_, 1), round(mul, 1)
        if precio:
            it["precio"] = precio
        res.append(it)

    # --- goles (más/menos 2,5 y ambos anotan) con los goles esperados que salen de las cuotas del partido
    cu = m.get("cuotas") or {}
    pin = m.get("pinnacle_1x2") or None
    fx = m.get("fd_mkt") or {}
    ref = m.get("mercados") or {}
    base1 = pin or (cu if cu and all(cu.get(k) for k in ("local", "empate", "visitante")) else None)
    tot = fx.get("total") or ref.get("total")
    mu = None
    fuente_g = ""
    mu_ctx = None   # goles esperados con el contexto del partido (1X2 ajustado por las reglas de contexto)
    if base1:
        try:
            p3 = _devig([base1["local"], base1["empate"], base1["visitante"]])
            t_ = (float(tot["linea"]), _nv2(tot["mas"], tot["menos"])) if tot else None
            mu = _mu_cuotas(p3, t_)
            if valor and mu:
                pa = [valor["resultados"][k]["p_ajustada"] / 100.0 for k in ("local", "empate", "visitante")]
                z = sum(pa)
                if z > 0.9:
                    mu_ctx = _mu_cuotas([x / z for x in pa], t_)
            fuente_g = "cuotas 1X2" + (" de Pinnacle" if pin else "") + (f" + más/menos {float(tot['linea']):g} ({'Pinnacle' if 'Pinnacle' in str(tot.get('fuente')) else 'promedio de casas'})".replace(".", ",") if t_ else "")
        except Exception:  # noqa: BLE001
            mu = None
    if mu is None and goles_sim:
        mu, fuente_g = (goles_sim[0], goles_sim[1]), "simulación del partido (sin cuotas de total)"
    if mu:
        out["gm"] = {"mu": [round(float(mu[0]), 3), round(float(mu[1]), 3)], "mc": ([round(float(mu_ctx[0]), 3), round(float(mu_ctx[1]), 3)] if mu_ctx else None), "f": fuente_g}
        sou, sbt = me.get("goles", {}).get("sg_ou"), me.get("goles", {}).get("sg_btts")
        if sou:
            pm = _nv2(tot["mas"], tot["menos"]) if (tot and abs(float(tot["linea"]) - 2.5) < 1e-9) else p_mas(mu[0] + mu[1], 0.0, 2.5)   # con cuota de total, la probabilidad del propio mercado
            pb = lg["ob"]["goles"]
            dctx = 0.0
            if mu_ctx and mu:
                dctx = p_mas(mu_ctx[0] + mu_ctx[1], 0.0, 2.5) - p_mas(mu[0] + mu[1], 0.0, 2.5)
                pm = min(0.97, max(0.03, pm + dctx))
            pc = pb + min(sou["w"], 1.0) * (pm - pb)
            mas = pc >= pb
            ps, pbs = (pc, pb) if mas else (1 - pc, 1 - pb)
            precio = None
            if tot and abs(float(tot["linea"]) - 2.5) < 1e-9:
                o = tot["mas"] if mas else tot["menos"]
                omax = (tot.get("mas_max") if mas else tot.get("menos_max")) or o
                precio = {"o": o, "omax": omax, "ev": round((ps * o - 1) * 100, 1), "evmax": round((ps * omax - 1) * 100, 1), "src": tot.get("fuente") or "mercado"}
            item("ou25", nombre_lado(mas, "goles", 2.5), ps, pbs, sou["w"], sou["t_oos"], fuente_g, precio, 2.5, mu[0] + mu[1], lg["goles"][0] + lg["goles"][1])
            res[-1]["ctx_pp"] = round(dctx * 100 * (1 if mas else -1), 1)
        if sbt:
            pm0 = (1 - math.exp(-mu[0])) * (1 - math.exp(-mu[1])) + sbt.get("sesgo", 0.0)     # el modelo de Poisson subestima ambos anotan: se corrige con lo medido
            pm = pm0
            if mu_ctx:
                pm = pm0 + (1 - math.exp(-mu_ctx[0])) * (1 - math.exp(-mu_ctx[1])) - (1 - math.exp(-mu[0])) * (1 - math.exp(-mu[1]))
            pb = lg["ob"]["btts"]
            pc = pb + min(sbt["w"], 1.0) * (pm - pb)
            si = pc >= pb
            ps, pbs = (pc, pb) if si else (1 - pc, 1 - pb)
            pbt = (m.get("pin_mk") or {}).get("btts")
            precio = None
            if pbt:
                o = pbt["si"] if si else pbt["no"]
                precio = {"o": o, "omax": o, "ev": round((ps * o - 1) * 100, 1), "evmax": round((ps * o - 1) * 100, 1), "src": "Pinnacle"}
            item("btts", f"Ambos anotan: {'Sí' if si else 'No'}", ps, pbs, sbt["w"], sbt["t_oos"], fuente_g + " (corregido por el sesgo medido)", precio)
            res[-1]["ctx_pp"] = round((pm - pm0) * 100 * (1 if si else -1), 1)
    # --- córners, tarjetas, faltas, tiros: modelo del equipo + goles esperados
    for g in ("corners", "tarjetas", "faltas", "tiros", "tiros_puerta"):
        v, mg_, lin = out["s"].get(g), me.get(g), (lg.get("lin") or {}).get(g)
        if not v or not mg_ or not lin or not mg_.get("sg"):
            continue
        L = min(lin, key=lambda x: abs(lin[x] - 0.5))
        Lf = float(L)
        pm = p_mas(v["mu"][0] + v["mu"][1], v.get("k") or 0.0, Lf)
        pb = lin[L]
        w = mg_["sg"]["w"]
        pc = pb + min(w, 1.0) * (pm - pb)
        mas = pc >= pb
        ps, pbs = (pc, pb) if mas else (1 - pc, 1 - pb)
        cxs = (out.get("cx") or {}).get(g)
        precio = None
        pl = ((m.get("pin_mk") or {}).get({"corners": "corners", "tarjetas": "tarjetas"}.get(g, "_")) or {}).get(f"{Lf:g}")
        if pl:
            o = pl["mas"] if mas else pl["menos"]
            precio = {"o": o, "omax": o, "ev": round((ps * o - 1) * 100, 1), "evmax": round((ps * o - 1) * 100, 1), "src": "Pinnacle"}
        item(g, nombre_lado(mas, g, Lf), ps, pbs, w, mg_["sg"]["t_oos"], "historia de los dos equipos" + (" + goles esperados por las cuotas" if out.get("s_mercado") else ""), precio, Lf, v["mu"][0] + v["mu"][1], lg[g][0] + lg[g][1])
        if cxs:
            res[-1]["ctx_n"] = ", ".join(f"{k} {v:+.1f} %" for k, v in cxs.items())
    res.sort(key=lambda x: -x["pr"])
    if m.get("pin_mk"):
        try:
            out["pc"] = comparar_pinnacle(m, out, lg, me, mu, mu_ctx, valor)
        except Exception:  # noqa: BLE001
            out["pc"] = None
    return res or None


def _mat(mu):
    P = np.outer(_pois(mu[0]), _pois(mu[1]))
    return P / P.sum()


def _lado_goles(P, L, mas):
    """(probabilidad de ganar, de devolución) de más/menos L goles, L entera o con .5."""
    t = _II + _JJ
    return (float(P[t > L].sum()), float(P[t == L].sum())) if mas else (float(P[t < L].sum()), float(P[t == L].sum()))


def _lado_ah(P, h, local):
    """(gana, devolución) del hándicap h del LOCAL (h puede ser entero o .5): local gana si goles_l - goles_v + h > 0."""
    d = _II - _JJ + h
    return (float(P[d > 0].sum()), float(P[d == 0].sum())) if local else (float(P[d < 0].sum()), float(P[d == 0].sum()))


def comparar_pinnacle(m, out, lg, me, mu, mu_ctx, valor):
    """Cada mercado con cuota de Pinnacle frente a la probabilidad del modelo (con el contexto del partido). Devuelve filas ordenadas por valor.

    Regla de honestidad: en goles, ambos anotan y hándicaps el modelo propio NO supera al mercado (medido: el coeficiente del modelo sobre el mercado no es distinto
    de cero), así que la probabilidad parte de la de Pinnacle sin margen y solo se mueve lo que el contexto del partido cambia los goles esperados.
    En córners y tarjetas la probabilidad es la del modelo de los dos equipos, encogida hacia la tasa de la liga según la pendiente medida fuera de muestra."""
    pin = m.get("pin_mk") or {}
    filas = []

    def fila(f, nom, L, o, pn, p, extra=None, push=0.0, t=None, lado=None):
        ev = (p * o + push - 1) * 100
        r = {"f": f, "nom": nom, "o": round(o, 3), "pn": round(pn, 4), "p": round(p, 4), "ev": round(ev, 1), "dp": round((p - pn) * 100, 1),
             "justa": round(1 / max(p, 0.01), 2), "lado": lado}
        if L is not None:
            r["L"] = L
        if t is not None:
            r["t"] = round(t, 1)
        if extra is not None:
            r["ctx_pp"] = round(extra * 100, 1)
        filas.append(r)

    P0 = _mat(mu) if mu else None
    P1 = _mat(mu_ctx) if (mu and mu_ctx) else P0
    # --- 1X2 (probabilidad ajustada por contexto, ya calculada en el valor del partido)
    h = pin.get("h2h")
    if h and valor:
        try:
            for k, nom in (("local", f"Gana {m['local']['nombre']}"), ("empate", "Empate"), ("visitante", f"Gana {m['visitante']['nombre']}")):
                pn = float(_devig([h["local"], h["empate"], h["visitante"]])[("local", "empate", "visitante").index(k)])
                p = valor["resultados"][k]["p_ajustada"] / 100.0
                fila("1x2", nom, None, h[k], pn, p, p - pn, lado=k)
        except Exception:  # noqa: BLE001
            pass
    if P0 is not None:
        # --- más/menos de goles (líneas con .5 o enteras; las de cuarto de gol no se evalúan)
        for Ls, v in (pin.get("totales") or {}).items():
            L = float(Ls)
            if abs(L * 2 - round(L * 2)) > 1e-9:
                continue
            w0, p0 = _lado_goles(P0, L, True)
            w1, p1 = _lado_goles(P1, L, True)
            u0, _ = _lado_goles(P0, L, False)
            u1, _ = _lado_goles(P1, L, False)
            pn = _nv2(v["mas"], v["menos"])
            mejor = None
            for mas, o, pnl, d, pp0, pp1 in ((True, v["mas"], pn, w1 - w0, p0, p1), (False, v["menos"], 1 - pn, u1 - u0, p0, p1)):
                p = min(0.97, max(0.03, pnl * (1 - pp0) + d))
                ev = (p * o + pp1 - 1) * 100
                if mejor is None or ev > mejor[0]:
                    mejor = (ev, mas, o, pnl, p, d, pp1, pp0)
            _, mas, o, pnl, p, d, pp1, pp0 = mejor
            fila("goles", f"{'Más' if mas else 'Menos'} de {L:g} goles".replace(".", ","), L, o, pnl * (1 - pp0), p, d, push=pp1, lado="mas" if mas else "menos")
        # --- hándicap asiático (solo líneas enteras o .5)
        for Hs, v in (pin.get("ah") or {}).items():
            hl = float(Hs)
            if abs(hl * 2 - round(hl * 2)) > 1e-9:
                continue
            w0, k0 = _lado_ah(P0, hl, True)
            w1, k1 = _lado_ah(P1, hl, True)
            a0, _ = _lado_ah(P0, hl, False)
            a1, _ = _lado_ah(P1, hl, False)
            pn = _nv2(v["loc"], v["vis"])
            mejor = None
            for loc, o, pnl, d in ((True, v["loc"], pn, w1 - w0), (False, v["vis"], 1 - pn, a1 - a0)):
                p = min(0.97, max(0.03, pnl * (1 - k0) + d))
                ev = (p * o + k1 - 1) * 100
                if mejor is None or ev > mejor[0]:
                    mejor = (ev, loc, o, pnl, p, d)
            _, loc, o, pnl, p, d = mejor
            pnl = pnl * (1 - k0)
            hh = hl if loc else -hl
            eq = m["local"]["nombre"] if loc else m["visitante"]["nombre"]
            fila("ah", f"Hándicap {eq} {hh:+g}".replace(".", ","), hh, o, pnl, p, d, push=k1, lado="local" if loc else "visitante")
        # --- ambos anotan y apuesta sin empate
        pb = pin.get("btts")
        if pb and mu:
            b0 = (1 - math.exp(-mu[0])) * (1 - math.exp(-mu[1]))
            b1 = (1 - math.exp(-mu_ctx[0])) * (1 - math.exp(-mu_ctx[1])) if mu_ctx else b0
            pn = _nv2(pb["si"], pb["no"])
            d = b1 - b0
            ps, pnn = min(0.97, max(0.03, pn + d)), min(0.97, max(0.03, 1 - pn - d))
            if ps * pb["si"] >= pnn * pb["no"]:
                fila("btts", "Ambos anotan: Sí", None, pb["si"], pn, ps, d, lado="si")
            else:
                fila("btts", "Ambos anotan: No", None, pb["no"], 1 - pn, pnn, -d, lado="no")
        dn = pin.get("dnb")
        if dn:
            def _dnb(P):
                ph, pa = float(P[_II > _JJ].sum()), float(P[_II < _JJ].sum())
                return ph / (ph + pa)
            d = _dnb(P1) - _dnb(P0)
            pn = _nv2(dn["local"], dn["visitante"])
            pl = min(0.97, max(0.03, pn + d))
            if pl * dn["local"] >= (1 - pl) * dn["visitante"]:
                fila("dnb", f"Sin empate: {m['local']['nombre']}", None, dn["local"], pn, pl, d, lado="local")
            else:
                fila("dnb", f"Sin empate: {m['visitante']['nombre']}", None, dn["visitante"], 1 - pn, 1 - pl, -d, lado="visitante")
    # --- córners y tarjetas: modelo de los dos equipos encogido hacia la liga
    for g, clave in (("corners", "corners"), ("tarjetas", "tarjetas")):
        v, mg_, lin = out["s"].get(g), me.get(g), (lg.get("lin") or {}).get(g)
        if not v or not mg_ or not lin or not mg_.get("sg"):
            continue
        w, t = min(mg_["sg"]["w"], 1.0), mg_["sg"]["t_oos"]
        for Ls, cu in (pin.get(clave) or {}).items():
            if Ls not in lin:
                continue
            L = float(Ls)
            pm = p_mas(v["mu"][0] + v["mu"][1], v.get("k") or 0.0, L)
            pc = lin[Ls] + w * (pm - lin[Ls])
            pn = _nv2(cu["mas"], cu["menos"])
            u = {"corners": "córners", "tarjetas": "tarjetas"}[g]
            if pc * cu["mas"] >= (1 - pc) * cu["menos"]:
                fila(g, f"Más de {L:g} {u}".replace(".", ","), L, cu["mas"], pn, pc, None, t=t, lado="mas")
            else:
                fila(g, f"Menos de {L:g} {u}".replace(".", ","), L, cu["menos"], 1 - pn, 1 - pc, None, t=t, lado="menos")
    filas.sort(key=lambda r: -r["ev"])
    return filas


def calidad():
    """Resumen de la prueba hacia adelante para mostrar en la página (más la validación de los mercados de goles, clave «_goles_val»)."""
    D = cargar() or {}
    out = {s: {"n": x["n"], "mejora": x["mejora_pct"], "ece": x["ece_pct"], "mae": x["mae_modelo"], "mae_liga": x["mae_liga"], "dif": x.get("mejora_dif_pct"), "linea": x["linea"],
               "vs_pinnacle": (x.get("vs_pinnacle") or {}).get("mejora_pct"), "ctx": x.get("ctx") or {}, "oos_reg": x.get("oos_reg")} for s, x in (D.get("meta") or {}).items()}
    val = cargar_json(os.path.join(BASE_DIR, "data", "validacion_goles.json"), por_defecto=None)
    if val:
        out["_goles_val"] = val
    return out
