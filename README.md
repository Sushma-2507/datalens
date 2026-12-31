# DataLens — Data Quality Auditor

DataLens is a Flask web application that will audit uploaded CSV datasets for
quality issues and explain how to address them. Uploaded data will be processed
in memory and will not be permanently stored.

> **Status:** Milestone M0 (project foundation) is complete. CSV upload and
> audit features are not implemented yet.

## Planned MVP features

- CSV upload, validation, and data preview
- Dataset summary with rows, columns, and inferred data types
- Missing-value and duplicate-record detection
- Conservative consistency and format checks
- IQR-based outlier screening
- Transparent `score-v1` quality score with category breakdown
- Rule-based recommendations
- Interactive Chart.js dashboard
- Downloadable HTML audit report, with optional JSON export

## Tech stack

- Python 3.14 (tested with 3.14.7), Flask, Pandas, NumPy
- HTML, CSS, vanilla JavaScript, Chart.js
- Pytest and GitHub Actions
- Gunicorn on Render

## Run locally

From the project root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Open <http://127.0.0.1:5000>.

On macOS or Linux, use `.venv/bin/python` in place of
`.venv\Scripts\python.exe`.

## Approved MVP limits

| Limit | Value |
|---|---:|
| Maximum upload size | 5 MB |
| Maximum data rows | 50,000 |
| Maximum columns | 50 |
| Score formula | `score-v1` |

## Project layout

```text
app.py                  # Entry point for Flask and Gunicorn
config.py               # Shared application settings
datalens/               # Application package
  __init__.py           # Flask application factory
  templates/            # HTML pages
  static/               # CSS, JavaScript, and vendored assets
requirements.txt        # Runtime dependencies
requirements-dev.txt    # Runtime and test dependencies
```

Further documentation, including missing-value token defaults and the scoring
method, will be added as those features are implemented.

## Deployment

Deployment to Render with Gunicorn is planned for milestone M6, subject to
hosting availability. The production start command will be:

```text
gunicorn app:app
```
