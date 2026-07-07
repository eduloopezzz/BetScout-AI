# ⚽ BetScout AI — Football Match Intelligence Agent

**Agentic football prediction system**
Combina un **modelo estadístico Dixon-Coles** con un **agente ReAct** sobre **Gemini 2.5-flash**
para producir predicciones de partidos honestas: probabilidades, nunca certezas. No es un tipster.

> **Pregunta que responde:** dado un partido, ¿cuáles son las probabilidades reales de 1X2,
> Over/Under 2.5 y BTTS, qué dice la lectura táctica y con cuánta confianza — contrastado con el mercado?

---

## Live Dashboard

**https://<tu-usuario>.github.io/betscout-ai/**

El dashboard muestra la última ejecución del agente: probabilidades, goles esperados, modelo vs
mercado, lectura táctica, conclusión, nivel de confianza y hallazgos con puntuación y *flag* de
revisión humana. **El navegador no llama a ninguna API** — solo lee `docs/last_run.json`.

---

## AI Tools Used

| Herramienta | Para qué |
| --- | --- |
| **Google Gemini 2.5-flash** | Modelo de razonamiento del bucle ReAct (investigación + redacción) |
| **Google AI Studio** | Obtener la API key **gratuita** de Gemini |
| **Google Colab** | Entorno de ejecución del notebook |
| **soccerdata** | Acceso unificado a FBref, Understat y Club Elo (con caché) |
| **FBref · Understat · Club Elo** | Fuentes de datos reputadas: xG/xGA y fuerza de equipo |
| **Dixon-Coles (propio)** | Modelo de goles que calcula las probabilidades (no las inventa el LLM) |
| **Claude (Anthropic)** | Pair programming — diseño de arquitectura, prompt y dashboard |

---

## Qué lo hace más completo que un agente solo-LLM

La diferencia clave: **las probabilidades no las inventa el modelo de lenguaje**. Gemini elige la
competición y llama a `analyze_stats`, que **cruza varias fuentes de datos reputadas**, combina xG y
Elo en los goles esperados (ensemble) y corre un modelo **Dixon-Coles** (Poisson bivariante con
corrección para marcadores bajos). El LLM hace lo que hace bien —elegir fuentes, leer bajas y cuotas,
redactar— y el modelo hace los números.

## Fuentes de datos (cruzadas)

`analyze_stats` no depende de una sola web: consulta varias y las **contrasta**. Si coinciden, la
fiabilidad sube; si discrepan o alguna no cubre la competición, baja — y eso se refleja en el nivel
de confianza del informe.

| Fuente | Aporta | Cobertura | Reputación |
| --- | --- | --- | --- |
| **FBref** (datos de StatsBomb) | xG / xGA | Big-5 ligas + Champions/**Mundial**/Euro | Estándar de oro en métricas avanzadas |
| **Understat** | xG / xGA | Solo Big-5 ligas de clubs | Pioneros del xG |
| **Club Elo** | Fuerza de equipo (Elo) | Solo clubs | Referencia histórica de rating |

Acceso vía la librería **`soccerdata`** (con caché local). Para lo que los datos no dan —bajas,
alineaciones probables, cuotas de mercado o competiciones no cubiertas— el agente usa `fetch_url`.

> **Nota honesta:** son *scrapers* de webs públicas reputadas. Ocasionalmente una fuente puede fallar
> o cambiar de formato; por eso el agente **cruza varias y degrada con elegancia** en vez de romperse.
> En **selecciones/Mundial**, el xG solo llega vía FBref (Understat y Club Elo son de clubs), así que
> la confianza baja y se apoya más en `fetch_url` — el agente lo dice.

---

## Architecture

```
┌───────────────────────────── Google Colab ─────────────────────────────┐
│  betscout_ai_agent.ipynb                                                │
│                                                                         │
│   ┌──────────────┐      ┌──────────────────────────┐                    │
│   │  ReAct Agent │ ───▶ │   Gemini 2.5-flash        │                   │
│   │  (Python)    │ ◀─── │ (Automatic Func. Calling) │                   │
│   └──────┬───────┘      └──────────────────────────┘                    │
│          │                                                              │
│   ┌──────▼─────────────────────────────────────────────┐               │
│   │            Tool Registry                             │              │
│   │  ┌───────────────────────────┐  ┌────────────────┐  │              │
│   │  │ analyze_stats             │  │ fetch_url      │  │              │
│   │  │ FBref+Understat+ClubElo   │  │ (bajas, cuotas)│  │              │
│   │  │  → ensemble → Dixon-Coles │  └────────────────┘  │              │
│   │  └──────────────┬────────────┘                      │              │
│   └──────────────────┼─────────────────────────────────┘              │
│                                    ┌──────────▼─────────┐               │
│                                    │  last_run.json     │               │
│                                    └──────────┬─────────┘               │
└───────────────────────────────────────────────┼─────────────────────────┘
                                        git push docs/
                                                ▼
                        ┌───────────────────────────────┐
                        │   GitHub Pages (docs/)         │
                        │   index.html  +  last_run.json │  ← sin llamadas a API
                        └───────────────────────────────┘
```

**Qué corre dónde**
- **Python (Colab):** lógica del agente, herramientas, llamada a Gemini, cálculo Dixon-Coles, JSON.
- **Repo:** código + salida pre-computada (`docs/last_run.json`).
- **Navegador (Pages):** solo descarga y pinta el JSON. Sin coste, sin clave expuesta.

---

## Estructura

```
betscout-ai/
├─ betscout_ai_agent.ipynb   # el agente (Colab)
├─ model.py                  # Dixon-Coles como módulo reutilizable/testeable
├─ data/
│  └─ sample_matches.csv     # xG/xGA y forma de ejemplo
├─ docs/
│  ├─ index.html             # dashboard de GitHub Pages
│  └─ last_run.json          # última ejecución (ejemplo incluido)
└─ .gitignore
```

