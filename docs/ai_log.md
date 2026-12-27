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

## Phase 1: Raw Data Profiling (2026-12-27)

### What We Did
- Wrote read-only profiling pipeline `src/profile_raw.py` (executed via `.venv\Scripts\python.exe`) to profile all 9 files in `data/raw/` (`orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_rider_by_hour.csv`, `cost_sheet.json`, `README.md`, `questions.md`) without modifying `data/raw/` or writing any cleaned datasets.
- Saved all code-backed counts, quantiles, cross-tabs, join checks, SHA-256 checksums, and raw examples to `outputs/data_profile_metrics.json`.
- Wrote `src/render_data_profile.py` to generate `docs/data_profile.md` directly from `outputs/data_profile_metrics.json` (plus verbatim read-only excerpts of `cost_sheet.json`, `README.md`, and `questions.md`), ensuring every number is code-backed.
- Completed all 6 anomaly hunts plus the 3 additional checks:
  1. Recounted duplicates in memory after converting UTC timestamps to IST and normalizing city names: `1,133` raw exact full-row duplicates -> `2,155` after IST + city normalization (retaining `source_system`, `+1,022` from city variants) -> `3,702` when also ignoring `source_system` (`+1,547` cross-source `app`/`legacy_pos` pairs for the identical second in IST; 100% of all `3,702` duplicate `order_id` pairs).
  2. Discovered 100% (`10,128` raw / `10,005` unique) of `REFUNDED` rows have a `-R` suffix on `order_id` (`O0306630-R`), link 1-to-1 to non-test `DELIVERED` orders when `-R` is stripped, are mostly partial (`99.34%`, `20%–100%` of GMV), and are stamped **exactly +6.0 hours** after the original order (causing 100% of night refunds to appear during day hours and `2,946` day refunds to appear during night hours, plus `36` lagged refund rows on `2026-11-23`).
  3. Audited all 28 stores for night operations: 16 `night_enabled = True` stores operate from `2026-09-28` through `2026-11-22` (`56` nights, `896` enabled store-nights, **`0` zero-order store-nights**, minimum `10` delivered night orders per store-night); 12 `night_enabled = False` stores have `0` delivered/cancelled night orders.
  4. Documented all revenue and cost definitions from `README.md`, `cost_sheet.json`, `cost_rider_by_hour.csv`, and `questions.md`, flagged ambiguities (especially refund treatment in Q6/Q7 contribution margin), and compiled Decisions `D1–D11` with exact code-backed row-count impacts.

### Assumptions
- All timestamp conversions, city normalizations, and duplicate counts in Phase 1 were performed strictly **in memory** for diagnostic comparison; no cleaned files were written to `data/processed/`.
- Operating calendar since launch was evaluated over `2026-09-28` through `2026-11-22` (`56` calendar nights matching the 16-week order window starting `2026-08-03`), flagging the `36` lagged `+6h` refund rows on `2026-11-23` as a calendar-end decision (`D10`).
- Business definitions that are silent or ambiguous in the source docs (refunds in Q6/Q7 CM, discount funding formula, on-time `<=` vs `<`, Q10/Q12 denominators) were explicitly flagged for user confirmation rather than assumed.

### How to Verify
1. Re-run profiling and report rendering with `.venv` Python:
   ```powershell
   .\.venv\Scripts\python.exe src/profile_raw.py
   .\.venv\Scripts\python.exe src/render_data_profile.py
   ```
2. Verify `data/raw/` is untouched (check SHA-256 hashes in `outputs/data_profile_metrics.json` and confirm `git status` shows zero tracked/staged files in `data/raw/` and zero files in `data/processed/`):
   ```powershell
   git status -uall
   Get-ChildItem data\processed -Force
   ```

### Errors Found
- **Date-column heuristic matched `status` (`src/profile_raw.py`, first run cancelled):** Checking `"at" in col.lower()` matched `status`, triggering slow `dateutil` fallback parsing and a `UserWarning`. **Resolution:** Narrowed date-column matching to `col.lower().endswith(("_at", "_date", "_time")) or col.lower() in {"date", "timestamp"}`.
- **Empty exact-`order_id` refund join (`src/profile_raw.py`, exited with code 1):** Joining `REFUNDED` rows on raw `order_id` returned 0 matches (`KeyError: "['gmv_ratio', 'lag_hours'] not in index"`), revealing that every refund `order_id` carries a `-R` suffix (`O0306630-R`). Also saw a `Pandas4Warning` on `DataFrame.join(..., rsuffix=...)` and a regex capture-group `UserWarning` on `str.contains`. **Resolution:** Guarded empty-match paths, switched to `suffixes=("", "_orig")`, used a non-capturing regex `(?:...)`, and linked refunds via `base_order_id = order_id.str.removesuffix("-R")` (achieving 100.00% 1-to-1 match on all `10,005` unique refunds).
- **JSON string key lookup (`src/render_data_profile.py`, exited with code 1):** Indexing `hourly_by_source_raw_unconverted['legacy_pos'][4]` failed with `KeyError: 4` because JSON keys load as strings. **Resolution:** Changed keys to `'4'` and `'5'` and re-ran cleanly (exit code 0).

### Approved Phase 1 Decisions (`D1–D11`) & Conflict Check
- Verified `data/raw/questions.md`, `data/raw/README.md`, `data/raw/cost_sheet.json`, and `data/raw/cost_rider_by_hour.csv` against approved decisions `D1–D11`: **zero conflicts** found.
- Recorded all approved decisions and rationales in `docs/decisions.md`:
  - **D1–D8, D10, D11:** Accepted all Phase 1 recommendations (`3,702` dedup on `order_id` ignoring `source_system`, drop `900` unique `is_test = True` orders, normalize 13 city strings to 4 canonical names, convert `102,224` UTC rows to IST, strip `-R` and attribute all `10,005` refunds to original order `created_at_ist`, `orders_delivered.parquet` = `316,981` delivered orders + audit table, no outlier trimming, inclusive on-time `<=`, literal `cost_sheet.json` mechanics & `16 × 56 = 896` store-night calendar spine excluding `2026-11-23`, gross GMV AOV, ITT denominator `42,000` assigned users for Q12).
  - **D9 (Refunds in Contribution Margin):** Approved **Option A** (literal `cost_sheet.json`, excluding refunds from CM) as the headline metric for Q6/Q7/unit economics, with **Option B** (subtract 100% `refund_gmv`) and **Option C** (`0.22 * (GMV - refund_gmv - discount)`) reported as explicit sensitivities, stating whether the overall profitability conclusion or worst city changes.

## Phase 2: Data Cleaning, Parquet Marts & Verification Suite (2026-12-27)

