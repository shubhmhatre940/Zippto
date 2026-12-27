# AI Engineering Log — Zippto Night Owl

## Phase 0: Project Setup (2026-12-27)

### What We Did
- Inspected the existing workspace and confirmed `data/raw/` already contains 9 source files (`orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_sheet.json`, `cost_rider_by_hour.csv`, `README.md`, `questions.md`); left `data/raw/` completely untouched.
- Initialized Git on branch `main` and configured remote `origin` as `https://github.com/shubhmhatre940/Zippto`; confirmed `origin` had no existing commits or branches via `git ls-remote`.
- Saved the project goal and all 9 working rules in `AGENTS.md`.
- Created project directories `data/processed`, `sql`, `src`, `app`, `tests`, `docs`, and `outputs` (adding `.gitkeep` placeholders to empty tracked folders; never touching `data/raw`).
- Created `.gitignore` excluding `data/raw/`, `.venv/`, `*.duckdb`, `*.duckdb.wal`, `*.duckdb.tmp`, `.streamlit/secrets.toml`, and Python/OS caches, while leaving `sql/` and `data/processed/` Parquet files unignored.
- Installed CPython `3.11.16` via `uv`, created `.venv` with seed packages (`pip`, `setuptools`, `wheel`), and installed `duckdb`, `pandas`, `pyarrow`, `numpy`, `scipy`, `statsmodels`, `streamlit`, `plotly`, and `pytest`.
- Created `requirements.txt` listing only the 9 top-level packages pinned with `==` to their installed versions.
- Created a short root `README.md` with the project goal, layout, and setup steps.

### Assumptions
- Empty tracked directories (`data/processed`, `sql`, `src`, `app`, `tests`, `outputs`) use `.gitkeep` files so Git tracks the repository layout before code and Parquet outputs are added.
- Because `origin` is currently empty, pushing `main` will initialize the remote branch without needing merges or force pushes.
- `requirements.txt` pins only the 9 top-level packages as requested; transitive dependencies resolve during installation.

### How to Verify
1. Verify Python 3.11 and package imports:
   ```powershell
   .\.venv\Scripts\python.exe -c "import sys, importlib.metadata as m; print(sys.version); pkgs=['duckdb','pandas','pyarrow','numpy','scipy','statsmodels','streamlit','plotly','pytest']; [__import__(p) for p in pkgs]; print('\n'.join(f'{p}=={m.version(p)}' for p in pkgs))"
   ```
2. Verify `.gitignore` rules:
   ```powershell
   git check-ignore -v data/raw data/raw/orders.csv .venv sample.duckdb .streamlit/secrets.toml sql/query.sql data/processed/orders.parquet
   ```
3. Verify Git remote, branch, and clean staging (no files from `data/raw/`):
   ```powershell
   git remote -v
   git status -uall
   ```

### Errors Found
- **Missing local Python 3.11 (initial inspection):** Only Python `3.12.10` and `3.14.7` were installed locally, and WindowsApps `py.exe`/`python.exe` aliases were inaccessible inside the sandbox. Resolved by installing CPython `3.11.16` via `uv`.
- **Commands that exited with code 1 (and resolutions):**
  1. `git ls-remote https://github.com/shubhmhatre940/Zippto` — exited with code 1 (`Could not resolve host: github.com` in the offline sandbox). **Resolution:** Re-ran with network access enabled; exited 0 and confirmed `origin` was empty.
  2. `uv python install 3.11` — exited with code 1 (`failed to create directory 'C:\Users\SHUBH\AppData\Roaming\uv\python': Access is denied (os error 5)` in the sandbox). **Resolution:** Re-ran with write/network access enabled; downloaded and installed CPython `3.11.16`.
  3. `uv venv .venv --python 3.11 --seed` — exited with code 1 (`Failed to fetch: https://pypi.org/simple/pip/ ... No such host is known (os error 11001)` in the offline sandbox). **Resolution:** Re-ran `uv venv .venv --python 3.11 --seed --clear` with network access enabled; created `.venv` with seed packages (`pip`, `setuptools`, `wheel`, `packaging`).
  4. `uv pip install --python .venv\Scripts\python.exe duckdb pandas pyarrow numpy scipy statsmodels streamlit plotly pytest` — exited with code 1 (`Failed to fetch: https://pypi.org/simple/numpy/ ... No such host is known (os error 11001)` in the offline sandbox). **Resolution:** Re-ran with network access enabled; resolved and installed all 9 top-level packages (46 total) into `.venv`, then verified imports inside the sandbox.
