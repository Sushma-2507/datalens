"""Static contract checks for the M5 frontend modules and vendored library."""

import json
import re
from pathlib import Path

from datalens import create_app

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "datalens" / "static" / "js"
VENDOR_DIR = ROOT / "datalens" / "static" / "vendor"
FIXTURES_DIR = ROOT / "tests" / "frontend" / "fixtures"

EXPECTED_MODULES = {
    "app.mjs",
    "api.mjs",
    "charts.mjs",
    "format.mjs",
    "render.mjs",
    "report.mjs",
    "validation.mjs",
}


def strip_js_comments(source: str) -> str:
    without_block_comments = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return re.sub(r"^\s*//.*$", "", without_block_comments, flags=re.MULTILINE)


def test_expected_frontend_modules_exist_and_relative_imports_resolve():
    files = {path.name for path in JS_DIR.glob("*.mjs")}
    assert files == EXPECTED_MODULES

    for path in sorted(JS_DIR.glob("*.mjs")):
        source = path.read_text(encoding="utf-8")
        for target in re.findall(r'from\s+["\'](\./[^"\']+)["\']', source):
            assert (path.parent / target).resolve().is_file(), f"{path.name} -> {target}"
        for target in re.findall(r'import\s+["\'](\./[^"\']+)["\']', source):
            assert (path.parent / target).resolve().is_file(), f"{path.name} -> {target}"


def test_frontend_code_avoids_unsafe_html_sinks_and_browser_storage():
    forbidden = (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "document.writeln",
        "eval(",
        "new Function",
        "localStorage",
        "sessionStorage",
        "indexedDB",
    )
    for path in sorted(JS_DIR.glob("*.mjs")):
        active_code = strip_js_comments(path.read_text(encoding="utf-8"))
        for token in forbidden:
            assert token not in active_code, f"{path.name} must not use {token}"


def test_frontend_modules_do_not_load_external_network_assets():
    for path in sorted(JS_DIR.glob("*.mjs")):
        active_code = strip_js_comments(path.read_text(encoding="utf-8"))
        assert "http://" not in active_code, path.name
        assert "https://" not in active_code, path.name
        assert "cdn." not in active_code.lower(), path.name


def test_only_report_module_serializes_html_and_it_escapes_values():
    report_source = (JS_DIR / "report.mjs").read_text(encoding="utf-8")
    assert "export function escapeHtml" in report_source
    assert "replace(/[&<>\"']/g" in report_source
    assert "<script" not in report_source
    assert "textContent" in (JS_DIR / "render.mjs").read_text(encoding="utf-8")

    for path in sorted(JS_DIR.glob("*.mjs")):
        if path.name == "app.mjs":
            # app.mjs may only create static anchor elements for downloads.
            continue
        source = path.read_text(encoding="utf-8")
        assert "document.createElement" not in source or path.name == "render.mjs", path.name


def test_template_has_no_inline_scripts_or_inline_event_handlers():
    app = create_app()
    app.config.update(TESTING=True)
    html = app.test_client().get("/").get_data(as_text=True)

    assert "<script>" not in html
    script_tags = re.findall(r"<script\b[^>]*>", html, flags=re.IGNORECASE)
    assert len(script_tags) == 2
    assert all("src=" in tag for tag in script_tags)
    assert not re.search(r"\son[a-z]+\s*=", html, flags=re.IGNORECASE)


def test_vendored_chartjs_and_license_are_local_and_pinned():
    chart = VENDOR_DIR / "chart.umd.min.js"
    license_file = VENDOR_DIR / "LICENSE.chartjs.md"
    assert chart.is_file() and license_file.is_file()

    chart_text = chart.read_text(encoding="utf-8")
    assert "Chart.js v4.6.4" in chart_text[:500]
    assert "Released under the MIT License" in chart_text[:500]
    license_text = license_file.read_text(encoding="utf-8")
    assert "The MIT License (MIT)" in license_text
    assert "Chart.js Contributors" in license_text


def test_frontend_fixtures_follow_the_approved_api_shape():
    keys = {
        "dataset",
        "profile",
        "missing",
        "duplicates",
        "consistency",
        "outliers",
        "score",
        "recommendations",
        "recommendation_count",
    }
    fixtures = sorted(FIXTURES_DIR.glob("*.json"))
    assert {path.stem for path in fixtures} == {"clean", "messy", "text-only", "outliers"}

    scores = {}
    for path in fixtures:
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert set(payload) == keys
        assert isinstance(payload["recommendations"], list)
        assert payload["recommendation_count"] == len(payload["recommendations"])
        assert payload["score"]["score_version"] == "score-v1"
        category_keys = [category["key"] for category in payload["score"]["categories"]]
        assert category_keys == [
            "completeness",
            "uniqueness",
            "consistency",
            "outlier_health",
        ]
        scores[path.stem] = payload["score"]["overall_score"]

    assert scores == {
        "clean": 100.0,
        "messy": 94.46,
        "text-only": 100.0,
        "outliers": 96.25,
    }
    text_only = json.loads((FIXTURES_DIR / "text-only.json").read_text(encoding="utf-8"))
    outlier = next(
        category
        for category in text_only["score"]["categories"]
        if category["key"] == "outlier_health"
    )
    assert outlier["included"] is False
    assert outlier["score"] is None
    assert [item["key"] for item in text_only["score"]["excluded_categories"]] == [
        "outlier_health"
    ]