### What We Did
- Implemented the SQL-first DuckDB cleaning and mart-building pipeline (`sql/01_clean_orders.sql` and `sql/02_build_marts.sql`), strictly following approved decisions `D1–D11` in `docs/decisions.md` and reading all cost parameters dynamically from `data/processed/cost_sheet.json` (zero hardcoded cost constants).
- Wrote `src/clean_data.py` to copy `data/raw/cost_sheet.json` -> `data/processed/cost_sheet.json` (read-only on `data/raw/`), execute both SQL scripts in an in-memory DuckDB connection (`:memory:`, leaving zero `*.duckdb` files), export 8 ZSTD-compressed Parquet tables to `data/processed/` (`orders_delivered.parquet`, `orders_all_cleaned.parquet`, `store_nights.parquet`, `customers.parquet`, `stores.parquet`, `riders.parquet`, `experiment_assignment.parquet`, `cost_rider_by_hour.parquet`), and write `outputs/cleaning_audit.json`.
- Wrote `src/render_data_quality.py` to generate `docs/data_quality.md` directly from `outputs/cleaning_audit.json`, documenting every data-quality issue, rows affected, fix applied, step-by-step before/after counts, delivered join row preservation, and `₹0.01`-tolerance money conservation checks.
- Wrote `tests/test_cleaning.py` (10 `pytest` tests): 8 processed-only tests that run exclusively from `data/processed/` (including explicit verification that no join adds or drops delivered rows and all money checks pass within `₹0.01`), plus 2 raw-dependent tests (SHA-256 immutability and raw-to-processed reconciliation) decorated with `@requires_raw` so they skip cleanly with a clear message when `data/raw/` is absent.

### Assumptions
- All Parquet tables are exported with ZSTD compression to keep tracked files compact in Git (`19.36 MB` total across all 9 files in `data/processed/`).
- `tests/test_cleaning.py` supports an optional `ZIPPTO_RAW_DIR` environment variable (defaulting to `data/raw/`) so absent-raw skip behavior can be verified without modifying or moving `data/raw/`.
- Deterministic deduplication (`D1`) prefers `source_system = 'app'` over `'legacy_pos'` and canonical raw city spellings over variants so results are order-independent.

### How to Verify
1. Re-run the full cleaning pipeline and data-quality report renderer:
   ```powershell
   .\.venv\Scripts\python.exe src/clean_data.py
   .\.venv\Scripts\python.exe src/render_data_quality.py
   ```
2. Run tests with `data/raw/` present (`10 passed`):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   ```
3. Run tests simulating absent `data/raw/` (`8 passed, 2 skipped` with clear skip reason):
   ```powershell
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```

### Errors Found
- **DuckDB `read_csv` `nullstr = []` BinderException (`src/clean_data.py` first run, exited with code 1):** DuckDB 2.0.1 raised `Binder Error: CSV Reader function option "nullstr" requires a non-empty list of possible null strings (varchar) as input` on line 22 of `sql/01_clean_orders.sql`. **Resolution:** Removed `nullstr = []` from `read_csv(..., header = true, all_varchar = true)` and wrapped nullable columns with `NULLIF(TRIM(COALESCE(..., '')), '')`, then re-ran cleanly (exit code 0).

## Phase 3: Answering the 12 Business Questions (2026-12-27)

### What We Did
- Verified verbatim wording of all 12 questions against `data/raw/questions.md` (enforced programmatically in `tests/test_questions.py`) and quoted every question verbatim in the answer tables.
- Wrote 14 standalone DuckDB SQL files in `sql/questions/`:
  - `q01_delivered_orders.sql` through `q09_refund_rate.sql` and `q12_experiment_lift.sql`: run strictly from `data/processed/` (`*.parquet` and `cost_sheet.json`), working with zero dependency on `data/raw/`.
  - `q10_duplicates_raw.sql` and `q11_utc_rows_raw.sql`: main raw-data SQL queries running directly on `data/raw/orders.csv` when present.
  - `q10_duplicates_audit.sql` and `q11_utc_rows_audit.sql`: fallback queries reading `outputs/cleaning_audit.json` only when `data/raw/` is absent.
- Wrote `src/answer_questions.py` to execute all 12 queries, compute Q12 statistical significance (Welch's t-test, delta-method 95% CI, Mann-Whitney U, and conversion vs frequency decomposition) across **all 42,000 assigned users including all 33,032 zero-night-order users**, evaluate the D9 sensitivity verdict (Options A, B, and C), and save `outputs/answers_12_questions.json`.
- Wrote `src/render_answers.py` to generate `outputs/answers_table.csv` and `docs/answers_12_questions.md` (complete Answer Table with verbatim questions, exact SQL queries, D9 A/B/C sensitivity tables, Q10 alternative definitions `3,685` and `3,461`, and transparent flags for every surprising finding or dual reading).
- Wrote `tests/conftest.py` and `tests/test_questions.py` independently recomputing Q1–Q9 and Q12 in pandas/Python from `data/processed/`, testing Q10/Q11 audit arithmetic invariants when `data/raw/` is absent, and testing verbatim `questions.md` wording + raw Q10/Q11 SQL vs pandas recount when `data/raw/` is present.

### Assumptions & Key Analytical Flags
- **D9 Sensitivity Stability:** Neither the overall Night Owl profitability conclusion (losing money under A `-₹21.52`, B `-₹34.44`, and C `-₹24.36`/order) nor the worst city (**Hyderabad** under A `-₹52.14`, B `-₹63.64`, and C `-₹54.67`/order; all 4 cities negative) changes across A, B, or C. Flagged that under Option B Hyderabad and Gurugram (`-₹63.53`) narrow to `₹0.11/order`, and by total rupee loss rather than per-order CM, Gurugram (`-₹265,379.95` Opt A) is slightly worse than Hyderabad (`-₹263,896.17` Opt A).
- **Flagged surprises & dual readings:** Q5 Night on-time % (`80.31%`) beats Day (`66.58%`) only because Night SLA is 15 min vs Day 10 min (Night is 3.39 min slower on average; strict `<` gives `71.66%` vs `55.62%`); Q8 night repeat rate is remarkably high (`85.72%`, even `83.26%` in paid control); Q9 Night refund rate (`2.72%`) is `1.50x` Day (`1.81%`, order incidence `4.62%` vs `2.99%`); Q10 headline is `3,702` (all raw duplicates on `order_id` before removing test orders) with alternatives `3,685` and `3,461` explicitly noted; Q12 `+14.85%` lift (`p = 1.66e-10`) is frequency-driven among existing night buyers (`+12.97%`, `p = 2.17e-29`) rather than new-buyer conversion (`+0.35 pp`, `p = 0.377`), with a headline causal free-delivery policy effect of `-₹12.48/assigned user` (`95% CI: [-₹14.16, -₹10.80]`, `p = 5.50e-48`) before fixed store cost (`-₹19.17/assigned user`, `95% CI: [-₹20.50, -₹17.84]` kept strictly as an allocation-dependent view).

### How to Verify
1. Re-run Phase 3 execution and report rendering:
   ```powershell
   .\.venv\Scripts\python.exe src/answer_questions.py
   .\.venv\Scripts\python.exe src/render_answers.py
   ```
2. Run the full test suite with `data/raw/` present (`18 passed`):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   ```
3. Run the full test suite simulating absent `data/raw/` (`14 passed, 4 skipped`):
   ```powershell
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```

