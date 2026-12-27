# AGENTS.md — Zippto Night Owl

## Project Goal
**Zippto Night Owl:** Determine whether late-night orders are making or losing money.

## Rules (Follow in Every Task)
1. **Never edit `data/raw`.** Treat `data/raw/` as strictly read-only.
2. **Night definition:** `00:00:00` to `03:59:59` IST. Everything else is day.
3. **Since launch definition:** Order time `>= 2026-09-28 00:00:00` IST.
4. **Cleaned delivered scope:** Answer on cleaned, delivered orders, unless a question explicitly asks about raw rows.
5. **No guessing:** Never guess a column meaning or business definition. Show the evidence and ask.
6. **Code-backed numbers only:** Every number in a report or dashboard must come from code in this repo.
7. **Phase AI log:** After each phase, append to `docs/ai_log.md`: what you did, assumptions, how to verify, and errors found.
8. **Review before commit & push:** After each phase, show the changed files, then commit and push once approved.
9. **Plan before coding:** Plan first and wait for approval before writing code.

## Repository Conventions
- **Environment:** Python 3.11 virtual environment in `.venv` with top-level packages pinned (`==`) in `requirements.txt`.
- **Git hygiene:** `.gitignore` excludes `data/raw/`, `.venv/`, `*.duckdb`, and `.streamlit/secrets.toml`, and must **not** exclude `sql/` or `data/processed/` Parquet files.
- **Git remote & branch:** `origin` is `https://github.com/shubhmhatre940/Zippto`, using the `main` branch. Never force push.
