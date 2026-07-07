"""
sources.py — Capa de datos multi-fuente de BetScout AI.

Reúne xG/xGA y fuerza de equipo de fuentes reputadas y las CRUZA entre sí: si
coinciden, sube la fiabilidad; si discrepan o alguna no cubre la competición,
la baja. Todo con la librería `soccerdata` (caché local incluida).

Fuentes y cobertura
-------------------
  FBref (datos de StatsBomb)  xG/xGA · Big-5 ligas + Champions/Mundial/Euro   [estándar de oro]
  Understat                   xG/xGA · solo Big-5 ligas de clubs              [pioneros del xG]
  Club Elo                    fuerza (Elo) · solo clubs                       [contraste/ensemble]

Principio de diseño: NINGUNA función lanza excepción hacia arriba. Si una fuente
falla o no cubre la competición, se omite y se refleja en la fiabilidad. Así el
agente nunca se rompe: degrada con elegancia y lo dice.

IDs de liga (soccerdata): "ESP-La Liga", "ENG-Premier League", "ITA-Serie A",
"GER-Bundesliga", "FRA-Ligue 1", "INT-World Cup", "INT-European Championship".
"""
from __future__ import annotations
from typing import Optional
import statistics


# --------------------------------------------------------------------- utilidades
def _flat_cols(df):
    """Aplana columnas MultiIndex a strings minúsculos tipo 'expected_xg'."""
    import pandas as pd
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = ["_".join(str(x) for x in tup if str(x) != "").lower()
                      for tup in df.columns]
    else:
        df = df.copy()
        df.columns = [str(c).lower() for c in df.columns]
    return df


def _pick(cols, *musts, avoid=()):
    """Primera columna que contiene TODOS los 'musts' y ninguno de 'avoid'."""
    for c in cols:
        if all(m in c for m in musts) and not any(a in c for a in avoid):
            return c
    return None


def _team_rows(df, team):
    """Filtra filas cuyo índice/columna de equipo contenga 'team' (case-insensitive)."""
    t = team.strip().lower()
    # el nombre de equipo suele estar en el índice
    idx = df.index.to_frame().astype(str).apply(lambda r: " ".join(r).lower(), axis=1)
    mask = idx.str.contains(t, regex=False)
    return df[mask.values]


# --------------------------------------------------------------------- FBref
def fbref_xg(team: str, league: str, season: str) -> dict:
    """xG a favor y en contra por partido desde FBref (datos StatsBomb).
    Cubre Big-5 + Champions/Mundial/Euro."""
    try:
        import soccerdata as sd
        fb = sd.FBref(leagues=league, seasons=season)
        for_ = _flat_cols(fb.read_team_season_stats("standard"))
        ag = _flat_cols(fb.read_team_season_stats("standard", opponent_stats=True))

        xg_col = _pick(for_.columns, "xg", avoid=("xga", "np", "/", "per"))
        mp_col = _pick(for_.columns, "mp") or _pick(for_.columns, "games") or _pick(for_.columns, "playing", "min")
        xga_col = _pick(ag.columns, "xg", avoid=("xga", "np", "/", "per"))
        if not (xg_col and mp_col and xga_col):
            return {"source": "FBref", "error": "columnas xG no encontradas"}

        rf, ra = _team_rows(for_, team), _team_rows(ag, team)
        if rf.empty:
            teams = _flat_cols(fb.read_team_season_stats("standard")).index.get_level_values(-1).tolist()
            return {"source": "FBref", "error": f"'{team}' no encontrado", "available": teams[:40]}

        mp = float(rf.iloc[0][mp_col]) or 1.0
        return {"source": "FBref",
                "xg_for": round(float(rf.iloc[0][xg_col]) / mp, 2),
                "xg_against": round(float(ra.iloc[0][xga_col]) / mp, 2),
                "matches": int(mp)}
    except Exception as e:
        return {"source": "FBref", "error": f"{e.__class__.__name__}: {e}"}


