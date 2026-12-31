/**
 * DOM rendering for the audit dashboard.
 *
 * Every value from the API or uploaded file is written with textContent or
 * setAttribute on a freshly created element. No uploaded value is ever parsed
 * as HTML, and no audit logic is duplicated here: the functions only format
 * and display fields from the API response.
 */

import {
    bandClass,
    categoryLabel,
    dateFormatLabel,
    describeTypeCounts,
    formatBackendCountLabel,
    formatConfidence,
    formatCountWithUnit,
    formatFindingMagnitude,
    formatInteger,
    formatNumeric,
    formatPercentage,
    formatRowNumbers,
    formatScore,
    formatWeightPercent,
    pluralize,
    reasonLabel,
    severityClass,
    severityLabel,
    skippedReasonLabel,
    typeLabel,
    unitForm,
} from "./format.mjs";

const SCORE_RING_RADIUS = 52;
const SCORE_RING_CIRCUMFERENCE = 2 * Math.PI * SCORE_RING_RADIUS;
const BAND_TONES = {
    Good: "good",
    "Needs review": "review",
    Poor: "poor",
    Critical: "critical",
};

const DYNAMIC_TEXT_IDS = [
    "dataset-name",
    "dataset-meta",
    "score-version",
    "score-band",
    "overall-score",
    "score-summary",
    "score-rounding-note",
    "recommendation-summary",
    "preview-summary",
    "missing-findings-summary",
    "duplicates-summary",
    "consistency-summary",
    "empty-columns-summary",
    "outlier-summary",
    "outlier-columns-empty",
    "skipped-columns-summary",
    "metric-missing-value",
    "metric-missing-detail",
    "metric-duplicates-value",
    "metric-duplicates-detail",
    "metric-inconsistency-value",
    "metric-inconsistency-detail",
    "metric-outliers-value",
    "metric-outliers-detail",
    "missing-chart-empty",
    "category-chart-empty",
    "outlier-chart-empty",
    "missing-chart-note",
    "category-chart-note",
    "outlier-chart-note",
];

const DYNAMIC_CONTAINER_IDS = [
    "score-categories-body",
    "score-totals",
    "excluded-categories-list",
    "recommendation-list",
    "preview-head",
    "preview-body",
    "column-types-body",
    "missing-findings-body",
    "duplicates-content",
    "consistency-content",
    "uncertain-columns-body",
    "outlier-columns-content",
    "skipped-columns-body",
];

function byId(doc, id) {
    const element = doc.getElementById(id);
    if (!element) {
        throw new Error(`Dashboard markup is missing #${id}.`);
    }
    return element;
}

function make(doc, tag, { className, text } = {}) {
    const element = doc.createElement(tag);
    if (className) {
        element.className = className;
    }
    if (text !== undefined) {
        element.textContent = String(text);
    }
    return element;
}

function clear(element) {
    element.replaceChildren();
}

function setText(doc, id, text) {
    byId(doc, id).textContent = text === null || text === undefined ? "" : String(text);
}

function scopedCell(text, className = "") {
    return { text, className };
}

function appendTable(doc, container, headers, rows, { className = "data-table", ariaLabel = "" } = {}) {
    const wrap = make(doc, "div", { className: "table-wrap" });
    const table = make(doc, "table", { className });
    if (ariaLabel) {
        table.setAttribute("aria-label", ariaLabel);
    }

    const thead = make(doc, "thead");
    const headRow = make(doc, "tr");
    for (const header of headers) {
        const th = make(doc, "th", { text: header });
        th.scope = "col";
        headRow.append(th);
    }
    thead.append(headRow);

    const tbody = make(doc, "tbody");
    for (const row of rows) {
        const tr = make(doc, "tr");
        for (const entry of row) {
            const cell = typeof entry === "object" && entry !== null ? entry : { text: entry };
            const td = make(doc, "td", { text: cell.text ?? "", className: cell.className ?? "" });
            tr.append(td);
        }
        tbody.append(tr);
    }

    table.append(thead, tbody);
    wrap.append(table);
    container.append(wrap);
    return wrap;
}

function createStatGrid(doc, items) {
    const grid = make(doc, "dl", { className: "stat-grid" });
    for (const [label, value] of items) {
        const item = make(doc, "div", { className: "stat-item" });
        item.append(make(doc, "dt", { text: label }), make(doc, "dd", { text: value }));
        grid.append(item);
    }
    return grid;
}

function displayText(value) {
    return value === "" || value === null || value === undefined ? "empty" : String(value);
}

function previewValueText(value) {
    return value === "" || value === null || value === undefined ? "empty" : String(value);
}

