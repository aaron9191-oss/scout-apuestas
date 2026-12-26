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
        cols = ["FTHG", "FTAG", "HC", "AC", "HS", "AS", "HST", "AST", "HF", "AF", "HY", "AY", "HR", "AR", "P>2.5", "P<2.5"]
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
    equipos, ligas, resid = {}, {}, {s: {"mu": [], "y": [], "base": [], "dif_mu": [], "dif_y": [], "fl": [], "pos": []} for s in STATS}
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
                for s in STATS:
                    Fh, Ah = _fuerzas(est[h][s]); Fa, Aa = _fuerzas(est[a][s])
                    mh, ma = L[s][0] * Fh * Aa, L[s][1] * Fa * Ah
                    tot = y[s][0] + y[s][1]
                    rs = resid[s]
                    rs["mu"].append(mh + ma); rs["y"].append(tot); rs["base"].append(L[s][0] + L[s][1])
                    rs["dif_mu"].append(mh - ma); rs["dif_y"].append(y[s][0] - y[s][1]); rs["fl"].append(fl); rs["pos"].append(n_total / max(len(d), 1))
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
        ligas[div] = {"n": n_total, **{s: [round(float(np.mean(reg[s]["h"][-VENTANA_LIGA:])), 3), round(float(np.mean(reg[s]["a"][-VENTANA_LIGA:])), 3)] for s in STATS}}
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
        for mi, bi, yi in zip(mu, base, y):
            pm, pb = min(max(p_mas(mi, k, linea), 0.01), 0.99), min(max(p_mas(bi, kb, linea), 0.01), 0.99)
            o = 1.0 if yi > linea else 0.0
            ll_m += -(o * math.log(pm) + (1 - o) * math.log(1 - pm)); ll_b += -(o * math.log(pb) + (1 - o) * math.log(1 - pb))
            b = min(int(pm * 10), 9)
            c = cal.setdefault(b, [0, 0.0, 0.0]); c[0] += 1; c[1] += pm; c[2] += o
        n = len(y)
        ece = sum(c[0] * abs(c[1] / c[0] - c[2] / c[0]) for c in cal.values() if c[0] >= 30) / n
        meta[s] = {"n": n, "k": round(k, 4), "sd_dif": round(sd_dif, 3), "beta": round(beta, 3), "gamma": round(gamma, 3), "dif_media": round(float(dy.mean()), 3),
                   "mae_modelo": round(float(np.mean(np.abs(y - mu))), 3), "mae_liga": round(float(np.mean(np.abs(y - base))), 3), "linea": linea,
                   "ll_modelo": round(ll_m / n, 4), "ll_liga": round(ll_b / n, 4), "mejora_pct": round((1 - ll_m / ll_b) * 100, 2), "ece_pct": round(ece * 100, 2),
                   "sobre_pct": round(float((y > linea).mean()) * 100, 1),
                   "mejora_dif_pct": round((1 - float(np.var(dy - dmu) / np.var(dy))) * 100, 1), "ctx": ctx, "ctx_oos": ctx_oos}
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
                if me:   # calibración medida hacia adelante (ver construir)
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


def calidad():
    """Resumen de la prueba hacia adelante para mostrar en la página (más la validación de los mercados de goles, clave «_goles_val»)."""
    D = cargar() or {}
    out = {s: {"n": x["n"], "mejora": x["mejora_pct"], "ece": x["ece_pct"], "mae": x["mae_modelo"], "mae_liga": x["mae_liga"], "dif": x.get("mejora_dif_pct"), "linea": x["linea"],
               "vs_pinnacle": (x.get("vs_pinnacle") or {}).get("mejora_pct"), "ctx": x.get("ctx") or {}} for s, x in (D.get("meta") or {}).items()}
    val = cargar_json(os.path.join(BASE_DIR, "data", "validacion_goles.json"), por_defecto=None)
    if val:
        out["_goles_val"] = val
    return out