# --------------------------------------------------------------------- Understat
def understat_xg(team: str, league: str, season: str, last_n: int = 8) -> dict:
    """xG a favor/en contra (media de los últimos N partidos) desde Understat.
    Solo Big-5 ligas de clubs; para selecciones devolverá error (esperado)."""
    try:
        import soccerdata as sd
        us = sd.Understat(leagues=league, seasons=season)
        df = _flat_cols(us.read_team_match_stats())
        rows = _team_rows(df, team)
        if rows.empty:
            return {"source": "Understat", "error": f"'{team}' no encontrado / liga no cubierta"}
        rows = rows.tail(last_n)
        xgf = _pick(rows.columns, "xg", avoid=("xga", "against", "np"))
        xga = _pick(rows.columns, "xga") or _pick(rows.columns, "xg", "against")
        if not (xgf and xga):
            return {"source": "Understat", "error": "columnas xG no encontradas"}
        return {"source": "Understat",
                "xg_for": round(float(rows[xgf].astype(float).mean()), 2),
                "xg_against": round(float(rows[xga].astype(float).mean()), 2),
                "matches": int(len(rows))}
    except Exception as e:
        return {"source": "Understat", "error": f"{e.__class__.__name__}: {e}"}


# --------------------------------------------------------------------- Club Elo
def club_elo(team: str) -> dict:
    """Rating Elo actual del equipo (Club Elo). Solo clubs; sin clave, muy fiable."""
    try:
        import soccerdata as sd
        hist = sd.ClubElo().read_team_history(team)
        if hist is None or hist.empty:
            return {"source": "ClubElo", "error": f"'{team}' no encontrado"}
        col = _pick([c.lower() for c in hist.columns], "elo") or "elo"
        hist2 = _flat_cols(hist)
        elo = float(hist2.iloc[-1][_pick(hist2.columns, "elo") or col])
        return {"source": "ClubElo", "elo": round(elo, 1)}
    except Exception as e:
        return {"source": "ClubElo", "error": f"{e.__class__.__name__}: {e}"}


# --------------------------------------------------------------------- agregación
def get_team_profile(team: str, league: str = "ESP-La Liga", season: str = "2526") -> dict:
    """Perfil agregado de un equipo cruzando fuentes.

    Devuelve xG a favor/en contra (media de las fuentes que aportaron dato),
    el desglose por fuente, el Elo si aplica, y una fiabilidad HIGH/MEDIUM/LOW
    según cuántas fuentes coincidieron.
    """
    fb = fbref_xg(team, league, season)
    us = understat_xg(team, league, season)
    elo = club_elo(team)

    xgf_vals = [s["xg_for"] for s in (fb, us) if "xg_for" in s]
    xga_vals = [s["xg_against"] for s in (fb, us) if "xg_against" in s]
    used = [s["source"] for s in (fb, us) if "xg_for" in s]

    if not xgf_vals:
        reliability, note = "LOW", "Ninguna fuente de xG cubrió esta competición; usa fetch_url o el CSV."
        xgf = xga = None
    else:
        xgf = round(statistics.mean(xgf_vals), 2)
        xga = round(statistics.mean(xga_vals), 2)
        if len(xgf_vals) >= 2:
            spread = abs(xgf_vals[0] - xgf_vals[1])
            reliability = "HIGH" if spread <= 0.30 else "MEDIUM"
            note = f"{len(used)} fuentes; discrepancia xG {round(spread,2)}."
        else:
            reliability, note = "MEDIUM", "Solo una fuente de xG disponible."

    return {
        "team": team,
        "xg_for": xgf, "xg_against": xga,
        "elo": elo.get("elo"),
        "sources_used": used,
        "reliability": reliability,
        "note": note,
        "breakdown": {"fbref": fb, "understat": us, "club_elo": elo},
    }


