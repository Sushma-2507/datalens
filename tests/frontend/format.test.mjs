import test from "node:test";
import assert from "node:assert/strict";

import {
    bandClass,
    categoryLabel,
    dateFormatLabel,
    describeTypeCounts,
    formatBackendCountLabel,
    formatBytes,
    formatConfidence,
    formatCountWithUnit,
    formatFileSize,
    formatFindingMagnitude,
    formatInteger,
    formatNumeric,
    formatPercentage,
    formatRowNumbers,
    formatScore,
    formatWeightPercent,
    humanizeToken,
    pluralize,
    reasonLabel,
    severityClass,
    severityLabel,
    skippedReasonLabel,
    typeLabel,
    unitForm,
} from "../../datalens/static/js/format.mjs";

test("missing and non-finite numeric values format as N/A instead of zero", () => {
    for (const value of [null, undefined, NaN, Infinity, -Infinity, "3"]) {
        assert.equal(formatInteger(value), "N/A");
        assert.equal(formatNumeric(value), "N/A");
        assert.equal(formatScore(value), "N/A");
        assert.equal(formatPercentage(value), "N/A");
        assert.equal(formatWeightPercent(value), "N/A");
        assert.equal(formatConfidence(value), "N/A");
    }
    assert.equal(formatInteger(0), "0");
    assert.equal(formatScore(0), "0.00");
    assert.equal(formatPercentage(0), "0.00%");
});

test("numeric displays keep API values while applying readable rounding", () => {
    assert.equal(formatInteger(50000), "50,000");
    assert.equal(formatScore(94.46), "94.46");
    assert.equal(formatScore(100), "100.00");
    assert.equal(formatPercentage(8.33), "8.33%");
    assert.equal(formatPercentage(100), "100.00%");
    assert.equal(formatWeightPercent(0.3), "30.00%");
    assert.equal(formatWeightPercent(0.35294117647058826), "35.29%");
    assert.equal(formatConfidence(0.909), "90.9%");
    assert.equal(formatNumeric(32.6875), "32.6875");
    assert.equal(formatNumeric(1234.5), "1,234.5");
});

test("file sizes use readable units and safe fallbacks", () => {
    assert.equal(formatBytes(512), "512 bytes");
    assert.equal(formatBytes(2048), "2.0 KB");
    assert.equal(formatBytes(5 * 1024 * 1024), "5.00 MB");
    assert.equal(formatFileSize(0), "0 bytes");
    assert.equal(formatFileSize(1536), "1.5 KB");
    assert.equal(formatFileSize(undefined), "Size unavailable");
});

test("unit forms and backend count labels singularize only when count is one", () => {
    assert.equal(unitForm("rows", 1), "row");
    assert.equal(unitForm("rows", 2), "rows");
    assert.equal(unitForm("cells", 0), "cells");
    assert.equal(unitForm("custom-unit", 2), "custom-unit");
    assert.equal(unitForm(null, 2), "items");
    assert.equal(formatCountWithUnit(1, "cells"), "1 cell");
    assert.equal(formatCountWithUnit(2, "cells"), "2 cells");
    assert.equal(formatBackendCountLabel(1, "missing cells"), "missing cell");
    assert.equal(formatBackendCountLabel(2, "missing cells"), "missing cells");
    assert.equal(formatBackendCountLabel(1, "class"), "class");
    assert.equal(pluralize(1, "group"), "group");
    assert.equal(pluralize(0, "group"), "groups");
    assert.equal(pluralize(null, "group"), "groups");
});

test("magnitude phrases combine counts, units, and percentages", () => {
    assert.equal(
        formatFindingMagnitude(2, 12, 16.67, "rows"),
        "2 rows (16.67% of 12 rows)",
    );
    assert.equal(
        formatFindingMagnitude(1, 11, 9.09, "cells"),
        "1 cell (9.09% of 11 cells)",
    );
});

test("labels and severity/band classes use friendly names with safe fallbacks", () => {
    assert.equal(bandClass("Good"), "band-good");
    assert.equal(bandClass("Needs review"), "band-review");
    assert.equal(bandClass("Poor"), "band-poor");
    assert.equal(bandClass("Critical"), "band-critical");
    assert.equal(bandClass("Unknown"), "");

    assert.equal(severityClass("high"), "severity-high");
    assert.equal(severityClass("medium"), "severity-medium");
    assert.equal(severityClass("low"), "severity-low");
    assert.equal(severityClass("info"), "severity-info");
    assert.equal(severityClass("unexpected"), "severity-info");
    assert.equal(severityLabel("high"), "High");
    assert.equal(severityLabel("unexpected"), "Info");

    assert.equal(typeLabel("decimal"), "Decimal");
    assert.equal(typeLabel("mixed"), "Mixed");
    assert.equal(typeLabel("custom_type"), "Custom type");
    assert.equal(reasonLabel("date_format_mismatch"), "Date-format mismatch");
    assert.equal(skippedReasonLabel("zero_iqr"), "Zero IQR");
    assert.equal(skippedReasonLabel("insufficient_numeric_values"), "Insufficient numeric values");
    assert.equal(dateFormatLabel("iso_dash"), "ISO (YYYY-MM-DD)");
    assert.equal(dateFormatLabel("slash_dmy"), "Day-first (DD/MM/YYYY)");
    assert.equal(categoryLabel("outlier_health"), "Outlier health");
    assert.equal(humanizeToken(null), "N/A");
    assert.equal(humanizeToken("some_new_token"), "Some new token");
});

test("type counts and row number lists omit zero counts and label truncation", () => {
    assert.equal(
        describeTypeCounts({ boolean: 0, decimal: 10, date: 0, text: 1 }),
        "Decimal 10 · Text 1",
    );
    assert.equal(describeTypeCounts({ boolean: 0, text: 0 }), "No non-missing values");
    assert.equal(describeTypeCounts(null), "No non-missing values");
    assert.equal(formatRowNumbers([1, 11]), "1, 11");
    assert.equal(formatRowNumbers([1, 11], true), "1, 11 … (truncated)");
    assert.equal(formatRowNumbers([], false), "N/A");
});
