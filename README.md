# Zippto Night Owl

## Project Goal
Determine whether Zippto's late-night orders (**Night:** `00:00:00` to `03:59:59` IST; **Since launch:** `>= 2026-09-28 00:00:00` IST) are making or losing money, using reproducible SQL/Python pipelines and an interactive dashboard.

**Live Streamlit Dashboard:** https://shubhmhatre940-zippto-appstreamlit-app-bcqnyu.streamlit.app/

## Repository Layout
- `data/raw/` — Read-only raw source data (gitignored; never edited).
- `data/processed/` — Cleaned datasets (Parquet files tracked in Git).
- `sql/` — DuckDB SQL queries and transformations.
- `src/` — Python data cleaning, modeling, and metrics modules.
- `app/` — Streamlit dashboard application.
- `tests/` — Automated `pytest` verification suite.
- `docs/` — Project documentation and phase log (`docs/ai_log.md`).
- `outputs/` — Generated tables, charts, and reports.

## Setup
1. Place the raw dataset files inside `data/raw/` (do not modify them).
2. Create a Python 3.11 virtual environment in `.venv`:
   ```powershell
   uv venv .venv --python 3.11
   ```
   *(Or with standard Python 3.11: `py -3.11 -m venv .venv`)*
3. Activate `.venv` and install pinned dependencies:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   *(Or with `uv`: `uv pip install --python .venv\Scripts\python.exe -r requirements.txt`)*
4. Run the full verification test suite:
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   ```

## Running the Interactive Dashboard
**Live App:** https://shubhmhatre940-zippto-appstreamlit-app-bcqnyu.streamlit.app/

The Streamlit dashboard runs exclusively from `data/processed/` and `outputs/` (**zero `data/raw/` dependency**).

### Local Launch
```powershell
.\.venv\Scripts\streamlit.exe run app/streamlit_app.py
```
Then open `http://localhost:8501` in your browser.

### Streamlit Community Cloud Deployment
1. Go to [share.streamlit.io](https://share.streamlit.io) and connect repository `shubhmhatre940/Zippto`.
2. Set **Branch** to `main`, **Main file path** to `app/streamlit_app.py`, and **Python version** (Advanced settings) to `3.11`.
3. Deploy — no secrets and no `data/raw/` files are required (`requirements.txt`, `.streamlit/config.toml`, `data/processed/`, `outputs/`, and `sql/` are all tracked in Git).

See `AGENTS.md` for project rules and `docs/ai_log.md` for the phase-by-phase engineering log.