# --------------------------------------------------- goles esperados (ensemble)
def expected_goals(home: dict, away: dict, neutral: bool = False) -> tuple[float, float]:
    """Combina el ataque de un equipo con la defensa del rival (xG) y ajusta
    ligeramente por diferencia de Elo cuando ambos la tienen. Devuelve (λ_local, λ_visitante)."""
    LIGA_MEDIA = 1.35  # xG medio por equipo y partido en las grandes ligas
    ha = 1.0 if neutral else 1.10

    lh = (home.get("xg_for") or LIGA_MEDIA) * ((away.get("xg_against") or LIGA_MEDIA) / LIGA_MEDIA) * ha
    la = (away.get("xg_for") or LIGA_MEDIA) * ((home.get("xg_against") or LIGA_MEDIA) / LIGA_MEDIA)

    eh, ea = home.get("elo"), away.get("elo")
    if eh and ea:
        # cada ~100 puntos de Elo ≈ ~8% de ajuste multiplicativo, suave y acotado
        adj = max(0.85, min(1.15, 1 + (eh - ea) / 1000.0))
        lh *= adj
        la /= adj

    return round(min(max(lh, 0.2), 4.0), 2), round(min(max(la, 0.2), 4.0), 2)


# ----------------------------------------------------- contexto cualitativo (web)
def fetch_url(url: str) -> str:
    """Descarga una página pública y devuelve su texto (recortado a 6000 chars).
    Úsala para lo que las fuentes de datos no dan: bajas, alineaciones probables,
    cuotas de mercado o competiciones no cubiertas por FBref/Understat."""
    try:
        import requests
        from bs4 import BeautifulSoup
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        for t in soup(["script", "style", "nav", "footer"]):
            t.extract()
        return " ".join(soup.get_text(" ").split())[:6000]
    except Exception as e:
        return f"ERROR fetch {url}: {e}"


# ------------------------------------------- herramienta de alto nivel (una llamada)
def analyze_stats(home_team: str, away_team: str,
                  league: str = "ESP-La Liga", season: str = "2526",
                  neutral: bool = False) -> dict:
    """Análisis estadístico completo de un partido en UNA llamada.

    Cruza FBref + Understat + Club Elo para cada equipo, combina xG y Elo en los
    goles esperados (ensemble) y corre el modelo Dixon-Coles. Devuelve las
    probabilidades (1X2, Over/Under 2.5, BTTS, marcador) junto con el desglose
    por fuente y la fiabilidad de los datos. Los porcentajes salen del modelo.

    league: ID soccerdata (p.ej. 'ESP-La Liga', 'ENG-Premier League', 'INT-World Cup').
    season: '2526' para 2025-26 de clubs; el año para torneos de selecciones.
    neutral: True en campo neutral (torneos), quita la ventaja de local.
    """
    from model import match_probabilities

    home = get_team_profile(home_team, league, season)
    away = get_team_profile(away_team, league, season)
    lh, la = expected_goals(home, away, neutral)
    m = match_probabilities(lh, la)
    probs = {  # formato plano, igual que el dashboard y el JSON final
        "home": m["one_x_two"]["home"], "draw": m["one_x_two"]["draw"],
        "away": m["one_x_two"]["away"], "over_2_5": m["over_2_5"],
        "under_2_5": m["under_2_5"], "btts_yes": m["btts_yes"],
        "btts_no": m["btts_no"], "most_likely_score": m["most_likely_score"],
    }

    order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    data_reliability = min([home["reliability"], away["reliability"]], key=lambda r: order[r])

    return {
        "home_profile": home, "away_profile": away,
        "expected_goals": {"home": lh, "away": la},
        "probabilities": probs,
        "data_reliability": data_reliability,
        "sources_note": "xG cruzado de FBref + Understat; fuerza de Club Elo. "
                        "Fiabilidad = la menor de los dos equipos.",
    }