---

## Requisitos

- Python 3.10+
- Cuenta de Google Colab (gratis) o Jupyter local
- **API key de Gemini (gratis)** en https://aistudio.google.com

### Dependencias

```
pip install -r requirements.txt
```

(google-generativeai, soccerdata, pandas, lxml, beautifulsoup4, requests). En Colab y en
GitHub Actions se instalan automáticamente.

---

## Cómo ejecutarlo

### Opción A — Un clic desde GitHub (recomendado)

Escribes el partido en GitHub y el agente hace todo lo demás. Sin Colab, sin instalar nada,
gratis, y sin exponer la clave.

**Preparación (una sola vez):**
1. Consigue tu API key gratis en https://aistudio.google.com → "Get API key".
2. En tu repo: **Settings → Secrets and variables → Actions → New repository secret**.
   Nombre: `GEMINI_API_KEY` · Valor: tu clave. (Queda oculta y segura.)
3. En **Settings → Pages**, activa GitHub Pages sirviendo la carpeta `/docs`.

**Cada vez que quieras un análisis:**
1. Ve a la pestaña **Actions** → *Analizar partido (BetScout AI)*.
2. Pulsa **Run workflow**, **escribe el partido** en la casilla y confirma.
3. En ~1 minuto el agente investiga, calcula y **actualiza el dashboard solo**.
   Abre tu página de Pages y ahí está el informe completo.

### Opción B — Notebook en Google Colab

1. Consigue la API key gratis (arriba).
2. Abre `betscout_ai_agent.ipynb` en Colab.
3. Guarda la clave en Colab Secrets (icono de llave): nombre `GEMINI_API_KEY`.
4. **Runtime → Run all.** Genera el análisis (~30–60 s) y descarga `output/last_run.json`.
5. Copia ese archivo a `docs/last_run.json`, `git push`, y el dashboard se actualiza.

### Opción C — Línea de comandos

```bash
GEMINI_API_KEY=xxxx MATCH="España vs Bélgica" python run.py
```

Probar solo el modelo (sin clave, solo matemática):

```bash
python model.py
```

---

## API Keys Required

| Clave | Dónde | Coste |
| --- | --- | --- |
| `GEMINI_API_KEY` | https://aistudio.google.com → Get API key | **Gratis (free tier)** |

**Nunca subas claves al repo.** Usa Colab Secrets o un `.env` (incluido en `.gitignore`).

---

## Salida esperada (`last_run.json`)

```jsonc
{
  "match": "España vs Bélgica",
  "competition": "Mundial 2026 · Cuartos de final",
  "expected_goals": { "home": 1.5, "away": 1.0 },
  "probabilities": { "home": 48.2, "draw": 27.2, "away": 24.6,
                     "over_2_5": 45.6, "btts_yes": 49.7, "most_likely_score": "1-1" },
  "edge_vs_market": { "home": {"model_pct":48.2,"market_pct":49.9,"edge_pts":-1.7}, ... },
  "tactical_read": "...", "conclusion": "...",
  "confidence": { "level": "Media", "why": "..." },
  "findings": [ { "claim":"...", "confidence":"HIGH", "source":"...", "human_review": false } ],
  "sources": [ "..." ]
}
```

**Cómo leer el dashboard**
- **Probabilidades 1X2 / O-U / BTTS** — del modelo Dixon-Coles, no del LLM.
- **Modelo vs Mercado** — `edge_pts` positivo = el modelo ve más valor que la casa; > ~4 pts merece revisión. Nunca es garantía.
- **Confianza Alta/Media/Baja** — según calidad y tamaño de muestra de los datos.
- **Revisión humana** — hallazgos de fuentes débiles (onces sin confirmar, rumores) van marcados.

---

## Known Limitations

| Limitación | Impacto |
| --- | --- |
| **Scrapers de datos** | FBref/Understat/Club Elo son webs públicas; si una falla o cambia, el agente cruza las demás y baja la fiabilidad (no se rompe) |
| **FBref necesita Chrome** | El lector de FBref usa un navegador headless; el workflow instala Chrome automáticamente (en Colab ya está) |
| **xG de selecciones** | En Mundial/Euro solo FBref da xG (Understat/Club Elo son de clubs); la confianza baja y se apoya en `fetch_url` |
| **Onces sin confirmar** | Bajas/alineaciones hasta el acta oficial → hallazgos marcados para revisión humana |
| **Cuotas en tiempo real** | El mercado se mueve; la comparación es del momento de la ejecución |
| **Dashboard estático** | Muestra la última ejecución pre-computada; no llama al agente en vivo |
| **Rate limiting** | FBref limita peticiones; `soccerdata` cachea y espera, pero conviene no abusar |
| **Sin memoria** | Cada ejecución es independiente |

---

## Roadmap (para hacerlo aún más complejo)

- Calibrar fuerzas ataque/defensa por máxima verosimilitud con decaimiento temporal.
- **Ensemble**: mezclar Dixon-Coles + Elo + probabilidad implícita del mercado.
- Modelar **prórroga y penaltis** en eliminatorias (pase de ronda, no solo 90').
- Guardar histórico y medir el acierto con **Brier score** (calibración real).
- Penalizar λ por bajas de jugadores decisivos (xG por jugador).

---

## Aviso

BetScout AI ofrece análisis probabilístico, **no consejos de apuesta**. El fútbol tiene varianza
alta y ninguna predicción es garantía. Juega con responsabilidad. Solo **+18**.
España: **jugarbien.es** · **900 200 225**.

*Powered by Google Gemini 2.5-flash · Modelo Dixon-Coles propio*
