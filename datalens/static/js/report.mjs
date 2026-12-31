/**
 * Self-contained, print-friendly audit report builder.
 *
 * Every value that originates from the uploaded dataset or API response is
 * escaped before it is placed in the report markup. The report contains no
 * scripts, external stylesheets, fonts, or network resources, so it can be
 * saved, printed, and shared as a single HTML file.
 */

import {
    bandClass,
    categoryLabel,
    dateFormatLabel,
    describeTypeCounts,
    formatConfidence,
    formatCountWithUnit,
    formatFindingMagnitude,
    formatInteger,
    formatNumeric,
    formatPercentage,
    formatRowNumbers,
    formatScore,
    formatWeightPercent,
    humanizeToken,
    reasonLabel,
    severityClass,
    severityLabel,
    skippedReasonLabel,
    typeLabel,
    unitForm,
} from "./format.mjs";

const HTML_ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
};

export function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => HTML_ESCAPES[character]);
}

function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
}

function utcTimestamp(date) {
    const parsed = date instanceof Date ? date : new Date(date);
    if (Number.isNaN(parsed.getTime())) {
        return "";
    }
    return `${parsed.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

function fileStamp(date) {
    const parsed = date instanceof Date ? date : new Date(date);
    if (Number.isNaN(parsed.getTime())) {
        return "report";
    }
    return parsed.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
}

export function safeDatasetBaseName(filename) {
    const base = String(filename ?? "")
        .replace(/^.*[\\/]/, "")
        .replace(/\.csv$/i, "")
        .replace(/[^\p{L}\p{N}._-]+/gu, "-")
        .replace(/^[-.]+|[-.]+$/g, "")
        .slice(0, 60)
        .replace(/[-.]+$/g, "");
    return base || "dataset";
}

export function buildDownloadFilename(result, extension = "html", date = new Date()) {
    const safeExtension = String(extension).replace(/[^a-z0-9]/gi, "").toLowerCase() || "txt";
    const prefix = safeExtension === "json" ? "datalens-audit" : "datalens-report";
    const base = safeDatasetBaseName(result?.dataset?.filename);
    return `${prefix}-${base}-${fileStamp(date)}.${safeExtension}`;
}

export function buildJsonExport(result) {
    return `${JSON.stringify(result, null, 2)}\n`;
}

function safeBarWidth(value) {
    if (!isFiniteNumber(value)) {
        return "0";
    }
    return Math.max(0, Math.min(100, value)).toFixed(2);
}

function previewCell(value) {
    if (value === "" || value === null || value === undefined) {
        return '<span class="muted">empty</span>';
    }
    return escapeHtml(value);
}

function displayValue(value, truncated = false) {
    if (value === "" || value === null || value === undefined) {
        return '<span class="muted">empty</span>';
    }
    const suffix = truncated ? ' <span class="muted">(truncated)</span>' : "";
    return `${escapeHtml(value)}${suffix}`;
}

function reportMetricCards(result) {
    const { missing, duplicates, consistency, outliers } = result;

    const duplicateApplicable = duplicates.applicable !== false;
    const consistencyApplicable = consistency.applicable !== false;
    const outlierApplicable = outliers.applicable !== false;

    const cards = [
        {
            label: "Missing cells",
            value: formatInteger(missing.total_missing),
            detail: `${formatPercentage(missing.overall_percentage)} of ${formatInteger(missing.total_cells)} cells`,
            state: missing.total_missing === 0 ? "good" : "warn",
        },
        {
            label: "Extra duplicate rows",
            value: duplicateApplicable ? formatInteger(duplicates.extra_duplicate_rows) : "N/A",
            detail: duplicateApplicable
                ? `${formatPercentage(duplicates.extra_duplicate_percentage)} of ${formatInteger(duplicates.total_rows)} rows across ${formatInteger(duplicates.duplicate_group_count)} groups`
                : "N/A — no rows were available",
            state: duplicateApplicable ? (duplicates.extra_duplicate_rows === 0 ? "good" : "warn") : "na",
        },
        {
            label: "Inconsistent cells",
            value: consistencyApplicable ? formatInteger(consistency.inconsistent_cell_count) : "N/A",
            detail: consistencyApplicable
                ? `${formatPercentage(consistency.inconsistent_percentage)} of ${formatInteger(consistency.evaluated_cell_count)} evaluated cells`
                : "N/A — no eligible non-missing cells",
            state: consistencyApplicable
                ? consistency.inconsistent_cell_count === 0
                    ? "good"
                    : "warn"
                : "na",
        },
        {
            label: "Potential outlier cells",
            value: outlierApplicable ? formatInteger(outliers.outlier_cell_count) : "N/A",
            detail: outlierApplicable
                ? `${formatPercentage(outliers.outlier_percentage)} of ${formatInteger(outliers.evaluated_numeric_cell_count)} eligible numeric values`
                : "N/A — no eligible numeric columns",
            state: outlierApplicable ? (outliers.outlier_cell_count === 0 ? "good" : "warn") : "na",
        },
    ];

    return `<div class="metric-grid">${cards
        .map(
            (card) =>
                `<div class="metric metric-${card.state}"><p class="metric-label">${escapeHtml(card.label)}</p>` +
                `<p class="metric-value">${escapeHtml(card.value)}</p>` +
                `<p class="metric-detail">${escapeHtml(card.detail)}</p></div>`,
        )
        .join("")}</div>`;
}

function reportDatasetSummary(result) {
    const { dataset, score, recommendation_count: recommendationCount, recommendations } = result;
    const columns = dataset.column_names.map((name) => escapeHtml(name)).join(", ");
    return `<section aria-labelledby="summary-heading">
  <h2 id="summary-heading">Dataset summary</h2>
  <div class="table-scroll">
    <table>
      <tbody>
        <tr><th scope="row">File name</th><td>${escapeHtml(dataset.filename)}</td></tr>
        <tr><th scope="row">Encoding</th><td>${escapeHtml(dataset.encoding)}</td></tr>
        <tr><th scope="row">Rows</th><td>${escapeHtml(formatInteger(dataset.row_count))}</td></tr>
        <tr><th scope="row">Columns</th><td>${escapeHtml(formatInteger(dataset.column_count))}: ${columns}</td></tr>
        <tr><th scope="row">Score version</th><td>${escapeHtml(score.score_version)}</td></tr>
        <tr><th scope="row">Overall score and band</th><td>${escapeHtml(formatScore(score.overall_score))} / 100 — ${escapeHtml(score.band)}</td></tr>
        <tr><th scope="row">Recommendations</th><td>${escapeHtml(formatInteger(recommendationCount ?? recommendations.length))}</td></tr>
      </tbody>
    </table>
  </div>
</section>`;
}

function reportScoreBreakdown(result) {
    const score = result.score;
    const rows = score.categories
        .map((category) => {
            const included = category.included === true && isFiniteNumber(category.score);
            const scoreCell = included
                ? `<span class="score-cell"><span class="bar"><span style="width:${safeBarWidth(category.score)}%"></span></span>${escapeHtml(formatScore(category.score))}</span>`
                : '<span class="na">N/A</span>';
            const evidence = included
                ? `${formatInteger(category.issue_count)} ${category.count_label} / ${formatInteger(category.denominator)} ${category.denominator_label}`
                : `Excluded: ${reasonLabel(category.exclusion_reason)}`;
            return `<tr>
        <th scope="row">${escapeHtml(category.label)}</th>
        <td>${scoreCell}</td>
        <td>${escapeHtml(formatWeightPercent(category.original_weight))}</td>
        <td>${included ? escapeHtml(formatWeightPercent(category.effective_weight)) : '<span class="na">N/A</span>'}</td>
        <td>${included ? escapeHtml(formatScore(category.weighted_contribution)) : '<span class="na">N/A</span>'}</td>
        <td>${included ? escapeHtml(formatScore(category.points_lost)) : '<span class="na">N/A</span>'}</td>
        <td>${escapeHtml(evidence)}</td>
      </tr>`;
        })
        .join("");

    const excluded = score.excluded_categories.length
        ? `<div class="callout"><h3>Excluded categories</h3><p>An excluded category is shown as N/A instead of zero because it had no eligible denominator. Its original weight was redistributed across the remaining categories.</p><ul>${score.excluded_categories
              .map(
                  (category) =>
                      `<li><strong>${escapeHtml(category.label)}</strong> — original weight ${escapeHtml(formatWeightPercent(category.original_weight))}. ${escapeHtml(category.detail)}</li>`,
              )
              .join("")}</ul></div>`
        : "";

    return `<section aria-labelledby="score-heading">
  <h2 id="score-heading">Score breakdown</h2>
  <p class="section-lead">Original weights show the fixed score-v1 model. Effective weights show how those weights are redistributed when a category has no eligible denominator.</p>
  <div class="table-scroll">
    <table class="score-table">
      <thead>
        <tr><th scope="col">Category</th><th scope="col">Score</th><th scope="col">Original weight</th><th scope="col">Effective weight</th><th scope="col">Weighted contribution</th><th scope="col">Points lost</th><th scope="col">Evidence</th></tr>
      </thead>
      <tbody>${rows}</tbody>
      <tfoot>
        <tr><th scope="row">Overall</th><td>${escapeHtml(formatScore(score.overall_score))}</td><td>${escapeHtml(formatWeightPercent(score.original_weight_total))}</td><td>${escapeHtml(formatWeightPercent(score.effective_weight_total))}</td><td>${escapeHtml(formatScore(score.weighted_contribution_total))}</td><td>${escapeHtml(formatScore(score.total_points_lost))}</td><td>Rounding tolerance ±${escapeHtml(formatScore(score.rounding_tolerance))}</td></tr>
      </tfoot>
    </table>
  </div>
  <p class="caption">Displayed contributions are rounded to two decimals and reconcile with the overall score within the score-v1 rounding tolerance of ±${escapeHtml(formatScore(score.rounding_tolerance))} points.</p>
  ${excluded}
</section>`;
}

function reportPreview(result) {
    const { dataset, profile } = result;
    const preview = profile.preview;
    const headerCells = dataset.column_names.map((name) => `<th scope="col">${escapeHtml(name)}</th>`).join("");
    const bodyRows = preview.rows
        .map(
            (row) =>
                `<tr>${row.map((cell) => `<td>${previewCell(cell)}</td>`).join("")}</tr>`,
        )
        .join("");
    const summary = preview.truncated
        ? `Showing the first ${formatInteger(preview.rows_shown)} of ${formatInteger(preview.total_rows)} data rows. Original cell text is preserved; empty cells are marked "empty".`
        : `Showing all ${formatInteger(preview.rows_shown)} data rows. Original cell text is preserved; empty cells are marked "empty".`;

    return `<section aria-labelledby="preview-heading">
  <h2 id="preview-heading">Dataset preview</h2>
  <p class="section-lead">${escapeHtml(summary)}</p>
  <div class="table-scroll">
    <table class="preview-table">
      <thead><tr>${headerCells}</tr></thead>
      <tbody>${bodyRows}</tbody>
    </table>
  </div>
</section>`;
}

function reportMissingFindings(result) {
    const { missing, dataset } = result;
    const rows = missing.columns
        .map(
            (column) => `<tr>
        <th scope="row">${escapeHtml(column.column)}</th>
        <td>${escapeHtml(formatInteger(column.missing_count))}</td>
        <td>${escapeHtml(formatInteger(dataset.row_count))}</td>
        <td>${escapeHtml(formatPercentage(column.missing_percentage))}</td>
      </tr>`,
        )
        .join("");

    return `<section aria-labelledby="missing-heading">
  <h2 id="missing-heading">Missing-value findings</h2>
  <p class="section-lead">${escapeHtml(formatInteger(missing.total_missing))} of ${escapeHtml(formatInteger(missing.total_cells))} cells are missing (${escapeHtml(formatPercentage(missing.overall_percentage))}). Missing tokens are matched case-insensitively as whole cells after trimming whitespace.</p>
  <div class="table-scroll">
    <table>
      <thead><tr><th scope="col">Column</th><th scope="col">Missing cells</th><th scope="col">Column rows</th><th scope="col">Missing percentage</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  </div>
</section>`;
}

function reportDuplicateFindings(result) {
    const duplicates = result.duplicates;
    let body = "";

    if (duplicates.applicable === false) {
        body = '<p class="empty">N/A — duplicate detection has no rows to evaluate.</p>';
    } else if (duplicates.duplicate_group_count === 0) {
        body = `<p class="empty">No exact duplicate rows were detected across ${escapeHtml(formatInteger(duplicates.total_rows))} rows.</p>`;
    } else {
        const rows = duplicates.groups
            .map(
                (group, index) => `<tr>
        <td>${escapeHtml(formatInteger(index + 1))}</td>
        <td>${escapeHtml(formatInteger(group.occurrence_count))}</td>
        <td>${escapeHtml(formatInteger(group.extra_count))}</td>
        <td>${escapeHtml(formatRowNumbers(group.row_numbers, group.row_numbers_truncated))}</td>
        <td>${escapeHtml(formatRowNumbers(group.extra_row_numbers, group.extra_row_numbers_truncated))}</td>
      </tr>`,
            )
            .join("");
        if (rows) {
            body += `<div class="table-scroll"><table>
        <thead><tr><th scope="col">Group</th><th scope="col">Occurrences</th><th scope="col">Extra rows</th><th scope="col">Rows in group (1-based data rows)</th><th scope="col">Extra row numbers</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>`;
        }
        if (duplicates.groups_truncated) {
            body += `<p class="caption">Showing ${escapeHtml(formatInteger(duplicates.groups_shown))} of ${escapeHtml(formatInteger(duplicates.duplicate_group_count))} duplicate groups. Counts above still cover the full dataset.</p>`;
        } else if (!rows) {
            body += '<p class="caption">No group examples were returned. Counts above still cover the full dataset.</p>';
        }
    }

    const summary =
        duplicates.applicable === false
            ? "N/A — duplicate detection has no rows to evaluate."
            : `${formatInteger(duplicates.extra_duplicate_rows)} extra duplicate rows (${formatPercentage(duplicates.extra_duplicate_percentage)} of ${formatInteger(duplicates.total_rows)} rows) across ${formatInteger(duplicates.duplicate_group_count)} duplicate groups. ${formatInteger(duplicates.rows_in_duplicate_groups)} rows participate in duplicate groups (${formatPercentage(duplicates.rows_in_duplicate_groups_percentage)} of rows).`;

    return `<section aria-labelledby="duplicates-heading">
  <h2 id="duplicates-heading">Duplicate groups</h2>
  <p class="section-lead">${escapeHtml(summary)}</p>
  ${body}
</section>`;
}

function reportConsistencyFindings(result) {
    const consistency = result.consistency;
    let summary;
    if (consistency.applicable === false) {
        summary =
            "N/A — no non-missing cells belong to confidently typed columns, so consistency was excluded from scoring.";
    } else {
        summary =
            `${formatInteger(consistency.inconsistent_cell_count)} inconsistent cells ` +
            `(${formatPercentage(consistency.inconsistent_percentage)} of ${formatInteger(consistency.evaluated_cell_count)} evaluated cells) ` +
            `across ${formatInteger(consistency.evaluated_column_count)} of ${formatInteger(consistency.total_columns)} columns: ` +
            `${formatInteger(consistency.type_inconsistent_cell_count)} type ${formatInteger(consistency.type_inconsistent_cell_count) === "1" ? "mismatch" : "mismatches"} and ` +
            `${formatInteger(consistency.format_inconsistent_cell_count)} date-format ${formatInteger(consistency.format_inconsistent_cell_count) === "1" ? "mismatch" : "mismatches"}.`;
    }

    const affected = consistency.columns.filter((column) => column.inconsistent_cell_count > 0);
    let affectedHtml = "";
    if (affected.length === 0) {
        affectedHtml = `<p class="empty">${
            consistency.applicable === false
                ? "No consistency check could be scored for this dataset."
                : "No inconsistent cells were flagged in the evaluated columns."
        }</p>`;
    } else {
        affectedHtml = affected
            .map((column) => {
                const stats = [
                    ["Inferred type", typeLabel(column.inferred_type)],
                    ["Evaluated values", formatInteger(column.evaluated_value_count)],
                    ["Inconsistent cells", formatInteger(column.inconsistent_cell_count)],
                    ["Inconsistent rate", formatPercentage(column.inconsistent_percentage)],
                    ["Type mismatches", formatInteger(column.type_inconsistent_count)],
                    ["Date-format mismatches", formatInteger(column.format_inconsistent_count)],
                ];
                if (column.inferred_type === "date") {
                    stats.push(
                        ["Dominant date format", column.dominant_date_format ? dateFormatLabel(column.dominant_date_format) : "N/A"],
                        ["Format confidence", formatConfidence(column.format_confidence)],
                        ["Ambiguous dates", formatInteger(column.ambiguous_date_count)],
                    );
                }
                const statHtml = stats
                    .map(
                        ([label, value]) =>
                            `<div class="stat"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`,
                    )
                    .join("");

                const examples = Array.isArray(column.examples) ? column.examples : [];
                let exampleHtml = "";
                if (examples.length) {
                    const rows = examples
                        .map((example) => {
                            const detail =
                                example.observed_type !== undefined
                                    ? `Observed type: ${typeLabel(example.observed_type)}`
                                    : example.date_format_family !== undefined
                                      ? `Date format: ${dateFormatLabel(example.date_format_family)}`
                                      : "N/A";
                            return `<tr>
                <td>${escapeHtml(formatInteger(example.row_number))}</td>
                <td>${displayValue(example.value, example.value_truncated)}</td>
                <td>${escapeHtml(reasonLabel(example.reason))}</td>
                <td>${escapeHtml(detail)}</td>
              </tr>`;
                        })
                        .join("");
                    exampleHtml = `<div class="table-scroll"><table class="examples-table">
            <thead><tr><th scope="col">Row</th><th scope="col">Value</th><th scope="col">Reason</th><th scope="col">Detail</th></tr></thead>
            <tbody>${rows}</tbody>
          </table></div>`;
                }
                const shown = isFiniteNumber(column.examples_shown) ? column.examples_shown : examples.length;
                let caption = `Showing ${formatInteger(shown)} example ${plural(shown, "cell")} of ${formatInteger(column.inconsistent_cell_count)} flagged ${plural(column.inconsistent_cell_count, "cell")}.`;
                if (column.examples_truncated) {
                    caption += " Results are capped; counts use all evaluated values.";
                }

                return `<div class="finding-card">
          <div class="finding-head"><h3>${escapeHtml(column.column)}</h3><span class="pill pill-warn">${escapeHtml(formatCountWithUnit(column.inconsistent_cell_count, "cells"))} inconsistent</span></div>
          <dl class="stat-grid">${statHtml}</dl>
          ${exampleHtml}
          <p class="caption">${escapeHtml(caption)}</p>
        </div>`;
            })
            .join("");
    }

    let uncertainHtml = "";
    if (consistency.uncertain_columns.length) {
        const rows = consistency.uncertain_columns
            .map(
                (column) => `<tr>
          <th scope="row">${escapeHtml(column.column)}</th>
          <td>${escapeHtml(typeLabel(column.inferred_type))}</td>
          <td>${escapeHtml(formatConfidence(column.confidence))}</td>
          <td>${escapeHtml(formatInteger(column.non_missing_count))}</td>
          <td>${escapeHtml(describeTypeCounts(column.type_counts))}</td>
          <td>${escapeHtml(reasonLabel(column.reason))}</td>
        </tr>`,
            )
            .join("");
        uncertainHtml = `<div class="callout"><h3>Uncertain columns excluded from consistency scoring</h3><p>No type reached the dominance threshold for these columns, so they were not guessed or scored for consistency.</p><div class="table-scroll"><table>
      <thead><tr><th scope="col">Column</th><th scope="col">Inferred type</th><th scope="col">Top-type confidence</th><th scope="col">Non-missing values</th><th scope="col">Observed type counts</th><th scope="col">Reason</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div></div>`;
    }

    const emptyHtml = consistency.empty_columns.length
        ? `<div class="callout"><h3>All-missing columns</h3><p>${escapeHtml(formatCountWithUnit(consistency.empty_columns.length, "columns"))} with no non-missing values were excluded from consistency scoring: ${consistency.empty_columns.map((name) => escapeHtml(name)).join(", ")}.</p></div>`
        : "";

    return `<section aria-labelledby="consistency-heading">
  <h2 id="consistency-heading">Consistency findings</h2>
  <p class="section-lead">${escapeHtml(summary)} Inconsistencies are review flags, not confirmed data-entry errors.</p>
  ${affectedHtml}
  ${uncertainHtml}
  ${emptyHtml}
</section>`;
}

function reportOutlierFindings(result) {
    const outliers = result.outliers;
    let summary;
    if (!outliers.applicable) {
        summary =
            "N/A — no numeric column met the outlier screening requirements, so outlier health was excluded from scoring.";
    } else {
        summary =
            `${formatInteger(outliers.outlier_cell_count)} potential outlier cells ` +
            `(${formatPercentage(outliers.outlier_percentage)} of ${formatInteger(outliers.evaluated_numeric_cell_count)} eligible numeric values) ` +
            `across ${formatInteger(outliers.evaluated_column_count)} eligible ${plural(outliers.evaluated_column_count, "column")}. ` +
            `${formatInteger(outliers.lower_outlier_count)} below lower fences and ${formatInteger(outliers.upper_outlier_count)} above upper fences.`;
    }

    let columnsHtml = "";
    if (!outliers.applicable || outliers.columns.length === 0) {
        columnsHtml =
            '<p class="empty">N/A — no eligible numeric column met the outlier screening requirements. At least 10 finite numeric values are needed in a non-constant, non-identifier numeric column.</p>';
    } else {
        columnsHtml = outliers.columns
            .map((column) => {
                const stats = [
                    ["Valid numeric values", formatInteger(column.valid_numeric_count)],
                    ["Potential outliers", formatInteger(column.outlier_count)],
                    ["Outlier rate", formatPercentage(column.outlier_percentage)],
                    ["Lower fence", formatNumeric(column.lower_fence)],
                    ["Q1", formatNumeric(column.q1)],
                    ["Q3", formatNumeric(column.q3)],
                    ["IQR", formatNumeric(column.iqr)],
                    ["Upper fence", formatNumeric(column.upper_fence)],
                    ["Below lower / above upper", `${formatInteger(column.lower_outlier_count)} / ${formatInteger(column.upper_outlier_count)}`],
                    ["Excluded non-finite", formatInteger(column.non_finite_excluded_count)],
                    ["Excluded non-numeric", formatInteger(column.non_numeric_excluded_count)],
                ];
                const statHtml = stats
                    .map(
                        ([label, value]) =>
                            `<div class="stat"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`,
                    )
                    .join("");

                const examples = Array.isArray(column.examples) ? column.examples : [];
                let examplesHtml;
                if (examples.length) {
                    const rows = examples
                        .map(
                            (example) => `<tr>
              <td>${escapeHtml(formatInteger(example.row_number))}</td>
              <td>${displayValue(example.raw_value)}</td>
              <td>${escapeHtml(formatNumeric(example.value))}</td>
            </tr>`,
                        )
                        .join("");
                    examplesHtml = `<div class="table-scroll"><table class="examples-table">
            <thead><tr><th scope="col">Row</th><th scope="col">Raw value</th><th scope="col">Parsed numeric value</th></tr></thead>
            <tbody>${rows}</tbody>
          </table></div>`;
                } else if (column.outlier_count > 0) {
                    examplesHtml = `<p class="caption">${escapeHtml(formatCountWithUnit(column.outlier_count, "values"))} flagged; no example values were returned for this column.</p>`;
                } else {
                    examplesHtml = '<p class="caption">No potential outliers were flagged for this column. Values inside the fences are not listed.</p>';
                }
                const shown = isFiniteNumber(column.examples_shown) ? column.examples_shown : examples.length;
                let caption = "";
                if (examples.length) {
                    caption = `Showing ${formatInteger(shown)} example ${plural(shown, "value")} of ${formatInteger(column.outlier_count)} flagged ${plural(column.outlier_count, "value")}.`;
                    if (column.examples_truncated) {
                        caption += " Results are capped; statistics use every valid numeric value.";
                    }
                }

                return `<div class="finding-card">
          <div class="finding-head"><h3>${escapeHtml(column.column)}</h3><span class="pill ${column.outlier_count > 0 ? "pill-warn" : "pill-good"}">${escapeHtml(formatCountWithUnit(column.outlier_count, "values"))} flagged</span></div>
          <dl class="stat-grid">${statHtml}</dl>
          ${examplesHtml}
          ${caption ? `<p class="caption">${escapeHtml(caption)}</p>` : ""}
        </div>`;
            })
            .join("");
    }

    let skippedHtml = "";
    if (outliers.skipped_columns.length) {
        const rows = outliers.skipped_columns
            .map(
                (column) => `<tr>
          <th scope="row">${escapeHtml(column.column)}</th>
          <td>${escapeHtml(typeLabel(column.inferred_type))}</td>
          <td>${escapeHtml(skippedReasonLabel(column.reason))}</td>
          <td>${escapeHtml(column.detail)}</td>
        </tr>`,
            )
            .join("");
        skippedHtml = `<div class="callout"><h3>Skipped columns</h3><p>${escapeHtml(formatInteger(outliers.skipped_column_count))} of ${escapeHtml(formatInteger(outliers.total_columns))} columns were not screened by the IQR rule.</p><div class="table-scroll"><table>
      <thead><tr><th scope="col">Column</th><th scope="col">Inferred type</th><th scope="col">Reason</th><th scope="col">Detail</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div></div>`;
    }

    return `<section aria-labelledby="outliers-heading">
  <h2 id="outliers-heading">Outlier screening</h2>
  <p class="section-lead">${escapeHtml(summary)} Potential outliers are review candidates, not confirmed errors; values outside the IQR fences can be genuine extremes.</p>
  ${columnsHtml}
  ${skippedHtml}
</section>`;
}

function reportRecommendationExamples(recommendation) {
    const examples = Array.isArray(recommendation.examples) ? recommendation.examples : [];
    if (examples.length === 0) {
        return "";
    }

    let headers = "";
    let rows = "";

    if (recommendation.code === "duplicate_rows") {
        headers =
            "<th>Group</th><th>Occurrences</th><th>Extra rows</th><th>Rows in group</th><th>Extra row numbers</th>";
        rows = examples
            .map(
                (example, index) => `<tr>
          <td>${escapeHtml(formatInteger(index + 1))}</td>
          <td>${escapeHtml(formatInteger(example.occurrence_count))}</td>
          <td>${escapeHtml(formatInteger(example.extra_count))}</td>
          <td>${escapeHtml(formatRowNumbers(example.row_numbers, example.row_numbers_truncated))}</td>
          <td>${escapeHtml(formatRowNumbers(example.extra_row_numbers, example.extra_row_numbers_truncated))}</td>
        </tr>`,
            )
            .join("");
    } else if (recommendation.code === "consistency_mismatch") {
        headers = "<th>Row</th><th>Value</th><th>Reason</th><th>Detail</th>";
        rows = examples
            .map((example) => {
                const detail =
                    example.observed_type !== undefined
                        ? `Observed type: ${typeLabel(example.observed_type)}`
                        : example.date_format_family !== undefined
                          ? `Date format: ${dateFormatLabel(example.date_format_family)}`
                          : "N/A";
                return `<tr>
          <td>${escapeHtml(formatInteger(example.row_number))}</td>
          <td>${displayValue(example.value, example.value_truncated)}</td>
          <td>${escapeHtml(reasonLabel(example.reason))}</td>
          <td>${escapeHtml(detail)}</td>
        </tr>`;
            })
            .join("");
    } else if (recommendation.code === "potential_outliers") {
        headers = "<th>Row</th><th>Raw value</th><th>Parsed numeric value</th>";
        rows = examples
            .map(
                (example) => `<tr>
          <td>${escapeHtml(formatInteger(example.row_number))}</td>
          <td>${displayValue(example.raw_value)}</td>
          <td>${escapeHtml(formatNumeric(example.value))}</td>
        </tr>`,
            )
            .join("");
    } else if (recommendation.code === "excluded_outlier_screen") {
        headers = "<th>Column</th><th>Skip reason</th>";
        rows = examples
            .map(
                (example) => `<tr>
          <td>${escapeHtml(example.column)}</td>
          <td>${escapeHtml(skippedReasonLabel(example.reason))}</td>
        </tr>`,
            )
            .join("");
    } else {
        headers = "<th>Example</th><th>Details</th>";
        rows = examples
            .map((example, index) => {
                const details = Object.entries(example)
                    .map(([key, value]) => {
                        const rendered = Array.isArray(value)
                            ? value.join(", ")
                            : value !== null && typeof value === "object"
                              ? JSON.stringify(value)
                              : String(value ?? "");
                        return `${humanizeToken(key)}: ${rendered}`;
                    })
                    .join(" · ");
                return `<tr><td>${escapeHtml(formatInteger(index + 1))}</td><td>${escapeHtml(details)}</td></tr>`;
            })
            .join("");
    }

    const shown = isFiniteNumber(recommendation.examples_shown)
        ? recommendation.examples_shown
        : examples.length;
    let caption = `Showing ${formatInteger(shown)} ${plural(shown, "example")} of ${formatInteger(recommendation.count)} flagged ${unitForm(recommendation.unit, recommendation.count)}.`;
    if (recommendation.examples_truncated) {
        caption += " Results are capped; totals still reflect the full dataset.";
    }

    return `<div class="examples"><h4>Examples</h4><div class="table-scroll"><table class="examples-table"><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table></div><p class="caption">${escapeHtml(caption)}</p></div>`;
}

function reportRecommendations(result) {
    const recommendations = Array.isArray(result.recommendations) ? result.recommendations : [];
    const lead = recommendations.length
        ? `${formatInteger(recommendations.length)} ${plural(recommendations.length, "recommendation")} generated from the audit findings. Recommendations are rule-based review prompts, not proof of errors.`
        : "No review actions were triggered by the audit rules for this dataset.";
    if (recommendations.length === 0) {
        return `<section aria-labelledby="recommendations-heading">
  <h2 id="recommendations-heading">Recommendations</h2>
  <p class="section-lead">${escapeHtml(lead)}</p>
</section>`;
    }

    const cards = recommendations
        .map((recommendation) => {
            const severity = severityClass(recommendation.severity);
            return `<article class="recommendation rec-${escapeHtml(severity)}">
        <div class="rec-top"><span class="pill ${escapeHtml(severity)}">${escapeHtml(severityLabel(recommendation.severity))} severity</span><span class="rec-meta">${escapeHtml(categoryLabel(recommendation.category))} · ${escapeHtml(formatFindingMagnitude(recommendation.count, recommendation.denominator, recommendation.percentage, recommendation.unit))}</span></div>
        <p class="label">Detected issue</p>
        <h3>${escapeHtml(recommendation.issue)}</h3>
        <div class="rec-body">
          <div><p class="label">Potential impact</p><p>${escapeHtml(recommendation.potential_impact)}</p></div>
          <div><p class="label">Suggested action</p><p>${escapeHtml(recommendation.suggested_action)}</p></div>
        </div>
        ${reportRecommendationExamples(recommendation)}
      </article>`;
        })
        .join("");

    return `<section aria-labelledby="recommendations-heading">
  <h2 id="recommendations-heading">Recommendations</h2>
  <p class="section-lead">${escapeHtml(lead)}</p>
  <div class="rec-list">${cards}</div>
</section>`;
}

function reportMethodology(result) {
    const score = result.score;
    return `<section aria-labelledby="methodology-heading">
  <h2 id="methodology-heading">Scoring methodology — ${escapeHtml(score.score_version)}</h2>
  <p class="section-lead">DataLens uses a fixed, transparent scoring model to summarize four observable quality signals. It is a project-specific decision aid, not an industry standard or proof that the dataset is fit for a particular purpose.</p>
  <div class="table-scroll">
    <table>
      <thead><tr><th scope="col">Category</th><th scope="col">Weight</th><th scope="col">Score formula</th></tr></thead>
      <tbody>
        <tr><th scope="row">Completeness</th><td>30%</td><td><code>100 × (1 − missing cells / total cells)</code></td></tr>
        <tr><th scope="row">Uniqueness</th><td>20%</td><td><code>100 × (1 − extra duplicate rows / total rows)</code></td></tr>
        <tr><th scope="row">Consistency</th><td>35%</td><td><code>100 × (1 − inconsistent cells / evaluated non-missing cells)</code></td></tr>
        <tr><th scope="row">Outlier health</th><td>15%</td><td><code>100 × (1 − min(1, outlier rate / 0.20))</code></td></tr>
      </tbody>
    </table>
  </div>
  <div class="method-notes">
    <p><strong>Bands:</strong> Good ≥ 85 · Needs review ≥ 70 · Poor ≥ 50 · Critical &lt; 50.</p>
    <p><strong>Excluded categories:</strong> A category with no eligible denominator is shown as N/A, not zero. Remaining original weights are renormalized proportionally and reported as effective weights.</p>
    <p><strong>Rounding:</strong> Displayed contributions are rounded to two decimals. The overall score and totals reconcile within the rounding tolerance of ±${escapeHtml(formatScore(score.rounding_tolerance))} points.</p>
  </div>
</section>`;
}

function reportLimitations() {
    return `<section aria-labelledby="limitations-heading">
  <h2 id="limitations-heading">Limitations</h2>
  <ul class="limitations">
    <li><strong>Context is not inferred.</strong> Rules and thresholds cannot understand every business context, so findings are review prompts rather than proof of errors or unfitness.</li>
    <li><strong>Missing tokens can match real values.</strong> Default tokens such as <code>NA</code>, <code>None</code>, or <code>-</code> are counted as missing when they appear as whole cells, even if they are legitimate values in a particular dataset.</li>
    <li><strong>Duplicates are exact full-row matches only.</strong> Near-duplicates, key-based duplicates, and business-rule duplicates are not detected.</li>
    <li><strong>Outliers are potential anomalies.</strong> IQR screening flags unusual numerical values for review; genuine extremes and measurement extremes look the same to the rule.</li>
    <li><strong>Examples and previews can be capped.</strong> Capped examples never change the full counts and denominators, which always cover the whole dataset.</li>
    <li><strong>Reports may contain uploaded dataset values.</strong> This file was generated locally in the browser and includes preview values, example cells, and column names. Store and share it carefully.</li>
  </ul>
</section>`;
}

const REPORT_STYLES = `
:root {
  --navy: #0f172a;
  --slate-700: #334155;
  --slate-600: #475569;
  --slate-500: #64748b;
  --line: #e2e8f0;
  --line-strong: #cbd5e1;
  --surface: #ffffff;
  --muted-bg: #f8fafc;
  --indigo: #4338ca;
  --green: #15803d;
  --green-bg: #dcfce7;
  --amber: #92400e;
  --amber-bg: #fef3c7;
  --orange: #9a3412;
  --orange-bg: #ffedd5;
  --red: #991b1b;
  --red-bg: #fee2e2;
  --indigo-bg: #eef2ff;
  --font: "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background: #f4f6fb;
  color: var(--navy);
  font-family: var(--font);
  font-size: 13px;
  line-height: 1.5;
}
.page { max-width: 1080px; margin: 0 auto; padding: 28px 20px 48px; }
.report-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  padding: 24px 26px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
}
.eyebrow { margin: 0 0 8px; color: var(--indigo); font-size: 10px; font-weight: 750; letter-spacing: .11em; text-transform: uppercase; }
h1 { margin: 0 0 6px; font-size: 28px; line-height: 1.15; letter-spacing: -.025em; overflow-wrap: anywhere; }
.subtitle { margin: 0; color: var(--slate-600); font-size: 12px; overflow-wrap: anywhere; }
.hero-score {
  min-width: 190px;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-top: 4px solid var(--indigo);
  border-radius: 12px;
  background: var(--muted-bg);
  text-align: center;
}
.hero-score.band-good { border-top-color: var(--green); }
.hero-score.band-review { border-top-color: var(--amber); }
.hero-score.band-poor { border-top-color: var(--orange); }
.hero-score.band-critical { border-top-color: var(--red); }
.hero-score-value { font-size: 36px; font-weight: 760; line-height: 1; letter-spacing: -.04em; }
.hero-score .denominator { margin-left: 4px; color: var(--slate-500); font-size: 12px; font-weight: 650; }
.hero-score .band { display: inline-block; margin-top: 8px; padding: 3px 9px; border: 1px solid var(--line-strong); border-radius: 999px; background: var(--surface); font-size: 11px; font-weight: 750; }
.hero-score .version { margin: 7px 0 0; color: var(--slate-500); font-size: 10px; }
.sensitivity { margin: 14px 0 0; padding: 10px 14px; border: 1px solid #fde68a; border-radius: 10px; background: #fffbeb; color: var(--amber); font-size: 11.5px; }
section { margin-top: 16px; padding: 20px 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); }
h2 { margin: 0 0 6px; font-size: 18px; line-height: 1.25; letter-spacing: -.015em; }
h3 { margin: 0 0 6px; font-size: 14px; line-height: 1.3; }
h4 { margin: 0 0 6px; font-size: 12px; }
p { margin: 0 0 10px; }
p:last-child { margin-bottom: 0; }
.section-lead { max-width: 95ch; margin-bottom: 12px; color: var(--slate-600); font-size: 12px; }
.metric-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-top: 16px; }
.metric { padding: 14px 16px; border: 1px solid var(--line); border-top: 3px solid var(--line-strong); border-radius: 12px; background: var(--surface); }
.metric-warn { border-top-color: #d97706; }
.metric-good { border-top-color: #16a34a; }
.metric-na { border-top-color: var(--slate-400, #94a3b8); }
.metric-label { margin: 0 0 4px; color: var(--slate-600); font-size: 9.5px; font-weight: 750; letter-spacing: .06em; text-transform: uppercase; }
.metric-value { margin: 0 0 2px; font-size: 25px; font-weight: 760; line-height: 1.1; letter-spacing: -.03em; }
.metric-warn .metric-value { color: var(--amber); }
.metric-good .metric-value { color: var(--green); }
.metric-na .metric-value { color: var(--slate-500); }
.metric-detail { margin: 0; color: var(--slate-600); font-size: 11px; }
.table-scroll { width: 100%; overflow-x: auto; border: 1px solid var(--line); border-radius: 10px; }
table { width: 100%; border-collapse: collapse; font-size: 11.5px; }
th, td { padding: 8px 10px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
thead th { background: var(--muted-bg); color: var(--slate-600); font-size: 9.5px; font-weight: 750; letter-spacing: .05em; text-transform: uppercase; white-space: nowrap; }
tbody th { color: var(--slate-700); font-weight: 650; }
tbody tr:last-child th, tbody tr:last-child td { border-bottom: 0; }
tfoot th, tfoot td { border-top: 1px solid var(--line-strong); border-bottom: 0; background: var(--muted-bg); font-weight: 700; }
.score-table td:nth-child(n+2), .score-table th:nth-child(n+2) { white-space: nowrap; }
.score-cell { display: inline-flex; align-items: center; gap: 8px; font-variant-numeric: tabular-nums; }
.bar { display: inline-block; width: 72px; height: 6px; overflow: hidden; border-radius: 999px; background: #e2e8f0; }
.bar > span { display: block; height: 100%; border-radius: inherit; background: var(--indigo); }
.caption { margin: 8px 0 0; color: var(--slate-500); font-size: 10.5px; }
.na { color: var(--slate-500); font-weight: 700; }
.muted { color: #94a3b8; font-style: italic; }
.empty { margin: 0; padding: 12px 14px; border: 1px dashed var(--line-strong); border-radius: 10px; background: var(--muted-bg); color: var(--slate-600); font-size: 11.5px; }
.callout { margin-top: 12px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 10px; background: var(--muted-bg); }
.callout h3 { margin-bottom: 4px; }
.callout p { color: var(--slate-600); font-size: 11.5px; }
.callout ul { margin: 8px 0 0; padding-left: 18px; color: var(--slate-700); font-size: 11.5px; }
.callout li + li { margin-top: 4px; }
.callout .table-scroll { margin-top: 8px; background: var(--surface); }
.preview-table { min-width: max-content; }
.preview-table th, .preview-table td { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.finding-card { margin-top: 12px; padding: 14px 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface); }
.finding-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.finding-head h3 { margin: 0; overflow-wrap: anywhere; }
.pill { display: inline-block; padding: 3px 8px; border: 1px solid var(--line); border-radius: 999px; background: var(--muted-bg); color: var(--slate-700); font-size: 10px; font-weight: 750; white-space: nowrap; }
.pill-warn { border-color: #fde68a; background: var(--amber-bg); color: var(--amber); }
.pill-good { border-color: #bbf7d0; background: var(--green-bg); color: var(--green); }
.pill.severity-high { border-color: #fecaca; background: var(--red-bg); color: var(--red); }
.pill.severity-medium { border-color: #fde68a; background: var(--amber-bg); color: var(--amber); }
.pill.severity-low { border-color: #c7d2fe; background: var(--indigo-bg); color: var(--indigo); }
.pill.severity-info { border-color: var(--line); background: #f1f5f9; color: var(--slate-700); }
.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(132px, 1fr)); gap: 7px; margin: 0 0 10px; }
.stat { padding: 7px 9px; border: 1px solid var(--line); border-radius: 8px; background: var(--muted-bg); }
.stat dt { margin: 0 0 2px; color: var(--slate-500); font-size: 9px; font-weight: 750; letter-spacing: .04em; text-transform: uppercase; }
.stat dd { margin: 0; color: var(--navy); font-size: 11.5px; font-weight: 650; overflow-wrap: anywhere; }
.examples { margin-top: 10px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px; background: var(--muted-bg); }
.examples .table-scroll { background: var(--surface); }
.examples-table { font-size: 11px; }
.examples-table th, .examples-table td { padding: 6px 8px; }
.rec-list { display: grid; gap: 10px; }
.recommendation { padding: 13px 15px; border: 1px solid var(--line); border-left: 4px solid var(--slate-400, #94a3b8); border-radius: 10px; background: var(--surface); }
.recommendation.rec-severity-high { border-left-color: var(--red); }
.recommendation.rec-severity-medium { border-left-color: #d97706; }
.recommendation.rec-severity-low { border-left-color: #6366f1; }
.recommendation.rec-severity-info { border-left-color: var(--slate-400, #94a3b8); }
.rec-top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 7px; }
.rec-meta { color: var(--slate-500); font-size: 10.5px; font-weight: 600; }
.label { margin: 0 0 2px; color: var(--slate-500); font-size: 9px; font-weight: 750; letter-spacing: .06em; text-transform: uppercase; }
.recommendation h3 { margin-bottom: 9px; overflow-wrap: anywhere; }
.rec-body { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.rec-body p:not(.label) { color: var(--slate-700); font-size: 11.5px; }
code { padding: 1px 4px; border-radius: 4px; background: #f1f5f9; font-family: var(--mono); font-size: 10.5px; }
.method-notes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
.method-notes p { color: var(--slate-600); font-size: 11.5px; }
.limitations { margin: 8px 0 0; padding-left: 18px; color: var(--slate-700); font-size: 12px; }
.limitations li + li { margin-top: 6px; }
.report-footer { margin-top: 16px; padding: 12px 4px 0; color: var(--slate-500); font-size: 10.5px; text-align: center; }
@media (max-width: 720px) {
  .page { padding: 16px 12px 32px; }
  section, .report-header { padding: 16px; }
  h1 { font-size: 23px; }
  .hero-score { width: 100%; }
  .rec-body, .method-notes { grid-template-columns: minmax(0, 1fr); }
}
@media print {
  @page { size: A4; margin: 12mm; }
  body { background: #ffffff; font-size: 9.5pt; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .page { max-width: none; padding: 0; }
  .report-header, section { border-color: #cbd5e1; border-radius: 8px; padding: 14px 16px; }
  section { margin-top: 12px; }
  .sensitivity { break-inside: avoid; }
  .finding-card, .recommendation, .callout, .examples, .stat, tr { break-inside: avoid; }
  .table-scroll { overflow: visible; }
  table { font-size: 8.5pt; }
  th, td { padding: 5px 7px; }
  .preview-table th, .preview-table td { max-width: 130px; }
  code { border: 1px solid #e2e8f0; }
}
`;

export function buildReportHtml(result, { generatedAt = new Date() } = {}) {
    const score = result.score;
    const dataset = result.dataset;
    const generated = utcTimestamp(generatedAt);
    const title = `${dataset.filename} — DataLens Audit Report`;

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="DataLens">
<title>${escapeHtml(title)}</title>
<style>${REPORT_STYLES}</style>
</head>
<body>
<div class="page">
  <header class="report-header">
    <div>
      <p class="eyebrow">DataLens · Data Quality Audit Report</p>
      <h1>${escapeHtml(dataset.filename)}</h1>
      <p class="subtitle">${escapeHtml(formatInteger(dataset.row_count))} rows · ${escapeHtml(formatInteger(dataset.column_count))} columns · Encoding: ${escapeHtml(dataset.encoding)}${generated ? ` · Generated ${escapeHtml(generated)}` : ""}</p>
    </div>
    <div class="hero-score ${escapeHtml(bandClass(score.band))}">
      <span class="hero-score-value">${escapeHtml(formatScore(score.overall_score))}</span><span class="denominator">/ 100</span>
      <div><span class="band">${escapeHtml(score.band)}</span></div>
      <p class="version">${escapeHtml(score.score_version)}</p>
    </div>
  </header>
  <p class="sensitivity">This report may contain uploaded dataset values, including preview cells, column names, and example records. Store and share it carefully. It was generated locally in the browser and loads no external resources.</p>
  ${reportMetricCards(result)}
  ${reportDatasetSummary(result)}
  ${reportScoreBreakdown(result)}
  ${reportPreview(result)}
  <section aria-labelledby="findings-heading">
    <h2 id="findings-heading">Detailed findings</h2>
    <p class="section-lead">Findings use only the counts, examples, and explanations returned by the audit. Row numbers are 1-based data rows after the header.</p>
    ${reportMissingFindings(result)}
    ${reportDuplicateFindings(result)}
    ${reportConsistencyFindings(result)}
    ${reportOutlierFindings(result)}
  </section>
  ${reportRecommendations(result)}
  ${reportMethodology(result)}
  ${reportLimitations()}
  <footer class="report-footer">
    DataLens · Data Quality Auditor · ${escapeHtml(score.score_version)} · Self-contained report generated in your browser. Treat this file as potentially sensitive because it can include uploaded dataset values.
  </footer>
</div>
</body>
</html>
`;
}

// Kept for readability of report wording in one place.
function plural(count, singular, pluralForm = `${singular}s`) {
    return count === 1 ? singular : pluralForm;
}