### Errors Found
- **`ModuleNotFoundError: No module named 'src'` during bare `.\.venv\Scripts\pytest.exe` collection (exited with collection error):** Bare `pytest.exe` does not insert the repository root onto `sys.path` (unlike `python -m pytest`). **Resolution:** Added `tests/conftest.py` inserting `REPO_ROOT` onto `sys.path`; re-ran both raw-present (`18 passed`) and raw-absent (`14 passed, 4 skipped`) suites cleanly (exit code 0).

## Phase 4: Unit Economics Deep-Dive, Break-Even & Closure Scenarios (2026-12-27)

### What We Did
- Implemented processed-only SQL views (`sql/04_unit_economics.sql`) and analyzer (`src/analyze_unit_economics.py`) strictly reusing Phase 2 margin columns (`cm_headline`, `cm_sens_b`, `cm_sens_c`, `net_revenue`, `rider_cost`, `packaging_cost`, `night_store_cost_allocated`) and spreading night store cost by store-night from `data/processed/store_nights.parquet` and `data/processed/cost_sheet.json` (zero `data/raw/` dependency, zero hardcoded cost constants).
- Generated `outputs/unit_economics_summary.json`, 7 CSV tables (`ue_waterfall_night_day.csv`, `ue_by_hour_band_city.csv`, `ue_by_city.csv`, `ue_by_store.csv`, `ue_by_hour.csv`, `ue_breakeven_by_city.csv`, `ue_scenarios.csv`), and both interactive Plotly HTML (`outputs/waterfall_night_vs_day.html`) and Markdown-embeddable SVG (`outputs/waterfall_night_vs_day.svg`) Night vs Day waterfall charts showing GMV, discount, 78% COGS, 22% gross margin, delivery fee, net revenue, rider cost, packaging, night store cost, and contribution margin.
- Wrote `src/render_unit_economics.py` to generate `docs/unit_economics.md` starting with the Executive Conclusion & 3 Key Findings, followed by the Waterfall Table & Chart, Hour Band (`00-04..20-24`) × City matrix with clear Yes/No verdicts, detailed operational cuts, Break-Even orders/store-night by city (with `"not achievable"` whenever margin before store cost `<= 0`), and Detailed Counterfactual Scenarios (`S0–S8`) across Options A, B, and C.
- Wrote `tests/test_unit_economics.py` (6 processed-only tests) verifying Phase 2 margin-column reuse, exact reconciliation with Phase 3 Q6/Q7 within `₹0.01`, hour-band completeness & Yes/No flags, break-even math & `"not achievable"` guard, scenario P&L conservation, and mandatory assumption disclosures.

### Assumptions (Explicitly Labeled as Assumptions, Not Findings)
- **Demand recapture (`S1–S3`, `S8`: 0% recapture; `S4a/b/c`: 0%, 50%, 75% recapture):** Every recapture rate — including `0%` demand recapture when closing Hyderabad and/or Gurugram (`S1`, `S2`, `S3`, `S8`) or consolidating 4→2 hubs (`S4a/b/c`) — is an assumption, not an observed finding.
- **Pro-rata hourly night store cost savings (`S5b`, `S6b`: `₹575/store-hour` = `₹2,300 / 4`)** is an assumption contrasting with the literal flat nightly shift cost in `cost_sheet.json` (`S5a`, `S6a`).
- **Mechanical break-even delivery fee & break-even AOV** hold current store-night order volume constant; **break-even delivery fee explicitly ignores lost demand** from raising delivery fees.
- **Causal pricing scenario (`S7`) & Combined post-hoc scenario (`S8`):** `S7` applies observed randomized `control` (`₹25` fee) order rates per assigned user by city to 100% of assigned users (incorporating the observed `-12.93%` volume reduction on the `free_delivery` arm). `S8` combines `S7` with closing Hyderabad & Gurugram (`0%` demand recapture assumption) and was **chosen post-hoc after inspecting city-level results**; it is positive only under Options A (`+₹69,344.46`) and C (`+₹16,110.15`), and remains negative under Option B (`-₹172,629.68`).

### How to Verify
1. Re-run Phase 4 analysis and report rendering:
   ```powershell
   .\.venv\Scripts\python.exe src/analyze_unit_economics.py
   .\.venv\Scripts\python.exe src/render_unit_economics.py
   ```
