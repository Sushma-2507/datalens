/**
 * Chart.js models and lifecycle management.
 *
 * Model builders are pure functions over the API result so they can be tested
 * without a browser. ChartManager destroys every previous Chart.js instance
 * before mounting new charts and shows an explanatory empty state whenever a
 * chart has no eligible data.
 */

import {
    formatInteger,
    formatPercentage,
    formatScore,
    formatWeightPercent,
} from "./format.mjs";

export const CHART_COLORS = Object.freeze({
    good: "#15803d",
    review: "#b45309",
    poor: "#c2410c",
    critical: "#b91c1c",
    indigo: "#4f46e5",
    quiet: "#c7d2fe",
    grid: "#e2e8f0",
    axis: "#526078",
    label: "#0f172a",
});

function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
}

function missingColor(percentage) {
    if (percentage >= 20) {
        return CHART_COLORS.critical;
    }
    if (percentage >= 5) {
        return CHART_COLORS.review;
    }
    if (percentage > 0) {
        return CHART_COLORS.indigo;
    }
    return CHART_COLORS.quiet;
}

function categoryColor(score) {
    if (score >= 85) {
        return CHART_COLORS.good;
    }
    if (score >= 70) {
        return CHART_COLORS.review;
    }
    if (score >= 50) {
        return CHART_COLORS.poor;
    }
    return CHART_COLORS.critical;
}

function outlierColor(percentage) {
    if (percentage >= 20) {
        return CHART_COLORS.critical;
    }
    if (percentage >= 10) {
        return CHART_COLORS.review;
    }
    if (percentage > 0) {
        return CHART_COLORS.indigo;
    }
    return CHART_COLORS.quiet;
}

function rowHeight(labelCount, minimum = 280) {
    return Math.min(1800, Math.max(minimum, labelCount * 30 + 64));
}

export function buildMissingChartModel(result) {
    const columns = Array.isArray(result?.missing?.columns) ? result.missing.columns : [];
    const totalMissing = result?.missing?.total_missing;

    if (columns.length === 0) {
        return {
            empty: true,
            message: "No columns are available to chart.",
            note: "",
        };
    }

    if (!isFiniteNumber(totalMissing) || totalMissing <= 0) {
        return {
            empty: true,
            message:
                `No missing cells were detected across ${formatInteger(columns.length)} ` +
                `${columns.length === 1 ? "column" : "columns"} (0.00%).`,
            note: "",
        };
    }

    const labels = columns.map((column) => String(column.column));
    const values = columns.map((column) =>
        isFiniteNumber(column.missing_percentage) ? column.missing_percentage : 0,
    );
    const tooltipTexts = columns.map((column, index) => {
        const rowCount = isFiniteNumber(result?.dataset?.row_count)
            ? result.dataset.row_count
            : column.missing_count;
        return (
            `${formatPercentage(values[index])} — ` +
            `${formatInteger(column.missing_count)} of ${formatInteger(rowCount)} rows missing`
        );
    });
    const highest = Math.max(...values);

    return {
        empty: false,
        labels,
        values,
        colors: values.map(missingColor),
        tooltipTexts,
        height: rowHeight(columns.length),
        ariaLabel:
            `Horizontal bar chart of missing-value percentages by column for ` +
            `${columns.length} columns. Highest: ${formatPercentage(highest)}.`,
        note: "Bar color reflects missing-cell share: indigo below 5%, amber 5% to under 20%, red 20% or more.",
    };
}

