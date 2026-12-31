"""Deployment configuration and sample checks for Render (M6)."""

from io import BytesIO
from pathlib import Path
import re

from app import app as wsgi_app
from datalens import create_app

ROOT = Path(__file__).resolve().parent.parent


def test_render_blueprint_configures_free_python_service_and_health_check():
    lines = [
        line.strip()
        for line in (ROOT / "render.yaml").read_text(encoding="utf-8").splitlines()
    ]

    assert "- type: web" in lines
    assert "runtime: python" in lines
    assert "plan: free" in lines
    assert "branch: main" in lines
    assert "buildCommand: pip install -r requirements.txt" in lines
    assert "healthCheckPath: /healthz" in lines

    start_command = next(line for line in lines if line.startswith("startCommand:"))
    assert "gunicorn app:app" in start_command
    assert "--bind 0.0.0.0:$PORT" in start_command
    assert "--workers 1" in start_command
    assert "--threads 2" in start_command
    assert "--timeout" in start_command

    assert "- key: PYTHON_VERSION" in lines
    assert 'value: "3.14.7"' in lines


def test_python_version_is_pinned_for_render():
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.14.7"


def test_gunicorn_is_pinned_in_runtime_requirements():
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert any(re.fullmatch(r"gunicorn==\d+\.\d+\.\d+", line.strip()) for line in lines)


def test_production_wsgi_app_disables_debug(monkeypatch):
    monkeypatch.setenv("FLASK_DEBUG", "1")
    fresh = create_app()

    for application in (wsgi_app, fresh):
        assert application.debug is False
        assert application.config["DEBUG"] is False


def test_wsgi_app_health_endpoint_matches_render_health_check_path():
    response = wsgi_app.test_client().get("/healthz")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
    assert response.headers["Cache-Control"] == "no-store"


def test_sample_messy_csv_matches_documented_demo_audit():
    sample = ROOT / "samples" / "sample_messy.csv"
    assert sample.is_file()

    app = create_app()
    app.config.update(TESTING=True)
    response = app.test_client().post(
        "/api/audit",
        data={"file": (BytesIO(sample.read_bytes()), "sample_messy.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    result = response.get_json()
    assert result["dataset"]["filename"] == "sample_messy.csv"
    assert result["dataset"]["row_count"] == 13
    assert result["dataset"]["column_count"] == 5
    assert result["score"]["overall_score"] == 93.17
    assert result["score"]["band"] == "Good"
    assert result["missing"]["total_missing"] == 2
    assert result["duplicates"]["extra_duplicate_rows"] == 1
    assert result["duplicates"]["duplicate_group_count"] == 1
    assert result["consistency"]["inconsistent_cell_count"] == 2
    assert result["outliers"]["outlier_cell_count"] == 1
    assert result["recommendation_count"] == 6
