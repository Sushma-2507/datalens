import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
    CHART_COLORS,
    ChartManager,
    buildCategoryChartModel,
    buildMissingChartModel,
    buildOutlierChartModel,
    createBarConfig,
    truncateLabel,
} from "../../datalens/static/js/charts.mjs";

const fixturesDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");
function fixture(name) {
    return JSON.parse(readFileSync(path.join(fixturesDir, `${name}.json`), "utf8"));
}

const clean = fixture("clean");
const messy = fixture("messy");
const textOnly = fixture("text-only");
const outliers = fixture("outliers");

function fakeTarget() {
    return {
        canvas: {
            hidden: false,
            attributes: {},
            setAttribute(name, value) {
                this.attributes[name] = value;
            },
        },
        empty: { hidden: true, textContent: "" },
        wrap: { style: { height: "" } },
        note: { hidden: true, textContent: "" },
    };
}

function fakeElements() {
    return {
        missing: fakeTarget(),
        category: fakeTarget(),
        outliers: fakeTarget(),
    };
}

class FakeChart {
    static created = [];
    static events = [];
    static byCanvas = new Map();

    static reset() {
        FakeChart.created = [];
        FakeChart.events = [];
        FakeChart.byCanvas = new Map();
    }

    static getChart(canvas) {
        return FakeChart.byCanvas.get(canvas) ?? null;
    }

    constructor(canvas, config) {
        this.canvas = canvas;
        this.config = config;
        this.destroyed = 0;
        FakeChart.created.push(this);
        FakeChart.events.push({ type: "create", chart: this });
        FakeChart.byCanvas.set(canvas, this);
    }

    destroy() {
        this.destroyed += 1;
        FakeChart.events.push({ type: "destroy", chart: this });
        if (FakeChart.byCanvas.get(this.canvas) === this) {
            FakeChart.byCanvas.delete(this.canvas);
        }
    }
}

test("missing chart model uses API percentages by column and an empty state at zero missing", () => {
    const model = buildMissingChartModel(messy);
    assert.equal(model.empty, false);
    assert.deepEqual(model.labels, ["id", "name", "amount", "when", "status"]);
    assert.deepEqual(model.values, [0, 0, 8.33, 0, 8.33]);
    assert.equal(model.colors[0], CHART_COLORS.quiet);
    assert.equal(model.colors[2], CHART_COLORS.review);
    assert.match(model.tooltipTexts[2], /8\.33% — 1 of 12 rows missing/);
    assert.match(model.note, /amber/);
    assert.match(model.ariaLabel, /Highest: 8\.33%/);
    assert.ok(model.height >= 280);

    const empty = buildMissingChartModel(clean);
    assert.equal(empty.empty, true);
    assert.match(empty.message, /No missing cells were detected across 2 columns/);
    assert.equal(empty.note, "");

    const noColumns = buildMissingChartModel({ missing: { columns: [], total_missing: 0 } });
    assert.equal(noColumns.empty, true);
    assert.match(noColumns.message, /No columns/);

    const manyColumns = buildMissingChartModel({
        dataset: { row_count: 10 },
        missing: {
            total_missing: 2,
            columns: Array.from({ length: 40 }, (_, index) => ({
                column: `column_${index}`,
                missing_count: index === 0 ? 2 : 0,
                missing_percentage: index === 0 ? 20 : 0,
            })),
        },
    });
    assert.equal(manyColumns.colors[0], CHART_COLORS.critical);
    assert.equal(manyColumns.colors[1], CHART_COLORS.quiet);
    assert.ok(manyColumns.height > 280);
    assert.ok(manyColumns.height <= 1800);
});

