# DataLens — Data Quality Auditor

[![CI](https://github.com/Sushma-2507/datalens/actions/workflows/ci.yml/badge.svg)](https://github.com/Sushma-2507/datalens/actions/workflows/ci.yml)

DataLens is a Flask web application that audits CSV datasets for quality issues
and explains how to address them. Uploaded data is processed in memory and is
never permanently stored.

**Live deployment:** <https://datalens-4782.onrender.com> (Render Free web
service, Singapore region).

> **Project status:** Milestones M0 through M7 (foundation, ingestion and
> profiling, quality checks, scoring and recommendations, API, responsive
> frontend and reports, Render deployment, and final verification/documentation)
> are complete. The public deployment and its audit API were verified against
> `samples/sample_messy.csv`.

> **Free hosting note:** The live site runs on Render's Free plan. It spins down
> after 15 minutes without inbound traffic, so the first request after idle can
> take about **one minute** to wake up. Subsequent requests are fast; the audit
> works again as soon as the page loads.

## Problem statement

CSV files often look clean in a spreadsheet while hiding missing cells, exact
duplicate rows, type or date-format inconsistencies, and numeric outliers.
Checking these by hand is slow and inconsistent, and many scoring tools either
hide their methodology or require uploading sensitive data to an opaque
service.

DataLens solves this by validating and auditing one CSV in memory, reporting
the exact rows/columns behind each finding (with skipped checks explained),
computing a transparent weighted score (`score-v1`), and turning real findings
into prioritized recommendations. It also generates a self-contained HTML
audit report and JSON export in the browser, without storing the uploaded
dataset.

## Live deployment

- **Application:** <https://datalens-4782.onrender.com>
- **Health check:** <https://datalens-4782.onrender.com/healthz>
- **Platform:** Render Free Python web service from `render.yaml` (Gunicorn,
  Python 3.14.7, one worker with two threads, 0.1 CPU / 512 MB RAM).
- **Cold start:** Free instances spin down after 15 minutes idle; allow up to
  about one minute for the first request to wake the service.

Live verification results (checked against the public URL):

| Check | Result |
|---|---|
| `GET /` | `200 OK`, HTML dashboard page |
| `GET /healthz` | `200 OK`, `{"status":"ok"}`, `Cache-Control: no-store` |
| `POST /api/audit` with `samples/sample_messy.csv` | `200 OK`, JSON result, `Cache-Control: no-store` |
| Overall score / band | `93.17` / Good |
| Missing values | 2 of 65 cells (`age` 1, `salary` 1) |
| Duplicates | 1 duplicate group, 1 extra duplicate row |
| Consistency | 2 inconsistent cells of 63 evaluated (1 type, 1 date format) |
| Potential outliers | 1 in `salary` (23 eligible values, 2 eligible columns, 3 skipped) |
| Recommendations | 6 |
| Browser flow | Sample upload, dashboard score `93.17`, 3 Chart.js charts, no console/page errors, no browser storage |

## Screenshots

Screenshots captured from the live Render deployment
(<https://datalens-4782.onrender.com>) with the bundled
`samples/sample_messy.csv` dataset:

![DataLens upload page on the live deployment](docs/screenshots/live-home.png)

![DataLens audit dashboard showing the 93.17 score on the live deployment](docs/screenshots/live-dashboard.png)

![DataLens visual overview charts on the live deployment](docs/screenshots/live-charts.png)

## Features

**Core analysis (`datalens.core`, Flask-independent):**

- Validate CSV bytes and load them into a raw-string DataFrame in memory.
- Detect duplicate and empty headers before any normalization.
- Summarize rows, columns, column names, and conservatively inferred types.
- Produce a limited preview that preserves original cell text.
- Detect missing values with per-column and overall statistics.
- Detect exact full-row duplicates without changing the data.
- Flag cells that disagree with a confidently inferred column type or date
  format family, while separating uncertain columns for review.
- Screen numeric columns for potential outliers with the IQR rule and list
  every skipped column with its reason.
- Calculate the transparent `score-v1` score with renormalized weights when a
  category has no eligible denominator.
- Generate actionable, deduplicated recommendations from actual findings.
- Run one end-to-end core audit that returns structured, strictly
  JSON-serializable results with capped examples.

**HTTP API:**

- `POST /api/audit` — upload one CSV as `multipart/form-data` and receive the
  complete audit result as JSON.
- `GET /healthz` — return a minimal `{"status": "ok"}` health response.
- Consistent error envelope, strict JSON, `Cache-Control: no-store`, and
  no-store handling of uploads.

**Web dashboard and reports:**

- Accept one CSV by file picker or drag-and-drop, with client-side preflight
  checks and clear loading, success, error, and reset states.
- Render the overview score and band, dataset dimensions, issue counts,
  category scores with original and effective weights, and excluded categories
  as `N/A` rather than zero.
- Draw local Chart.js visualizations for missing values, category scores, and
  potential outliers, with empty/`N/A` states and explicit instance cleanup.
- Show detailed findings (preview, inferred types, missing values, duplicate
  groups, consistency findings, and outlier statistics/examples) and the
  API-generated recommendations.
- Generate a self-contained, print-friendly HTML audit report in the browser,
  plus an optional JSON export of the API result.
- Responsive layout for desktop and mobile, local-only assets, and safe DOM/
  report rendering.

**Deployment:**

- Production Gunicorn command bound to Render's `$PORT`, health check on
  `/healthz`, debug disabled, Python 3.14.7 pinned, and a Render Blueprint for
  a Free web service.

Every quality check is read-only: the loaded DataFrame is never sorted,
deduplicated, edited, or converted. Uploaded files are processed in memory and
are never permanently stored. Frontend code only presents API results; it does
not recompute scores or quality checks.

## Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.14.7 (application and analysis), Node.js 24 (frontend tests only) |
| Backend | Flask 3.1.3, pandas 3.1.2, NumPy 2.6.0, Gunicorn 27.0.1 |
| Frontend | Semantic HTML5, custom responsive CSS, vanilla ES modules, Chart.js v4.6.4 (vendored, MIT) |
| Reports | Browser-generated self-contained HTML with inline print CSS; JSON export |
| Testing / CI | pytest 9.2.0, Node.js built-in test runner, GitHub Actions (Python + Gunicorn smoke + Node.js) |
| Hosting | Render Free Python web service via `render.yaml` (ephemeral, no database) |
| Storage | None — uploads and results exist only in memory/page state |

## Architecture

```text
Browser (HTML/CSS/ES modules + vendored Chart.js)
   │  multipart/form-data (one CSV, client preflight)
   ▼
POST /api/audit  ──►  datalens/api.py (thin HTTP boundary, error envelope, strict JSON)
                          │
                          ▼
                     datalens/core/
                     loader.py  →  missing.py / profiler.py
                                →  duplicates.py / consistency.py / outliers.py
                                →  scoring.py (score-v1)  →  recommendations.py
                                →  audit.py (single orchestration)
                          │
                          ▼
                     AuditResult JSON (strict, no NaN/Infinity, Cache-Control: no-store)
   │
   ▼
render.mjs / charts.mjs / report.mjs (presentation only; no scoring in JS)
   ├─ Dashboard: overview, charts, findings, recommendations
   ├─ HTML report: escaped, self-contained, print-friendly
   └─ JSON export: exact API response
```

- **`datalens/core/`** has no Flask dependency and contains all validation,
  quality checks, scoring, and recommendation logic.
- **`datalens/api.py`** only handles HTTP concerns: upload field checking,
  configured limits, calling `load_csv`/`audit_dataset`, and JSON/error
  formatting.
- **`datalens/static/js/`** is split into controller (`app.mjs`), API client
  (`api.mjs`), validation (`validation.mjs`), display formatting
  (`format.mjs`), safe DOM rendering (`render.mjs`), chart models/lifecycle
  (`charts.mjs`), and report/export generation (`report.mjs`).
- **`config.py`** holds the approved limits and `DEBUG = False`; `app.py`
  exposes `app:app` for Gunicorn.
- **`render.yaml`** defines the Render Free web service, build/start commands,
  health check path, and Python version.

Scoring in brief: `score-v1` weights **Completeness 30%**, **Uniqueness 20%**,
**Consistency 35%**, and **Outlier health 15%**; categories with no eligible
denominator are excluded and remaining weights renormalize. Bands are Good
(`>= 85`), Needs review (`>= 70`), Poor (`>= 50`), and Critical (`< 50`). Full
formulas are in
[Scoring, recommendations, and audit (M3)](#scoring-recommendations-and-audit-m3).

## Approved MVP limits

| Limit | Value |
|---|---:|
| Maximum file size | 5 MB (`5 × 1024 × 1024` bytes) |
| Maximum data rows | 50,000 |
| Maximum columns | 50 |
| Score formula | `score-v1` |

Flask's request limit allows 64 KB above the file limit for multipart form
overhead. The loader itself enforces the exact 5 MB file limit.

## Ingestion rules

- **In memory only:** the loader accepts bytes and never writes them to disk.
- **File name:** must end in `.csv` (case-insensitive). Any client-side path is
  removed for display only.
- **Delimiter:** comma-separated values are supported. Quoted fields may contain
  commas and newlines.
- **Encodings:** UTF-8 (with or without a BOM) is tried first, then strict
  Windows-1252 (`cp1252`), which is common in Excel exports. Files containing
  NUL bytes or bytes invalid in both encodings are rejected. UTF-16 is not
  supported.
- **Raw values are preserved:** every non-empty cell stays a string, including
  zero-padded values such as `00123`, decimal text such as `10.50`, and
  surrounding spaces. No numeric conversion, date conversion, or automatic
  missing-value replacement happens during loading.
- **Malformed records are rejected:** every data record must have the same
  number of fields as the header. Unclosed quotes and characters after a closing
  quote are reported as errors. Completely blank physical lines are ignored;
  a row such as `001,` is a real row with an empty second field.
- **Headers are validated first:** the original header row is checked before
  any automatic renaming could occur. Empty or whitespace-only headers are
  rejected. Duplicate headers are rejected when their names match after
  trimming surrounding whitespace (matching is case-sensitive). Original header
  text is kept as the column label.
- **Non-empty data required:** files with only a header (or a header and blank
  lines) are rejected.

### Validation error codes

Validation failures raise `DatasetValidationError`, which exposes `code`,
`message`, and optional `details`. The API returns these fields inside its
consistent JSON error envelope (see [HTTP API (M4)](#http-api-m4)).

| Code | Meaning |
|---|---|
| `invalid_filename` | No file name was supplied |
| `invalid_extension` | File name does not end in `.csv` |
| `file_too_large` | File bytes exceed the configured limit |
| `empty_file` | File or decoded text is empty |
| `unsupported_encoding` | Not valid UTF-8/cp1252, or contains NUL bytes |
| `empty_header` | Header row is blank or a column header is empty |
| `duplicate_header` | Two headers collide after trimming whitespace |
| `too_many_columns` | Header has more columns than allowed |
| `too_many_rows` | Data has more rows than allowed |
| `malformed_csv` | Bad quoting or a record with the wrong field count |
| `no_data_rows` | Header exists but there are no data rows |

## Missing-value detection

Missing detection is separate from loading, so raw cells remain untouched. The
default tokens are:

```text
"" (empty or whitespace-only), NA, N/A, NaN, NULL, None, nil, missing, ?, -
```

Matching is **case-insensitive after trimming surrounding whitespace** and only
applies when the **whole cell** matches a token. For example, `" n/a "` is
missing, but `"N/A note"` and `"N/A."` are not.

**Limitations:** token matching has no context. A legitimate person's name
recorded as `None`, a country or state code recorded as `NA`, or a dash used as
real text will be counted as missing. Pass a custom `missing_tokens` tuple to
`detect_missing`, `missing_mask`, `infer_column_type`, or `build_profile` when
different rules are needed. Missing counts never alter the DataFrame or
preview.

The profile reports overall missing cells and, for each column, the missing
count and percentage (rounded to two decimal places). Zero-row inputs return
zero counts and `0.0` percentages instead of dividing by zero.

## Conservative type inference

Type inference is a read-only summary of the raw strings. It never converts the
stored values. Each non-missing value is classified as `boolean`, `integer`,
`decimal`, `date`, or `text`.

- A type is inferred only when it covers **at least 80%** of a column's
  non-missing values.
- If no type reaches 80%, the column is labelled `mixed` with
  `type_uncertain: true`. The dominant share is still reported as confidence,
  and `type_counts` shows the evidence.
- If every value is missing, the column is labelled `empty` with confidence
  `0.0` and is not marked uncertain.
- Zero-padded digit strings (`00123`, `+01`) are classified as `text`, never
  `integer`, so identifiers are not misread as numbers.
- Booleans are limited to `true`/`false`. Dates are limited to complete,
  calendar-valid shapes: `YYYY-MM-DD`, `YYYY/MM/DD`, and day-first or
  month-first forms using `/`, `-`, or `.` separators with a four-digit year
  (for example `31/12/2024`). Date values with different formats are still
  typed as `date`; M2 consistency analysis compares their format families.
- Thousands separators (`1,234`) are not parsed as numbers.

## Core quality checks (M2)

All three checks return frozen dataclass results with a `to_dict()` method that
contains only JSON-safe values. Counts and denominators always cover the whole
dataset; example lists are capped separately. Row numbers in examples and
references are **1-based data rows after the header** (row 1 is the first data
row).

### Duplicate detection

`analyze_duplicates(frame, max_groups=100, max_row_references=5)` compares
complete rows using their exact raw cell text. It never drops or alters rows.

- A duplicate group is two or more rows in which every column matches exactly.
  Header text is not part of the comparison, and missing-value tokens are not
  normalized: for example `NA` and an empty cell are different values.
- Two counts are reported separately:
  - `rows_in_duplicate_groups` — every row that belongs to a group (a group of
    three identical rows contributes three).
  - `extra_duplicate_rows` — the occurrences after the first in each group (a
    group of three contributes two). These are the rows that would be removed
    if exact duplicates were later deduplicated.
- Both counts have a percentage of `total_rows`:
  `extra_duplicate_percentage` and `rows_in_duplicate_groups_percentage`.
- Each group lists `occurrence_count`, `extra_count`, limited `row_numbers`
  (all participating rows), and limited `extra_row_numbers` (the extra rows),
  plus truncation flags. At most `max_groups` groups and `max_row_references`
  row numbers per list are returned; totals still count everything.
- `groups_truncated` shows whether the returned group examples are incomplete.
  Zero-row input sets `applicable: false` and returns `0.0` percentages.

### Consistency analysis

`analyze_consistency(frame, ...)` reuses M1 missing-value rules and M1 type
inference. It is a review aid, not proof of data-entry errors.

- A column is evaluated only when type inference confidently finds a dominant
  type (at least 80% of non-missing values by default). A cell is counted as a
  **type inconsistency** when its observed type does not match that dominant
  type. Each inconsistent cell is counted at most once.
- A whole number is accepted inside a decimal-dominant column (`10` alongside
  `10.50`) and is not flagged. A decimal inside an integer-dominant column is
  flagged as a type inconsistency.
- Zero-padded values (`00123`) are classified as text, so they never turn an
  identifier column into a numeric type. If such a value appears inside a
  numeric-dominant column, it is treated as identifier-like ambiguity and is
  not counted as an inconsistency.
- Columns with no confident dominant type are reported in `uncertain_columns`
  with their type counts, confidence, and reason instead of producing
  inconsistency counts. All-missing columns are listed in `empty_columns`.
- For date columns, dates are also grouped into format families such as
  `iso_dash`, `iso_slash`, `slash_dmy`, `slash_mdy`, `dash_dmy`, and `dot_dmy`.
  A date that parses both ways (for example `01/02/2024`) is classified as
  ambiguous (`slash_ambiguous` and similar) and is **never** flagged for format.
- Format comparison runs only when one unambiguous family covers at least 80%
  of the unambiguous date values (`date_format_dominance_threshold`). If the
  unambiguous values are split or tied, `dominant_date_format` is `null`,
  `format_uncertain` is `true`, and no format mismatches are counted. A
  non-ambiguous date in a different family is counted as a
  `date_format_mismatch`; a non-date value in a date column is a
  `type_mismatch`. `format_confidence` is measured over unambiguous dates only.
- For each evaluated column the result includes `evaluated_value_count` (all
  non-missing values), `inconsistent_cell_count`, `inconsistent_percentage`,
  the type and format subtotals, date format counts, and capped examples.
  Dataset totals use `evaluated_cell_count` as the denominator for
  `inconsistent_percentage`; uncertain and empty columns are excluded from that
  denominator. Zero-row or all-uncertain input sets `applicable: false` and
  returns `0.0` percentages.
- Examples include a row number, a display value truncated at 80 characters
  with `value_truncated`, a `reason`, and either `observed_type` or
  `date_format_family`. Limits and thresholds are configurable; invalid values
  raise `ValueError`.

### IQR outlier screening

`analyze_outliers(frame, ...)` flags values that are unusually far from the
middle of a numeric column. Outliers are **potential anomalies for review**,
not confirmed errors: extreme values can be legitimate.

- A column is eligible only when its name does not look identifier-like, M1
  type inference confidently infers `integer` or `decimal` (at least 80% of
  non-missing values by default), it has at least **10 valid numeric values**,
  and its IQR is greater than zero.
- Identifier-like names (`id`, `customer_id`, `phone_number`, `postal_code`,
  `product_code`, etc.) are skipped with reason `identifier_column`.
  Zero-padded identifier text columns are skipped with `identifier_like`.
- M1 missing tokens are removed first. Within a numeric column, non-finite
  numbers (`NaN` when not treated as missing, `inf`, `-inf`, or overflow such as
  `1e999`) are excluded as `non_finite_excluded_count`; values that are not
  finite numeric measurements (for example `oops` or zero-padded `001`) are
  excluded as `non_numeric_excluded_count`. They never enter quartile maths.
- Quartiles use NumPy's linear interpolation method. With `IQR = Q3 - Q1`, the
  fences are `Q1 - 1.5 * IQR` and `Q3 + 1.5 * IQR`. Values strictly below the
  lower fence or strictly above the upper fence are outliers; values exactly
  on a fence are not.
- Each evaluated column reports `valid_numeric_count`, lower/upper/total
  outlier counts, `outlier_percentage` (denominator:
  `valid_numeric_count`), `q1`, `q3`, `iqr`, both fences, exclusion counts, and
  capped examples with row number, numeric value, and original `raw_value`.
- Dataset totals include `evaluated_numeric_cell_count` (the denominator for
  overall `outlier_percentage`), `outlier_cell_count`, lower/upper totals, and
  exclusion totals. If no column is eligible, `applicable` is `false`, the
  percentage is `0.0`, and every column appears in `skipped_columns` with a
  machine-readable `reason`, explanatory `detail`, inferred type, and counts:
  `identifier_column`, `identifier_like`, `empty_column`, `uncertain_type`,
  `not_numeric`, `insufficient_numeric_values`, `zero_iqr`, or
  `non_finite_statistics` (quartiles/fences beyond the finite float range).

### M2 limitations

- Duplicates are exact full-row matches only. Near-duplicates, key-based
  duplicates, case differences, and whitespace differences are not detected,
  and duplicate checking does not use missing-token equivalence.
- Consistency checks only compare values with the dominant type inferred from
  the same column. They do not check cross-column business rules, units, or
  whether a value is semantically plausible.
- Identifier recognition is a simple name/text heuristic, not a guarantee.
  Unusual identifier names may be screened as numeric, while non-identifier
  measurements with names such as `product_code` are skipped; every skip
  reason is reported so a reviewer can override it.
- Date parsing covers only the complete formats listed above (no times,
  time zones, or two-digit years). Ambiguous day/month orders are never
  treated as format errors.
- IQR screening needs at least 10 finite numeric values and a non-zero IQR, so
  small columns and constant/near-constant columns are skipped rather than
  guessed at. IQR is sensitive to ties and can miss anomalies in tiny samples.
- Percentages are rounded to two decimals and confidences to three decimals.
  Displayed examples are capped; use the counts and denominators alongside
  `score-v1` rather than recomputing from examples. Examples for each check
  default to at most 100 duplicate groups, 5 row references per group, and 5
  examples per column for consistency and outliers.
- The M2 results are ready for the future `score-v1` calculation: duplicate
  denominators use `total_rows`, consistency uses `evaluated_cell_count`, and
  outliers use `evaluated_numeric_cell_count`.

## Scoring, recommendations, and audit (M3)

`score-v1` is a **project-specific decision aid**, not an industry standard and
not proof that a dataset is usable for any particular purpose. It summarizes
observable signals from the M1 and M2 checks; domain review is still required.

### `score-v1` methodology

All category scores are on a 0-100 scale.

| Category | Original weight | Formula | Denominator | Excluded when |
|---|---:|---|---|---|
| Completeness | 30% | `100 × (1 − missing cells / total cells)` | `total_cells` | No cells (`no_cells`) |
| Uniqueness | 20% | `100 × (1 − extra duplicate rows / total rows)` | `total_rows` | No rows (`no_rows`) |
| Consistency | 35% | `100 × (1 − inconsistent cells / evaluated non-missing cells)` | `evaluated_cell_count` | No evaluated cells (`no_evaluated_cells`) |
| Outlier health | 15% | `100 × (1 − min(1, outlier rate / 0.20))` | `evaluated_numeric_cell_count` | No eligible numeric columns (`no_eligible_numeric_columns`) |

- The outlier rate is `outlier_cell_count / evaluated_numeric_cell_count`.
  Outlier health reaches `0` at a 20% outlier rate and stays at `0` above it;
  the `min(1, ...)` prevents negative scores.
- A category with a zero denominator is **excluded**. Excluded categories keep
  their original weight in the report but receive effective weight `0`, score
  `null`, contribution `0`, and `0` points lost. Their reasons and details are
  returned in `excluded_categories`.
- The original weights of the remaining categories are renormalized
  proportionally: `effective_weight = original_weight / sum(included original
  weights)`. Effective weights sum to `1` for the included categories.
- If every category is excluded (possible only with manually constructed empty
  summaries), the fallback is overall score `0.0`, band `Critical`, and
  effective weight total `0.0`. Loaded non-empty CSV files always have
  completeness and uniqueness denominators.
- Category scores are computed from unrounded counts. Weighted contributions
  (`raw_score × effective_weight`, in points out of 100) and the overall score
  are computed before display rounding so intermediate values are not
  prematurely rounded.
- Displayed category scores, weighted contributions, and points lost are
  rounded to **2 decimals**. Original and effective weights are returned as
  fractions at full precision. The overall score is rounded once to 2 decimals.
- `points_lost` is the **weighted** loss from the overall score:
  `effective_weight × (100 − score)`. Across included categories, weighted
  contributions sum to the overall score and contributions plus lost points
  sum to 100, allowing for display rounding. The documented reconciliation
  tolerance is **0.05 points** (`rounding_tolerance`); e.g. two-decimal
  category contributions can differ from the overall score by 0.01.
- Bands are applied to the final displayed overall score:

| Score | Band |
|---:|---|
| 85 or above | Good |
| 70 to below 85 | Needs review |
| 50 to below 70 | Poor |
| Below 50 | Critical |

`calculate_score(...)` returns the formula version (`score-v1`), overall score,
band, each category's score, original and effective weights, weighted
contribution, weighted points lost, issue count, denominator, count labels,
exclusion reason/detail, plus excluded-category summaries and weight totals.
These fields provide the counts and denominators needed for transparent
score-v1 reporting.

### Rule-based recommendations

`generate_recommendations(...)` builds deterministic, deduplicated
recommendations directly from the audit's findings and score exclusions. Each
recommendation includes:

- `issue` (the detected problem), `category`, and `code`;
- `column` when the finding applies to one column, otherwise `null`;
- `count`, `denominator`, `percentage`, and `unit`;
- `severity` (`high`, `medium`, `low`, or `info`);
- `potential_impact` and `suggested_action`;
- capped `examples`, `examples_shown`, and `examples_truncated`.

Examples are limited to **3** per recommendation by default
(`max_recommendation_examples`). To avoid repetitive output, at most **5**
column-specific recommendations are shown per category/case by default
(`max_column_recommendations`); additional affected columns are summarized in
one aggregate recommendation.

Severity is rule-based, not a prediction of business impact:

- Missing values: `high` at 50% or more of a column's rows, `medium` at 20% or
  more, otherwise `low`.
- Exact duplicates: `high` at 20% or more of rows, `medium` at 5% or more,
  otherwise `low`.
- Consistency mismatches: `high` at 20% or more of evaluated cells in the
  column, `medium` at 5% or more, otherwise `low`.
- Potential outliers: `high` at 20% or more of evaluated numeric values,
  `medium` at 10% or more, otherwise `low` (aligned with the outlier-health
  tolerance).
- Uncertain column types are reported at `low` severity; excluded checks are
  reported at `info` severity.

Recommendations deliberately avoid unsafe claims or actions:

- Outliers are described as **potential anomalies, not confirmed errors**, and
  the action asks for source/domain review before deciding how to handle them.
- Consistency mismatches are described as review flags; the dominant type or
  format is not assumed to be automatically correct.
- No recommendation suggests deleting or overwriting records automatically.
  Duplicate and mismatch actions point to source review and documented
  correction; DataLens leaves data unchanged.
- Uncertain columns explain why they were not scored by consistency analysis,
  and excluded categories explain their original weight and redistribution.

### Core audit orchestration

`audit_dataset(dataset, ...)` in `datalens/core/audit.py` runs the complete M3
pipeline once and returns an `AuditResult`:

- It calls profiling, duplicate detection, consistency analysis, and outlier
  screening once each, then reuses the profile's missing-value summary for
  scoring instead of recalculating missing values.
- It calculates `score-v1` once from those summaries and generates
  recommendations once from the same findings.
- The source DataFrame is never modified.
- `AuditResult.to_dict()` is strictly JSON-serializable (no NaN/Infinity) and
  contains: `dataset` (filename, encoding, row/column counts, names), `profile`
  (column profiles and limited preview), `missing`, `duplicates`,
  `consistency`, `outliers`, `score`, `recommendations`, and
  `recommendation_count`.
- Options such as `preview_rows`, `missing_tokens`, dominance thresholds,
  example limits, and recommendation limits are passed through to the relevant
  checks. Missing tokens are shared across missing, consistency, and outlier
  analyses.

### M3 limitations

- `score-v1` weights and bands are fixed project choices, not validated
  industry benchmarks. A high score does not prove fitness for a specific
  business use.
- Excluding a category changes the effective weights, so overall scores from
  datasets with different excluded categories are not directly comparable
  without checking `effective_weight` and `excluded_categories`.
- Recommendations are rule-based text assembled from findings; they do not
  understand domain-specific business rules and should be reviewed by a data
  owner.
- Severity thresholds are presentation heuristics based on percentages, not
  estimates of real-world impact or statistical significance.
- Examples shown in recommendations are capped; counts and denominators remain
  complete and should be used for decisions.
- Flask API routes, persistence, and frontend presentation are intentionally
  not part of M3.

## HTTP API (M4)

The Flask routes are intentionally thin. `datalens/api.py` handles only HTTP
concerns: checking the upload field, passing configured limits to the existing
CSV loader, calling the existing `audit_dataset` orchestration, and formatting
JSON success or error responses. No analysis logic is duplicated in routes.

### `POST /api/audit`

Upload exactly **one** CSV file as `multipart/form-data` using the field name
`file`:

```powershell
curl.exe -X POST http://127.0.0.1:5000/api/audit -F "file=@sample.csv"
```

- Only `.csv` filenames are accepted (case-insensitive).
- The approved limits apply: 5 MB file, 50,000 data rows, and 50 columns. The
  configured limits are passed to the loader for each request.
- Extra file parts in other form fields are rejected as multiple files.
- The original upload stays in memory and is never permanently stored.
- A successful response is `200 OK`, `Content-Type: application/json`, and
  includes the complete result from `audit_dataset`:

```json
{
  "dataset": {
    "filename": "clean.csv",
    "encoding": "utf-8",
    "row_count": 10,
    "column_count": 2,
    "column_names": ["id", "amount"]
  },
  "profile": {
    "columns": [],
    "preview": {"columns": [], "rows": [], "rows_shown": 10, "truncated": false}
  },
  "missing": {},
  "duplicates": {},
  "consistency": {},
  "outliers": {},
  "score": {
    "score_version": "score-v1",
    "overall_score": 100.0,
    "band": "Good",
    "categories": [],
    "excluded_categories": []
  },
  "recommendations": [],
  "recommendation_count": 0
}
```

The example above is abbreviated for readability: empty objects and arrays
stand in for the full nested details. The real response contains the full
objects documented in the M1-M3 sections: `profile` (column types and limited
preview), `missing`, `duplicates`, `consistency`, `outliers`, `score` (weights,
contributions, lost points, counts, denominators, exclusions), and
`recommendations`.

### `GET /healthz`

Returns a small health response with no environment, version, host, or file
system information:

```powershell
curl.exe http://127.0.0.1:5000/healthz
```

```json
{"status": "ok"}
```

### Caching and JSON strictness

- Responses from `/api/...` and `/healthz` include `Cache-Control: no-store`.
  This applies to audit errors as well as successful audits.
- The API's JSON provider uses `allow_nan=False`, so `NaN` and `Infinity` can
  never be emitted as invalid JSON numbers.

### Error responses

Every API error uses the same envelope. `code` is stable and machine-readable;
`message` is safe to show to a user; `details` is always an object with
optional structured context:

```json
{
  "error": {
    "code": "invalid_extension",
    "message": "Only .csv files are supported. Choose a file whose name ends in .csv.",
    "details": {"filename": "data.txt"}
  }
}
```

| HTTP status | Error code | When it occurs |
|---:|---|---|
| 400 | `missing_file` | No file part was sent, the file is in the wrong field, no filename was selected, or the multipart body could not be parsed into a file |
| 400 | `multiple_files` | More than one file was sent in `file`, or an additional file was sent in another field |
| 400 | `invalid_filename` | The uploaded filename is unusable after path stripping |
| 400 | `invalid_extension` | The filename does not end in `.csv` or is only `.csv` |
| 400 | `empty_file` | The file bytes or decoded text are empty |
| 400 | `unsupported_encoding` | Bytes are neither valid UTF-8 nor strict Windows-1252, or contain NUL bytes |
| 400 | `empty_header` | The header row is blank or a column header is empty |
| 400 | `duplicate_header` | Two column headers collide after trimming whitespace; details give positions, not header text |
| 400 | `too_many_columns` | The header exceeds the configured column limit |
| 400 | `too_many_rows` | The data exceeds the configured row limit |
| 400 | `malformed_csv` | Bad quoting or a record with the wrong number of fields |
| 400 | `no_data_rows` | A header exists but there are no data rows |
| 400 | `bad_request` | Another malformed HTTP request error |
| 404 | `not_found` | The requested endpoint does not exist |
| 405 | `method_not_allowed` | The endpoint does not support that HTTP method; an `Allow` header is included |
| 413 | `file_too_large` | The file exceeds 5 MB, or the whole multipart request exceeds Flask's content limit |
| 500 | `internal_error` | Any unexpected server error |

Error responses deliberately exclude stack traces, uploaded cell or header
values, and internal file paths. Unexpected exceptions are returned only as the
generic `internal_error` response and are not logged with exception details by
the API handler. Validation errors reuse the core loader's user-safe codes and
messages, with duplicate-header names removed at the API boundary.

### API design notes

- Reusing `load_csv` keeps all CSV parsing, encoding, header, and limit checks
  identical between direct core use and HTTP uploads.
- Reusing `audit_dataset` means the API response is the same structured audit
  result used by tests and future frontend code.
- The `MAX_CONTENT_LENGTH` request limit is slightly larger than the file limit
  to allow multipart boundaries and headers. The loader enforces the exact file
  limit; whichever limit is crossed first produces HTTP `413`.
- HTTP status codes separate request problems (`400`), size problems (`413`),
  routing problems (`404`/`405`), and server faults (`500`), while the JSON
  envelope stays consistent.

## Frontend dashboard and reports (M5)

The page served at `/` is a responsive single-page dashboard. All frontend
assets are served locally: no CDN, external fonts, or third-party runtime
requests are used. Chart.js v4.6.4 is vendored at
`datalens/static/vendor/chart.umd.min.js` under its MIT license
(`LICENSE.chartjs.md`).

### Upload and audit flow

- **Choose or drop one CSV:** users can drag a file onto the drop zone or use
  the file picker. The supported format and approved limits (5 MB, 50,000 data
  rows, 50 columns) are shown on the upload panel.
- **Client preflight:** `validation.mjs` checks that exactly one `.csv` file is
  selected, the file is not empty, and its size does not exceed the configured
  5 MB limit. The limit is read from the page's
  `data-max-file-size-bytes` attribute; the server remains authoritative.
- **Clear states:** selecting a valid file shows its name and size, enables
  **Analyze**, and hides the drop zone. Inline errors explain invalid files or
  API failures (using the API error envelope `message` when available).
- **No duplicate submissions:** **Analyze** is disabled and guarded against
  re-entry while a request is in flight. Buttons and status text show loading
  progress without inventing metrics.
- **Reset and rerun:** **Audit another dataset** (header and dashboard) and the
  selected-file **Remove** control reset the view, clear previous results, and
  destroy existing chart instances so one dataset's results never appear over
  another's. The selected file and audit result stay only in page memory.

### Dashboard sections

- **Overview:** overall `score-v1` score and band, dataset dimensions, missing
  cells, duplicate rows, inconsistencies, potential outliers, and a category
  scoring table with original weight, effective weight, contribution, lost
  points, and excluded categories. Excluded categories display `N/A`, never `0`.
- **Charts:** missing-value percentage by column (horizontal bars, with an
  explanatory empty state when nothing is missing), category quality scores
  (only scored categories; excluded categories are listed in a note as `N/A`),
  and potential outliers by eligible numeric column (zero-rate bars remain
  visible; an `N/A` state explains when no numeric column is eligible).
- **Chart lifecycle:** `ChartManager` destroys each previous Chart.js instance
  before creating a replacement and on reset/unload. If Chart.js is unavailable
  or chart creation fails, a readable fallback message is shown instead of a
  blank canvas.
- **Detailed findings:** preview rows with inferred column types, missing-value
  summary, duplicate groups, consistency findings and uncertain columns,
  outlier statistics and example rows, and skipped columns with reasons. Capped
  or truncated lists/tables are labelled, and outlier results are described as
  potential anomalies, not confirmed errors.
- **Recommendations:** severity, detected issue, potential impact, suggested
  action, and any example rows come directly from the API's `recommendations`
  list; when there are none, an empty-state message is shown.

### Downloadable reports

- **HTML audit report:** generated entirely in the browser as a single
  self-contained HTML document with inline print-friendly styles. It includes
  the dataset summary, overall score and band, scoring methodology, key
  findings, recommendations, limitations, and a sensitivity notice. It contains
  no scripts, external stylesheets, fonts, images, or network requests.
- **JSON export:** downloads the exact API audit result as pretty-printed JSON
  with a trailing newline.
- **Download safety:** filenames are sanitized and timestamped. Downloaded
  reports and exports may contain uploaded dataset values (including preview
  and example rows); the dashboard shows a brief reminder after download and
  the README and report footer state this explicitly. Treat generated files as
  sensitive.
- **Rendering safety:** dynamic content is built with `textContent` and DOM
  APIs in the dashboard, and every user-controlled value is HTML-escaped in the
  exported report. No `innerHTML` is used for dataset content. Dataset contents
  are never written to `localStorage`, `sessionStorage`, cookies, or a backend
  store.

### Frontend source layout

| File | Responsibility |
|---|---|
| `datalens/static/js/app.mjs` | Controller and state machine: upload, busy guard, API calls, render/reset, downloads |
| `datalens/static/js/api.mjs` | `POST /api/audit` client, error parsing, response-shape guard |
| `datalens/static/js/validation.mjs` | Client-side file preflight mirroring the approved limits |
| `datalens/static/js/format.mjs` | Display-only formatting, `N/A` labels, and class/label maps |
| `datalens/static/js/render.mjs` | Safe DOM rendering of overview, charts metadata, findings, and recommendations |
| `datalens/static/js/charts.mjs` | Pure chart models and `ChartManager` lifecycle |
| `datalens/static/js/report.mjs` | Escaped self-contained HTML report, JSON export, filenames |
| `datalens/templates/index.html` | Jinja page shell with upload controls and dashboard structure |
| `datalens/static/css/styles.css` | Responsive design system, upload/dashboard states, and layout |
| `datalens/static/vendor/` | Vendored Chart.js v4.6.4 UMD build and MIT license |

## Setup and run locally

Prerequisites: Git and Python 3.14.7. Node.js 24 is optional and only needed
for the frontend regression tests; there is no Node build step, database, or
secret configuration.

```powershell
git clone https://github.com/Sushma-2507/datalens.git
cd datalens
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Open <http://127.0.0.1:5000>. Debug mode is disabled by default and in
production; the `--debug` flag opts in only for local development. On macOS or
Linux, use `.venv/bin/python` instead, and to approximate production locally
(Gunicorn does not support Windows) run:

```bash
.venv/bin/python -m gunicorn app:app --bind 127.0.0.1:8000 --workers 1 --threads 2
```

Manual checks that are still worth repeating in a real desktop browser: drag a
file directly from the OS file manager, analyze clean/messy/invalid/text-only
CSVs, confirm charts and `N/A` states, reset and audit a second file, download
and open/print the HTML report and JSON export, and inspect a narrow mobile
viewport. Automated checks cover these flows in headless Chromium, but real
file-manager drag-and-drop, PDF/print preview, and assistive-technology review
require a human pass.

## Run the tests

Python tests:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Frontend unit/regression tests (Node.js 24, no npm install required):

```powershell
node --test "tests/frontend/*.test.mjs"
```

The Python suite covers valid and quoted CSV input, raw identifier preservation,
encodings, malformed records, empty datasets, duplicate/empty headers, size/row/
column limits, missing tokens and their limitations, conservative type
inference, exact duplicate groups and counts, zero-padded identifiers and mixed
or ambiguous date formats in consistency analysis, uncertain and empty columns,
IQR statistics, fences, exclusions and skip reasons, outlier numerical limits,
exact score-v1 calculations and band boundaries, weight renormalization and
excluded categories, unrounded intermediate calculations, clean/messy/all-
missing/constant/text-only audits, recommendation relevance/severity/example
caps and excluded-check explanations, single-pass orchestration, no-mutation
checks, strict JSON serialization, and Flask independence of `datalens.core`.
API tests use Flask's test client to cover successful complete audits, missing
and multiple files, invalid CSV inputs, file/row/column and request limits,
`404`/`405` responses, the health endpoint, strict JSON output, consistent
error envelopes, `Cache-Control: no-store`, delegation to `load_csv` and
`audit_dataset` with configured limits, and safe `500` handling without leaked
data, paths, tracebacks, or exception logs. Page/static tests verify the
dashboard shell, local-only assets, vendored Chart.js and license, module
imports, forbidden unsafe DOM sinks, no inline scripts/handlers, no browser
storage APIs, and fixture shape/score consistency. Deployment tests verify the
Render Blueprint, Python version pin, pinned Gunicorn dependency, disabled
debug mode, `/healthz` wiring, and the documented `samples/sample_messy.csv`
audit result.

The Node.js suite covers display formatting and `N/A` handling, client-side
file validation, API error/shape handling, pure chart models and chart
destruction/replacement, escaped self-contained report generation, download
filenames, and JSON export fidelity. Fixtures in `tests/frontend/fixtures/` are
recorded from real Flask API responses for clean, messy, text-only, and
outlier datasets.

GitHub Actions runs the Python suite (Python 3.14.7, pinned dependencies)
followed by a Linux Gunicorn smoke test of the production start command, and
the Node.js frontend tests (Node.js 24), on every push and pull request. The CI
status badge at the top of this README reflects the latest `main` run.

## Limitations

- **CSV only, in memory, size-limited:** one comma-separated file per audit,
  up to 5 MB, 50,000 data rows, and 50 columns. Encodings are limited to UTF-8
  (with/without BOM) and strict Windows-1252; UTF-16 and other formats are not
  supported. There is no database, persistence, authentication, user accounts,
  or audit history.
- **Heuristic checks, not semantic validation:** missing detection relies on a
  configured token list; type inference is conservative and mixed/uncertain
  columns are flagged rather than guessed; consistency checks only flag type
  disagreements and date-format family mismatches against confident columns;
  duplicates are exact full-row matches only; outliers are IQR screening
  candidates (potential anomalies, not confirmed errors) that require at least
  10 numeric values and skip non-numeric/identifier columns with explanations.
- **Score scope:** `score-v1` summarizes only the implemented quality
  dimensions (Completeness 30%, Uniqueness 20%, Consistency 35%, Outlier health
  15%). It is not a certification of fitness for a particular use and does not
  check business rules, referential integrity, PII, or domain constraints.
  Example lists are capped and labelled; review full data when needed.
- **Data sensitivity:** no dataset contents are stored by the app or written
  to browser storage, and the HTML report is self-contained with no scripts or
  network resources, but downloaded reports/JSON exports may contain uploaded
  dataset values. Treat them as sensitive. The public demo has no login or
  per-user isolation; do not upload confidential or personal datasets.
- **Deployment constraints:** Render's Free instance has 0.1 CPU and 512 MB RAM,
  spins down after 15 minutes idle (about a one-minute cold start), has
  ephemeral storage (compatible with DataLens's in-memory design), and is not
  intended for heavy or concurrent workloads. Near-limit 50,000 × 50 datasets
  can take minutes on 0.1 CPU.
- **Browser scope:** requires a modern browser with ES modules, `fetch`,
  `FormData`, and `Blob` downloads. Detailed M2/M3 limitations are documented in
  the corresponding core sections above.

## Project layout

```text
app.py                         # WSGI entry point (app:app) for Flask and Gunicorn
config.py                      # Approved limits, debug-off default, shared settings
render.yaml                    # Render Blueprint (free Python web service)
.python-version                # Pinned Python version for Render (3.14.7)
docs/screenshots/              # Screenshots captured from the live deployment
samples/
  sample_messy.csv             # Fictional demo dataset for evaluators
datalens/
  __init__.py                  # Flask application factory
  api.py                       # HTTP routes, error envelope, strict JSON setup
  core/                        # Flask-independent analysis logic
    audit.py                   # End-to-end audit orchestration
    consistency.py             # Type and date-format consistency analysis
    duplicates.py              # Exact full-row duplicate detection
    errors.py                  # Structured validation errors
    identifiers.py             # Shared identifier-name/value heuristics
    loader.py                  # In-memory CSV validation and loading
    missing.py                 # Missing tokens and per-column statistics
    outliers.py                # IQR outlier screening and skip reporting
    profiler.py                # Summary, preview, conservative type inference
    recommendations.py         # Rule-based recommendations from findings
    scoring.py                 # Transparent score-v1 calculation
  templates/index.html         # Upload panel and dashboard shell
  static/css/styles.css        # Responsive frontend styles
  static/js/                   # ES modules: controller, API, validation, rendering, charts, reports
  static/vendor/               # Vendored Chart.js v4.6.4 and its MIT license
tests/                         # Pytest suite: core, API, frontend contract, deployment
  frontend/                    # Node.js tests and real API response fixtures
.github/workflows/ci.yml       # Push / pull-request workflow (Python, Gunicorn smoke, Node.js)
pytest.ini
requirements.txt               # Pinned runtime dependencies (installed on Render)
requirements-dev.txt           # Runtime and test dependencies
```

## Sample dataset

`samples/sample_messy.csv` is a small fictional dataset for evaluators. It has
13 data rows and 5 columns (`id`, `name`, `age`, `salary`, `join_date`) and
exhibits several deliberate issues:

| Result | Expected value |
|---|---:|
| Overall score / band | `93.17` / Good |
| Missing cells | 2 of 65 |
| Duplicate groups / extra duplicate rows | 1 / 1 |
| Inconsistent cells | 2 of 63 evaluated |
| Potential outliers | 1 (`salary`, row 11) |
| Recommendations | 6 |

The file is sample data only and contains no real personal information. The
live deployment at <https://datalens-4782.onrender.com> returns the same result
for this file (verified through the public `/api/audit` endpoint and in the
browser dashboard). Upload it on the live site to reproduce the screenshots
above, or test it through the API:

```powershell
curl.exe -X POST https://datalens-4782.onrender.com/api/audit -F "file=@samples/sample_messy.csv"
```

## Deploying to Render

DataLens is deployed as a Render **Free** Python web service at
<https://datalens-4782.onrender.com> using the Blueprint in this repository.
The same files allow anyone to recreate the deployment. No database, persistent
disk, build step for frontend assets, or secret environment variables are
required.

### Deployment files

- `render.yaml` - Render Blueprint defining one free Python web service named
  `datalens` in the `singapore` region on `main`.
- `.python-version` - pins Python `3.14.7` for Render's Python runtime.
- `requirements.txt` - pinned runtime dependencies, including Gunicorn.
- `samples/sample_messy.csv` - sample upload for post-deploy verification.

### Render compatibility notes

- **Python 3.14.7:** Render supports any released Python version from 3.7.3
  onward via the `PYTHON_VERSION` environment variable or `.python-version`
  file; `render.yaml` sets `PYTHON_VERSION` to `3.14.7` explicitly. (Render's
  current default at the time of writing is 3.14.10, so pinning avoids surprise
  upgrades.)
- **Pinned dependencies:** `requirements.txt` contains Flask `3.1.3`, pandas
  `3.1.2`, NumPy `2.6.0`, and Gunicorn `27.0.1`. Flask and Gunicorn are pure
  Python wheels. pandas `3.1.2` and NumPy `2.6.0` publish CPython 3.14
  `manylinux_2_28_x86_64` wheels, so Render's Linux build installs prebuilt
  binaries without compiling NumPy/pandas from source.
- **Build command:** `pip install -r requirements.txt` (development/test
  dependencies are not installed on Render).
- **Start command:**

  ```text
  gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 120 --graceful-timeout 30 --max-requests 200 --max-requests-jitter 50 --access-logfile -
  ```

  `app:app` is the WSGI entry point in `app.py`. Gunicorn binds to
  `0.0.0.0:$PORT` so Render can route public traffic and health checks to the
  container.
- **Debug mode:** `Config.DEBUG` is explicitly `False`; Gunicorn runs Flask
  without the debugger or reloader. Use
  `.\.venv\Scripts\python.exe -m flask --app app run --debug` only for local
  development.
- **Health check:** Render probes `GET /healthz` and treats any `2xx`/`3xx`
  response within 5 seconds as healthy. The endpoint is dependency-free and
  returns `{"status": "ok"}` with `Cache-Control: no-store`.
- **Auto-deploy:** `autoDeployTrigger: checksPass` deploys a new commit only
  after the GitHub Actions checks (Python tests and Node.js frontend tests)
  pass.

### Free instance sizing, memory, and timeouts

Render's Free web instance provides **0.1 CPU and 512 MB RAM**, spins down after
15 minutes without inbound traffic (about a one-minute cold start on the next
request), and has no persistent disk. DataLens stores uploads only in memory,
so the ephemeral filesystem does not affect it.

- **One worker:** avoids loading multiple copies of pandas/NumPy in 512 MB.
- **Two threads:** use Gunicorn's threaded worker so `/healthz` can still
  respond within Render's 5-second health-check budget while a CSV audit is
  using the worker. This also prevents Render from restarting an instance just
  because an audit is running.
- **Worker recycling:** `--max-requests 200 --max-requests-jitter 50` recycles
  the single worker periodically to bound long-lived memory use.
- **Timeout:** `--timeout 120` and `--graceful-timeout 30` provide bounded
  worker/shutdown behavior. Render's own HTTP response limit is much longer
  (up to 100 minutes), and Gunicorn's threaded worker continues heartbeating
  during active requests, so large-but-valid uploads are not cut off by a
  short request timeout. Expect near-limit datasets (for example 50,000 rows ×
  50 columns) to be slow on 0.1 CPU; audit time grows with rows × columns.
- **Request size:** Flask/Gunicorn still enforce the existing 5 MB CSV and
  multipart guard; Gunicorn has no separate upload-size limit configured.
- **Local sizing check:** measured locally with Python 3.14.7 and the Flask test
  client (not a Render benchmark): baseline RSS after loading the app is about
  90 MB; `sample_messy.csv` peaks at about 91 MB; a 50,000-row × 5-column CSV
  peaks at about 107 MB; and a near-limit 50,000-row × 50-column (5 MB) CSV
  peaks at about 168 MB, leaving roughly 340 MB of headroom under Render's
  512 MB Free limit. That near-limit audit took 72-168 seconds locally
  depending on CPU contention and will take longer on 0.1 CPU, so the Free
  instance is best suited to small and moderate demo datasets.
- **CI smoke test:** GitHub Actions starts the production Gunicorn command on
  Linux, waits for `/healthz`, uploads `samples/sample_messy.csv` to
  `/api/audit`, and checks the returned score before a commit is considered
  deployable. (Gunicorn is not supported on Windows, so this smoke test runs in
  CI/Linux.)

### Deploy from scratch with the Render Blueprint (free plan)

The steps below recreate the live deployment in your own Render account:

1. Push this repository to GitHub with the changes on `main` and confirm the
   latest [GitHub Actions run](https://github.com/Sushma-2507/datalens/actions)
   is green.
2. Sign in to [Render](https://dashboard.render.com) with the GitHub account
   that can access `Sushma-2507/datalens`.
3. In the Render Dashboard, choose **New → Blueprint**.
4. Select the `Sushma-2507/datalens` repository (branch `main`). Render reads
   `render.yaml` from the repository root.
5. Review the Blueprint summary. It should show one web service named
   `datalens`, runtime Python, plan **Free**, region Singapore, build command
   `pip install -r requirements.txt`, the Gunicorn start command above, health
   check path `/healthz`, and `PYTHON_VERSION=3.14.7`. No secret values need to
   be entered.
6. Click **Apply** / **Create Web Service** to start the first build and
   deploy. If the name `datalens` or its `onrender.com` subdomain is already
   taken, change `name` in `render.yaml` to a unique name (for example
   `datalens-auditor`), commit and push, then create the Blueprint again.
7. Watch the deploy logs until the build installs `requirements.txt`, Gunicorn
   starts on Render's assigned `$PORT`, and the service reports **Live** after
   passing the `/healthz` health check.
8. Open the service's `https://<service-name>.onrender.com` URL. A Free
   instance may take about a minute to wake up on the first request.

### Manual deployment fallback (without Blueprint)

If creating a standalone Web Service instead of using the Blueprint:

- Repository: `Sushma-2507/datalens`, branch `main`
- Language/Runtime: **Python**
- Build Command: `pip install -r requirements.txt`
- Start Command (exact):
  `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 120 --graceful-timeout 30 --max-requests 200 --max-requests-jitter 50 --access-logfile -`
- Health Check Path: `/healthz`
- Environment variable: `PYTHON_VERSION=3.14.7`
- Instance type: **Free**

### Verifying the live deployment

The live deployment at <https://datalens-4782.onrender.com> was verified on
31 December 2026:

- `GET /` returned `200 OK` HTML with the DataLens dashboard shell.
- `GET /healthz` returned `200 OK`, `{"status":"ok"}`, `Cache-Control: no-store`.
- `POST /api/audit` with `samples/sample_messy.csv` returned `200 OK`,
  `Cache-Control: no-store`, score **93.17 (Good)**, 2 missing cells, 1 extra
  duplicate row, 2 inconsistent cells, 1 potential outlier, and 6
  recommendations.
- A headless browser loaded the live site, uploaded the sample, rendered all
  three charts, showed score `93.17`, and reported no console/page errors or
  browser-storage writes.

To re-verify at any time (allow up to about one minute on the first request if
the Free instance has spun down):

```powershell
$base = "https://datalens-4782.onrender.com"

# 1. Health check (expect HTTP 200 and {"status":"ok"})
curl.exe --max-time 120 -i "$base/healthz"

# 2. Frontend page (expect HTTP 200 HTML)
curl.exe --max-time 120 -I "$base/"

# 3. Real audit through the public API using the bundled sample
curl.exe --max-time 120 -X POST "$base/api/audit" -F "file=@samples/sample_messy.csv"
```

The API response should report overall score `93.17` (Good), 2 missing cells,
1 extra duplicate row, 2 inconsistent cells, and 1 potential outlier. Open the
site in a browser and upload `samples/sample_messy.csv` to confirm charts,
findings, recommendations, and the HTML/JSON downloads work from the deployed
instance.

### Secret and repository hygiene

- `.env`, `.env.*` (except `.env.example`), `.venv/`, `venv/`, `env/`,
  private-key files (`*.pem`, `*.key`, `*.p12`, `*.pfx`), logs, caches, and
  editor files are ignored by `.gitignore`.
- `render.yaml` contains no credentials or secret prompts; the app needs no
  secrets to run.
- Only the fictional sample `samples/sample_messy.csv` is committed under
  `samples/`. Do not commit personal or confidential datasets; use the bundled
  sample or another synthetic CSV for testing.
- No database or persistent storage is configured, matching DataLens's
  in-memory-only design.
