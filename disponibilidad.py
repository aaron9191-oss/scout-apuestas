"""
disponibilidad.py
-----------------
Bajas, sanciones y alineaciones, con fuentes públicas SIN clave:

- Fantasy Premier League (fantasy.premierleague.com): lesiones, sanciones y % de jugar de TODOS los jugadores de la Premier League.
  Cada baja se pondera por cuánto juega ese jugador (titular habitual pesa más que un suplente).
- ESPN (summary del partido): once inicial y formación cuando el club ya los confirmó (aprox. 1 h antes del partido).
  La rotación se mide comparando ese once con el del partido anterior del club.

Limitaciones (honestas): FPL solo cubre la Premier League; ESPN no entrega árbitro asignado en fútbol. Para otras ligas o para
árbitros haría falta una API con clave (API-Football, etc.). Si una fuente falla, simplemente no se muestra: nunca se inventa.
"""
import re
import unicodedata

import requests

FPL_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"
UA = {"User-Agent": "Mozilla/5.0 (compatible; scout-valor/1.0)"}
ALIAS = {"spurs": "tottenham hotspur", "man city": "manchester city", "man utd": "manchester united", "nott'm forest": "nottingham forest",
         "wolves": "wolverhampton wanderers", "newcastle": "newcastle united", "west ham": "west ham united", "leeds": "leeds united",
         "brighton": "brighton hove albion", "leicester": "leicester city", "ipswich": "ipswich town", "luton": "luton town",
         "sheffield utd": "sheffield united", "sunderland": "sunderland", "burnley": "burnley"}
RUIDO = {"fc", "afc", "cf", "the", "and", "&"}
PESO_PTS = 2.0       # puntos de Context Score por cada "baja ponderada completa"
TOPE_BAJAS = 10.0
PTS_ROTACION = 0.5   # por cambio por encima de 3 respecto al once anterior
TOPE_ROTACION = 3.0


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return s.replace("'", "").strip()


def _toks(s):
    return {t for t in re.findall(r"[a-z0-9]+", _norm(s)) if t not in RUIDO and len(t) > 1}


def _sim(a, b):
    if not a or not b:
        return 0.0
    i = len(a & b)
    return i / min(len(a), len(b)) if i else 0.0


class Disponibilidad:
    def __init__(self, log=None):
        self.log = log
        self._fpl = None
        self._intentado = False

    # ------------------------------------------------------------------ FPL (Premier League)
    def _cargar_fpl(self):
        if self._intentado:
            return self._fpl
        self._intentado = True
        try:
            r = requests.get(FPL_URL, headers=UA, timeout=25)
            r.raise_for_status()
            d = r.json()
        except Exception as e:  # noqa: BLE001
            if self.log:
                self.log.warning("FPL no disponible (%s); se omiten las bajas de la Premier League", e)
            return None
        gws = max(1, sum(1 for ev in d.get("events", []) if ev.get("finished")))
        equipos = {}
        for t in d.get("teams", []):
            nombre = ALIAS.get(_norm(t["name"]), t["name"])
            equipos[t["id"]] = {"toks": _toks(nombre), "nombre": t["name"], "bajas": [], "tarj": []}
        pos = {1: "POR", 2: "DEF", 3: "MED", 4: "DEL"}
        por_equipo = {}
        for p in d.get("elements", []):
            por_equipo.setdefault(p["team"], []).append(p)
        for tid, jugadores in por_equipo.items():
            if tid not in equipos:
                continue
            top_pts = sorted(jugadores, key=lambda x: -x.get("total_points", 0))[:3]
            top_ids = {x["id"] for x in top_pts}
            for p in jugadores:
                st = p.get("status")
                yc, rc_, mins = int(p.get("yellow_cards") or 0), int(p.get("red_cards") or 0), int(p.get("minutes") or 0)
                if mins >= 270 and st in ("a", "d") and (yc >= 3 or rc_ >= 1):
                    equipos[tid]["tarj"].append({"n": p.get("web_name"), "yc": yc, "rc": rc_, "min": mins,
                                                 "cerca": yc in (4, 9, 14)})
                if st not in ("i", "s", "d"):
                    continue  # a: disponible; u/n: fuera de la plantilla (traspasos, cesiones)
                ch = p.get("chance_of_playing_next_round")
                if st == "d":
                    grav = {0: 1.0, 25: 0.75, 50: 0.5, 75: 0.25}.get(ch, 0.4 if ch is None else max(0.0, (100 - ch) / 100))
                else:
                    grav = 1.0
                inic = (p.get("starts") if p.get("starts") is not None else (p.get("minutes", 0) / 90.0)) / gws
                peso = 1.0 if inic >= 0.7 else (0.7 if inic >= 0.45 else (0.35 if inic >= 0.2 else 0.1))
                if p["id"] in top_ids:
                    peso = min(1.3, peso * 1.3)
                if peso * grav <= 0.05:
                    continue
                equipos[tid]["bajas"].append({
                    "n": p.get("web_name"), "p": pos.get(p.get("element_type"), "?"), "s": "sanción" if st == "s" else ("lesión" if st == "i" else "duda"),
                    "c": ch, "t": str(p.get("news") or "")[:110], "w": round(peso * grav, 2)})
        for e in equipos.values():
            e["bajas"].sort(key=lambda b: -b["w"])
        self._fpl = list(equipos.values())
        if self.log:
            self.log.info("FPL: %d equipos, %d bajas ponderadas", len(self._fpl), sum(len(e["bajas"]) for e in self._fpl))
        return self._fpl

    def tarjetas_equipo(self, nombre, liga_codigo):
        """Jugadores con muchas tarjetas (solo Premier League, fuente FPL). 'cerca' = a una amarilla del umbral típico de sanción (5/10/15)."""
        if liga_codigo != "eng.1":
            return None
        fpl = self._cargar_fpl()
        if not fpl:
            return None
        t = _toks(ALIAS.get(_norm(nombre), nombre))
        mejor, val = None, 0.0
        for e in fpl:
            s = _sim(t, e["toks"])
            if s > val:
                mejor, val = e, s
        if mejor is None or val < 0.5:
            return None
        return sorted(mejor["tarj"], key=lambda x: (-int(x["cerca"]), -x["yc"], -x["rc"]))[:5]

    def bajas_equipo(self, nombre, liga_codigo):
        """Bajas del equipo (solo Premier League). Devuelve {'lista': [...], 'pts': float} o None si no hay fuente para este equipo."""
        if liga_codigo != "eng.1":
            return None
        fpl = self._cargar_fpl()
        if not fpl:
            return None
        t = _toks(ALIAS.get(_norm(nombre), nombre))
        mejor, val = None, 0.0
        for e in fpl:
            s = _sim(t, e["toks"])
            if s > val:
                mejor, val = e, s
        if mejor is None or val < 0.5:
            return None
        total = sum(b["w"] for b in mejor["bajas"])
        return {"lista": mejor["bajas"][:6], "n": len(mejor["bajas"]), "pts": round(-min(TOPE_BAJAS, PESO_PTS * total), 1)}


def pts_rotacion(cambios):
    if cambios is None:
        return 0.0
    return round(-min(TOPE_ROTACION, PTS_ROTACION * max(0, cambios - 3)), 1)
