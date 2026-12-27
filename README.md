# Zippto Night Owl

## Project Goal
Determine whether Zippto's late-night orders (**Night:** `00:00:00` to `03:59:59` IST; **Since launch:** `>= 2026-09-28 00:00:00` IST) are making or losing money, using reproducible SQL/Python pipelines and an interactive dashboard.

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
4. Run verification tests (once added):
   ```powershell
   .\.venv\Scripts\pytest.exe
   ```

See `AGENTS.md` for project rules and `docs/ai_log.md` for the phase-by-phase engineering log.
