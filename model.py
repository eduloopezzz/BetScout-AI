"""
model.py — Modelo de goles Dixon-Coles / Poisson bivariante.

Convierte fuerzas de ataque/defensa (o directamente xG esperado por equipo)
en una matriz de probabilidades de marcador, y de ahí deriva 1X2, Over/Under 2.5
y BTTS. Es el "cerebro estadístico" de BetScout AI: matemática pura, sin red,
totalmente testeable.

Uso rápido:
    from model import match_probabilities
    out = match_probabilities(lambda_home=1.55, lambda_away=1.05)
    print(out["one_x_two"], out["over_2_5"], out["btts_yes"])
"""

from math import exp, factorial
from typing import Dict, List


def _poisson(k: int, lam: float) -> float:
    return exp(-lam) * lam ** k / factorial(k)


def _tau(i: int, j: int, lam: float, mu: float, rho: float) -> float:
    """Ajuste Dixon-Coles para resultados de pocos goles (0-0,1-0,0-1,1-1).

    Corrige la sub/sobre-estimación del Poisson simple en marcadores bajos,
    que es justo donde se decide gran parte del fútbol.
    """
    if i == 0 and j == 0:
        return 1.0 - lam * mu * rho
    if i == 0 and j == 1:
        return 1.0 + lam * rho
    if i == 1 and j == 0:
        return 1.0 + mu * rho
    if i == 1 and j == 1:
        return 1.0 - rho
    return 1.0


def score_matrix(lambda_home: float, lambda_away: float,
                 rho: float = -0.05, max_goals: int = 10) -> List[List[float]]:
    """Matriz P(marcador) = filas goles local, columnas goles visitante."""
    m = [[0.0] * (max_goals + 1) for _ in range(max_goals + 1)]
    total = 0.0
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            p = (_poisson(i, lambda_home) * _poisson(j, lambda_away)
                 * _tau(i, j, lambda_home, lambda_away, rho))
            p = max(p, 0.0)
            m[i][j] = p
            total += p
    # renormalizar (el truncado y tau rompen ligeramente la suma=1)
    if total > 0:
        for i in range(max_goals + 1):
            for j in range(max_goals + 1):
                m[i][j] /= total
    return m


def match_probabilities(lambda_home: float, lambda_away: float,
                        rho: float = -0.05, max_goals: int = 10) -> Dict:
    """Devuelve todos los mercados a partir de los goles esperados de cada equipo."""
    m = score_matrix(lambda_home, lambda_away, rho, max_goals)

    home = draw = away = over = btts = 0.0
    best_score, best_p = (0, 0), 0.0

    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            p = m[i][j]
            if i > j:
                home += p
            elif i == j:
                draw += p
            else:
                away += p
            if i + j >= 3:
                over += p
            if i >= 1 and j >= 1:
                btts += p
            if p > best_p:
                best_p, best_score = p, (i, j)

    pct = lambda x: round(100 * x, 1)
    return {
        "lambda_home": round(lambda_home, 2),
        "lambda_away": round(lambda_away, 2),
        "one_x_two": {"home": pct(home), "draw": pct(draw), "away": pct(away)},
        "over_2_5": pct(over),
        "under_2_5": pct(1 - over),
        "btts_yes": pct(btts),
        "btts_no": pct(1 - btts),
        "most_likely_score": f"{best_score[0]}-{best_score[1]}",
        "most_likely_score_prob": pct(best_p),
    }


def implied_from_odds(odds_home: float, odds_draw: float, odds_away: float) -> Dict:
    """Probabilidades implícitas del mercado, quitando el margen (overround)."""
    raw = [1 / odds_home, 1 / odds_draw, 1 / odds_away]
    s = sum(raw)
    return {
        "overround_pct": round((s - 1) * 100, 1),
        "home": round(100 * raw[0] / s, 1),
        "draw": round(100 * raw[1] / s, 1),
        "away": round(100 * raw[2] / s, 1),
    }


def edge_vs_market(model_probs: Dict, market_odds: Dict) -> Dict:
    """Compara modelo vs mercado y marca dónde (si es que hay) valor."""
    mk = implied_from_odds(market_odds["home"], market_odds["draw"], market_odds["away"])
    out = {}
    for k in ("home", "draw", "away"):
        model_p = model_probs["one_x_two"][k]
        out[k] = {
            "model_pct": model_p,
            "market_pct": mk[k],
            "edge_pts": round(model_p - mk[k], 1),  # positivo = el modelo ve más valor
        }
    out["_note"] = "edge_pts > ~4 sugiere revisar si hay valor; nunca es garantía."
    return out


if __name__ == "__main__":
    # Demo: local claramente superior (1.55 goles esperados) vs visitante (1.05)
    r = match_probabilities(1.55, 1.05)
    print("1X2:", r["one_x_two"])
    print("Over 2.5:", r["over_2_5"], "| Under 2.5:", r["under_2_5"])
    print("BTTS sí:", r["btts_yes"], "| no:", r["btts_no"])
    print("Marcador más probable:", r["most_likely_score"], f"({r['most_likely_score_prob']}%)")
    print("\nVs mercado (cuotas 1.95 / 3.50 / 4.20):")
    print(edge_vs_market(r, {"home": 1.95, "draw": 3.50, "away": 4.20}))
