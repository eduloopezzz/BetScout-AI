#!/usr/bin/env python3
"""
run.py — BetScout AI como script (para GitHub Actions o línea de comandos).

Lee el partido de la variable de entorno MATCH (o del primer argumento), corre el
agente (Gemini + herramientas multi-fuente + modelo Dixon-Coles) y escribe el
resultado en docs/last_run.json.

Uso local:
    GEMINI_API_KEY=xxx MATCH="Real Madrid vs Barcelona | league=ESP-La Liga" python run.py
"""
import os, sys, json
from datetime import datetime, timezone

import google.generativeai as genai
from sources import analyze_stats, fetch_url   # herramientas de datos

API_KEY = os.getenv("GEMINI_API_KEY")
if not API_KEY:
    sys.exit("Falta GEMINI_API_KEY (gratis en https://aistudio.google.com).")
genai.configure(api_key=API_KEY)
MODEL_NAME = "gemini-2.5-flash"

MATCH = os.getenv("MATCH") or (sys.argv[1] if len(sys.argv) > 1 else "")
if not MATCH:
    sys.exit('Indica el partido: MATCH="Real Madrid vs Barcelona" python run.py')

TOOLS = [analyze_stats, fetch_url]

SYSTEM = """Eres BetScout AI, analista de fútbol basado en datos. Das PROBABILIDADES,
nunca certezas, y eres honesto sobre la incertidumbre. NO eres un tipster.

Tienes dos herramientas:
- analyze_stats(home_team, away_team, league, season, neutral): cruza FBref + Understat
  (xG) y Club Elo (fuerza), calcula los goles esperados y corre el modelo Dixon-Coles.
  Devuelve las probabilidades (ya calculadas: NO las inventes tú) y la fiabilidad de los datos.
  IDs de liga: 'ESP-La Liga', 'ENG-Premier League', 'ITA-Serie A', 'GER-Bundesliga',
  'FRA-Ligue 1', 'INT-World Cup', 'INT-European Championship'. Pon neutral=true en torneos.
  season: '2526' para clubs 2025-26; el año para torneos de selecciones.
- fetch_url(url): para lo que los datos no dan: bajas, alineaciones probables, cuotas de mercado.

Método:
1. Identifica equipos, competición (elige el league correcto) y si el campo es neutral.
2. Llama a analyze_stats para obtener probabilidades y fiabilidad de datos.
3. Usa fetch_url en 1-2 fuentes para bajas/alineaciones y, si puedes, cuotas de mercado.
4. Ajusta el NIVEL DE CONFIANZA según la 'data_reliability' devuelta y las bajas:
   Alta solo si data_reliability=HIGH, sin bajas clave y coherente con el mercado;
   Baja si data_reliability=LOW o hay muchas incógnitas. No infles la confianza.

Responde SOLO con un JSON válido (sin markdown) con esta forma exacta:
{"match":"Local vs Visitante","competition":"","date":"","venue":"",
 "expected_goals":{"home":0,"away":0},
 "probabilities":{"home":0,"draw":0,"away":0,"over_2_5":0,"under_2_5":0,"btts_yes":0,"btts_no":0,"most_likely_score":"X-Y"},
 "edge_vs_market":null,
 "tactical_read":"2-3 frases","conclusion":"1-2 frases",
 "confidence":{"level":"Alta|Media|Baja","why":"..."},
 "findings":[{"claim":"","confidence":"HIGH|MEDIUM|LOW","source":"","human_review":false}],
 "sources":["..."]}
Copia expected_goals y probabilities TAL CUAL los devuelve analyze_stats. Marca
human_review=true en hallazgos de fuentes débiles (onces sin confirmar, rumores)."""


def main():
    model = genai.GenerativeModel(MODEL_NAME, system_instruction=SYSTEM, tools=TOOLS)
    chat = model.start_chat(enable_automatic_function_calling=True)
    resp = chat.send_message(
        f"Analiza este partido: {MATCH}. Sigue el método, usa analyze_stats para los "
        "números y termina devolviendo SOLO el JSON.")

    text = resp.text.strip().replace("```json", "").replace("```", "").strip()
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    data["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data["model"] = f"{MODEL_NAME} + Dixon-Coles (FBref/Understat/Club Elo)"
    data.setdefault("disclaimer",
        "Análisis probabilístico, no consejo de apuesta. El fútbol tiene varianza alta y "
        "ninguna predicción es garantía. Juega con responsabilidad. +18. jugarbien.es / 900 200 225.")

    os.makedirs("docs", exist_ok=True)
    with open("docs/last_run.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("OK -> docs/last_run.json")
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