test("category chart shows only scored categories and explains excluded ones as N/A", () => {
    const model = buildCategoryChartModel(messy);
    assert.equal(model.empty, false);
    assert.deepEqual(model.labels, ["Completeness", "Uniqueness", "Consistency", "Outlier health"]);
    assert.deepEqual(model.values, [96.67, 83.33, 96.55, 100]);
    assert.deepEqual(model.colors, [
        CHART_COLORS.good,
        CHART_COLORS.review,
        CHART_COLORS.good,
        CHART_COLORS.good,
    ]);
    assert.match(model.tooltipTexts[0], /96\.67 \/ 100/);
    assert.doesNotMatch(model.note, /N\/A/);

    const excludedModel = buildCategoryChartModel(textOnly);
    assert.equal(excludedModel.empty, false);
    assert.deepEqual(excludedModel.labels, ["Completeness", "Uniqueness", "Consistency"]);
    assert.deepEqual(excludedModel.values, [100, 100, 100]);
    assert.match(excludedModel.note, /^N\/A \(not scored\): Outlier health \(15\.00% original weight\)\.$/);
    assert.match(excludedModel.ariaLabel, /Not scored \(N\/A\): Outlier health/);
    assert.equal(excludedModel.values.includes(null), false);
    assert.equal(excludedModel.labels.includes("Outlier health"), false);

    const zeroScore = buildCategoryChartModel({
        score: {
            categories: [
                { label: "Completeness", included: true, score: 0 },
                { label: "Outlier health", included: false, score: null, original_weight: 0.5 },
            ],
        },
    });
    assert.deepEqual(zeroScore.labels, ["Completeness"]);
    assert.deepEqual(zeroScore.values, [0]);
    assert.equal(zeroScore.colors[0], CHART_COLORS.critical);
    assert.match(zeroScore.note, /Outlier health/);
    assert.ok(zeroScore.tooltipTexts[0].startsWith("0.00 / 100"));

    const none = buildCategoryChartModel({
        score: {
            categories: [
                { label: "Outlier health", included: false, score: null, original_weight: 0.15 },
            ],
        },
    });
    assert.equal(none.empty, true);
    assert.match(none.message, /reported as N\/A, not zero/);
    assert.match(none.note, /Outlier health/);
});

test("outlier chart plots eligible columns, including zero rates, and is N/A without eligible columns", () => {
    const outlierModel = buildOutlierChartModel(outliers);
    assert.equal(outlierModel.empty, false);
    assert.deepEqual(outlierModel.labels, ["amount"]);
    assert.equal(outlierModel.values.length, 1);
    assert.equal(outlierModel.values[0], 5);
    assert.equal(outlierModel.colors[0], CHART_COLORS.indigo);
    assert.match(outlierModel.tooltipTexts[0], /5\.00% — 1 of 20 valid numeric values flagged/);
    assert.match(outlierModel.ariaLabel, /not confirmed errors/i);

    const zeroModel = buildOutlierChartModel(clean);
    assert.equal(zeroModel.empty, false);
    assert.deepEqual(zeroModel.values, [0]);
    assert.equal(zeroModel.colors[0], CHART_COLORS.quiet);

    const none = buildOutlierChartModel(textOnly);
    assert.equal(none.empty, true);
    assert.match(none.message, /^N\/A — no eligible numeric column/);
    assert.match(none.message, /skipped-column table/);

    const notApplicable = buildOutlierChartModel({
        outliers: {
            applicable: false,
            columns: [{ column: "amount", outlier_percentage: 20 }],
        },
    });
    assert.equal(notApplicable.empty, true);
});

test("bar config uses 0-100 percent axes, safe label truncation, and model tooltips", () => {
    const longLabel = "a_very_long_column_name_that_should_be_shortened_on_the_axis";
    const model = buildMissingChartModel({
        dataset: { row_count: 4 },
        missing: {
            total_missing: 1,
            columns: [
                { column: longLabel, missing_count: 1, missing_percentage: 25 },
                { column: "ok", missing_count: 0, missing_percentage: 0 },
            ],
        },
    });
    const config = createBarConfig(model, { indexAxis: "y", reducedMotion: true });

    assert.equal(config.type, "bar");
    assert.equal(config.options.indexAxis, "y");
    assert.equal(config.options.animation, false);
    assert.deepEqual(config.data.labels, model.labels);
    assert.deepEqual(config.data.datasets[0].data, [25, 0]);
    assert.equal(config.options.scales.x.max, 100);
    assert.equal(config.options.scales.x.ticks.callback(25), "25%");
    assert.equal(config.options.scales.y.ticks.autoSkip, false);

    const tick = config.options.scales.y.ticks.callback(longLabel, 0);
    assert.equal(tick, truncateLabel(longLabel));
    assert.ok(tick.length <= 28);
    assert.ok(tick.endsWith("…"));
    assert.equal(truncateLabel("short", 28), "short");

    assert.equal(
        config.options.plugins.tooltip.callbacks.title([{ dataIndex: 0 }]),
        longLabel,
    );
    assert.equal(
        config.options.plugins.tooltip.callbacks.label({ dataIndex: 0 }),
        ` ${model.tooltipTexts[0]}`,
    );

    const vertical = createBarConfig(buildCategoryChartModel(messy), { indexAxis: "x" });
    assert.equal(vertical.options.scales.y.max, 100);
    assert.equal(vertical.options.scales.y.ticks.callback(50), "50%");
    assert.equal(vertical.options.indexAxis, "x");
    assert.equal(vertical.options.animation.duration, 320);
});

