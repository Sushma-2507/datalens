# DataLens — Data Quality Auditor

[![CI](https://github.com/Sushma-2507/datalens/actions/workflows/ci.yml/badge.svg)](https://github.com/Sushma-2507/datalens/actions/workflows/ci.yml)

DataLens is a Flask web application that audits CSV datasets for quality issues
and explains how to address them. Uploaded data is processed in memory and is
never permanently stored.

> **Status:** Milestones M0 (project foundation) and M1 (ingestion and
> profiling) are complete. The upload API and dashboard are not implemented yet.

## What works now

The Flask-independent `datalens.core` package can:

- Validate CSV bytes and load them into a raw-string DataFrame in memory.
- Detect duplicate and empty headers before any normalization.
- Summarize rows, columns, column names, and conservatively inferred types.
- Produce a limited preview that preserves original cell text.
- Detect missing values with per-column and overall statistics.
- Return structured, JSON-serializable profile results.

The web page is still the M0 placeholder.

## Approved MVP limits

| Limit | Value |
|---|---:|
| Maximum file size | 5 MB (`5 × 1024 × 1024` bytes) |
| Maximum data rows | 50,000 |
| Maximum columns | 50 |
| Score formula (planned) | `score-v1` |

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
`message`, and optional `details`. These fields are ready to become a JSON error
response in the API milestone.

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
  typed as `date`; format comparison is planned for M2.
- Thousands separators (`1,234`) are not parsed as numbers.

## Run locally

From the project root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Open <http://127.0.0.1:5000>.

On macOS or Linux, use `.venv/bin/python` instead.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The suite covers valid and quoted CSV input, raw identifier preservation,
encodings, malformed records, empty datasets, duplicate/empty headers, size/row/
column limits, missing tokens and their limitations, conservative type
inference, JSON serialization, and Flask independence of `datalens.core`.

GitHub Actions runs the same suite on every push and pull request using Python
3.14.7 and the pinned dependencies.

## Project layout

```text
app.py                         # Entry point for Flask and Gunicorn
config.py                      # Approved limits and shared settings
datalens/
  __init__.py                  # Flask application factory
  core/                        # Flask-independent analysis logic
    errors.py                  # Structured validation errors
    loader.py                  # In-memory CSV validation and loading
    missing.py                 # Missing tokens and per-column statistics
    profiler.py                # Summary, preview, conservative type inference
  templates/index.html         # M0 placeholder page
  static/css/styles.css
tests/                         # Pytest suite
.github/workflows/ci.yml       # Push / pull-request test workflow
pytest.ini
requirements.txt               # Runtime dependencies
requirements-dev.txt           # Runtime and test dependencies
```

## Deployment

Deployment to Render with Gunicorn is planned for milestone M6, subject to
hosting availability. The production start command will be:

```text
gunicorn app:app
```