2. Run the full test suite with `data/raw/` present (`24 passed`) and simulating absent `data/raw/` (`20 passed, 4 skipped`):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```

### Errors Found
- **DuckDB correlated-subquery `BinderException` (`src/analyze_unit_economics.py` first run, exited with code 1):** Referencing `sn2.store_nights` inside a correlated scalar subquery inside `GROUP BY` raised `Binder Error: column "store_nights" must appear in the GROUP BY clause`. **Resolution:** Replaced the correlated subquery with a clean `blended_density` CTE joined on `city`; re-ran cleanly (exit code 0) and passed all 24 tests.
- **AI framing error caught in review (`-₹19.17` vs `-₹12.48` free-delivery policy effect, plus `0%` recapture & post-hoc `S8`):** Initially presented `-₹19.17/assigned user` (after allocated fixed store cost) alongside or ahead of `-₹12.48/assigned user` (before fixed store cost) as the incremental policy effect of `free_delivery`. Because fixed store shift cost (`₹2,300/store-night`) does **not** vary with treatment assignment, spreading fixed cost per order mechanically allocates `-₹6.69/user` of unchanged fixed store cost onto the higher-volume `free_delivery` arm, overstating the policy loss. Also initially labeled `0%` demand recapture in `S1–S3` and `S8` as "Observed" rather than an assumption, and did not explicitly note that `S8` was selected post-hoc after inspecting city-level results. **Resolution:** Updated Phase 3 (`docs/answers_12_questions.md`, `outputs/answers_table.csv`) and Phase 4 (`docs/unit_economics.md`, `outputs/ue_scenarios.csv`, `outputs/unit_economics_summary.json`) so `-₹12.48/assigned user` (`95% CI: [-₹14.16, -₹10.80]`, before fixed store cost) is the headline free-delivery policy effect, `-₹19.17/user` is kept solely as an allocation-dependent view with explicit explanation, `0%` demand recapture in `S1–S3` & `S8` is explicitly labeled `[ASSUMPTION]`, and `S8` is explicitly disclosed as positive only under Options A & C (negative under Option B) and chosen post-hoc after viewing city results. Added automated `pytest` assertions in `tests/test_unit_economics.py` to lock in these disclosures.


## Phase 5: Free-Delivery Experiment Evaluation, Randomisation Balance (SMDs), Novelty Decay & 24-Hour Cannibalisation (2026-12-27)

### What We Did
- Wrote processed-only DuckDB SQL views (`sql/05_experiment_analysis.sql`) creating the `42,000`-user ITT master view (`v_exp_users_master`), the `29,343`-row order-level night view (`v_exp_night_orders`), the balanced `336,000`-row user × week panel (`v_exp_user_week_panel`, Weeks 9–16), and the delivery-fee compliance view (`v_exp_compliance`) — reusing Phase 2 margin columns and `data/processed/cost_sheet.json` with zero `data/raw/` dependency.
- Wrote `src/analyze_experiment.py` (using `duckdb`, `scipy`, `statsmodels`, and `plotly`) to compute:
  1. **Core Night Orders Table:** Conversion, orders per assigned user, AOV (`[Conditional on ordering]`, user-clustered SEs across `8,968` active night buyers), variable margin per order (`[Conditional on ordering]`, user-clustered SEs), and variable margin per assigned user (before fixed store cost, Opt A headline `-₹12.48/user`), plus D9 Options B & C and allocation-dependent sensitivities.
  2. **Randomisation & Balance Checks (reported as found using pooled-SD SMDs):** SRM (`χ² = 0.9147`, `p = 0.3389`), delivery fee compliance (`0` violations), 13 baseline/pre-launch covariates (`max |SMD| = 0.0306`, all `< 0.05`, but `2` covariates at `p < 0.01`: `pre_active` `SMD = +0.0306`, `p = 0.0017` and `tenure_days_at_launch` `SMD = -0.0255`, `p = 0.0088`), and an omnibus HC3 Wald F-test (`F(10, 41,989) = 2.894`, `p = 0.0013`) rejecting strict balance — with CUPED covariate adjustment verifying the night policy effect changes by `< ₹0.02/user` (`-₹12.48` -> `-₹12.50`).
  3. **Novelty vs. Persistence Analysis:** Weekly ITT lift with `95% CIs` (fading from `+36.57%` in W9 to `-0.03%`, `95% CI: [-7.50%, +7.44%]`, `p = 0.9940` in W16 — **not distinguishable from zero**), `treatment × week` interaction tests with SEs clustered by `customer_id` (`42,000` clusters: linear slope `p = 5.37e-14`, unrestricted categorical joint Wald `p = 5.40e-12`), First 2 weeks (`W9–10`: `+31.90%`, `p = 7.33e-21`) vs. Last 2 weeks (`W15–16`: `+3.67%`, `p = 0.2287`, not distinguishable from zero; within-user decay `p = 2.35e-14`, only `12.1%` retained while 2-week variable-margin loss doubled from `-₹1.94` to `-₹4.00/user`), plus an **`S7_w15_16` sensitivity** (`[ASSUMPTION ABOUT THE FUTURE]`, extrapolating Weeks 15–16 rates `×4` to 8 weeks, also added to Phase 4 `ue_scenarios.csv` and `docs/unit_economics.md`) contrasting with Phase 4 `S7`'s 8-week average `-12.93%` order drop.
  4. **24-Hour Cannibalisation Analysis:** ITT and CUPED-adjusted estimates across Night, 5 Daytime hour bands, Day Total, and Total 24-Hour Orders, GMV, and Variable CM (Options A, B, and C). No daytime cannibalisation was detected (`0.0%` point estimate; unadjusted 95% CI rules out `> 26.9%`, while ruling out `> 9.5%` applies to the CUPED-adjusted estimate only), yet Total 24-Hour Variable CM remains significantly negative across all three refund options (`-₹7.47` Opt A, `-₹8.77` Opt B, `-₹7.75` Opt C unadjusted; `-₹7.14` / `-₹8.51` / `-₹7.45` CUPED).
  5. **Exploratory Subgroup Heterogeneity (labeled `EXPLORATORY`):** City, pre-launch activity tier, signup cohort, and basket/promo decompositions with joint interaction F-tests (all `p >= 0.077`, no significant heterogeneity) and Holm-Bonferroni adjusted p-values (every subgroup loses variable margin). Cohort retention and refund-driver modeling were skipped per user scope.
- Exported `outputs/experiment_deep_dive.json`, 5 CSV tables (`exp_core_night_table.csv`, `exp_randomisation_balance.csv`, `exp_weekly_novelty.csv`, `exp_24h_cannibalisation.csv`, `exp_subgroups_exploratory.csv`), interactive Plotly HTML + Markdown-embeddable SVG charts (`exp_weekly_novelty.{svg,html}`, `exp_24h_cannibalization.{svg,html}`), and rendered `docs/experiment_analysis.md` via `src/render_experiment.py` (ending with a Plain-English Verdict — stating no conversion effect was detected and Week 16 lift is not distinguishable from zero — and 7 concrete ways the result could be wrong).
- Wrote `tests/test_experiment.py` (6 processed-only tests verifying independent pandas/scipy reconciliation with Phase 2 & Phase 3, SMD & omnibus imbalance reporting, weekly conservation & clustered interaction decay, exact 24-hour additive identities, `EXPLORATORY` subgroup labeling, `S7_w15_16` reconciliation, and wording disclosures).

### Assumptions & Key Analytical Caveats
- **Conditional-on-ordering metrics (`Night AOV` and `Night variable margin / order`):** Explicitly labeled conditional on ordering and estimated with `customer_id`-clustered SEs (`8,968` clusters), as treatment can alter buyer/frequency composition.
- **Policy effect estimand:** Variable margin before fixed night store cost (`-₹12.48/assigned user`) treats night store shift cost (`₹2,300/store-night`) as fixed across treatment arms; allocation-dependent `-₹19.17/user` is kept strictly as a non-causal sensitivity view.
- **Detected baseline imbalance (`pre_active`, `tenure_days_at_launch`, omnibus `p = 0.0013`):** Reported strictly as found without assuming randomisation passed; verified night ITT invariance under CUPED adjustment and flagged as a limitation (unobserved imbalance cannot be ruled out).
- **`S7_w15_16` sensitivity (`[ASSUMPTION ABOUT THE FUTURE]`):** Extrapolating Weeks 15–16 control rates `×4` to an 8-week future run rate is explicitly labeled as an assumption about the future, contrasting with Phase 4 `S7` (which uses the 8-week average `-12.93%` order drop).
- **Subgroup analyses:** Explicitly labeled `EXPLORATORY` (not pre-specified); joint interaction tests show no statistically significant heterogeneity.
- **Skipped scope:** Cohort retention and refund-driver regression were intentionally omitted per Phase 5 instructions.

### How to Verify
1. Re-run Phase 4 (updated with `S7_w15_16`) and Phase 5 analysis + report renderers:
   ```powershell
   .\.venv\Scripts\python.exe src/analyze_unit_economics.py
   .\.venv\Scripts\python.exe src/render_unit_economics.py
   .\.venv\Scripts\python.exe src/analyze_experiment.py
   .\.venv\Scripts\python.exe src/render_experiment.py
   ```
2. Run the full test suite with `data/raw/` present (`30 passed`) and simulating absent `data/raw/` (`26 passed, 4 skipped`):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```