function scoreEvidence(category) {
    if (!category.included) {
        return `Excluded — ${reasonLabel(category.exclusion_reason)}`;
    }
    const countLabel = formatBackendCountLabel(category.issue_count, category.count_label);
    const denominatorLabel = formatBackendCountLabel(category.denominator, category.denominator_label);
    return (
        `${formatInteger(category.issue_count)} ${countLabel} / ` +
        `${formatInteger(category.denominator)} ${denominatorLabel}`
    );
}

function setMetricCard(doc, key, { value, detail, state }) {
    const card = byId(doc, `metric-card-${key}`);
    card.classList.remove("has-issues", "is-clean", "is-na");
    card.classList.add(state);
    setText(doc, `metric-${key}-value`, value);
    setText(doc, `metric-${key}-detail`, detail);
}

function renderHeaderAndScore(doc, result) {
    const { dataset, score } = result;

    setText(doc, "dataset-name", dataset.filename);
    setText(
        doc,
        "dataset-meta",
        `${formatInteger(dataset.row_count)} rows · ${formatInteger(dataset.column_count)} columns · ${dataset.encoding}`,
    );

    const band = byId(doc, "score-band");
    band.textContent = score.band;
    band.className = `badge ${bandClass(score.band)}`.trim();

    setText(doc, "score-version", score.score_version);
    setText(doc, "overall-score", formatScore(score.overall_score));

    const clamped = Number.isFinite(score.overall_score)
        ? Math.max(0, Math.min(100, score.overall_score))
        : 0;
    const ring = byId(doc, "score-ring-value");
    ring.style.strokeDashoffset = String(SCORE_RING_CIRCUMFERENCE * (1 - clamped / 100));
    ring.classList.remove("tone-good", "tone-review", "tone-poor", "tone-critical");
    const tone = BAND_TONES[score.band];
    if (tone) {
        ring.classList.add(`tone-${tone}`);
    }

    const includedCount = score.categories.filter((category) => category.included).length;
    setText(
        doc,
        "score-summary",
        `${formatScore(score.overall_score)} falls in the ${score.band} band. ` +
            `${formatInteger(includedCount)} of ${formatInteger(score.categories.length)} categories contributed; ` +
            `${formatScore(score.total_points_lost)} points were lost to detected issues.`,
    );

    const duplicateApplicable = result.duplicates.applicable !== false;
    const consistencyApplicable = result.consistency.applicable !== false;
    const outlierApplicable = result.outliers.applicable !== false;

    setMetricCard(doc, "missing", {
        value: formatInteger(result.missing.total_missing),
        detail: `${formatPercentage(result.missing.overall_percentage)} of ${formatInteger(result.missing.total_cells)} cells`,
        state: result.missing.total_missing === 0 ? "is-clean" : "has-issues",
    });
    setMetricCard(doc, "duplicates", {
        value: duplicateApplicable ? formatInteger(result.duplicates.extra_duplicate_rows) : "N/A",
        detail: duplicateApplicable
            ? `${formatPercentage(result.duplicates.extra_duplicate_percentage)} of ${formatInteger(result.duplicates.total_rows)} rows · ${formatInteger(result.duplicates.duplicate_group_count)} duplicate ${pluralize(result.duplicates.duplicate_group_count, "group")}`
            : "N/A — no data rows to evaluate",
        state: duplicateApplicable
            ? result.duplicates.extra_duplicate_rows === 0
                ? "is-clean"
                : "has-issues"
            : "is-na",
    });
    setMetricCard(doc, "inconsistency", {
        value: consistencyApplicable ? formatInteger(result.consistency.inconsistent_cell_count) : "N/A",
        detail: consistencyApplicable
            ? `${formatPercentage(result.consistency.inconsistent_percentage)} of ${formatInteger(result.consistency.evaluated_cell_count)} evaluated cells`
            : "N/A — no eligible non-missing cells",
        state: consistencyApplicable
            ? result.consistency.inconsistent_cell_count === 0
                ? "is-clean"
                : "has-issues"
            : "is-na",
    });
    setMetricCard(doc, "outliers", {
        value: outlierApplicable ? formatInteger(result.outliers.outlier_cell_count) : "N/A",
        detail: outlierApplicable
            ? `${formatPercentage(result.outliers.outlier_percentage)} of ${formatInteger(result.outliers.evaluated_numeric_cell_count)} eligible values · ${formatInteger(result.outliers.evaluated_column_count)} ${pluralize(result.outliers.evaluated_column_count, "column")}`
            : "N/A — no eligible numeric columns",
        state: outlierApplicable
            ? result.outliers.outlier_cell_count === 0
                ? "is-clean"
                : "has-issues"
            : "is-na",
    });
}

