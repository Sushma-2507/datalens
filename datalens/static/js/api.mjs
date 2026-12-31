/**
 * Client for the existing M4 audit endpoint.
 *
 * The frontend never performs scoring or analysis itself. It sends one CSV to
 * `POST /api/audit` and validates that the response has the expected top-level
 * audit shape before the dashboard tries to render it.
 */

export class AuditApiError extends Error {
    constructor(message, { code = "unknown_error", status = 0 } = {}) {
        super(message);
        this.name = "AuditApiError";
        this.code = code;
        this.status = status;
    }
}

function isRecord(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function isValidAuditPayload(payload) {
    if (!isRecord(payload)) {
        return false;
    }
    const { dataset, profile, missing, duplicates, consistency, outliers, score, recommendations } =
        payload;

    return (
        isRecord(dataset) &&
        typeof dataset.filename === "string" &&
        Array.isArray(dataset.column_names) &&
        isRecord(profile) &&
        Array.isArray(profile.columns) &&
        isRecord(profile.preview) &&
        Array.isArray(profile.preview.rows) &&
        isRecord(missing) &&
        Array.isArray(missing.columns) &&
        isRecord(duplicates) &&
        Array.isArray(duplicates.groups) &&
        isRecord(consistency) &&
        Array.isArray(consistency.columns) &&
        Array.isArray(consistency.uncertain_columns) &&
        isRecord(outliers) &&
        Array.isArray(outliers.columns) &&
        Array.isArray(outliers.skipped_columns) &&
        isRecord(score) &&
        Array.isArray(score.categories) &&
        Array.isArray(score.excluded_categories) &&
        Array.isArray(recommendations)
    );
}

function fallbackHttpMessage(status) {
    if (status === 413) {
        return "The upload is too large. CSV files must be 5 MB or smaller.";
    }
    if (status >= 500) {
        return "The server could not complete the audit. Please try again.";
    }
    if (status === 0) {
        return "Could not reach the server. Check your connection and try again.";
    }
    return `The server could not analyze this file (HTTP ${status}).`;
}

/**
 * Upload one CSV file and return the parsed audit result.
 *
 * All expected API failures are converted into AuditApiError with a message
 * suitable for display. Unexpected network or JSON failures receive a safe
 * generic message instead of leaking low-level error text.
 */
export async function requestAudit(file, options = {}) {
    const fetchImpl = Object.hasOwn(options, "fetchImpl") ? options.fetchImpl : globalThis.fetch;
    if (typeof fetchImpl !== "function") {
        throw new AuditApiError("This browser could not send the file for analysis.");
    }

    const formData = new FormData();
    formData.append("file", file, file.name);

    let response;
    try {
        response = await fetchImpl("/api/audit", {
            method: "POST",
            body: formData,
            headers: { Accept: "application/json" },
            signal: options.signal,
        });
    } catch (error) {
        if (error?.name === "AbortError") {
            throw error;
        }
        throw new AuditApiError(fallbackHttpMessage(0), { code: "network_error" });
    }

    let payload = null;
    try {
        payload = await response.json();
    } catch {
        payload = null;
    }

    if (!response.ok) {
        const envelope = isRecord(payload) && isRecord(payload.error) ? payload.error : null;
        const message =
            typeof envelope?.message === "string" && envelope.message.trim()
                ? envelope.message.trim()
                : fallbackHttpMessage(response.status);
        const code =
            typeof envelope?.code === "string" && envelope.code.trim()
                ? envelope.code
                : "http_error";
        throw new AuditApiError(message, { code, status: response.status });
    }

    if (!isValidAuditPayload(payload)) {
        throw new AuditApiError(
            "The server returned an unexpected response. Please try again.",
            { code: "invalid_response", status: response.status },
        );
    }

    return payload;
}