### Errors Found
- **PowerShell 5.1 escaped-quote parsing error on ad-hoc inspection (`exit code 1`):** Escaped double quotes inside `python -c "..."` caused PowerShell to interpret `week_num` as a cmdlet. **Resolution:** Used a PowerShell single-quoted here-string (`@' ... '@ | .\.venv\Scripts\python.exe -`) for ad-hoc read-only inspection (exit code 0).
- **`csv.DictWriter` `ValueError` on heterogeneous core-table keys (`src/analyze_experiment.py` first run, `exit code 1`):** ITT rows contained `n_t`/`n_c`/`df` while conditional order-level rows contained `n_orders_t`/`n_orders_c`/`n_clusters`, causing `DictWriter(fieldnames=list(rows[0].keys()))` to fail. **Resolution:** Updated `write_csv` to use the ordered union of keys across all rows (`list(dict.fromkeys(k for r in rows for k in r.keys()))`) and factorized `customer_id` cluster codes; re-ran cleanly in 13s (exit code 0).
- **`KeyError: 'q12_stats'` in `tests/test_experiment.py` first run (`exit code 1`):** Referenced `q12_stats` instead of the actual Phase 3 JSON key `q12_significance`. **Resolution:** Updated `tests/test_experiment.py` to read `q12_significance["pct_lift"]` and `q12_significance["experiment_economics_headline_opt_a"]["incremental_cm_per_assigned_user_before_store"]["diff"]`, then re-ran the full test suite cleanly in both modes.
- **Pre-commit wording precision review (caught in review):** Tightened statistical phrasing so Week 16 lift is stated as **not distinguishable from zero** (not "is zero"), conversion is stated as **no conversion effect was detected** (not "failed to convert" / "did not bring in new customers"), the `> 9.5%` cannibalisation exclusion bound is explicitly qualified as **applying to the CUPED estimate only** (vs `> 26.9%` unadjusted), and added explicit `S7_w15_16` sensitivity (`[ASSUMPTION ABOUT THE FUTURE]`) across both Phase 4 and Phase 5 outputs to contrast with `S7`'s 8-week average drop. Locked in with automated assertions in `tests/test_experiment.py`.


## Phase 6: Interactive Streamlit Dashboard (`app/`) & Cloud Deployment Readiness (2026-12-27)

### What We Did
- Built a modular, Streamlit-Community-Cloud-ready dashboard running strictly from `data/processed/`, `outputs/`, and `sql/questions/` (**zero `data/raw/` dependency**):
  - `app/data_loader.py` — Pure-Python + parameterized DuckDB query layer powering dynamic Overview KPIs, Weekly Trends, and 4-level cascading Drill-Down (`City > Store > Hour > Capped Order List`, capped at `<= 500` rows, default `250`), plus safe empty-selection and 0-row-intersection guards.
  - `app/streamlit_app.py` — 5-tab executive dashboard:
    1. **Overview:** 6 responsive KPI cards (`Orders`, `GMV`, `AOV`, `Margin / Order`, `Repeat Rate`, `On-Time %`), weekly volume/GMV, margin, and SLA trends across all 16 weeks (with Night Owl launch marker at Week 9), and explicit on-screen metric behavior definitions under filters.
    2. **Drill-Down (`City > Store > Hour > Order List`):** Cascading summary tables, Plotly charts, and a capped order-level table (`100 / 250 / 500` rows, default `250`) with CSV download.
    3. **Unit Economics & Precomputed Scenarios:** Full since-launch waterfall (D9 Options A/B/C), Hour Band × City heatmap, break-even chart & table (`"not achievable"` on `<₹300` baskets), and the **precomputed scenarios table only (`S0`–`S8` + `S7_w15_16`)** (no interactive simulator), badged as unaffected by sidebar filters.
    4. **Free-Delivery Experiment & Novelty:** Full `42,000`-user core 5-row night table (`[Conditional on ordering]` on AOV & margin/order), weekly novelty decay charts & clustered `treatment × week` interaction metrics, 24-hour cannibalisation forest plots (Unadjusted vs CUPED toggle; `> 9.5%` bound qualified as CUPED-only), as-found SMD balance plot (`pre_active`, `tenure`, omnibus `p = 0.0013`), `EXPLORATORY` subgroups expander, and Plain-English Verdict + 7 limitations — explicitly badged as **unaffected by sidebar filters**.
    5. **12 Business Questions & Data Quality:** Verbatim Q1–Q12 answers, interactive SQL query viewer, and Phase 2 cleaning audit funnel — badged as unaffected by sidebar filters.
  - Global sidebar filters defaulting to **All Data**: City (`4`), Hour Band (`all 6 bands`), Week (`all 16`), Experiment Group (`both`), plus D9 Refund-in-Margin Rule (`Option A / B / C`) and quick presets (`All Data`, `Night W9–16`).
  - `.streamlit/config.toml` — Clean light theme and `gatherUsageStats = false` (`.streamlit/secrets.toml` remains gitignored).
  - Updated `README.md` with local run command and Streamlit Community Cloud deployment steps (`app/streamlit_app.py`, Python `3.11`).
