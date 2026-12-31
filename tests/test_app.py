"""Page shell and static asset checks for the M5 dashboard."""

from datalens import create_app


def _client():
    app = create_app()
    app.config.update(TESTING=True)
    return app.test_client()


def test_dashboard_page_renders_upload_shell_and_hidden_results():
    response = _client().get("/")

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    html = response.get_data(as_text=True)

    assert "Project foundation is running" not in html
    assert "DataLens" in html
    assert 'data-max-file-size-bytes="5242880"' in html
    assert 'id="upload-form"' in html
    assert 'id="dropzone"' in html
    assert 'role="button"' in html
    assert 'id="file-input"' in html
    assert 'accept=".csv,text/csv"' in html
    assert "CSV only" in html
    assert "Up to 5 MB" in html
    assert "Up to 50,000 rows" in html
    assert "Up to 50 columns" in html
    assert 'id="analyze-button"' in html
    assert 'id="upload-error"' in html
    assert 'role="alert"' in html
    assert "Files are processed in memory" in html

    # Results stay hidden until an audit succeeds.
    assert (
        'id="dashboard-section" class="dashboard" '
        'aria-labelledby="dashboard-heading" hidden'
    ) in html
    assert 'id="header-reset-button"' in html
    assert 'id="download-report-button"' in html
    assert "Download HTML report" in html
    assert 'id="download-json-button"' in html
    assert "Export JSON" in html
    assert "Downloaded reports and JSON exports may contain uploaded dataset values." in html

    # Required dashboard regions and chart notes.
    for element_id in (
        "score-band",
        "overall-score",
        "score-ring-value",
        "metric-card-missing",
        "score-categories-body",
        "excluded-categories-block",
        "missing-chart",
        "missing-chart-empty",
        "missing-chart-note",
        "category-chart",
        "category-chart-empty",
        "category-chart-note",
        "outlier-chart",
        "outlier-chart-empty",
        "outlier-chart-note",
        "recommendation-list",
        "preview-head",
        "preview-body",
        "column-types-body",
        "duplicates-content",
        "consistency-content",
        "uncertain-columns-block",
        "outlier-columns-content",
        "skipped-columns-block",
    ):
        assert f'id="{element_id}"' in html

    assert "scores" not in html.lower().split('id="dashboard-section"')[0][-40:]
    assert "/static/vendor/chart.umd.min.js" in html
    assert "/static/js/app.mjs" in html


def test_dashboard_does_not_show_fabricated_metrics_before_an_audit():
    html = _client().get("/").get_data(as_text=True)

    before_dashboard = html.split('id="dashboard-section"')[0]
    assert "overall-score" not in before_dashboard
    assert "score-categories-body" not in before_dashboard


def test_frontend_assets_are_served_with_correct_content_types():
    client = _client()
    modules = [
        "js/app.mjs",
        "js/api.mjs",
        "js/charts.mjs",
        "js/format.mjs",
        "js/render.mjs",
        "js/report.mjs",
        "js/validation.mjs",
    ]
    for module_path in modules:
        response = client.get(f"/static/{module_path}")
        assert response.status_code == 200, module_path
        assert "javascript" in response.mimetype, module_path
        assert len(response.get_data()) > 0

    css = client.get("/static/css/styles.css")
    assert css.status_code == 200
    assert css.mimetype == "text/css"
    assert b"@media (max-width: 700px)" in css.get_data()

    chart = client.get("/static/vendor/chart.umd.min.js")
    assert chart.status_code == 200
    assert "javascript" in chart.mimetype
    chart_text = chart.get_data(as_text=True)
    assert "Chart.js v4.6.4" in chart_text
    assert "MIT License" in chart_text

    license_file = client.get("/static/vendor/LICENSE.chartjs.md")
    assert license_file.status_code == 200
    assert "MIT License" in license_file.get_data(as_text=True)
    assert "Chart.js Contributors" in license_file.get_data(as_text=True)
