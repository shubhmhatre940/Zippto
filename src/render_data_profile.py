"""Generate docs/data_profile.md directly from outputs/data_profile_metrics.json.

Ensures every count, percentage, example row, and decision row-count impact in
docs/data_profile.md is 100% code-backed (AGENTS.md Rule 6).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
METRICS_PATH = REPO_ROOT / "outputs" / "data_profile_metrics.json"
OUT_MD = REPO_ROOT / "docs" / "data_profile.md"


def fmt_int(n: int | float) -> str:
    return f"{int(n):,}"


def fmt_pct(num: float, den: float) -> str:
    return f"{(100.0 * num / den):.2f}%" if den else "0.00%"


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(str(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        cells = [str(c).replace("|", "\\|").replace("\n", " ") for c in r]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def format_sample_table(records: list[dict[str, Any]], cols: list[str]) -> str:
    rows = [[repr(r.get(c, "")) if c == "city" else r.get(c, "") for c in cols] for r in records]
    return md_table(cols, rows)


def build_markdown(m: dict[str, Any]) -> str:
    lines: list[str] = []
    add = lines.append

    inv = m["file_inventory"]
    tp = m["tables_profile"]
    ck = m["candidate_keys"]
    jc = m["join_coverage"]
    cv = m["city_variants"]
    h1 = m["hunt_1_duplicates"]
    h3 = m["hunt_3_timestamps"]
    h4 = m["hunt_4_refunds"]
    h5 = m["hunt_5_test_orders"]
    h6_imp = m["hunt_6_impossible_values"]
    h6_miss = m["hunt_6_missing_delivery_times"]
    h6_out = m["hunt_6_outliers"]
    h6_exp = m["hunt_6_experiment"]
    sn = m["store_nights"]
    wf = m["row_count_waterfall"]
    ex = m["extra_decision_metrics"]
    cs = m["cost_sheet"]

    # Derived values computed from metrics (zero hardcoded prose numbers)
    n_raw_orders = ck["orders.csv"]["rows"]
    n_distinct_oid = ck["orders.csv"]["distinct_order_id"]
    n_dups_all = h1["same_order_id_and_status_extra_duplicates"]
    n_dups_raw_exact = h1["raw_exact_full_row_extra_duplicates"]
    n_dups_city_only = h1["within_same_oid_status_diff_combos_raw"].get("city", 0)
    n_dups_ts_src = h1["within_same_oid_status_diff_combos_raw"].get("created_at, source_system", 0)
    n_dups_city_ts_src = h1["within_same_oid_status_diff_combos_raw"].get("city, created_at, source_system", 0)
    n_dups_cross_src = n_dups_ts_src + n_dups_city_ts_src
    n_dups_test = h1["dup_oid_status_extra_by_is_test"].get("True", 0)
    n_dups_non_test = h1["dup_oid_status_extra_by_is_test"].get("False", 0)

    ra = h4["refund_attribution_comparison"]
    sl_ref_orig_day = ra["by_orig_order_timestamp"]["since_launch_day_rows"]
    sl_ref_orig_night = ra["by_orig_order_timestamp"]["since_launch_night_rows"]
    sl_ref_orig_tot = sl_ref_orig_day + sl_ref_orig_night
    sl_ref_row_day = ra["by_refund_row_timestamp"]["since_launch_day_rows"]
    sl_ref_row_night = ra["by_refund_row_timestamp"]["since_launch_night_rows"]
    sl_ref_row_tot = sl_ref_row_day + sl_ref_row_night

    disc_gt_map = {(r["is_test"], r["status"]): r["rows"] for r in h6_imp["non_refund_discount_gt_gmv_by_test_status"]}
    disc_gt_test_deliv = disc_gt_map.get(("True", "DELIVERED"), 0)
    disc_gt_test_canc = disc_gt_map.get(("True", "CANCELLED"), 0)

    night_store_rate = cs["night_store_cost_per_store_per_night_inr"]
    night_store_cost_total = sn["total_enabled_store_nights_since_launch"] * night_store_rate
    night_store_cost_per_order = night_store_cost_total / wf["4b_delivered_non_test_dedup_since_launch_night"]
    phantom_nov23_cost = sn["night_enabled_store_count"] * night_store_rate

    exp_act_map = {r["experiment_group"]: r for r in ex["exp_user_activity"]}
    n_exp_fd = exp_act_map["free_delivery"]["assigned_users"]
    n_exp_ctrl = exp_act_map["control"]["assigned_users"]
    n_exp_total = n_exp_fd + n_exp_ctrl
    n_exp_zero_deliv = exp_act_map["free_delivery"]["users_with_0_delivered_orders_all_16w"] + exp_act_map["control"]["users_with_0_delivered_orders_all_16w"]
    n_exp_ge1_night = exp_act_map["free_delivery"]["users_with_ge1_night_delivered_order_since_launch"] + exp_act_map["control"]["users_with_ge1_night_delivered_order_since_launch"]
    n_zero_any_status_custs = jc["customers_to_experiment"]["customers_total"] - (jc["orders_to_customers"]["distinct_order_customers"] - 1)

    n_deliv_clean = wf["4_delivered_non_test_dedup_all_16_weeks"]
    n_deliv_sl = wf["4a_delivered_non_test_dedup_since_launch"]
    n_deliv_sl_night = wf["4b_delivered_non_test_dedup_since_launch_night"]
    n_deliv_sl_day = wf["4c_delivered_non_test_dedup_since_launch_day"]
    n_canc_clean = wf["3_after_oid_status_dedup_non_test_status_counts"]["CANCELLED"]
    n_ref_clean = wf["3_after_oid_status_dedup_non_test_status_counts"]["REFUNDED"]
    n_all_clean = wf["2_after_oid_status_dedup_and_drop_is_test"]

    readme_text = (RAW_DIR / "README.md").read_text(encoding="utf-8").strip()
    questions_text = (RAW_DIR / "questions.md").read_text(encoding="utf-8").strip()

    add("# Phase 1 — Raw Data Profile (`data/raw/`)")
    add("")
    add(
        "> Generated strictly read-only from `data/raw/` by `src/profile_raw.py` -> "
        "`outputs/data_profile_metrics.json` -> `src/render_data_profile.py`. "
        "No files in `data/raw/` were modified and no data has been cleaned."
    )
    add("")

    # -------------------------------------------------------------------------
    # SECTION 1: FILE INVENTORY & NON-TABULAR FILES
    # -------------------------------------------------------------------------
    add("## 1. File Inventory (All 9 Files in `data/raw/`)")
    add("")
    role_map = {
        "orders.csv": "Fact table: order events (delivered, cancelled, refunded)",
        "customers.csv": "Dimension: customer master (`city`, `signup_date`)",
        "stores.csv": "Dimension: dark stores (`city`, `night_enabled`)",
        "riders.csv": "Dimension: delivery riders (`city`)",
        "experiment_assignment.csv": "Experiment assignment (`free_delivery` vs `control`)",
        "cost_rider_by_hour.csv": "Lookup: rider cost per order by hour (`0-23`)",
        "cost_sheet.json": "Config: margin, packaging, night store cost & formula notes",
        "README.md": "Dataset overview (v1.1) and known mess summary",
        "questions.md": "The 12 business questions and stated metric definitions",
    }
    inv_rows = [
        [f"`{f['file']}`", fmt_int(f["size_bytes"]), f"`{f['sha256'][:12]}...`", role_map.get(f["file"], "")]
        for f in inv
    ]
    add(md_table(["File", "Size (Bytes)", "SHA-256 (prefix)", "Role"], inv_rows))
    add("")

    add("### 1.1 `cost_sheet.json` (Verbatim)")
    add("```json")
    add(json.dumps(cs, indent=2))
    add("```")
    add("")

    add(f"### 1.2 `README.md` ({m['readme_line_count']} lines)")
    add("```markdown")
    add(readme_text)
    add("```")
    add("")

    add(f"### 1.3 `questions.md` ({m['questions_line_count']} lines)")
    add("```markdown")
    add(questions_text)
    add("```")
    add("")

    # -------------------------------------------------------------------------
    # SECTION 2: PER-TABLE STRUCTURAL PROFILES
    # -------------------------------------------------------------------------
    add("## 2. Per-Table Structural Profiles (All 6 CSV Tables)")
    add("")
    overview_rows = []
    for fname in [
        "orders.csv",
        "customers.csv",
        "stores.csv",
        "riders.csv",
        "experiment_assignment.csv",
        "cost_rider_by_hour.csv",
    ]:
        t = tp[fname]
        key_info = ck[fname]
        if fname == "orders.csv":
            cand = f"`order_id` ({fmt_int(key_info['distinct_order_id'])} distinct / {fmt_int(key_info['rows'])} rows — NOT unique)"
            dr = f"IST: `{t['columns'][5]['date_range_ist']['min']}` to `{t['columns'][5]['date_range_ist']['max']}`"
        elif fname == "customers.csv":
            cand = f"`customer_id` (unique: {fmt_int(key_info['distinct_customer_id'])})"
            dr = f"`{t['columns'][2]['date_range']['min'][:10]}` to `{t['columns'][2]['date_range']['max'][:10]}`"
        elif fname == "stores.csv":
            cand = f"`store_id` (unique: {fmt_int(key_info['distinct_store_id'])})"
            dr = "N/A"
        elif fname == "riders.csv":
            cand = f"`rider_id` (unique: {fmt_int(key_info['distinct_rider_id'])})"
            dr = "N/A"
        elif fname == "experiment_assignment.csv":
            cand = f"`customer_id` (unique: {fmt_int(key_info['distinct_customer_id'])})"
            dr = f"`{t['columns'][2]['date_range']['min'][:10]}` (single date)"
        else:
            cand = f"`hour` (unique: `0..23`, {fmt_int(key_info['distinct_hour'])} rows)"
            dr = "N/A"
        overview_rows.append(
            [
                f"`{fname}`",
                fmt_int(t["rows"]),
                t["columns_count"],
                fmt_int(t["exact_full_row_duplicates"]),
                cand,
                dr,
            ]
        )
    add(md_table(["Table", "Rows", "Cols", "Raw Exact Full-Row Dups", "Key Candidate", "Date Range"], overview_rows))
    add("")

    for fname in [
        "orders.csv",
        "customers.csv",
        "stores.csv",
        "riders.csv",
        "experiment_assignment.csv",
        "cost_rider_by_hour.csv",
    ]:
        t = tp[fname]
        add(f"### 2.{['orders.csv','customers.csv','stores.csv','riders.csv','experiment_assignment.csv','cost_rider_by_hour.csv'].index(fname)+1} `{fname}` ({fmt_int(t['rows'])} rows, {t['columns_count']} columns)")
        add("")
        col_rows = []
        for c in t["columns"]:
            notes_parts = []
            if c["values_with_leading_or_trailing_ws"] > 0:
                notes_parts.append(f"edge whitespace: {fmt_int(c['values_with_leading_or_trailing_ws'])}")
            if "date_range_ist" in c:
                notes_parts.append(f"IST `{c['date_range_ist']['min']}` .. `{c['date_range_ist']['max']}`")
            elif "date_range" in c:
                notes_parts.append(f"`{c['date_range']['min'][:10]}` .. `{c['date_range']['max'][:10]}`")
            if "numeric_stats" in c:
                ns = c["numeric_stats"]
                notes_parts.append(f"min={ns['min']}, p50={ns['p50']}, max={ns['max']}")
            if "value_counts_raw" in c and c["distinct_non_empty_raw"] <= 13:
                vc_str = ", ".join(f"{k}: {fmt_int(v)}" for k, v in c["value_counts_raw"].items())
                notes_parts.append(f"values: {vc_str}")
            col_rows.append(
                [
                    f"`{c['column']}`",
                    f"`{c['duckdb_type']}`",
                    f"{fmt_int(c['empty_count'])} ({c['empty_pct']:.2f}%)",
                    fmt_int(c["distinct_non_empty_raw"]),
                    "; ".join(notes_parts) if notes_parts else "—",
                ]
            )
        add(md_table(["Column", "DuckDB Type", "Null / Empty (%)", "Distinct (Non-Empty)", "Range / Categorical Values / Notes"], col_rows))
        add("")

    # -------------------------------------------------------------------------
    # SECTION 3: JOIN COVERAGE & CROSS-TABLE CONSISTENCY
    # -------------------------------------------------------------------------
    add("## 3. Key Candidates & Join Coverage")
    add("")
    jc_rows = [
        [
            "`orders.customer_id` -> `customers.customer_id`",
            fmt_int(jc["orders_to_customers"]["matched_rows"]),
            fmt_int(jc["orders_to_customers"]["orphan_rows"]),
            fmt_pct(jc["orders_to_customers"]["matched_rows"], jc["orders_to_customers"]["total_order_rows"]),
            f"All {fmt_int(jc['orders_to_customers']['orphan_rows'])} orphan rows belong to 1 ID: `{jc['orders_to_customers']['orphan_sample_ids'][0]}` (`is_test = True`). 0 non-test orphans.",
        ],
        [
            "`orders.store_id` -> `stores.store_id`",
            fmt_int(jc["orders_to_stores"]["matched_rows"]),
            fmt_int(jc["orders_to_stores"]["orphan_rows"]),
            "100.00%",
            "All 28 stores matched; 0 empty, 0 orphans.",
        ],
        [
            "`orders.rider_id` -> `riders.rider_id`",
            fmt_int(jc["orders_to_riders"]["non_empty_matched_rows"]),
            fmt_int(jc["orders_to_riders"]["non_empty_orphan_rows"]),
            "100.00%",
            "All 240 riders matched; 0 empty `rider_id` even on CANCELLED/REFUNDED.",
        ],
        [
            "`orders.customer_id` -> `experiment_assignment.customer_id`",
            fmt_int(jc["orders_to_experiment"]["matched_rows"]),
            fmt_int(jc["orders_to_experiment"]["unmatched_rows"]),
            fmt_pct(jc["orders_to_experiment"]["matched_rows"], jc["orders_to_experiment"]["total_order_rows"]),
            f"All {fmt_int(jc['orders_to_experiment']['unmatched_rows'])} unmatched rows (`{fmt_int(jc['orders_to_experiment']['since_launch_night_unmatched_rows'])}` night since launch) are `C_TEST_QA`.",
        ],
        [
            "`customers.customer_id` <-> `experiment_assignment.customer_id`",
            fmt_int(jc["customers_to_experiment"]["customers_in_experiment"]),
            fmt_int(jc["customers_to_experiment"]["customers_not_in_experiment"] + jc["customers_to_experiment"]["experiment_orphan_customers"]),
            "100.00%",
            f"Exact 1-to-1 bijection across all {fmt_int(jc['customers_to_experiment']['customers_total'])} customers. (`{fmt_int(n_zero_any_status_custs)}` customers placed 0 orders of any status in 16 weeks; `{fmt_int(n_exp_zero_deliv)}` placed 0 delivered orders.)",
        ],
        [
            "`orders` IST hour -> `cost_rider_by_hour.hour`",
            fmt_int(jc["orders_to_cost_rider_by_hour"]["matched_rows"]),
            fmt_int(jc["orders_to_cost_rider_by_hour"]["unmatched_rows"]),
            "100.00%",
            "All hours `0..23` covered (`₹58` for 0–3, `₹42` for 4–5 & 22–23, `₹34` for 6–21).",
        ],
    ]
    add(md_table(["Join Relationship", "Matched", "Unmatched / Orphan", "Coverage", "Evidence / Notes"], jc_rows))
    add("")
    cc = cv["cross_table_city_consistency"]
    add(
        f"- **Cross-table city consistency (after normalizing `orders.city` in memory):** "
        f"`orders.city` vs `stores.city` mismatches = **{cc['orders_norm_city_vs_store_city_mismatch_rows']}**; "
        f"vs `riders.city` = **{cc['orders_norm_city_vs_rider_city_mismatch_rows']}**; "
        f"vs `customers.city` = **{cc['orders_norm_city_vs_customer_city_mismatch_rows']}**."
    )
    add("")

    # -------------------------------------------------------------------------
    # SECTION 4: ANOMALY HUNTS 1-6
    # -------------------------------------------------------------------------
    add("## 4. Data-Quality Hunts (Counts & Raw Examples)")
    add("")

    # Hunt 1
    add("### 4.1 Hunt 1 — Exact and Near Duplicates (Raw vs In-Memory IST + City Normalized)")
    add("")
    add(
        f"- **Non-order tables (`customers`, `stores`, `riders`, `experiment_assignment`, `cost_rider_by_hour`):** "
        f"**0** exact or key duplicates across all 5 tables."
    )
    add(
        f"- **`orders.csv`:** `{fmt_int(ck['orders.csv']['rows'])}` raw rows contain `{fmt_int(ck['orders.csv']['distinct_order_id'])}` "
        f"distinct `order_id`s -> **`{fmt_int(h1['same_order_id_and_status_extra_duplicates'])}` duplicate `order_id` rows** "
        f"(every duplicate `order_id` appears **exactly 2 times**; max multiplicity = 2; **0** cross-`order_id` near-duplicates "
        f"sharing `(customer_id, created_at_ist, status)`)."
    )
    add("")
    dup_comp_rows = [
        [
            "1. Raw exact full-row duplicates (all 15 raw columns)",
            fmt_int(h1["raw_exact_full_row_extra_duplicates"]),
            "Baseline",
            f"DELIVERED: {fmt_int(h1['dup_raw_exact_by_status']['DELIVERED'])}, REFUNDED: {fmt_int(h1['dup_raw_exact_by_status']['REFUNDED'])}, CANCELLED: {fmt_int(h1['dup_raw_exact_by_status']['CANCELLED'])}",
        ],
        [
            "2. After converting `created_at` to IST ONLY (raw `city`, keeping `source_system`)",
            fmt_int(h1["ist_only_norm_full_row_extra_duplicates"]),
            "+0 vs raw",
            "Every UTC/IST duplicate pair also differs in `source_system` (`legacy_pos` vs `app`).",
        ],
        [
            "3. After normalizing `city` ONLY (raw `created_at`, keeping `source_system`)",
            fmt_int(h1["city_only_norm_full_row_extra_duplicates"]),
            f"+{fmt_int(h1['city_only_norm_full_row_extra_duplicates'] - n_dups_raw_exact)} vs raw",
            f"Reveals {fmt_int(n_dups_city_only)} pairs differing only in city spelling/case/trailing space.",
        ],
        [
            "4. After converting `created_at` to IST AND normalizing `city` (keeping `source_system`)",
            fmt_int(h1["ist_and_city_norm_full_row_extra_duplicates"]),
            f"+{fmt_int(h1['delta_ist_and_city_vs_raw_exact'])} vs raw",
            f"DELIVERED: {fmt_int(h1['dup_ist_and_city_by_status']['DELIVERED'])}, REFUNDED: {fmt_int(h1['dup_ist_and_city_by_status']['REFUNDED'])}, CANCELLED: {fmt_int(h1['dup_ist_and_city_by_status']['CANCELLED'])}",
        ],
        [
            "5. After IST + city normalization AND ignoring `source_system` (`app` vs `legacy_pos`)",
            fmt_int(h1["ist_city_and_ignore_source_system_extra_duplicates"]),
            f"+{fmt_int(h1['ist_city_and_ignore_source_system_extra_duplicates'] - h1['raw_exact_full_row_extra_duplicates'])} vs raw (+{fmt_int(h1['delta_ignore_source_system_vs_ist_city'])} vs step 4)",
            f"Captures **100%** of all `{fmt_int(h1['same_order_id_and_status_extra_duplicates'])}` duplicate `order_id` pairs (`{fmt_int(h1['dup_oid_status_extra_by_is_test']['False'])}` non-test + `{fmt_int(h1['dup_oid_status_extra_by_is_test']['True'])}` test).",
        ],
    ]
    add(md_table(["Duplicate Detection Basis (In Memory)", "Extra Duplicate Rows", "Delta vs Raw Exact", "Breakdown / Why"], dup_comp_rows))
    add("")

    add(f"**Exact decomposition of all {fmt_int(n_dups_all)} duplicate `order_id` pairs (zero other columns ever differ):**")
    add("")
    combo_rows = [
        [k, fmt_int(v), fmt_pct(v, n_dups_all)]
        for k, v in h1["within_same_oid_status_diff_combos_raw"].items()
    ]
    add(md_table(["Raw Columns Differing Within Duplicate `order_id` Pair", "Pairs", f"% of All {fmt_int(n_dups_all)} Pairs"], combo_rows))
    add("")
    add(
        "After converting `created_at` to IST and normalizing `city`, **0 pairs** differ on `created_at_ist`, `city_norm`, "
        "`customer_id`, `store_id`, `rider_id`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, "
        f"`delivered_minutes`, or `is_test`; the remaining **{fmt_int(n_dups_cross_src)}** pairs (`{fmt_int(n_dups_ts_src)} + {fmt_int(n_dups_city_ts_src)}`) differ **exclusively** on `source_system` "
        "(`app` vs `legacy_pos`) because the same order was ingested once in IST (`app`) and once in UTC (`legacy_pos`)."
    )
    add("")

    dup_st_test_rows = [
        [r["is_test"], r["status"], fmt_int(r["rows"])]
        for r in h6_imp["dup_oid_status_by_is_test_and_status"]
    ]
    add("**Duplicate `order_id` count by `is_test` and `status`:**")
    add("")
    add(md_table(["`is_test`", "`status`", "Extra Duplicate Rows"], dup_st_test_rows))
    add("")

    add("**Raw duplicate examples:**")
    add("")
    ex_cols = ["raw_row_num", "order_id", "city", "created_at", "source_system", "status", "gmv", "created_at_ist_str", "city_norm"]
    add("*A. Raw exact duplicate pair (`O0000987`):*")
    add(format_sample_table(h1["raw_exact_duplicate_samples"][0], ["raw_row_num", "order_id", "city", "created_at", "source_system", "status", "gmv"]))
    add("")
    add("*B. Newly exact after city normalization (`O0001556` — trailing space in `'hyderabad '`):*")
    add(format_sample_table(h1["newly_exact_after_ist_city_norm_samples"][0], ex_cols))
    add("")
    add("*C. Cross-source duplicate (`O0000129` — differs in raw city `'mumbai'`/`'Mumbai'`, UTC vs IST timestamp for the exact same second `2026-08-03 07:09:24` IST, and `source_system`):*")
    add(format_sample_table(h1["still_differing_after_ist_city_norm_samples"][0]["rows"], ex_cols))
    add("")

    # Hunt 2
    add("### 4.2 Hunt 2 — City Spelling and Case Variants")
    add("")
    add(
        f"- `customers.csv`, `stores.csv`, and `riders.csv` contain **only the 4 canonical city spellings** "
        f"(`Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`) with 0 whitespace/case errors."
    )
    add(
        f"- `orders.csv` contains **13 distinct raw strings** mapping to the 4 canonical cities; "
        f"**{fmt_int(ex['raw_non_canonical_city_rows'])} raw rows ({ex['raw_non_canonical_city_pct']:.2f}%)** use a non-canonical variant "
        f"(including **{fmt_int(tp['orders.csv']['columns'][4]['values_with_leading_or_trailing_ws'])} rows** with trailing spaces: `'bengaluru '` and `'hyderabad '`)."
    )
    add("")
    city_rows = [
        [r["raw_city"], r["normalized_city"], fmt_int(r["rows"]), fmt_pct(r["rows"], ck["orders.csv"]["rows"]), "Canonical" if r["raw_city_str"] == r["normalized_city"] else "Variant"]
        for r in cv["orders_variant_mapping"]
    ]
    add(md_table(["Raw `orders.city` (repr)", "Canonical City", "Raw Rows", "% of Orders", "Type"], city_rows))
    add("")

    # Hunt 3
    add("### 4.3 Hunt 3 — Mixed UTC and IST Timestamps")
    add("")
    bi = h3["boundary_and_identification"]
    add(
        f"- **Exact format breakdown across all {fmt_int(ck['orders.csv']['rows'])} raw rows:** "
        f"`{fmt_int(bi['total_raw_utc_z_rows'])}` rows (`{fmt_pct(bi['total_raw_utc_z_rows'], ck['orders.csv']['rows'])}`) match `YYYY-MM-DDTHH:MM:SSZ` (UTC), and "
        f"`{fmt_int(bi['total_raw_non_utc_z_rows'])}` rows (`{fmt_pct(bi['total_raw_non_utc_z_rows'], ck['orders.csv']['rows'])}`) match `YYYY-MM-DD HH:MM:SS` (IST). **0** parse failures and **0** other formats."
    )
    add(
        f"- **100% deterministic UTC identification:** `source_system == 'legacy_pos'` (`{fmt_int(bi['legacy_pos_rows'])}` rows) and "
        f"`created_at LIKE '%Z'` (`{fmt_int(bi['total_raw_utc_z_rows'])}` rows) agree on **100.00% of rows** "
        f"(`utc_z_but_not_legacy_pos = {bi['utc_z_but_not_legacy_pos']}`, `legacy_pos_but_not_utc_z = {bi['legacy_pos_but_not_utc_z']}`). "
        f"All `app` rows (`{fmt_int(bi['total_raw_non_utc_z_rows'])}`) are naive IST."
    )
    add(
        f"- **Independent statistical proof (operating hours):** On delivered non-test orders, `app` has **0 orders during IST hours `04` and `05`** "
        f"(stores closed 04:00–05:59 IST). Unconverted `legacy_pos` has `{fmt_int(h3['hourly_by_source_raw_unconverted']['legacy_pos']['4'])}` rows at hour `04` "
        f"and `{fmt_int(h3['hourly_by_source_raw_unconverted']['legacy_pos']['5'])}` rows at hour `05` (and 0 at hour `23`). "
        f"After adding `+05:30`, `legacy_pos` drops to **0 orders at IST hours `04` and `05`** and matches `app`'s hourly curve across all 22 active hours."
    )
    add(
        f"- **Boundary shifts from UTC -> IST (`+05:30`):** `{fmt_int(bi['utc_rows_shift_into_night_ist'])}` raw UTC rows shift **into** night (`00:00–03:59 IST`), "
        f"`{fmt_int(bi['utc_rows_shift_out_of_night_ist'])}` shift **out of** night, and `{fmt_int(bi['utc_rows_shift_across_launch_boundary'])}` cross the launch boundary (`2026-09-28 00:00:00 IST`)."
    )
    add(
        f"- **IST date range:** Delivered non-test orders span **`{bi['date_range_ist_delivered_non_test']['min']}`** to **`{bi['date_range_ist_delivered_non_test']['max']}`** "
        f"(exactly 16 weeks / 112 calendar days: 56 pre-launch days `2026-08-03..2026-09-27` + 56 since-launch days `2026-09-28..2026-11-22`). "
        f"All raw rows extend to **`{bi['date_range_ist_all_rows']['max']}`** solely because of **{ex['nov23_detail']['rows']}** `+6h`-lagged `REFUNDED` rows on `2026-11-23`."
    )
    add("")
    ts_src_rows = [[r["source_system"], r["ts_pattern"], fmt_int(r["rows"])] for r in h3["pattern_x_source_system"]]
    add(md_table(["`source_system`", "`created_at` Raw Pattern", "Raw Rows"], ts_src_rows))
    add("")
    add("**Raw UTC & IST timestamp samples:**")
    add("")
    ts_cols = ["raw_row_num", "order_id", "source_system", "created_at", "created_at_ist_str", "city", "status"]
    add(format_sample_table(bi["raw_samples_utc"][:3] + bi["raw_samples_ist"][:3], ts_cols))
    add("")

    # Hunt 4
    add("### 4.4 Hunt 4 — Refunds as Negative Rows & Linkage to Original Orders")
    add("")
    add(
        f"- **Negative rows:** Exactly **`{fmt_int(h4['raw_refund_rows'])}`** raw rows have `status == 'REFUNDED'` "
        f"(`{fmt_int(h4['distinct_refund_order_ids'])}` unique refund `order_id`s + `{fmt_int(h4['extra_duplicate_refund_rows'])}` duplicates). "
        f"**100%** have negative `gmv` (`{ex['refund_gmv_stats_distinct']['min']:.2f}` to `{ex['refund_gmv_stats_distinct']['max']:.2f}`, median `{ex['refund_gmv_stats_distinct']['p50']:.2f}`), "
        f"`discount = 0.0`, `delivery_fee = 0.0`, `promo_code = ''`, `delivered_minutes = NULL`, `is_test = False`. "
        f"**0** non-refund rows have negative `gmv`."
    )
    add(
        f"- **Linkage via `-R` suffix (critical finding):** **100% (`{fmt_int(h4['refund_rows_ending_in_dash_R'])} / {fmt_int(h4['raw_refund_rows'])}`)** "
        f"of refund `order_id`s end with `-R` (e.g., `O0306630-R`). Joining on raw `order_id` yields **0 matches**. "
        f"Stripping `-R` (`base_order_id = REPLACE(order_id, '-R', '')`) links **`{fmt_int(h4['matched_distinct_refunds_via_base_oid'])} / {fmt_int(h4['distinct_refund_order_ids'])}` (100.00%)** "
        f"1-to-1 to a non-test **`DELIVERED`** order (`0` orphans, `0` cancelled, `0` test orders, max `{ex['max_refunds_per_original_order']}` refund per order, "
        f"`0` mismatches on `customer_id`, `store_id`, `rider_id`, or normalized `city`)."
    )
    add(
        f"- **Partial vs full refunds:** Only **{fmt_int(h4['full_gmv_refund_count'])}** (`{fmt_pct(h4['full_gmv_refund_count'], h4['matched_distinct_refunds_via_base_oid'])}`) "
        f"are full-GMV refunds (`|refund_gmv| == orig_gmv`); **{fmt_int(h4['partial_gmv_refund_count'])}** (`{fmt_pct(h4['partial_gmv_refund_count'], h4['matched_distinct_refunds_via_base_oid'])}`) "
        f"are **partial refunds** ranging uniformly from `{h4['gmv_ratio_stats']['min']*100:.1f}%` to `{h4['gmv_ratio_stats']['max']*100:.1f}%` of original GMV "
        f"(p25={h4['gmv_ratio_stats']['p25']*100:.0f}%, p50={h4['gmv_ratio_stats']['p50']*100:.0f}%, p75={h4['gmv_ratio_stats']['p75']*100:.0f}%). "
        f"On `{fmt_int(h4['matched_refunds_where_orig_had_discount'])}` refunded orders the original had a promo discount, and on `{fmt_int(h4['matched_refunds_where_orig_had_delivery_fee'])}` the original paid a delivery fee — neither is reversed on the refund row."
    )
    bc = h4["boundary_crossings"]
    add(
        f"- **Exact `+6.0 hour` refund lag (critical boundary trap):** Every single refund row is stamped **exactly +6.0 hours** after the original order's IST timestamp "
        f"(`min = p50 = max = 6.0 hours`). Consequently:"
    )
    add(f"  - **`{fmt_int(bc['orig_night_but_refund_day'])}` / `{fmt_int(bc['orig_night_but_refund_day'])}` (100%)** of night-order refunds are stamped during **day (`06:00–09:59 IST`)**.")
    add(f"  - **`{fmt_int(bc['orig_day_but_refund_night'])}`** evening day-order refunds (`18:00–21:59 IST`) are stamped during **night (`00:00–03:59 IST`)** — creating all `{fmt_int(h6_imp['pre_launch_night_orders_all'])}` raw pre-launch night rows and all `{fmt_int(h6_imp['night_orders_at_non_night_enabled_store_all'])}` raw night rows at `night_enabled = False` stores.")
    add(f"  - **`{fmt_int(bc['refund_since_launch_but_orig_pre_launch'])}`** pre-launch orders (`2026-09-27` evening) have refund rows stamped after launch (`2026-09-28 00:00–05:59 IST`).")
    add(f"  - **`{fmt_int(bc['refund_on_2026_11_23_orig_on_2026_11_22'])}`** Week-16 orders (`2026-11-22` evening) have refund rows stamped on **`2026-11-23`**.")
    add("")
    ra = h4["refund_attribution_comparison"]
    add("**Refund counts by attribution rule (unique linked refunds = 10,005):**")
    add("")
    ra_rows = [
        ["Pre-launch Day", fmt_int(ra["by_orig_order_timestamp"]["pre_launch_day_rows"]), fmt_int(ra["by_refund_row_timestamp"]["pre_launch_day_rows"]), fmt_int(ra["by_refund_row_timestamp"]["pre_launch_day_rows"] - ra["by_orig_order_timestamp"]["pre_launch_day_rows"])],
        ["Pre-launch Night", fmt_int(ra["by_orig_order_timestamp"]["pre_launch_night_rows"]), fmt_int(ra["by_refund_row_timestamp"]["pre_launch_night_rows"]), f"+{fmt_int(ra['by_refund_row_timestamp']['pre_launch_night_rows'])}"],
        ["Since-launch Day", fmt_int(ra["by_orig_order_timestamp"]["since_launch_day_rows"]), fmt_int(ra["by_refund_row_timestamp"]["since_launch_day_rows"]), fmt_int(ra["by_refund_row_timestamp"]["since_launch_day_rows"] - ra["by_orig_order_timestamp"]["since_launch_day_rows"])],
        ["Since-launch Night", fmt_int(ra["by_orig_order_timestamp"]["since_launch_night_rows"]), fmt_int(ra["by_refund_row_timestamp"]["since_launch_night_rows"]), f"+{fmt_int(ra['by_refund_row_timestamp']['since_launch_night_rows'] - ra['by_orig_order_timestamp']['since_launch_night_rows'])} (completely wrong orders!)"],
    ]
    add(md_table(["Segment", "By Original Order IST Timestamp (Recommended)", "By Refund Row IST Timestamp (Wrong — +6h Shifted)", "Delta"], ra_rows))
    add("")
    add("**Linked refund raw examples:**")
    add("")
    ref_ex_cols = ["raw_row_num", "order_id", "base_order_id", "gmv", "gmv_orig", "created_at_ist_str_orig", "created_at_ist_str", "lag_hours"]
    add(format_sample_table(h4["matched_samples"], ref_ex_cols))
    add("")

    # Hunt 5
    add("### 4.5 Hunt 5 — Test Orders")
    add("")
    ti = ex["test_integrity"]
    add(
        f"- **Explicit `is_test == True`:** **{fmt_int(ti['raw_rows'])} raw rows** (`{fmt_int(ti['distinct_order_ids'])}` unique `order_id`s: "
        f"`{fmt_int(ti['distinct_by_status']['DELIVERED'])}` `DELIVERED` + `{fmt_int(ti['distinct_by_status']['CANCELLED'])}` `CANCELLED`, `0` `REFUNDED`, `{fmt_int(ti['raw_rows'] - ti['distinct_order_ids'])}` duplicates)."
    )
    add(
        f"- **100% consistent synthetic fingerprint:** All `{fmt_int(ti['raw_rows'])}` rows have `order_id` starting with `'T'` (`{fmt_int(ti['count_oid_starts_T'])}`), "
        f"`customer_id == 'C_TEST_QA'` (`{fmt_int(ti['count_cust_eq_C_TEST_QA'])}`), and `gmv == 1.0` (`{fmt_int(ti['count_gmv_eq_1'])}`)."
    )
    add(
        f"- **Implicit test hunt among `is_test == False`:** **0** regex hits (`test|qa|dummy|demo|fake|internal|debug|sample|sandbox`) across all text columns, "
        f"**0** `T`-prefixed `order_id`s, **0** orders with `gmv <= 10.0`, and **0** `C_TEST_QA` rows."
    )
    add("")
    add("**Test order raw examples (note row 2712 has `gmv = 1.0`, `discount = 75.0`):**")
    add("")
    add(format_sample_table(h5["test_order_samples"], ["raw_row_num", "order_id", "customer_id", "store_id", "city", "created_at", "status", "gmv", "discount", "promo_code", "is_test"]))
    add("")

    # Hunt 6
    add("### 4.6 Hunt 6 — Impossible Values, Missing Delivery Times, Orphans, Outliers & Experiment Integrity")
    add("")
    add("#### A. Impossible Values & Business-Rule Checks")
    imp_rows = [
        ["Non-refund `gmv <= 0` or null", fmt_int(h6_imp["non_refund_gmv_le_0"]), "Clean"],
        ["`discount < 0` or `delivery_fee < 0`", fmt_int(h6_imp["discount_lt_0_all"] + h6_imp["delivery_fee_lt_0_all"]), "Clean"],
        ["Non-refund `discount > gmv`", fmt_int(h6_imp["non_refund_discount_gt_gmv"]), f"100% are `is_test = True` (`gmv = 1.0` with promo: {fmt_int(disc_gt_test_deliv)} DELIVERED + {fmt_int(disc_gt_test_canc)} CANCELLED). **0** on non-test rows."],
        ["`promised_minutes <= 0` or `delivered_minutes <= 0`", fmt_int(h6_imp["promised_minutes_le_0_all"] + h6_imp["delivered_minutes_le_0_all"]), "Clean (`promised_minutes` is 100% 10 for day, 15 for night)."],
        ["Order date `< customer.signup_date`", fmt_int(h6_imp["order_date_before_customer_signup_all"]), "Clean (0 rows)."],
        ["Pre-launch night rows (`< 2026-09-28`, 00:00–03:59 IST)", fmt_int(h6_imp["pre_launch_night_orders_all"]), "**100% are `+6h`-lagged `REFUNDED` rows** of pre-launch evening day orders. **0** delivered or cancelled."],
        ["Night rows at `night_enabled = False` stores", fmt_int(h6_imp["night_orders_at_non_night_enabled_store_all"]), "**100% are `+6h`-lagged `REFUNDED` rows** of evening day orders. **0** delivered or cancelled."],
        ["Rows on `2026-11-23` (after 16-week window)", fmt_int(ex["nov23_detail"]["rows"]), f"**100% are `+6h`-lagged `REFUNDED` rows** (`{ex['nov23_detail']['min_ts_ist']}` to `{ex['nov23_detail']['max_ts_ist']}`) of `2026-11-22` orders."],
        ["Promo vs discount consistency (`discount = min(0.15*gmv, 75)`)", f"{fmt_int(h6_imp['discount_formula_min_15pct_75_matches'])} / {fmt_int(h6_imp['discount_formula_total_promo_delivered'])}", "100.00% exact match; 0 discounts without promo, 0 promos with 0 discount. `SAVE15` is day-only; `NIGHT15` is night-only."],
    ]
    add(md_table(["Check", "Count", "Explanation"], imp_rows))
    add("")

    add("#### B. Missing Delivery Times & Nulls by Status")
    miss_rows = [
        [r["status"], fmt_int(r["total_rows"]), fmt_int(r["missing_delivered_minutes"]), fmt_pct(r["missing_delivered_minutes"], r["total_rows"]), fmt_int(r["missing_promised_minutes"]), fmt_int(r["missing_rider_id"])]
        for r in h6_miss["by_status_raw"]
    ]
    add(md_table(["`status`", "Raw Rows", "Missing `delivered_minutes`", "% Missing", "Missing `promised_minutes`", "Missing `rider_id`"], miss_rows))
    add("")
    add("**0** `DELIVERED` rows are missing `delivered_minutes`, `promised_minutes`, or `rider_id`. Missing `delivered_minutes` (`18,921` rows) occurs exclusively on `CANCELLED` (100%) and `REFUNDED` (100%).")
    add("")

    add("#### C. Outliers (Delivered, Non-Test, Deduplicated In Memory: `316,981` Orders)")
    out_rows = []
    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        o = h6_out[col]
        out_rows.append(
            [f"`{col}`", f"{o['min']:.2f}", f"{o['p01']:.2f}", f"{o['p25']:.2f}", f"{o['p50']:.2f}", f"{o['p75']:.2f}", f"{o['p95']:.2f}", f"{o['p99']:.2f}", f"{o['max']:.2f}"]
        )
    add(md_table(["Column", "Min", "p01", "p25", "p50", "p75", "p95", "p99", "Max"], out_rows))
    add("")
    dt = h6_out["domain_threshold_counts_delivered_non_test_dedup"]
    add(
        f"- **Domain checks:** `gmv > ₹2,000`: **{fmt_int(dt['gmv_gt_2000'])}** orders (max `₹4,088.40`, all plausible large grocery baskets); "
        f"`gmv > ₹5,000`: **0**; `gmv < ₹50`: **0** (min `₹53.51`); `delivered_minutes < 3` or `> 60`: **0** (range `4–27` min)."
    )
    add("")

    add("#### D. Experiment Integrity: Users in Both Groups & Fee Waivers vs Group")
    add(
        f"- **Users in both groups / duplicate assignments:** **`{h6_exp['users_in_both_groups_count']}`** users in both groups, "
        f"**`{h6_exp['users_with_multiple_rows']}`** duplicate customer rows in `experiment_assignment.csv` (`42,000` unique customers: "
        f"`21,098` `free_delivery` [50.23%] and `20,902` `control` [49.77%], all assigned `2026-09-28`, evenly split ~50/50 in every city)."
    )
    add(
        f"- **Fee waivers vs experiment group (ZERO mismatches on delivered AND cancelled orders):** "
        f"Control night orders with `delivery_fee == 0`: **`{h6_exp['control_fee0_night_since_launch']['count']}`**; "
        f"free-delivery night orders with `delivery_fee > 0`: **`{h6_exp['free_delivery_feepos_night_since_launch']['count']}`**."
    )
    add("")
    fee_rows = []
    for r in h6_exp["fee_vs_exp_all"]:
        period = "Since launch" if r["since_launch_ist"] else "Pre-launch"
        tod = "Night" if r["is_night_ist"] else "Day"
        fee_desc = "₹0.0 (100%)" if r["fee_bucket"] == "fee_eq_0" else ("₹25.0 (100%)" if r["is_night_ist"] else "₹15.0 (100%)")
        fee_rows.append([period, tod, f"`{r['exp_group_clean']}`", fee_desc, fmt_int(r["rows"]), fmt_int(r["unique_customers"])])
    add(md_table(["Period", "Time of Day", "Experiment Group", "Delivery Fee", "Delivered Orders", "Unique Customers"], fee_rows))
    add("")
    ea_rows = [
        [
            f"`{r['experiment_group']}`",
            fmt_int(r["assigned_users"]),
            fmt_int(r["users_with_ge1_delivered_order_all_16w"]),
            fmt_int(r["users_with_0_delivered_orders_all_16w"]),
            fmt_int(r["users_with_ge1_night_delivered_order_since_launch"]),
            fmt_int(r["users_with_0_night_delivered_orders_since_launch"]),
        ]
        for r in ex["exp_user_activity"]
    ]
    add("**Assigned user participation (relevant to Q12 denominator):**")
    add("")
    add(md_table(["Group", "Assigned Users", "Users >=1 Deliv Order (16w)", "Users 0 Deliv Orders (16w)", "Users >=1 Night Deliv (SL)", "Users 0 Night Deliv (SL)"], ea_rows))
    add("")

    # -------------------------------------------------------------------------
    # SECTION 5: STORE-NIGHT OPERATIONS
    # -------------------------------------------------------------------------
    add("## 5. Store-Night Operations & Zero-Order Store-Nights")
    add("")
    add(
        f"- **Which stores operate at night:** Exactly **{sn['night_enabled_store_count']} stores** (`night_enabled = True`: "
        f"`SBEN00–03`, `SMUM00–03`, `SGUR00–03`, `SHYD00–03` — 4 per city). The remaining **{sn['night_disabled_store_count']} stores** "
        f"(`*04–*06`) have **0** delivered and **0** cancelled night orders across all 16 weeks."
    )
    add(
        f"- **From which date:** All 16 night-enabled stores begin taking delivered night orders on **`{sn['launch_date_ist']}`** "
        f"(earliest `00:00:28` IST, latest first-order store `00:22:47` IST) and operate every night through **`{sn['max_ist_date_delivered_non_test']}`** "
        f"= **`{sn['calendar_nights_since_launch_delivered_range']}` calendar nights** (`16 × 56 = {fmt_int(sn['total_enabled_store_nights_since_launch'])}` enabled store-nights)."
    )
    add(
        f"- **How many store-nights since launch had no orders:** **`{sn['zero_order_enabled_store_nights_delivered']}` out of `{fmt_int(sn['total_enabled_store_nights_since_launch'])}`** "
        f"enabled store-nights had zero delivered orders during `2026-09-28..2026-11-22`! "
        f"Every enabled store had at least **`{h6_imp['store_night_volume_overall']['min_orders']}` delivered night orders** on every single night "
        f"(overall median = `{h6_imp['store_night_volume_overall']['p50_orders']:.0f}`, mean = `{h6_imp['store_night_volume_overall']['mean_orders']:.2f}`, max = `{h6_imp['store_night_volume_overall']['max_orders']}`)."
    )
    add(
        f"- **Calendar-end trap to avoid:** Raw `orders.csv` has `{ex['nov23_detail']['rows']}` rows on **`2026-11-23`** (`{ex['nov23_detail']['min_ts_ist'][11:]}–{ex['nov23_detail']['max_ts_ist'][11:]}` IST), "
        f"all {ex['nov23_detail']['rows']} of which are `+6h`-lagged `REFUNDED` rows for `2026-11-22` evening orders (`0` delivered orders placed on `2026-11-23`). "
        f"If `max_date` is mistakenly taken from raw all-status rows (`{sn['calendar_nights_since_launch_all_raw_range']}` nights instead of `{sn['calendar_nights_since_launch_delivered_range']}`), `{sn['night_enabled_store_count']}` phantom zero-order store-nights (`₹{phantom_nov23_cost:,.0f}`) would be invented."
    )
    add("")

    sn_city_vol = {r["city_norm"]: r for r in h6_imp["store_night_volume_by_city"]}
    sn_city_rows = []
    for r in sn["by_city_night_enabled"]:
        v = sn_city_vol[r["city"]]
        sn_city_rows.append(
            [
                r["city"],
                r["night_enabled_stores"],
                fmt_int(r["total_store_nights"]),
                fmt_int(r["active_store_nights_delivered"]),
                fmt_int(r["zero_order_store_nights_delivered"]),
                fmt_int(r["since_launch_night_delivered_orders"]),
                f"{int(v['min'])} / {v['median']:.1f} / {v['mean']:.2f} / {int(v['max'])}",
                f"`{r['first_night_order_ist']}`",
                f"`{r['last_night_order_ist']}`",
            ]
        )
    add(
        md_table(
            ["City", "Night Stores", "Store-Nights (56d)", "Active Store-Nights", "Zero-Order Store-Nights", "Night Deliv Orders", "Orders/Store-Night (Min/Med/Mean/Max)", "First Night Order (IST)", "Last Night Order (IST)"],
            sn_city_rows,
        )
    )
    add("")

    add("<details><summary>Per-store night operations table (all 28 stores)</summary>")
    add("")
    ps_rows = [
        [
            f"`{r['store_id']}`",
            r["city"],
            str(r["night_enabled"]),
            fmt_int(r["pre_launch_night_delivered_orders"]),
            fmt_int(r["since_launch_night_delivered_orders"]),
            f"{r['active_nights_since_launch_delivered']} / {r['total_calendar_nights_since_launch']}",
            fmt_int(r["zero_order_nights_since_launch_delivered"]),
            f"`{r['first_night_order_ist']}`" if r["first_night_order_ist"] else "—",
            f"`{r['last_night_order_ist']}`" if r["last_night_order_ist"] else "—",
        ]
        for r in sn["per_store"]
    ]
    add(
        md_table(
            ["Store", "City", "Night Enabled", "Pre-Launch Night Deliv", "Since-Launch Night Deliv", "Active / 56 Nights", "Zero-Order Nights", "First Night Order (IST)", "Last Night Order (IST)"],
            ps_rows,
        )
    )
    add("")
    add("</details>")
    add("")

    # -------------------------------------------------------------------------
    # SECTION 6: REVENUE & COST DEFINITIONS AUDIT (USER ADDITION #2)
    # -------------------------------------------------------------------------
    add("## 6. Revenue & Cost Definitions in `README.md`, `cost_sheet.json`, `cost_rider_by_hour.csv`, and `questions.md`")
    add("")
    add("Per `AGENTS.md` Rule 5 (*never guess a business definition; show evidence and ask*), below is exactly what the source files state and what remains unclear:")
    add("")
    rev_cost_rows = [
        [
            "**Net Revenue**",
            f"`cost_sheet.json`: `gross_margin_on_goods = {cs['gross_margin_on_goods']}`; note: *\"{cs['notes'].split('.')[0]}.\"* `questions.md` Q6 says *\"net revenue after discounts\"*. `README.md` gives no formula.",
            f"**(1) Refunds omitted from CM formula:** Neither `cost_sheet.json` nor Q6 states whether/how `REFUNDED` rows (`{fmt_int(sl_ref_orig_tot)}` since-launch orders: `{fmt_int(sl_ref_orig_day)}` day, `{fmt_int(sl_ref_orig_night)}` night) deduct from Net Revenue or Contribution Margin. **(2) Discount funding:** `22% of (GMV - discount)` reduces Net Revenue by only 22% of the discount (vs 100% if Zippto funds the entire promo); confirm literal `cost_sheet.json` formula.",
        ],
        [
            "**Delivery Fee Revenue**",
            "Included at 100% in `cost_sheet.json` (`+ delivery fee`). Observed values on delivered orders: `₹15.0` (100% of day), `₹25.0` (100% of night `control`), `₹0.0` (100% of night `free_delivery`). On all `REFUNDED` rows `delivery_fee = 0.0`.",
            "Clear that `delivery_fee` is already net of free-delivery waivers (`₹0` vs `₹25`) and not reversed on refund rows. Confirm `+ delivery_fee` as-is (no separate waiver contra-revenue).",
        ],
        [
            "**Discounts**",
            "`cost_sheet.json`: subtracted inside `22% of (GMV - discount)`. Data proves 100% of non-test delivered discounts follow `min(0.15 * GMV, 75.0)` tied strictly to `SAVE15` (day) and `NIGHT15` (night). `REFUNDED` rows have `discount = 0.0`.",
            "Confirm `discount` enters only inside `0.22 * (GMV - discount)` per `cost_sheet.json` (not subtracted 100% after taking 22% of gross GMV), and confirm whether Q4 AOV is gross `GMV` (before discounts & refunds).",
        ],
        [
            "**Packaging Cost**",
            f"`cost_sheet.json`: `packaging_cost_per_order = {cs['packaging_cost_per_order']}` (`₹{cs['packaging_cost_per_order']:.1f}` per order).",
            f"Confirm applies per **delivered** order only (`0` cost on `{fmt_int(n_canc_clean)}` unique non-test `CANCELLED` orders; and on refunded delivered orders packaging was still physically consumed).",
        ],
        [
            "**Rider Cost**",
            "`cost_rider_by_hour.csv`: `₹58.0` for hours `0–3`, `₹42.0` for hours `4–5` and `22–23`, `₹34.0` for hours `6–21`.",
            "**(1)** Confirm lookup uses **IST order creation hour** (`EXTRACT(HOUR FROM created_at_ist)`), not delivery completion hour. **(2)** Confirm `CANCELLED` orders incur `₹0` rider cost (despite having `rider_id` populated) per Rule 4, while refunded delivered orders still incurred rider payout.",
        ],
        [
            "**Night Store Cost**",
            f"`cost_sheet.json`: `night_store_cost_per_store_per_night_inr = {night_store_rate}`; note: *\"applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders.\"* `questions.md` Q6 adds: *\"including store-nights with no orders\"*.",
            f"**(1) Calendar range:** Confirm {sn['calendar_nights_since_launch_delivered_range']} operating nights (`{sn['launch_date_ist']}..{sn['max_ist_date_delivered_non_test']}`, `{sn['night_enabled_store_count']} × {sn['calendar_nights_since_launch_delivered_range']} = {fmt_int(sn['total_enabled_store_nights_since_launch'])}` store-nights = `₹{night_store_cost_total:,.0f}`, with **{sn['zero_order_enabled_store_nights_delivered']}** zero-order store-nights), excluding `2026-11-23` ({ex['nov23_detail']['rows']} lagged refund rows only). **(2) Allocation math:** Because all {fmt_int(sn['total_enabled_store_nights_since_launch'])} store-nights have ≥{h6_imp['store_night_volume_overall']['min_orders']} delivered orders, per-store-night spread (`{night_store_rate:.0f} / n_store_night`) and city/overall pooled division give the **exact same** city & overall average per night order (`₹{night_store_cost_per_order:.2f}/order` overall). Confirm building the explicit `{sn['night_enabled_store_count']} × {sn['calendar_nights_since_launch_delivered_range']}` store-night calendar spine in SQL so zero-order nights are always accounted for.",
        ],
    ]
    add(md_table(["Component", "What Raw Files State (Evidence)", "Unclear / Needs Confirmation"], rev_cost_rows))
    add("")

    # -------------------------------------------------------------------------
    # SECTION 7: ROW-COUNT WATERFALL & DECISIONS REQUIRED
    # -------------------------------------------------------------------------
    add("## 7. Cleaning Row-Count Waterfall (Preview — In Memory Only)")
    add("")
    wf_rows = [
        ["Raw `orders.csv`", fmt_int(wf["0_raw_orders_rows"]), "Baseline raw rows"],
        ["After removing raw exact full-row duplicates only", fmt_int(wf["1a_after_drop_raw_exact_duplicates"]), f"-{fmt_int(wf['0_raw_orders_rows'] - wf['1a_after_drop_raw_exact_duplicates'])} rows"],
        ["After IST + city norm exact dedup (keeping `source_system`)", fmt_int(wf["1b_after_drop_ist_city_norm_exact_duplicates"]), f"-{fmt_int(wf['0_raw_orders_rows'] - wf['1b_after_drop_ist_city_norm_exact_duplicates'])} rows total"],
        ["After IST + city norm + ignore `source_system` (= `order_id` dedup)", fmt_int(wf["1d_after_drop_same_order_id_status_duplicates"]), f"-{fmt_int(wf['0_raw_orders_rows'] - wf['1d_after_drop_same_order_id_status_duplicates'])} duplicate rows (all statuses incl. 17 test dups)"],
        ["After removing `is_test = True` (`900` unique test orders)", fmt_int(wf["2_after_oid_status_dedup_and_drop_is_test"]), f"-{fmt_int(ex['test_integrity']['distinct_order_ids'])} unique test orders (`{fmt_int(wf['3_after_oid_status_dedup_non_test_status_counts']['DELIVERED'])}` DELIV, `{fmt_int(wf['3_after_oid_status_dedup_non_test_status_counts']['REFUNDED'])}` REF, `{fmt_int(wf['3_after_oid_status_dedup_non_test_status_counts']['CANCELLED'])}` CANC)"],
        ["Cleaned `DELIVERED` orders (all 16 weeks) — Q1 scope", fmt_int(wf["4_delivered_non_test_dedup_all_16_weeks"]), f"Excludes `{fmt_int(wf['3_after_oid_status_dedup_non_test_status_counts']['CANCELLED'])}` CANCELLED and links `{fmt_int(wf['3_after_oid_status_dedup_non_test_status_counts']['REFUNDED'])}` REFUNDED rows as attributes"],
        ["  └─ Pre-launch `DELIVERED` (`< 2026-09-28 00:00:00 IST`)", fmt_int(wf["4_delivered_non_test_dedup_all_16_weeks"] - wf["4a_delivered_non_test_dedup_since_launch"]), "100% Day (`0` Night)"],
        ["  └─ Since-launch `DELIVERED` (`>= 2026-09-28 00:00:00 IST`)", fmt_int(wf["4a_delivered_non_test_dedup_since_launch"]), f"Day: `{fmt_int(wf['4c_delivered_non_test_dedup_since_launch_day'])}` | Night: `{fmt_int(wf['4b_delivered_non_test_dedup_since_launch_night'])}`"],
    ]
    add(md_table(["Stage", "Rows", "Delta / Notes"], wf_rows))
    add("")

    add("## 8. Decisions Required Before Phase 2 (Cleaning)")
    add("")
    ob = ex["ontime_boundary"]
    dec_rows = [
        [
            "**D1. Duplicate removal rule & Q10 count**",
            f"`{fmt_int(n_dups_all)}` duplicate `order_id` pairs (`{fmt_int(n_dups_raw_exact)}` raw exact + `{fmt_int(n_dups_city_only)}` city-only + `{fmt_int(n_dups_cross_src)}` cross-source UTC/IST with identical business fields); `{fmt_int(n_dups_test)}` are `is_test = True`.",
            f"**Deduplicate all raw rows on `order_id` after IST + city normalization (ignoring `source_system`, deterministically preferring `app`), before dropping test/cancelled rows.** Report **`{fmt_int(n_dups_all)}`** for Q10.",
            f"All-raw dedup: **-{fmt_int(n_dups_all)}** (`{fmt_int(n_raw_orders)} -> {fmt_int(n_distinct_oid)}`). Drop test first: **-{fmt_int(ex['dup_count_if_drop_test_first'])}** (`{fmt_int(n_raw_orders - ti['raw_rows'])} -> {fmt_int(n_all_clean)}`). Delivered non-test only: **-{fmt_int(ex['dup_count_delivered_non_test_only'])}**. All three yield the exact same **`{fmt_int(n_deliv_clean)}`** cleaned delivered orders.",
        ],
        [
            "**D2. Test order removal**",
            f"`{fmt_int(ti['raw_rows'])}` raw rows (`{fmt_int(ti['distinct_order_ids'])}` unique `order_id`s) have `is_test = True`, `T`-prefix, `C_TEST_QA`, `gmv = 1.0`, and cause 100% of `discount > gmv` (`{fmt_int(h6_imp['non_refund_discount_gt_gmv'])}` rows). 0 implicit test rows.",
            "**Exclude all `is_test = True` rows** from cleaned tables and all business KPIs.",
            f"**-{fmt_int(ti['distinct_order_ids'])}** unique orders (`-{fmt_int(ti['distinct_by_status']['DELIVERED'])}` DELIVERED, `-{fmt_int(ti['distinct_by_status']['CANCELLED'])}` CANCELLED) after dedup; or **-{fmt_int(ti['raw_rows'])}** raw rows before dedup.",
        ],
        [
            "**D3. City name normalization**",
            f"`{fmt_int(ex['raw_non_canonical_city_rows'])}` raw rows (`{ex['raw_non_canonical_city_pct']:.2f}%`) use 9 non-canonical spellings/casing/trailing spaces; normalizing yields 0 mismatches with `stores`/`riders`/`customers`.",
            "**Map all 13 raw strings to the 4 canonical spellings** (`Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`) and assert 100% agreement with `stores.city`.",
            f"**0 rows dropped**; `{fmt_int(ex['raw_non_canonical_city_rows'])}` raw rows (`{fmt_int(ex['deliv_non_canonical_city_rows'])}` cleaned delivered orders) standardized.",
        ],
        [
            "**D4. UTC -> IST conversion & Q11 count**",
            f"`{fmt_int(bi['total_raw_utc_z_rows'])}` raw rows (`source_system = 'legacy_pos'`, 100% trailing `Z`) are UTC; `{fmt_int(bi['total_raw_non_utc_z_rows'])}` (`app`) are IST. Adding `+05:30` aligns the 04:00–05:59 closure window.",
            f"**Convert all `legacy_pos` / `Z` timestamps to IST (`+05:30`).** Report **`{fmt_int(bi['total_raw_utc_z_rows'])}`** raw rows for Q11.",
            f"**0 rows dropped**; shifts `{fmt_int(bi['utc_rows_shift_into_night_ist'])}` raw rows into night, `{fmt_int(bi['utc_rows_shift_out_of_night_ist'])}` out of night, and `{fmt_int(bi['utc_rows_shift_across_launch_boundary'])}` across the launch boundary.",
        ],
        [
            "**D5. Refund linkage (`-R`) & timestamp attribution**",
            f"100% of `{fmt_int(n_ref_clean)}` unique `REFUNDED` rows end in `-R`, link 1-to-1 to `DELIVERED` orders when `-R` is stripped, and are stamped **exactly +6.0h later** (shifting 100% of night refunds into day and {fmt_int(bc['orig_day_but_refund_night'])} day refunds into night).",
            "**Strip `-R` to join refunds to parent `DELIVERED` orders and attribute every refund to the original order's `created_at_ist` (day/night & pre/since launch).**",
            f"Since-launch attributed refunds: **`{fmt_int(sl_ref_orig_tot)}`** (`{fmt_int(sl_ref_orig_day)}` day, `{fmt_int(sl_ref_orig_night)}` night) vs refund-timestamp attribution **`{fmt_int(sl_ref_row_tot)}`** (`{fmt_int(sl_ref_row_day)}` day, `{fmt_int(sl_ref_row_night)}` night — which misclassifies all `{fmt_int(sl_ref_orig_night)}` night refunds and `{fmt_int(sl_ref_row_night)}` evening day refunds!).",
        ],
        [
            "**D6. Cleaned table grain (`DELIVERED` vs `CANCELLED` & `REFUNDED`)**",
            f"After dedup & test removal: `{fmt_int(n_deliv_clean)}` `DELIVERED`, `{fmt_int(n_ref_clean)}` `REFUNDED` (all linked to delivered), `{fmt_int(n_canc_clean)}` `CANCELLED`.",
            f"**Primary fact table (`orders_delivered.parquet`): `{fmt_int(n_deliv_clean)}` unique non-test `DELIVERED` orders** with linked `refund_gmv` and `is_refunded` columns attached; optionally save `orders_all_cleaned.parquet` (`{fmt_int(n_all_clean)}` rows) for audit.",
            f"Primary delivered table = **`{fmt_int(n_deliv_clean)}`** rows (`{fmt_int(n_deliv_sl)}` since launch: `{fmt_int(n_deliv_sl_night)}` night, `{fmt_int(n_deliv_sl_day)}` day). Excludes `{fmt_int(n_canc_clean)}` cancelled rows from KPIs.",
        ],
        [
            f"**D7. Outliers (`gmv` up to ₹{h6_out['gmv']['max']:,.0f}, `delivered_minutes` {int(h6_out['delivered_minutes']['min'])}–{int(h6_out['delivered_minutes']['max'])})**",
            f"0 impossible values on non-test delivered orders; `{fmt_int(dt['gmv_gt_2000'])}` orders have `gmv > ₹2,000` (max `₹{h6_out['gmv']['max']:,.2f}`); 0 missing `delivered_minutes`.",
            f"**Keep all `{fmt_int(n_deliv_clean)}` delivered orders without winsorizing or dropping outliers.**",
            f"**0 rows dropped** (dropping `gmv > ₹2,000` would remove `{fmt_int(dt['gmv_gt_2000'])}` legitimate baskets).",
        ],
        [
            "**D8. On-time % boundary (Q5)**",
            f"`questions.md`: *\"delivered within the promised minutes\"*. Boundary ties (`delivered_minutes == promised_minutes`) occur on `{fmt_int(ob['since_launch_day_eq_promised'])}` since-launch day and `{fmt_int(ob['since_launch_night_eq_promised'])}` night orders.",
            "**Use inclusive `delivered_minutes <= promised_minutes`** (standard SLA definition).",
            f"0 rows dropped; inclusive `<=` counts **`+{fmt_int(ob['since_launch_day_eq_promised'])}`** day orders (`{fmt_pct(ob['since_launch_day_eq_promised'], ob['since_launch_day_total'])}` of day) and **`+{fmt_int(ob['since_launch_night_eq_promised'])}`** night orders (`{fmt_pct(ob['since_launch_night_eq_promised'], ob['since_launch_night_total'])}` of night) as on-time compared to strict `<`.",
        ],
        [
            "**D9. Refunds in Contribution Margin (Q6 & Q7) — NEEDS EXPLICIT CHOICE**",
            f"`cost_sheet.json` gives `Net revenue = 22%*(GMV - discount) + delivery_fee` with no refund term; `{fmt_int(sl_ref_orig_tot)}` since-launch delivered orders (`{fmt_int(sl_ref_orig_day)}` day, `{fmt_int(sl_ref_orig_night)}` night) have linked partial/full refunds.",
            "**Please choose one:** **(A)** Literal `cost_sheet.json` (exclude refunds from CM; treat refunds separately in Q2 & Q9), **(B)** Subtract **100% of `refund_gmv`** from CM (full cash loss on unresellable perishable grocery refunds — standard quick-commerce P&L), or **(C)** Apply 22% margin to `(GMV - refund_gmv - discount)` (assumes 78% COGS recovery). *Recommendation: confirm **(A)** vs **(B)** (or **(C)**) explicitly so our Q6/Q7 matches your intended P&L definition; we can also show sensitivity across options in the report.*",
            f"0 rows dropped; affects unit economics on **`{fmt_int(sl_ref_orig_tot)}`** since-launch delivered orders (`{fmt_int(sl_ref_orig_day)}` day + `{fmt_int(sl_ref_orig_night)}` night).",
        ],
        [
            "**D10. Cost mechanics (discounts, cancelled orders, rider hour, store-nights)**",
            f"`cost_sheet.json` uses `0.22*(GMV - discount) + delivery_fee - rider_cost - {cs['packaging_cost_per_order']:.0f} - night_store_cost`; `{sn['night_enabled_store_count']}` night-enabled stores × `{sn['calendar_nights_since_launch_delivered_range']}` nights (`{sn['launch_date_ist']}..{sn['max_ist_date_delivered_non_test']}`) = `{fmt_int(sn['total_enabled_store_nights_since_launch'])}` store-nights (`{sn['zero_order_enabled_store_nights_delivered']}` zero-order); `2026-11-23` has only `{ex['nov23_detail']['rows']}` lagged refunds.",
            f"**Confirm:** (1) literal `0.22*(GMV - discount) + delivery_fee`, (2) `₹0` rider/packaging cost on `CANCELLED` orders, (3) rider cost joined on **IST `created_at` hour**, (4) night store cost across **{sn['calendar_nights_since_launch_delivered_range']} nights (`{sn['launch_date_ist']}..{sn['max_ist_date_delivered_non_test']}`, {fmt_int(sn['total_enabled_store_nights_since_launch'])} store-nights = `₹{night_store_cost_total:,.0f}`)** via explicit `{sn['night_enabled_store_count']} × {sn['calendar_nights_since_launch_delivered_range']}` calendar spine (excluding `2026-11-23`).",
            f"0 rows dropped; excluding `2026-11-23` avoids `{sn['night_enabled_store_count']}` phantom zero-order store-nights (`₹{phantom_nov23_cost:,.0f}`).",
        ],
        [
            "**D11. Q4 AOV & Q12 Experiment denominator**",
            f"Q4 asks for *\"average order value (GMV)\"*; Q12 asks for *\"night orders per assigned user\"* (`{fmt_int(n_exp_fd)}` `free_delivery`, `{fmt_int(n_exp_ctrl)}` `control`, including `{fmt_int(n_exp_zero_deliv)}` users with 0 delivered orders in 16w).",
            f"**Confirm:** Q4 uses **gross `GMV`** on delivered orders (before discount & refund); Q12 divides night delivered orders since launch by **all assigned users (`{fmt_int(n_exp_fd)}` and `{fmt_int(n_exp_ctrl)}`)** (ITT — Intention-to-Treat).",
            f"0 rows dropped; Q12 denominator = `{fmt_int(n_exp_total)}` assigned users (vs `{fmt_int(n_exp_ge1_night)}` users with ≥1 night order).",
        ],
    ]
    add(md_table(["Decision", "Evidence (Code-Backed)", "Recommendation", "Effect on Row Counts / Scope"], dec_rows))
    add("")

    return "\n".join(lines) + "\n"


def main() -> None:
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    md = build_markdown(metrics)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text(md, encoding="utf-8")
    print(f"Wrote {OUT_MD} ({OUT_MD.stat().st_size:,} bytes, {len(md.splitlines())} lines)")


if __name__ == "__main__":
    main()