function renderScoreBreakdown(doc, result) {
    const { score } = result;
    const body = byId(doc, "score-categories-body");
    const foot = byId(doc, "score-totals");
    const excludedBlock = byId(doc, "excluded-categories-block");
    const excludedList = byId(doc, "excluded-categories-list");
    clear(body);
    clear(foot);
    clear(excludedList);

    for (const category of score.categories) {
        const included = category.included === true;
        const row = make(doc, "tr");
        if (included && category.issue_count > 0) {
            row.classList.add("row-has-issue");
        }

        row.append(
            scopedRowCell(doc, "th", category.label, { scope: "row" }),
            scopedRowCell(doc, "td", included ? formatScore(category.score) : "N/A", {
                className: included ? "" : "na-text",
            }),
            scopedRowCell(doc, "td", formatWeightPercent(category.original_weight)),
            scopedRowCell(doc, "td", included ? formatWeightPercent(category.effective_weight) : "N/A", {
                className: included ? "" : "na-text",
            }),
            scopedRowCell(doc, "td", included ? formatScore(category.weighted_contribution) : "N/A", {
                className: included ? "" : "na-text",
            }),
            scopedRowCell(doc, "td", included ? formatScore(category.points_lost) : "N/A", {
                className: included ? "" : "na-text",
            }),
            scopedRowCell(doc, "td", scoreEvidence(category)),
        );
        body.append(row);
    }

    const totalRow = make(doc, "tr");
    totalRow.append(
        scopedRowCell(doc, "td", "Overall"),
        scopedRowCell(doc, "td", formatScore(score.overall_score)),
        scopedRowCell(doc, "td", formatWeightPercent(score.original_weight_total)),
        scopedRowCell(doc, "td", formatWeightPercent(score.effective_weight_total)),
        scopedRowCell(doc, "td", formatScore(score.weighted_contribution_total)),
        scopedRowCell(doc, "td", formatScore(score.total_points_lost)),
        scopedRowCell(doc, "td", `Rounding tolerance ±${formatScore(score.rounding_tolerance)}`),
    );
    foot.append(totalRow);

    setText(
        doc,
        "score-rounding-note",
        `Displayed contributions are rounded to two decimals. Their sum reconciles with the overall score within the ` +
            `${score.score_version} rounding tolerance of ±${formatScore(score.rounding_tolerance)} points.`,
    );

    const excluded = Array.isArray(score.excluded_categories) ? score.excluded_categories : [];
    excludedBlock.hidden = excluded.length === 0;
    for (const category of excluded) {
        const item = make(doc, "li");
        const heading = make(doc, "strong", {
            text: `${category.label} — original weight ${formatWeightPercent(category.original_weight)}`,
        });
        const detail = make(doc, "p", {
            text: `${reasonLabel(category.reason)}. ${category.detail}`,
        });
        item.append(heading, detail);
        excludedList.append(item);
    }
}

function scopedRowCell(doc, tag, text, { className = "", scope } = {}) {
    const cell = make(doc, tag, { text, className });
    if (scope) {
        cell.scope = scope;
    }
    return cell;
}

