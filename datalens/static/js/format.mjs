/**
 * Display-only formatting helpers.
 *
 * Nothing here recomputes an audit metric. Values come from the API response
 * and are only rounded or labelled for display. Missing or excluded values are
 * rendered as "N/A" rather than as zero.
 */

const INTEGER_FORMATTER = new Intl.NumberFormat("en-US");
const DECIMAL_FORMATTER = new Intl.NumberFormat("en-US", {
    maximumFractionDigits: 6,
});

const UNIT_FORMS = {
    rows: ["row", "rows"],
    cells: ["cell", "cells"],
    values: ["value", "values"],
    columns: ["column", "columns"],
};

const TYPE_LABELS = {
    boolean: "Boolean",
    integer: "Integer",
    decimal: "Decimal",
    date: "Date",
    text: "Text",
    mixed: "Mixed",
    empty: "Empty",
};

const REASON_LABELS = {
    type_mismatch: "Type mismatch",
    date_format_mismatch: "Date-format mismatch",
    no_clear_dominant_type: "No clear dominant type",
};

const SKIPPED_REASON_LABELS = {
    identifier_column: "Identifier column",
    identifier_like: "Identifier-like values",
    empty_column: "Empty column",
    uncertain_type: "Uncertain type",
    not_numeric: "Not numeric",
    insufficient_numeric_values: "Insufficient numeric values",
    zero_iqr: "Zero IQR",
    non_finite_statistics: "Non-finite statistics",
};

const DATE_FORMAT_LABELS = {
    iso_dash: "ISO (YYYY-MM-DD)",
    iso_slash: "ISO (YYYY/MM/DD)",
    slash_dmy: "Day-first (DD/MM/YYYY)",
    slash_mdy: "Month-first (MM/DD/YYYY)",
    slash_ambiguous: "Ambiguous slash date",
    dash_dmy: "Day-first (DD-MM-YYYY)",
    dash_mdy: "Month-first (MM-DD-YYYY)",
    dash_ambiguous: "Ambiguous dash date",
    dot_dmy: "Day-first (DD.MM.YYYY)",
    dot_mdy: "Month-first (MM.DD.YYYY)",
    dot_ambiguous: "Ambiguous dot date",
};

const CATEGORY_LABELS = {
    completeness: "Completeness",
    uniqueness: "Uniqueness",
    consistency: "Consistency",
    outlier_health: "Outlier health",
};

const BAND_CLASSES = {
    Good: "band-good",
    "Needs review": "band-review",
    Poor: "band-poor",
    Critical: "band-critical",
};

const SEVERITY_CLASSES = {
    high: "severity-high",
    medium: "severity-medium",
    low: "severity-low",
    info: "severity-info",
};

const SEVERITY_LABELS = {
    high: "High",
    medium: "Medium",
    low: "Low",
    info: "Info",
};

export function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
}

export function formatInteger(value) {
    return isFiniteNumber(value) ? INTEGER_FORMATTER.format(value) : "N/A";
}

/** Format a numeric value without forcing a misleading number of decimals. */
export function formatNumeric(value) {
    return isFiniteNumber(value) ? DECIMAL_FORMATTER.format(value) : "N/A";
}

export function formatScore(value) {
    return isFiniteNumber(value) ? value.toFixed(2) : "N/A";
}

export function formatPercentage(value, digits = 2) {
    return isFiniteNumber(value) ? `${value.toFixed(digits)}%` : "N/A";
}

/** API weights are fractions (0.30); display them as percentages. */
export function formatWeightPercent(weight) {
    return isFiniteNumber(weight) ? `${(weight * 100).toFixed(2)}%` : "N/A";
}

/** API confidence values are fractions (0.909); display as percentages. */
export function formatConfidence(confidence) {
    return isFiniteNumber(confidence) ? `${(confidence * 100).toFixed(1)}%` : "N/A";
}

export function formatBytes(bytes) {
    if (!isFiniteNumber(bytes) || bytes < 0) {
        return "N/A";
    }
    if (bytes >= 1024 * 1024) {
        return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    }
    if (bytes >= 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }
    return `${INTEGER_FORMATTER.format(bytes)} bytes`;
}

export function formatFileSize(bytes) {
    if (!isFiniteNumber(bytes) || bytes < 0) {
        return "Size unavailable";
    }
    if (bytes >= 1024 * 1024) {
        return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    }
    if (bytes >= 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }
    return `${INTEGER_FORMATTER.format(bytes)} bytes`;
}

export function pluralize(count, singular, plural = `${singular}s`) {
    if (!isFiniteNumber(count)) {
        return plural;
    }
    return Math.abs(count) === 1 ? singular : plural;
}

export function unitForm(unit, count) {
    const forms = UNIT_FORMS[unit];
    if (!forms) {
        const fallback = typeof unit === "string" && unit.trim() ? unit.trim() : "items";
        return fallback;
    }
    return pluralize(count, forms[0], forms[1]);
}

export function formatCountWithUnit(count, unit) {
    return `${formatInteger(count)} ${unitForm(unit, count)}`;
}

/** Singularize a count label supplied by the API when the count is one. */
export function formatBackendCountLabel(count, label) {
    const text = typeof label === "string" && label.trim() ? label.trim() : "items";
    if (isFiniteNumber(count) && Math.abs(count) === 1 && text.endsWith("s") && !text.endsWith("ss")) {
        return text.slice(0, -1);
    }
    return text;
}

export function bandClass(band) {
    return BAND_CLASSES[band] ?? "";
}

export function severityClass(severity) {
    return SEVERITY_CLASSES[severity] ?? SEVERITY_CLASSES.info;
}

export function severityLabel(severity) {
    return SEVERITY_LABELS[severity] ?? "Info";
}

export function categoryLabel(key) {
    return CATEGORY_LABELS[key] ?? humanizeToken(key);
}

export function typeLabel(type) {
    return TYPE_LABELS[type] ?? humanizeToken(type);
}

export function reasonLabel(reason) {
    return REASON_LABELS[reason] ?? humanizeToken(reason);
}

export function skippedReasonLabel(reason) {
    return SKIPPED_REASON_LABELS[reason] ?? humanizeToken(reason);
}

export function dateFormatLabel(family) {
    return DATE_FORMAT_LABELS[family] ?? humanizeToken(family);
}

export function humanizeToken(value) {
    if (value === null || value === undefined || value === "") {
        return "N/A";
    }
    const text = String(value).replace(/_/g, " ").trim();
    if (!text) {
        return "N/A";
    }
    return text.charAt(0).toUpperCase() + text.slice(1);
}

export function describeTypeCounts(typeCounts) {
    if (!typeCounts || typeof typeCounts !== "object") {
        return "No non-missing values";
    }
    const parts = Object.entries(typeCounts)
        .filter(([, count]) => isFiniteNumber(count) && count > 0)
        .map(([type, count]) => `${typeLabel(type)} ${formatInteger(count)}`);
    return parts.length ? parts.join(" · ") : "No non-missing values";
}

export function formatRowNumbers(rowNumbers, truncated = false) {
    if (!Array.isArray(rowNumbers) || rowNumbers.length === 0) {
        return "N/A";
    }
    const numbers = rowNumbers.map((row) => formatInteger(row)).join(", ");
    return truncated ? `${numbers} … (truncated)` : numbers;
}

/** Build the "count (percentage of denominator)" phrase used in findings. */
export function formatFindingMagnitude(count, denominator, percentage, unit) {
    return (
        `${formatCountWithUnit(count, unit)} ` +
        `(${formatPercentage(percentage)} of ${formatCountWithUnit(denominator, unit)})`
    );
}
