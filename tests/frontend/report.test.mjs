import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
    buildDownloadFilename,
    buildJsonExport,
    buildReportHtml,
    escapeHtml,
    safeDatasetBaseName,
} from "../../datalens/static/js/report.mjs";

const fixturesDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");
function fixture(name) {
    return JSON.parse(readFileSync(path.join(fixturesDir, `${name}.json`), "utf8"));
}

const clean = fixture("clean");
const messy = fixture("messy");
const textOnly = fixture("text-only");
const outliers = fixture("outliers");
const fixedDate = new Date("2026-12-31T12:34:56Z");

test("escapeHtml escapes every HTML-significant character and handles null", () => {
    assert.equal(
        escapeHtml(`<script attr="x">'&</script>`),
        "&lt;script attr=&quot;x&quot;&gt;&#39;&amp;&lt;/script&gt;",
    );
    assert.equal(escapeHtml(null), "");
    assert.equal(escapeHtml(undefined), "");
    assert.equal(escapeHtml(0), "0");
});

test("report is a self-contained HTML document with the required audit sections", () => {
    const html = buildReportHtml(messy, { generatedAt: fixedDate });

    assert.ok(html.startsWith("<!DOCTYPE html>"));
    assert.match(html, /<html lang="en">/);
    assert.match(html, /<meta charset="utf-8">/);
    assert.match(html, /<meta name="viewport"/);
    assert.ok(html.includes("<style>"));
    assert.ok(html.includes("</style>"));
    assert.equal(html.includes("<script"), false);
    assert.equal(html.includes("<link"), false);
    assert.equal(html.includes("http://"), false);
    assert.equal(html.includes("https://"), false);

    assert.ok(html.includes("<title>messy.csv — DataLens Audit Report</title>"));
    assert.ok(html.includes("Generated 2026-12-31 12:34 UTC"));
    assert.ok(html.includes("94.46"));
    assert.ok(html.includes(">Good<"));
    assert.ok(html.includes("score-v1"));
    assert.ok(html.includes("Dataset summary"));
    assert.ok(html.includes("Score breakdown"));
    assert.ok(html.includes("Dataset preview"));
    assert.ok(html.includes("Missing-value findings"));
    assert.ok(html.includes("Duplicate groups"));
    assert.ok(html.includes("Consistency findings"));
    assert.ok(html.includes("Outlier screening"));
    assert.ok(html.includes("Recommendations"));
    assert.ok(html.includes("Scoring methodology"));
    assert.ok(html.includes("Limitations"));
    assert.ok(html.includes("This report may contain uploaded dataset values"));
    assert.ok(html.includes("not an industry standard or proof"));

    assert.ok(html.includes("Exact duplicate rows detected"));
    assert.ok(html.includes("Missing values in column &#39;amount&#39;"));
    assert.ok(html.includes("Mixed date formats in column &#39;when&#39;"));
    assert.ok(html.includes("Type mismatch"));
    assert.ok(html.includes("Date-format mismatch"));
    assert.ok(html.includes("Day-first (DD/MM/YYYY)"));
    assert.ok(html.includes("Rows in group (1-based data rows)"));
    assert.ok(html.includes("1, 11"));
    assert.ok(html.includes("Showing 1 example cell of 1 flagged cell."));
    assert.ok(html.includes("@media print"));
});

test("excluded categories and N/A metrics are not rendered as zero in the report", () => {
    const html = buildReportHtml(textOnly, { generatedAt: fixedDate });

    assert.match(
        html,
        /<th scope="row">Outlier health<\/th>\s*<td><span class="na">N\/A<\/span><\/td>/,
    );
    assert.match(
        html,
        /<p class="metric-label">Potential outlier cells<\/p><p class="metric-value">N\/A<\/p>/,
    );
    assert.ok(html.includes("Excluded categories"));
    assert.ok(html.includes("shown as N/A instead of zero"));
    assert.ok(html.includes("N/A — no eligible numeric column"));
    assert.ok(html.includes("Outlier screening was not scored"));
    assert.ok(html.includes("N/A (not scored)") === false);
    assert.ok(html.includes("Excluded: No eligible numeric columns"));
    assert.ok(html.includes("Skipped columns"));
    assert.ok(html.includes("Identifier column"));
    assert.ok(html.includes("Not numeric"));
});

test("clean dataset report shows the no-recommendations state and complete findings", () => {
    const html = buildReportHtml(clean, { generatedAt: fixedDate });

    assert.ok(html.includes("100.00"));
    assert.ok(html.includes("No review actions were triggered by the audit rules"));
    assert.ok(html.includes("No exact duplicate rows were detected"));
    assert.ok(html.includes("No inconsistent cells were flagged"));
    assert.ok(html.includes("No potential outliers were flagged for this column"));
    assert.ok(html.includes("Showing all 10 data rows"));
});

test("outlier report includes flagged statistics, examples, and recommendation examples", () => {
    const html = buildReportHtml(outliers, { generatedAt: fixedDate });

    assert.ok(html.includes("Potential numerical outliers in column &#39;amount&#39;"));
    assert.ok(html.includes("96.25"));
    assert.ok(html.includes("1000"));
    assert.ok(html.includes("5.00%"));
    assert.ok(html.includes("Showing 1 example value of 1 flagged value."));
    assert.ok(html.includes("Parsed numeric value"));
    assert.ok(html.includes("Potential outlier cells"));
});