function recommendationExampleBlock(doc, recommendation) {
    const examples = Array.isArray(recommendation.examples) ? recommendation.examples : [];
    const shown = Number.isFinite(recommendation.examples_shown)
        ? recommendation.examples_shown
        : examples.length;

    if (examples.length === 0) {
        if (!recommendation.examples_truncated) {
            return null;
        }
        const block = make(doc, "div", { className: "example-block" });
        block.append(
            make(doc, "h4", { text: "Examples" }),
            make(doc, "p", {
                className: "table-note",
                text: "No example values were returned. Results are capped; the count above covers all flagged items in the full dataset.",
            }),
        );
        return block;
    }

    let headers;
    let rows;

    switch (recommendation.code) {
        case "duplicate_rows":
            headers = ["Group", "Occurrences", "Extra rows", "Rows in group (1-based data rows)", "Extra row numbers"];
            rows = examples.map((example, index) => [
                formatInteger(index + 1),
                formatInteger(example.occurrence_count),
                formatInteger(example.extra_count),
                formatRowNumbers(example.row_numbers, example.row_numbers_truncated),
                formatRowNumbers(example.extra_row_numbers, example.extra_row_numbers_truncated),
            ]);
            break;
        case "consistency_mismatch":
            headers = ["Row", "Value", "Reason", "Detail"];
            rows = examples.map((example) => {
                const detail =
                    example.observed_type !== undefined
                        ? `Observed type: ${typeLabel(example.observed_type)}`
                        : example.date_format_family !== undefined
                          ? `Date format: ${dateFormatLabel(example.date_format_family)}`
                          : "N/A";
                const value = displayText(example.value) + (example.value_truncated ? " (truncated)" : "");
                return [
                    formatInteger(example.row_number),
                    scopedCell(value, example.value === "" ? "cell-empty" : ""),
                    reasonLabel(example.reason),
                    detail,
                ];
            });
            break;
        case "potential_outliers":
            headers = ["Row", "Raw value", "Parsed numeric value"];
            rows = examples.map((example) => [
                formatInteger(example.row_number),
                scopedCell(displayText(example.raw_value), example.raw_value === "" ? "cell-empty" : ""),
                formatNumeric(example.value),
            ]);
            break;
        case "excluded_outlier_screen":
            headers = ["Column", "Skip reason"];
            rows = examples.map((example) => [example.column, skippedReasonLabel(example.reason)]);
            break;
        default:
            headers = ["Example", "Details"];
            rows = examples.map((example, index) => [
                formatInteger(index + 1),
                Object.entries(example)
                    .map(([key, value]) => {
                        const rendered = Array.isArray(value)
                            ? value.join(", ")
                            : value !== null && typeof value === "object"
                              ? JSON.stringify(value)
                              : String(value ?? "");
                        return `${key.replace(/_/g, " ")}: ${rendered}`;
                    })
                    .join(" · "),
            ]);
            break;
    }

    const block = make(doc, "div", { className: "example-block" });
    block.append(make(doc, "h4", { text: "Examples" }));
    appendTable(doc, block, headers, rows, {
        className: "data-table",
        ariaLabel: `Examples for recommendation: ${recommendation.issue}`,
    });

    let caption =
        `Showing ${formatInteger(shown)} ${pluralize(shown, "example")} of ` +
        `${formatInteger(recommendation.count)} flagged ${unitForm(recommendation.unit, recommendation.count)}.`;
    if (recommendation.examples_truncated) {
        caption += " Results are capped; totals still reflect the full dataset.";
    }
    block.append(make(doc, "p", { className: "example-caption", text: caption }));
    return block;
}

function renderRecommendations(doc, result) {
    const recommendations = Array.isArray(result.recommendations) ? result.recommendations : [];
    const list = byId(doc, "recommendation-list");
    const empty = byId(doc, "recommendations-empty");
    clear(list);

    setText(
        doc,
        "recommendation-summary",
        recommendations.length
            ? `${formatInteger(recommendations.length)} ${pluralize(recommendations.length, "recommendation")} generated from the audit findings. Recommendations are rule-based review prompts, not proof of errors.`
            : "No recommendations were generated because no audit rule was triggered.",
    );
    empty.hidden = recommendations.length !== 0;

    for (const recommendation of recommendations) {
        const severity = severityClass(recommendation.severity);
        const borderTone = severity.replace("severity-", "");
        const card = make(doc, "article", {
            className: `recommendation-card severity-border-${borderTone}`,
        });

        const top = make(doc, "div", { className: "recommendation-top" });
        top.append(
            make(doc, "span", {
                className: `badge ${severity}`,
                text: `${severityLabel(recommendation.severity)} severity`,
            }),
            make(doc, "span", {
                className: "recommendation-meta",
                text:
                    `${categoryLabel(recommendation.category)} · ` +
                    formatFindingMagnitude(
                        recommendation.count,
                        recommendation.denominator,
                        recommendation.percentage,
                        recommendation.unit,
                    ),
            }),
        );

        const body = make(doc, "div", { className: "recommendation-body" });
        const impact = make(doc, "div");
        impact.append(
            make(doc, "p", { className: "recommendation-label", text: "Potential impact" }),
            make(doc, "p", { className: "recommendation-text", text: recommendation.potential_impact }),
        );
        const action = make(doc, "div");
        action.append(
            make(doc, "p", { className: "recommendation-label", text: "Suggested action" }),
            make(doc, "p", { className: "recommendation-text", text: recommendation.suggested_action }),
        );
        body.append(impact, action);

        card.append(
            top,
            make(doc, "p", { className: "recommendation-label", text: "Detected issue" }),
            make(doc, "h3", { text: recommendation.issue }),
            body,
        );

        const exampleBlock = recommendationExampleBlock(doc, recommendation);
        if (exampleBlock) {
            card.append(exampleBlock);
        }
        list.append(card);
    }
}