test("ChartManager destroys old instances before rendering new results and resets empty states", () => {
    FakeChart.reset();
    const elements = fakeElements();
    const manager = new ChartManager(FakeChart, elements);

    manager.render(messy);
    const firstBatch = [...FakeChart.created];
    assert.equal(firstBatch.length, 3);
    assert.equal(elements.missing.canvas.hidden, false);
    assert.equal(elements.missing.empty.hidden, true);
    assert.equal(elements.missing.note.hidden, false);
    assert.match(elements.missing.note.textContent, /missing-cell share/);
    assert.match(elements.missing.canvas.attributes["aria-label"], /Highest: 8\.33%/);
    assert.match(elements.missing.wrap.style.height, /px$/);
    assert.match(FakeChart.events[0].type, /create/);

    FakeChart.events = [];
    manager.render(textOnly);
    const secondBatch = [...FakeChart.created].slice(3);
    const secondCreateIndex = FakeChart.events.findIndex((event) => event.type === "create");

    assert.equal(firstBatch.every((chart) => chart.destroyed === 1), true);
    assert.ok(FakeChart.events.slice(0, secondCreateIndex).every((event) => event.type === "destroy"));
    assert.equal(secondCreateIndex, 3);
    assert.equal(secondBatch.length, 1);
    assert.ok(FakeChart.events.slice(secondCreateIndex).every((event) => event.type === "create"));
    assert.equal(secondBatch[0].canvas, elements.category.canvas);

    assert.equal(elements.missing.canvas.hidden, true);
    assert.equal(elements.missing.empty.hidden, false);
    assert.match(elements.missing.empty.textContent, /No missing cells/);
    assert.equal(elements.missing.wrap.style.height, "");
    assert.equal(elements.category.canvas.hidden, false);
    assert.equal(elements.category.empty.hidden, true);
    assert.match(elements.category.note.textContent, /N\/A \(not scored\): Outlier health/);
    assert.equal(elements.outliers.canvas.hidden, true);
    assert.equal(elements.outliers.empty.hidden, false);
    assert.match(elements.outliers.empty.textContent, /^N\/A — no eligible numeric column/);
    assert.equal(elements.outliers.note.hidden, true);

    FakeChart.events = [];
    manager.render(clean);
    const thirdBatch = [...FakeChart.created].slice(4);
    assert.equal(secondBatch[0].destroyed, 1);
    assert.equal(thirdBatch.length, 2);
    assert.equal(elements.missing.canvas.hidden, true);
    assert.equal(elements.category.canvas.hidden, false);
    assert.equal(elements.outliers.canvas.hidden, false);
    assert.equal(elements.outliers.empty.hidden, true);

    manager.render(outliers);
    assert.equal(thirdBatch.every((chart) => chart.destroyed === 1), true);

    const activeBeforeDestroy = FakeChart.created.slice(6);
    manager.destroy();
    assert.equal(activeBeforeDestroy.every((chart) => chart.destroyed === 1), true);
    assert.equal(manager.instances.length, 0);
});

test("ChartManager destroys an untracked Chart.js instance already on a canvas", () => {
    FakeChart.reset();
    const elements = fakeElements();
    const existing = {
        destroyed: 0,
        destroy() {
            this.destroyed += 1;
        },
    };

    class WithExistingChart extends FakeChart {
        static getChart(canvas) {
            return canvas === elements.category.canvas ? existing : null;
        }
    }

    const manager = new ChartManager(WithExistingChart, elements);
    manager.render(messy);
    assert.equal(existing.destroyed, 1);
    assert.equal(FakeChart.created.length, 3);
    manager.destroy();
});

test("ChartManager handles a missing or failing Chart.js library without breaking sections", () => {
    const withoutLibrary = fakeElements();
    const noLibraryManager = new ChartManager(undefined, withoutLibrary);
    const models = noLibraryManager.render(messy);
    assert.equal(models.missing.empty, false);
    assert.equal(noLibraryManager.instances.length, 0);
    assert.equal(withoutLibrary.missing.canvas.hidden, true);
    assert.match(withoutLibrary.missing.empty.textContent, /Charts could not load/);
    assert.equal(withoutLibrary.category.empty.hidden, false);
    assert.equal(withoutLibrary.outliers.empty.hidden, false);

    class ThrowingChart {
        constructor() {
            throw new Error("canvas context unavailable");
        }
    }

    const broken = fakeElements();
    const brokenManager = new ChartManager(ThrowingChart, broken);
    brokenManager.render(messy);
    for (const key of ["missing", "category", "outliers"]) {
        assert.equal(broken[key].canvas.hidden, true);
        assert.equal(broken[key].empty.hidden, false);
        assert.match(broken[key].empty.textContent, /could not be rendered/);
    }
    assert.equal(brokenManager.instances.length, 0);
});