- Wrote `tests/test_dashboard.py` (11 test cases, strictly processed-only):
  - 8 parametrized filter combinations verifying all 6 Overview KPIs + store cost match completely independent DuckDB SQL within `₹0.01` / `1e-4`.
  - Empty filter selections (`[]`) AND 0-row filter intersections (`Weeks 1–8` + `00-04`) verified to return clean messages with zero errors.
  - Weekly conservation, cascading `City > Store > Hour > Orders` conservation, and `<= 500` row-cap clamping verified.
  - Headless `streamlit.testing.v1.AppTest` smoke test verifying default render, D9 option switch, filtering, empty selection warning, and required on-screen notices with zero exceptions.

### Assumptions & On-Screen Metric Rules
- **Repeat rate under filters:** Computed strictly within the filtered delivered orders (`unique customers with >=2 filtered orders / unique customers in slice`; equals `Q8 = 85.72%` under Night + Weeks 9–16 + All Cities + Both Groups).
- **Night store cost under filters:** Sums Phase 2 `night_store_cost_allocated` (`₹2,300/store-night` spread across each enabled store-night's delivered night orders since launch; `₹0` for pre-launch and daytime bands). Equals exact `₹2,300 × store-nights` across any City × Week selection (0 zero-order store-nights), and shows an explicit single-arm allocation caution banner whenever filtered to one experiment arm with night orders included.
- **Statistical integrity:** Unit Economics benchmarks, Experiment/Novelty/Cannibalisation/SMD statistics, and Q1–Q12 answers stay on the full sample and are visibly badged as unaffected by sidebar filters.
- **No interactive simulator:** Per Phase 6 scope, only the precomputed scenarios table (`S0`–`S8` + `S7_w15_16`) is displayed.

### How to Verify
1. Run the full test suite with `data/raw/` present (`41 passed`) and simulating absent `data/raw/` (`37 passed, 4 skipped`):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```
2. Launch locally:
   ```powershell
   .\.venv\Scripts\streamlit.exe run app/streamlit_app.py
   ```

### Errors Found
- **`KeyError` JSON field-name mismatches in `app/streamlit_app.py` caught immediately by headless `AppTest` (`exit code 1`):** Tab 3 referenced `waterfall_night_vs_day`, `breakeven_delivery_fee_opt_a_assumption_ignores_lost_demand`, and `orders`/`aov` instead of `waterfall_night_day`, `assumption_breakeven_fee_opt_a_ignores_lost_demand`, and `night_orders`/`avg_gmv` in `outputs/unit_economics_summary.json`; Tab 5 referenced `cleaning_audit["processed_tables"]["orders_delivered"]["rows"]` instead of `ia["clean_status_counts"]["DELIVERED"]` in `outputs/cleaning_audit.json`. **Resolution:** Inspected both JSON schemas directly, fixed all 4 key references in `app/streamlit_app.py`, and re-ran the full `pytest` suite cleanly in both modes.


## Phase 7: Final CFO 1-Page Memo, Technical Report, PDF Verification & Live Dashboard Links (2026-12-27)

### What We Did
- Extended `src/analyze_unit_economics.py` (and `outputs/unit_economics_summary.json`) with two code-backed diagnostics surfaced in Phase 7 review:
  1. **`lt300_by_arm`:** Proved that the blended `<₹300` pre-store loss (`-₹2.60/order`) mixes both experiment arms — under the `₹25` fee (`control`, `2,930` orders), `<₹300` orders are **positive before store cost across all three refund options** (`+₹10.83/order` Opt A, `+₹3.74` Opt B, `+₹9.27` Opt C), whereas `free_delivery` (`₹0` fee, `3,371` orders) loses `-₹14.27/order` Opt A. Removed the `<₹300` basket-floor recommendation across docs.
  2. **`post_fee_city_density_vs_breakeven`:** Compared each city's expected post-fee density against its own `control` break-even (`S7` 8-week average & Weeks 15–16 run-rate assumption), showing Bengaluru clears Option A & C (`42.64` vs. `37.20`/`39.10`, `+₹75,430` Opt A) while **Mumbai's expected 8-week post-fee density (`36.70`) falls just below its own Option A break-even (`37.14`, `-₹6,086` Opt A, `-₹30,530` Opt C, `-₹117,197` Opt B)**, edging above only under Weeks 15–16 run-rate assumptions (`38.44` vs. `36.91`, `+₹21,301` Opt A).
- Built `src/render_final_docs.py` (strictly code-backed from `data/processed/cost_sheet.json`, `outputs/*.json`, `outputs/*.svg`, and `sql/questions/*.sql`; zero `data/raw/` dependency) rendering:
  - `docs/cfo_memo.md` and `docs/cfo_memo.pdf` (**strictly 1 page**, verified both programmatically and visually via `read_file` page image).
  - `docs/report.md` and `docs/report.pdf` (**12 pages**, verified page-by-page visually via `read_file` page images — zero cut-off tables, zero horizontally truncated SQL queries, crisp vector SVG charts).
  - Rendered PDFs natively via Microsoft Edge headless (`msedge.exe --headless=new --print-to-pdf`, requiring zero new Python packages in `requirements.txt`).
- Added the live Streamlit Community Cloud URL (`https://shubhmhatre940-zippto-appstreamlit-app-bcqnyu.streamlit.app/`) to `README.md`, `docs/cfo_memo.md`/`.pdf`, and `docs/report.md`/`.pdf`.
- Wrote `tests/test_final_docs.py` (3 processed-only tests verifying PDF validity, strict 1-page `cfo_memo.pdf`, independent reconciliation of `<₹300` by arm and post-fee city density, required caveats, live dashboard links, embedded Q1–Q12 SQL, and accurate AI Judgment disclosures).

### Assumptions & Key Framing Discipline
- Explicitly stated that ending free delivery alone still loses money (`S7`: `-₹368,029` Opt A; `S7_w15_16` assumption about the future: `-₹320,560` Opt A).
- Kept **`0%` demand recapture** and **`0%` daytime spillover** as **two separate untested assumptions** in `S3`/`S8`, and described `S8` as sensitive to assumptions, thin under Option C (`+₹16,110`), and negative under Option B (`-₹172,630`).
- Described the proposed 4-week Hyderabad & Gurugram pause explicitly as a **non-randomised comparison against Bengaluru and Mumbai** (not a direct causal measure) and stated that the `3%` daytime-drop guardrail is an **operational judgment, not a statistical power calculation**.
- Listed strictly checks genuinely performed in `AI Judgment` (separating the 5 independent checks run by the analyst — Q8 repeat rate, Q12 orders per user, margin per user by experiment group, weekly lift, and store-night cost total — from automated `pytest` / `AppTest` checks).

### How to Verify
1. Re-run Phase 7 final document & PDF generation:
   ```powershell
   .\.venv\Scripts\python.exe src/render_final_docs.py
   ```
2. Run the full test suite with `data/raw/` present (`44 passed`) and simulating absent `data/raw/` (`40 passed, 4 skipped`):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```

### Errors Found
- **Premature `<₹300` basket-floor recommendation (AI analytical error caught by human review during Phase 7 planning):** Recommended a `<₹300` basket floor from the blended `-₹2.60/order` pre-store loss without splitting by experiment arm. Disaggregating by arm proved `<₹300` orders under the `₹25` fee (`control`) are positive before store cost (`+₹10.83` Opt A, `+₹3.74` Opt B, `+₹9.27` Opt C). **Resolution:** Removed the basket-floor recommendation, added `lt300_by_arm` to `src/analyze_unit_economics.py`, updated `docs/unit_economics.md`, `docs/cfo_memo.md`, and `docs/report.md`, and documented the catch honestly in Section 7 (`AI Judgment`).
- **Unescaped pipe characters (`|`) splitting Markdown tables in first `docs/report.pdf` render (caught during visual page-by-page PDF inspection):** Literal `|` inside `answers_table.csv` cells (Q4, Q5, Q6, Q9, Q12), `95% CI (Diff \| % Lift)` header, and `|SMD| < 0.05` caused extra columns on Pages 4 and 12 of the initial 14-page PDF render. **Resolution:** Updated `src/render_final_docs.py` to escape cell pipes (`\|`), split both table headers and body rows with `re.split(r"(?<!\\)\|", ...)`, and allow `<pre>` SQL blocks to flow cleanly across pages; re-rendered to a clean **12-page `docs/report.pdf`** and re-verified every affected page visually (zero misaligned or cut-off tables/queries).


## Phase 6 Frontend Polish: Studio Editorial Redesign (2026-12-27)

### What We Did
- Redesigned only the presentation layer (`.streamlit/config.toml` and `app/streamlit_app.py`) with **zero backend changes** (`app/data_loader.py`, `data/processed/`, `outputs/`, `sql/`, `src/`, `docs/cfo_memo.*`, and `docs/report.*` untouched) and **100% feature parity** across all 4 global filters, D9 Option A/B/C toggle, and all 5 tabs:
  - **Studio palette & typography (`.streamlit/config.toml`):** Warm archival paper primary surface (`#FBF9F4`), muted warm stone secondary surface (`#F2EDE3` / sidebar `#F4EFE6`), single high-contrast burnt terracotta accent (`#B9380E`), `Fraunces` editorial serif headings, `Instrument Sans` body UI, `JetBrains Mono` numeric/SQL code, zero generic SaaS gradients, zero custom CSS overrides stripping focus rings.
  - **Editorial masthead & bottom guide (`app/streamlit_app.py`):** Structured as a logical argument — who it's for (CFO, city ops, pricing), concrete code-backed problem statement (polished to remove double negatives and nested parentheses), proof badge strip (`316,981 delivered orders`, `42,000 RCT users`, `896 store-nights`, `12 SQL queries`, `Zero raw-data dependency`), and a single primary CTA (`Inspect Night Owl since launch (W9–16)` via safe `on_click` callback) + quiet reset. Moved the 3-card responsive visual walkthrough (`render_page_guide()`) to the bottom of the page below the 5 tabs so the KPIs and charts sit directly underneath the masthead.
  - **Responsive layout & keyboard accessibility:** Upgraded KPI wall to responsive `st.grid(3, min_column_width=240)` equal-height bordered `st.metric(..., border=True, height="stretch")`, framed every chart/table section in native `st.card(...)` with transparent studio-palette Plotly styling, replaced horizontal radio on Tab 4 cannibalisation with native keyboard-accessible `st.segmented_control(..., required=True)`, replaced emoji icon with Material Symbols (`:material/...:`), added meaningful takeaway `alt=` attributes to all `10` Plotly charts and `13` dataframes, and ensured zero filler copy (`unlock`, `seamless`, `next-gen`).
  - Also surfaced the newly code-backed `<₹300` by-arm and post-fee Mumbai density tables inside Tab 3's break-even expander (strictly reading existing `outputs/unit_economics_summary.json`).
  - Added user-requested scoped `st.html` styles (`inject_studio_interaction_styles()` targeting `.st-key-main_nav_tabs` + standard ARIA `[role="tablist"]` / `[role="tab"]` and `button:hover`) giving the 5-tab bar a clearly visible warm-stone background (`#EAE1D2`) with `12px`/`10px` tab button spacing (`gap="medium"` on CTA/sidebar button groups), crisp inactive pills (`#FBF9F4`), high-contrast active terracotta pill (`#B9380E` with white text), and crisp hover borders on every interactive button without layout shift (preserving `:focus-visible` keyboard outlines).

### How to Verify
1. Full `pytest` suite (`44 passed` raw-present; `40 passed, 4 skipped` raw-absent):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```
2. Live Streamlit Agent API verification (`--server.enableAgentApi=true`): verified initial load (`316,981` orders), Primary CTA click (`29,343` orders / `-₹21.52` / `85.72%` repeat / `80.31%` on-time), `CUPED` segmented control toggle, Reset (`316,981` orders), zero exceptions, and `SERVER_WARNINGS: []`.

### Errors Found
- **Sandbox `PermissionError` on `$USERPROFILE\.streamlit\credentials.toml` during first live `streamlit run` check (`exit code 1`):** Streamlit attempted to read/write global `~/.streamlit/credentials.toml` outside the workspace sandbox. **Resolution:** Scoped `USERPROFILE`/`HOME` to a temporary directory for the sandboxed verification subprocess; server started cleanly with `HEALTH_READY: True` and zero warnings.


## Phase 8 (Bonus): Night Users' Day Orders & 4-Week Night Demand Forecast (2026-12-27)

### What We Did
- Added two processed-only SQL view definitions: `sql/08_bonus_day_orders.sql` (42,000-user panel comparing pre-launch W1–8 vs. post-launch W9–16 day orders) and `sql/09_bonus_night_daily.sql` (56-day × 4-city daily delivered night orders joined to `store_nights.parquet`).
- Built `src/analyze_bonus.py` (strictly `data/processed/` + Phase 4/5 `outputs/*.json`, zero `data/raw/` dependency, zero AI chat/API) generating `outputs/bonus_summary.json`, `outputs/bonus_daily_forecast.csv`, `outputs/bonus_holdout_metrics.csv`, `outputs/bonus_city_forecast_vs_breakeven.csv`, `outputs/bonus_did_by_city.csv`, and `outputs/bonus_night_forecast.svg`:
  - **Analysis 1A (OBSERVATIONAL):** Night users (`8,968`, ≥1 delivered night order since launch) vs. non-night users (`33,032`) before-to-after day orders/user/week DiD = **`-0.0066/user/week`** (`95% CI [-0.0143, +0.0010]`, `p = 0.0889`); signup-date sensitivity (`<= 2026-08-03`) includes all `42,000` users and is identical.
  - **Analysis 1B (CAUSAL, RCT only):** Day orders per assigned user since launch (`n = 42,000`, zero-order users included), `free_delivery` vs. `control` = **`+0.0326`** (`+0.95%`, `95% CI [-0.0260, +0.0912]`, `p = 0.2752`; CUPED `+0.0368`, `p = 0.1119`), matching Phase 5 exactly. Explicitly framed as measuring the ₹0 vs. ₹25 fee offer, not launching night delivery.
  - **Analysis 2 (4-Week Night Demand Forecast):** Tested seasonal naive vs. damped-trend weekly ETS (`statsmodels.tsa.exponential_smoothing.ets.ETSModel`) on a 14-day holdout (`2026-11-09` to `2026-11-22`). Seasonal naive won on pooled MAE (`9.66` vs. `9.83`; RMSE `13.44` vs. `12.85`; mean 80% coverage `91.1%` vs. `75.0%`). Refit on all 56 days to forecast 28 days (`2026-11-23` to `2026-12-20`; explicitly noted as already past and not checked against actuals, with 8 weeks highlighted as short history).
  - **28-day average break-even comparison & fee-restored assumption:** Computed 80% intervals of the 28-day average directly from `5,000` simulated paths (never averaging daily bounds). Made the Weeks 15–16 fee-restored scenario the main assumption (with 8-week average as sensitivity). Under the main fee-restored assumption (Option A ₹25-fee break-even): Bengaluru is `above` (`44.22 [40.55, 47.97]` vs. `37.20`), Mumbai `straddles` (`38.49 [35.67, 41.37]` vs. `37.14`), and Hyderabad (`20.67 [18.33, 23.00]` vs. `36.35`) & Gurugram (`20.76 [19.26, 22.29]` vs. `37.66`) are `below`.
- Added Tab 6 (`6. Bonus: Day Orders & Forecast`, labelled unaffected by sidebar filters) to `app/streamlit_app.py` (loading precomputed outputs via `app/data_loader.py`) and Section 8 (`Bonus`) to `docs/report.md` & `docs/report.pdf` via `src/render_final_docs.py --report-only` without touching `docs/cfo_memo.*`, `docs/my_memo.md`, `docs/my_ai_judgment.md`, or Section 7 (`AI Judgment`).
- Added `tests/test_bonus.py` (4 processed-only tests).

### How to Verify
1. Re-run bonus analysis and report-only PDF render:
   ```powershell
   .\.venv\Scripts\python.exe src\analyze_bonus.py
   .\.venv\Scripts\python.exe src\render_final_docs.py --report-only
   ```
2. Run the full test suite with `data/raw/` present and simulating absent `data/raw/`:
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   $env:ZIPPTO_RAW_DIR = "C:\__nonexistent_raw_dir__"; .\.venv\Scripts\pytest.exe -v -rs; Remove-Item Env:ZIPPTO_RAW_DIR
   ```

### Errors Found
- **Python 3.11 f-string nested-quote `SyntaxError` in `build_forecast_svg()` (`exit code 1`):** Double quotes inside a double-quoted f-string expression in `src/analyze_bonus.py`. **Resolution:** Extracted polyline/polygon point strings into local variables before formatting.
- **`ETSResults.simulate()` keyword argument `TypeError` (`exit code 1`):** `statsmodels 0.15.0` expects `rng=...` rather than `random_state=...`. **Resolution:** Inspected signature and passed `rng=np.random.default_rng(seed)`.
- **SVG footer legend overlapping bottom x-axis dates & 4-line trailing page in first `docs/report.pdf` render (caught via visual `read_file` PDF inspection):** Bottom date labels (`y = 508`) collided with the SVG legend (`y = 512`), and Hyderabad/Gurugram titles touched the break-even line. **Resolution:** Moved city titles above each panel box, increased vertical separation above the legend, and tightened panel height (`ph = 140`) so Section 8 fits cleanly with zero overlap.


### Phase 8 Audit Fixes (2026-12-27)
- Applied strictly the 4 requested audit fixes (zero edits to `docs/my_memo.md`, `docs/my_ai_judgment.md`, or `docs/cfo_memo.md`):
  1. **Fee-removal drop applied strictly to the `free_delivery` share (`src/analyze_bonus.py`):** Replaced pooled multiplicative scaling with weekday-matched `day_mult = (1 - p_fd) + p_fd * fd_order_factor` where `fd_order_factor = [ctrl_orders × (fd_users / ctrl_users)] / fd_orders` (leaving `control` orders untouched `× 1.0`). Added the per-city factors table to Tab 6 (`app/streamlit_app.py`) and Section 8 (`src/render_final_docs.py`), explicitly flagging **Bengaluru W15–16 (`1.0251`, `+2.51%`) as `Noise (> 1.0)`**.
  2. **Pre-launch baseline gap wording (`src/analyze_bonus.py`, `app/streamlit_app.py`, `src/render_final_docs.py`):** Replaced the unconditional baseline-imbalance claim with the actual result (`+0.0069/user/week`, `95% CI [-0.0020, +0.0157]`, `p = 0.1302`): no significant difference detected at baseline, but self-selection still prevents a causal claim.
  3. **Zero-order MAPE guard (`src/analyze_bonus.py`, `tests/test_bonus.py`):** Added `compute_mape_pct()` excluding zero-actual days (returning `None` if all days are zero) and added `test_mape_guarded_against_zero_order_days`.
  4. **Caveat & break-even wording (`src/analyze_bonus.py`, `app/streamlit_app.py`, `src/render_final_docs.py`):** Removed `"same shape in every city"` and stated explicitly that fee-restored break-even values use the **full 8-week control margin per order** (Weeks 9–16, lower noise than a 2-week slice).
- Re-exported `docs/cfo_memo.pdf` directly from `docs/my_memo.md` (`--memo-from-my-memo`, keeping the user's exact wording, **1 page**) and re-exported `docs/report.md` and `docs/report.pdf` (14 pages).
- Follow-up before commit: synced `docs/cfo_memo.md` verbatim with `docs/my_memo.md`, made `src/render_final_docs.py` use `docs/my_memo.md` by default (opt-in `--generated-memo` only), embedded `docs/my_ai_judgment.md` verbatim as Section 7 of `docs/report.md` (zero `"human review"` claims), promoted the city fee-removal factors caption to `<h4>` so it stays attached to its table across page breaks, and aligned `tests/test_final_docs.py` accordingly.