function renderPreviewAndTypes(doc, result) {
    const { dataset, profile } = result;
    const preview = profile.preview;

    setText(
        doc,
        "preview-summary",
        preview.truncated
            ? `Showing the first ${formatInteger(preview.rows_shown)} of ${formatInteger(preview.total_rows)} data rows. Original cell text is preserved; empty cells are marked "empty".`
            : `Showing all ${formatInteger(preview.rows_shown)} data rows. Original cell text is preserved; empty cells are marked "empty".`,
    );

    const head = byId(doc, "preview-head");
    const body = byId(doc, "preview-body");
    clear(head);
    clear(body);

    const headRow = make(doc, "tr");
    for (const name of dataset.column_names) {
        const th = make(doc, "th", { text: name });
        th.scope = "col";
        headRow.append(th);
    }
    head.append(headRow);

    if (preview.rows.length === 0) {
        const row = make(doc, "tr");
        const cell = make(doc, "td", { text: "No preview rows were returned.", className: "cell-empty" });
        cell.colSpan = Math.max(1, dataset.column_names.length);
        row.append(cell);
        body.append(row);
    } else {
        for (const previewRow of preview.rows) {
            const row = make(doc, "tr");
            for (let index = 0; index < dataset.column_names.length; index += 1) {
                const raw = previewRow[index] ?? "";
                const td = make(doc, "td", {
                    text: previewValueText(raw),
                    className: raw === "" ? "cell-empty" : "",
                });
                row.append(td);
            }
            body.append(row);
        }
    }

    const typesBody = byId(doc, "column-types-body");
    clear(typesBody);
    for (const column of profile.columns) {
        const row = make(doc, "tr");
        if (column.missing_count > 0 || column.type_uncertain) {
            row.classList.add("row-has-issue");
        }
        const confidence =
            column.inferred_type === "empty" ? "N/A" : formatConfidence(column.type_confidence);
        const missing = `${formatInteger(column.missing_count)} (${formatPercentage(column.missing_percentage)})`;
        row.append(
            scopedRowCell(doc, "td", column.name),
            scopedRowCell(doc, "td", typeLabel(column.inferred_type)),
            scopedRowCell(doc, "td", confidence, {
                className: confidence === "N/A" ? "na-text" : "",
            }),
            scopedRowCell(doc, "td", missing, {
                className: column.missing_count > 0 ? "" : "cell-empty",
            }),
            scopedRowCell(doc, "td", describeTypeCounts(column.type_counts)),
        );
        typesBody.append(row);
    }
}

function renderMissingFindings(doc, result) {
    const { missing } = result;
    const body = byId(doc, "missing-findings-body");
    clear(body);

    let summary =
        `${formatInteger(missing.total_missing)} of ${formatInteger(missing.total_cells)} cells are missing ` +
        `(${formatPercentage(missing.overall_percentage)}). Missing tokens are matched case-insensitively as whole cells after trimming whitespace.`;
    if (missing.total_missing === 0) {
        summary += " No missing cells were detected.";
    }
    setText(doc, "missing-findings-summary", summary);

    for (const column of missing.columns) {
        const row = make(doc, "tr");
        if (column.missing_count > 0) {
            row.classList.add("row-has-issue");
        }
        row.append(
            scopedRowCell(doc, "td", column.column),
            scopedRowCell(doc, "td", formatInteger(column.missing_count), {
                className: column.missing_count > 0 ? "" : "cell-empty",
            }),
            scopedRowCell(doc, "td", formatInteger(result.dataset.row_count)),
            scopedRowCell(doc, "td", formatPercentage(column.missing_percentage)),
        );
        body.append(row);
    }
}

function renderDuplicates(doc, result) {
    const duplicates = result.duplicates;
    const content = byId(doc, "duplicates-content");
    clear(content);

    if (duplicates.applicable === false) {
        const summary = "N/A — duplicate detection has no rows to evaluate.";
        setText(doc, "duplicates-summary", summary);
        content.append(make(doc, "p", { className: "empty-state", text: summary }));
        return;
    }

    setText(
        doc,
        "duplicates-summary",
        `${formatInteger(duplicates.extra_duplicate_rows)} extra duplicate ${pluralize(duplicates.extra_duplicate_rows, "row")} ` +
            `(${formatPercentage(duplicates.extra_duplicate_percentage)} of ${formatInteger(duplicates.total_rows)} rows) across ` +
            `${formatInteger(duplicates.duplicate_group_count)} duplicate ${pluralize(duplicates.duplicate_group_count, "group")}. ` +
            `${formatInteger(duplicates.rows_in_duplicate_groups)} ${pluralize(duplicates.rows_in_duplicate_groups, "row")} ` +
            `participate in duplicate groups (${formatPercentage(duplicates.rows_in_duplicate_groups_percentage)} of rows).`,
    );

    if (duplicates.duplicate_group_count === 0) {
        content.append(
            make(doc, "p", {
                className: "empty-state",
                text: `No exact duplicate rows were detected across ${formatInteger(duplicates.total_rows)} rows.`,
            }),
        );
        return;
    }

    const groups = Array.isArray(duplicates.groups) ? duplicates.groups : [];
    if (groups.length > 0) {
        const rows = groups.map((group, index) => [
            formatInteger(index + 1),
            formatInteger(group.occurrence_count),
            formatInteger(group.extra_count),
            formatRowNumbers(group.row_numbers, group.row_numbers_truncated),
            formatRowNumbers(group.extra_row_numbers, group.extra_row_numbers_truncated),
        ]);
        appendTable(
            doc,
            content,
            ["Group", "Occurrences", "Extra rows", "Rows in group (1-based data rows)", "Extra row numbers"],
            rows,
            { ariaLabel: "Exact duplicate row groups with limited row references" },
        );
    }

    let note = "";
    if (duplicates.groups_truncated) {
        note =
            `Showing ${formatInteger(duplicates.groups_shown)} of ${formatInteger(duplicates.duplicate_group_count)} duplicate groups. ` +
            "Counts above still cover the full dataset.";
    } else if (groups.length === 0) {
        note = "No group examples were returned. Counts above still cover the full dataset.";
    }
    if (note) {
        content.append(make(doc, "p", { className: "table-note", text: note }));
    }
}