export function buildCategoryChartModel(result) {
    const categories = Array.isArray(result?.score?.categories) ? result.score.categories : [];
    const included = categories.filter(
        (category) => category.included === true && isFiniteNumber(category.score),
    );
    const excluded = categories.filter(
        (category) => category.included !== true || !isFiniteNumber(category.score),
    );

    const excludedNote = excluded.length
        ? `N/A (not scored): ${excluded
              .map((category) => {
                  const weight = isFiniteNumber(category.original_weight)
                      ? ` (${formatWeightPercent(category.original_weight)} original weight)`
                      : "";
                  return `${category.label}${weight}`;
              })
              .join(", ")}.`
        : "";

    if (included.length === 0) {
        return {
            empty: true,
            message:
                "No scoring category received a numeric score. Categories without an eligible denominator are reported as N/A, not zero.",
            note: excludedNote,
        };
    }

    const labels = included.map((category) => String(category.label));
    const values = included.map((category) => category.score);

    return {
        empty: false,
        labels,
        values,
        colors: values.map(categoryColor),
        tooltipTexts: included.map(
            (category) => `${formatScore(category.score)} / 100 — ${category.label}`,
        ),
        height: rowHeight(included.length, 280),
        ariaLabel:
            `Bar chart of quality scores from 0 to 100 for ${included.length} ` +
            `${included.length === 1 ? "category" : "categories"}. ` +
            included.map((category) => `${category.label}: ${formatScore(category.score)}`).join("; ") +
            `.${excluded.length ? ` Not scored (N/A): ${excluded.map((category) => category.label).join(", ")}.` : ""}`,
        note:
            excludedNote ||
            "Bar color follows the score band: green 85 or above, amber 70 to under 85, orange 50 to under 70, red below 50.",
    };
}

export function buildOutlierChartModel(result) {
    const outliers = result?.outliers;
    const columns = Array.isArray(outliers?.columns) ? outliers.columns : [];

    if (!outliers?.applicable || columns.length === 0) {
        return {
            empty: true,
            message:
                "N/A — no eligible numeric column met the outlier screening requirements. " +
                "The skipped-column table lists each reason.",
            note: "",
        };
    }

    const labels = columns.map((column) => String(column.column));
    const values = columns.map((column) =>
        isFiniteNumber(column.outlier_percentage) ? column.outlier_percentage : 0,
    );
    const tooltipTexts = columns.map(
        (column, index) =>
            `${formatPercentage(values[index])} — ` +
            `${formatInteger(column.outlier_count)} of ${formatInteger(column.valid_numeric_count)} valid numeric values flagged`,
    );
    const highest = Math.max(...values);

    return {
        empty: false,
        labels,
        values,
        colors: values.map(outlierColor),
        tooltipTexts,
        height: rowHeight(columns.length),
        ariaLabel:
            `Horizontal bar chart of potential outlier percentages for ${columns.length} eligible numeric ` +
            `${columns.length === 1 ? "column" : "columns"}. Highest: ${formatPercentage(highest)}. ` +
            "These are review candidates, not confirmed errors.",
        note: "Eligible columns with no flagged values are shown at 0.00%. Percentages use valid numeric values as the denominator.",
    };
}

export function truncateLabel(value, maxLength = 28) {
    const text = String(value ?? "");
    if (text.length <= maxLength) {
        return text;
    }
    return `${text.slice(0, Math.max(1, maxLength - 1))}…`;
}

export function createBarConfig(model, { indexAxis = "x", reducedMotion = false } = {}) {
    const valueAxis = {
        beginAtZero: true,
        max: 100,
        ticks: {
            stepSize: 25,
            callback: (value) => `${value}%`,
            color: CHART_COLORS.axis,
            font: { size: 11 },
        },
        grid: { color: CHART_COLORS.grid },
        border: { display: false },
    };

    const categoryAxis = {
        grid: { display: false },
        border: { color: CHART_COLORS.grid },
        ticks: {
            color: CHART_COLORS.label,
            font: { size: 11 },
            autoSkip: false,
            callback(value, index) {
                return truncateLabel(model.labels[index] ?? value, 28);
            },
        },
    };

    const scales =
        indexAxis === "y"
            ? { x: valueAxis, y: categoryAxis }
            : { x: categoryAxis, y: valueAxis };

    return {
        type: "bar",
        data: {
            labels: model.labels,
            datasets: [
                {
                    label: "Quality chart",
                    data: model.values,
                    backgroundColor: model.colors,
                    borderRadius: 4,
                    borderSkipped: false,
                    barPercentage: 0.74,
                    categoryPercentage: 0.84,
                },
            ],
        },
        options: {
            indexAxis,
            responsive: true,
            maintainAspectRatio: false,
            animation: reducedMotion ? false : { duration: 320 },
            layout: { padding: { top: 4, right: 8, bottom: 0, left: 0 } },
            plugins: {
                legend: { display: false },
                tooltip: {
                    displayColors: false,
                    callbacks: {
                        title(items) {
                            const index = items?.[0]?.dataIndex;
                            return index === undefined ? "" : String(model.labels[index] ?? "");
                        },
                        label(context) {
                            const index = context.dataIndex;
                            return ` ${model.tooltipTexts?.[index] ?? formatScore(model.values[index])}`;
                        },
                    },
                },
            },
            scales,
        },
    };
}