test("capped or truncated examples are clearly labelled in the report", () => {
    const clone = structuredClone(messy);
    clone.duplicates.groups[0].row_numbers_truncated = true;
    clone.consistency.columns.find((column) => column.inconsistent_cell_count > 0).examples_truncated = true;
    const duplicateRecommendation = clone.recommendations.find(
        (recommendation) => recommendation.code === "duplicate_rows",
    );
    duplicateRecommendation.examples_truncated = true;
    duplicateRecommendation.examples_shown = 1;
    duplicateRecommendation.examples = duplicateRecommendation.examples.slice(0, 1);

    const html = buildReportHtml(clone, { generatedAt: fixedDate });
    assert.ok(html.includes("… (truncated)"));
    assert.ok(html.includes("Results are capped; counts use all evaluated values."));
    assert.ok(html.includes("Results are capped; totals still reflect the full dataset."));
    assert.ok(html.includes("Showing 1 example of 2 flagged rows."));
});

test("all user-controlled report fields are escaped and no raw payload becomes markup", () => {
    const payload = `"><script>alert('x')</script><img src=x onerror=alert(1)>&`;
    const escaped = escapeHtml(payload);
    const clone = structuredClone(messy);

    clone.dataset.filename = payload;
    clone.dataset.encoding = payload;
    clone.dataset.column_names[0] = payload;
    clone.profile.columns[0].name = payload;
    clone.profile.preview.rows[0][0] = payload;
    clone.missing.columns[0].column = payload;
    clone.consistency.columns[0].column = payload;
    clone.consistency.columns.find((column) => column.inconsistent_cell_count > 0).column = payload;
    clone.consistency.columns.find((column) => column.inconsistent_cell_count > 0).examples[0].value = payload;
    clone.consistency.uncertain_columns.push({
        column: payload,
        inferred_type: "mixed",
        confidence: 0.5,
        type_counts: { text: 2, integer: 2 },
        non_missing_count: 4,
        reason: "no_clear_dominant_type",
    });
    clone.outliers.columns[0].column = payload;
    clone.outliers.skipped_columns[0].column = payload;
    clone.outliers.skipped_columns[0].detail = payload;
    clone.outliers.skipped_columns[0].reason = payload;
    for (const recommendation of clone.recommendations) {
        recommendation.issue = payload;
        recommendation.potential_impact = payload;
        recommendation.suggested_action = payload;
        recommendation.category = payload;
    }
    const consistencyRecommendation = clone.recommendations.find(
        (recommendation) => recommendation.code === "consistency_mismatch",
    );
    consistencyRecommendation.examples[0].value = payload;
    const excludedRecommendation = clone.recommendations.find(
        (recommendation) => recommendation.code === "excluded_outlier_screen",
    );
    if (excludedRecommendation) {
        excludedRecommendation.examples[0].column = payload;
    }
    clone.score.excluded_categories.push({
        key: payload,
        label: payload,
        reason: payload,
        detail: payload,
        original_weight: 0.15,
    });
    clone.recommendations.push({
        code: "excluded_outlier_screen",
        category: payload,
        severity: "info",
        issue: payload,
        column: null,
        count: 1,
        denominator: 1,
        percentage: 100,
        unit: "columns",
        potential_impact: payload,
        suggested_action: payload,
        examples: [{ column: payload, reason: payload }],
        examples_shown: 1,
        examples_truncated: false,
    });

    const html = buildReportHtml(clone, { generatedAt: fixedDate });
    assert.equal(html.includes("<script"), false);
    assert.equal(html.includes("<img"), false);
    assert.equal(html.includes(payload), false);
    assert.ok(html.includes(escaped));

    const serialized = buildJsonExport(clone);
    assert.equal(JSON.parse(serialized).dataset.filename, payload);
});

test("download names are sanitized, timestamped, and scoped by format", () => {
    assert.equal(safeDatasetBaseName("../folder/My Sales 2026.csv"), "My-Sales-2026");
    assert.equal(safeDatasetBaseName("données_été.csv"), "données_été");
    assert.equal(safeDatasetBaseName(".csv"), "dataset");
    assert.equal(safeDatasetBaseName(""), "dataset");
    assert.equal(safeDatasetBaseName(null), "dataset");

    const hostile = safeDatasetBaseName("../../<script>alert(1)</script>.csv");
    assert.match(hostile, /^[A-Za-z0-9._-]+$/);
    assert.equal(hostile.includes(".."), false);
    assert.equal(hostile.includes("<"), false);

    assert.equal(
        buildDownloadFilename(messy, "html", fixedDate),
        "datalens-report-messy-20261231T123456Z.html",
    );
    assert.equal(
        buildDownloadFilename(messy, "json", fixedDate),
        "datalens-audit-messy-20261231T123456Z.json",
    );
    assert.equal(
        buildDownloadFilename({ dataset: { filename: "" } }, "HTML", new Date("invalid")),
        "datalens-report-dataset-report.html",
    );
});

test("JSON export preserves the API result exactly and ends with a newline", () => {
    const serialized = buildJsonExport(messy);
    assert.equal(serialized.endsWith("\n"), true);
    assert.deepEqual(JSON.parse(serialized), messy);
    assert.ok(serialized.includes('\n  "dataset": {'));
});