function formatConsistencyDetail(example) {
    if (example.observed_type !== undefined) {
        return `Observed type: ${typeLabel(example.observed_type)}`;
    }
    if (example.date_format_family !== undefined) {
        return `Date format: ${dateFormatLabel(example.date_format_family)}`;
    }
    return "N/A";
}

function renderConsistency(doc, result) {
    const consistency = result.consistency;
    const content = byId(doc, "consistency-content");
    const uncertainBlock = byId(doc, "uncertain-columns-block");
    const uncertainBody = byId(doc, "uncertain-columns-body");
    const emptyBlock = byId(doc, "empty-columns-block");
    clear(content);
    clear(uncertainBody);

    let summary;
    if (consistency.applicable === false) {
        summary =
            "N/A — no non-missing cells belong to confidently typed columns, so consistency was excluded from scoring.";
    } else {
        const typeWord = consistency.type_inconsistent_cell_count === 1 ? "mismatch" : "mismatches";
        const formatWord = consistency.format_inconsistent_cell_count === 1 ? "mismatch" : "mismatches";
        summary =
            `${formatInteger(consistency.inconsistent_cell_count)} inconsistent ${pluralize(consistency.inconsistent_cell_count, "cell")} ` +
            `(${formatPercentage(consistency.inconsistent_percentage)} of ${formatInteger(consistency.evaluated_cell_count)} evaluated cells) ` +
            `across ${formatInteger(consistency.evaluated_column_count)} of ${formatInteger(consistency.total_columns)} columns: ` +
            `${formatInteger(consistency.type_inconsistent_cell_count)} type ${typeWord} and ` +
            `${formatInteger(consistency.format_inconsistent_cell_count)} date-format ${formatWord}. ` +
            "Inconsistencies are review flags, not confirmed data-entry errors.";
    }
    setText(doc, "consistency-summary", summary);

    const affected = consistency.columns.filter((column) => column.inconsistent_cell_count > 0);
    if (affected.length === 0) {
        content.append(
            make(doc, "p", {
                className: "empty-state",
                text:
                    consistency.applicable === false
                        ? "No consistency check could be scored for this dataset."
                        : "No inconsistent cells were flagged in the evaluated columns.",
            }),
        );
    }

    for (const column of affected) {
        const block = make(doc, "div", { className: "finding-block" });
        const header = make(doc, "div", { className: "finding-block-header" });
        header.append(
            make(doc, "h3", { text: column.column }),
            make(doc, "span", {
                className: "badge severity-medium",
                text: `${formatInteger(column.inconsistent_cell_count)} inconsistent ${pluralize(column.inconsistent_cell_count, "cell")}`,
            }),
        );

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
                ["Format confidence", column.format_confidence === null ? "N/A" : formatConfidence(column.format_confidence)],
                ["Ambiguous dates", formatInteger(column.ambiguous_date_count)],
            );
        }

        block.append(header, createStatGrid(doc, stats));

        const examples = Array.isArray(column.examples) ? column.examples : [];
        const caption = make(doc, "p", { className: "table-note" });
        let captionText =
            `Showing ${formatInteger(column.examples_shown)} ${pluralize(column.examples_shown, "example")} ` +
            `of ${formatInteger(column.inconsistent_cell_count)} flagged ${pluralize(column.inconsistent_cell_count, "cell")}.`;
        if (column.examples_truncated) {
            captionText += " Results are capped; counts use all evaluated values.";
        } else if (examples.length === 0) {
            captionText = "No example values were returned for this column.";
        }
        caption.textContent = captionText;

        if (examples.length > 0) {
            const rows = examples.map((example) => [
                formatInteger(example.row_number),
                scopedCell(
                    displayText(example.value) + (example.value_truncated ? " (truncated)" : ""),
                    example.value === "" ? "cell-empty" : "",
                ),
                reasonLabel(example.reason),
                formatConsistencyDetail(example),
            ]);
            appendTable(
                doc,
                block,
                ["Row", "Value", "Reason", "Detail"],
                rows,
                { ariaLabel: `Inconsistent cells in column ${column.column}` },
            );
        }
        block.append(caption);
        content.append(block);
    }

    const uncertainColumns = Array.isArray(consistency.uncertain_columns)
        ? consistency.uncertain_columns
        : [];
    uncertainBlock.hidden = uncertainColumns.length === 0;
    for (const column of uncertainColumns) {
        const row = make(doc, "tr");
        row.append(
            scopedRowCell(doc, "th", column.column, { scope: "row" }),
            scopedRowCell(doc, "td", typeLabel(column.inferred_type)),
            scopedRowCell(doc, "td", formatConfidence(column.confidence)),
            scopedRowCell(doc, "td", formatInteger(column.non_missing_count)),
            scopedRowCell(doc, "td", describeTypeCounts(column.type_counts)),
            scopedRowCell(doc, "td", reasonLabel(column.reason)),
        );
        uncertainBody.append(row);
    }

    const emptyColumns = Array.isArray(consistency.empty_columns) ? consistency.empty_columns : [];
    emptyBlock.hidden = emptyColumns.length === 0;
    if (emptyColumns.length) {
        setText(
            doc,
            "empty-columns-summary",
            `${formatCountWithUnit(emptyColumns.length, "columns")} with no non-missing values ` +
                `were excluded from consistency scoring: ${emptyColumns.join(", ")}.`,
        );
    }
}