/**
 * Owns Chart.js instances for the dashboard and enforces clean lifecycle
 * transitions between consecutive audits and reset actions.
 */
export class ChartManager {
    constructor(ChartCtor, elements = {}, options = {}) {
        this.ChartCtor = typeof ChartCtor === "function" ? ChartCtor : null;
        this.elements = elements;
        this.reducedMotion = Boolean(options.reducedMotion);
        this.instances = [];
    }

    destroy() {
        for (const instance of this.instances) {
            try {
                instance.destroy();
            } catch {
                // A failed destroy should not block replacing the chart.
            }
        }
        this.instances = [];
    }

    _showEmpty(key, message, note = "") {
        const target = this.elements[key];
        if (!target) {
            return;
        }
        if (target.canvas) {
            target.canvas.hidden = true;
        }
        if (target.empty) {
            target.empty.textContent = message;
            target.empty.hidden = false;
        }
        if (target.note) {
            target.note.textContent = note;
            target.note.hidden = !note;
        }
        if (target.wrap?.style) {
            target.wrap.style.height = "";
        }
    }

    _mount(key, model, indexAxis) {
        const target = this.elements[key];
        if (!target?.canvas) {
            return;
        }

        if (target.empty) {
            target.empty.hidden = true;
            target.empty.textContent = "";
        }
        if (target.note) {
            target.note.textContent = model.note ?? "";
            target.note.hidden = !model.note;
        }
        target.canvas.hidden = false;
        if (target.wrap?.style) {
            target.wrap.style.height = `${model.height}px`;
        }
        if (typeof target.canvas.setAttribute === "function") {
            target.canvas.setAttribute("aria-label", model.ariaLabel);
        }

        try {
            // Defensive cleanup in case a Chart.js instance exists on the
            // canvas without being tracked by this manager.
            if (typeof this.ChartCtor.getChart === "function") {
                const existing = this.ChartCtor.getChart(target.canvas);
                if (existing && !this.instances.includes(existing)) {
                    existing.destroy();
                }
            }
            const config = createBarConfig(model, {
                indexAxis,
                reducedMotion: this.reducedMotion,
            });
            const chart = new this.ChartCtor(target.canvas, config);
            this.instances.push(chart);
        } catch {
            this._showEmpty(
                key,
                "This chart could not be rendered. The tables in the detailed findings contain the same results.",
            );
        }
    }

    /** Destroy old instances, build fresh models, and render all three charts. */
    render(result) {
        this.destroy();

        const models = {
            missing: buildMissingChartModel(result),
            category: buildCategoryChartModel(result),
            outliers: buildOutlierChartModel(result),
        };
        const axes = {
            missing: "y",
            category: "x",
            outliers: "y",
        };

        for (const key of Object.keys(models)) {
            const model = models[key];
            if (!this.ChartCtor) {
                this._showEmpty(
                    key,
                    model.empty
                        ? model.message
                        : "Charts could not load. The tables in the detailed findings contain the same results.",
                    model.empty ? model.note : "",
                );
            } else if (model.empty) {
                this._showEmpty(key, model.message, model.note);
            } else {
                this._mount(key, model, axes[key]);
            }
        }

        return models;
    }
}