function outlierColumnsText(result) {
    return (
        "N/A — no eligible numeric column met the outlier screening requirements. " +
        "At least 10 finite numeric values are needed in a non-constant, non-identifier numeric column. " +
        "The skipped-column table lists each reason."
    );
}

function renderOutliers(doc, result) {
    const { outliers } = result;
    const content = byId(doc, "outlier-columns-content");
    const empty = byId(doc, "outlier-columns-empty");
    const skippedBlock = byId(doc, "skipped-columns-block");
    const skippedBody = byId(doc, "skipped-columns-body");
    clear(content);
    clear(skippedBody);

    let summary;
    if (!outliers.applicable) {
        summary =
            "N/A — no numeric column met the outlier screening requirements, so outlier health was excluded from scoring.";
    } else {
        const nonFinite = formatInteger(outliers.non_finite_excluded_count);
        const nonNumeric = formatInteger(outliers.non_numeric_excluded_count);
        summary =
            `${formatInteger(outliers.outlier_cell_count)} potential outlier ${pluralize(outliers.outlier_cell_count, "cell")} ` +
            `(${formatPercentage(outliers.outlier_percentage)} of ${formatInteger(outliers.evaluated_numeric_cell_count)} eligible numeric values) ` +
            `across ${formatInteger(outliers.evaluated_column_count)} eligible ${pluralize(outliers.evaluated_column_count, "column")}. ` +
            `${formatInteger(outliers.lower_outlier_count)} below lower fences and ${formatInteger(outliers.upper_outlier_count)} above upper fences. ` +
            `${nonFinite} non-finite and ${nonNumeric} non-numeric values were excluded from numeric screening.`;
    }
    setText(doc, "outlier-summary", summary);

    const columns = Array.isArray(outliers.columns) ? outliers.columns : [];
    const hasEligibleColumns = outliers.applicable && columns.length > 0;
    empty.hidden = hasEligibleColumns;
    if (!hasEligibleColumns) {
        empty.textContent = outlierColumnsText(result);
    }

    for (const column of columns) {
        const card = make(doc, "article", { className: "outlier-column-card" });
        const header = make(doc, "div", { className: "finding-block-header" });
        header.append(
            make(doc, "h3", { text: column.column }),
            make(doc, "span", {
                className: `badge ${column.outlier_count > 0 ? "severity-medium" : "status-success"}`,
                text:
                    column.outlier_count > 0
                        ? `${formatInteger(column.outlier_count)} potential ${pluralize(column.outlier_count, "outlier")}`
                        : "No potential outliers",
            }),
        );

        const stats = [
            ["Inferred type", typeLabel(column.inferred_type)],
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
        card.append(header, createStatGrid(doc, stats));

        const examples = Array.isArray(column.examples) ? column.examples : [];
        if (examples.length > 0) {
            const rows = examples.map((example) => [
                formatInteger(example.row_number),
                scopedCell(displayText(example.raw_value), example.raw_value === "" ? "cell-empty" : ""),
                formatNumeric(example.value),
            ]);
            appendTable(
                doc,
                card,
                ["Row", "Raw value", "Parsed numeric value"],
                rows,
                { ariaLabel: `Potential outlier examples in column ${column.column}` },
            );
            let caption =
                `Showing ${formatInteger(column.examples_shown)} ${pluralize(column.examples_shown, "example")} ` +
                `of ${formatInteger(column.outlier_count)} flagged ${pluralize(column.outlier_count, "value")}.`;
            if (column.examples_truncated) {
                caption += " Results are capped; statistics use every valid numeric value.";
            }
            card.append(make(doc, "p", { className: "table-note", text: caption }));
        } else {
            const note =
                column.outlier_count > 0
                    ? `${formatInteger(column.outlier_count)} flagged ${pluralize(column.outlier_count, "value")}, but no example values were returned for this column.`
                    : "No potential outliers were flagged for this column. Values inside the IQR fences are not listed.";
            card.append(make(doc, "p", { className: "table-note", text: note }));
        }

        content.append(card);
    }

    const skipped = Array.isArray(outliers.skipped_columns) ? outliers.skipped_columns : [];
    skippedBlock.hidden = skipped.length === 0;
    if (skipped.length) {
        setText(
            doc,
            "skipped-columns-summary",
            `${formatInteger(outliers.skipped_column_count)} of ${formatInteger(outliers.total_columns)} columns were not ` +
                "screened by the IQR rule. Each reason is shown below.",
        );
        for (const column of skipped) {
            const row = make(doc, "tr");
            row.append(
                scopedRowCell(doc, "th", column.column, { scope: "row" }),
                scopedRowCell(doc, "td", typeLabel(column.inferred_type)),
                scopedRowCell(doc, "td", skippedReasonLabel(column.reason)),
                scopedRowCell(doc, "td", column.detail),
            );
            skippedBody.append(row);
        }
    }
}

/** Render every dynamic section of the dashboard from one API result. */
export function renderDashboard(result, doc = document) {
    renderHeaderAndScore(doc, result);
    renderScoreBreakdown(doc, result);
    renderRecommendations(doc, result);
    renderPreviewAndTypes(doc, result);
    renderMissingFindings(doc, result);
    renderDuplicates(doc, result);
    renderConsistency(doc, result);
    renderOutliers(doc, result);
}

/**
 * Remove previously rendered dataset content from the DOM when starting a new
 * audit or resetting. This keeps old values out of the page after a reset and
 * prevents stale content from flashing while the next result loads.
 */
export function clearDashboardData(doc = document) {
    for (const id of DYNAMIC_CONTAINER_IDS) {
        const element = doc.getElementById(id);
        if (element) {
            clear(element);
        }
    }
    for (const id of DYNAMIC_TEXT_IDS) {
        const element = doc.getElementById(id);
        if (element) {
            element.textContent = "";
        }
    }

    const scoreBand = doc.getElementById("score-band");
    if (scoreBand) {
        scoreBand.textContent = "—";
        scoreBand.className = "badge";
    }
    const ring = doc.getElementById("score-ring-value");
    if (ring) {
        ring.style.strokeDashoffset = String(SCORE_RING_CIRCUMFERENCE);
        ring.classList.remove("tone-good", "tone-review", "tone-poor", "tone-critical");
    }
    for (const key of ["missing", "duplicates", "inconsistency", "outliers"]) {
        const card = doc.getElementById(`metric-card-${key}`);
        if (card) {
            card.classList.remove("has-issues", "is-clean", "is-na");
        }
    }
    for (const id of [
        "excluded-categories-block",
        "uncertain-columns-block",
        "empty-columns-block",
        "skipped-columns-block",
        "outlier-columns-empty",
        "recommendations-empty",
    ]) {
        const element = doc.getElementById(id);
        if (element) {
            element.hidden = true;
        }
    }
    for (const [chart, wrapId] of [
        ["missing", "missing-chart-wrap"],
        ["category", "category-chart-wrap"],
        ["outlier", "outlier-chart-wrap"],
    ]) {
        for (const suffix of ["empty", "note"]) {
            const element = doc.getElementById(`${chart}-chart-${suffix}`);
            if (element) {
                element.hidden = true;
                element.textContent = "";
            }
        }
        const canvas = doc.getElementById(`${chart}-chart`);
        if (canvas) {
            canvas.hidden = false;
        }
        const wrap = doc.getElementById(wrapId);
        if (wrap?.style) {
            wrap.style.height = "";
        }
    }
}
