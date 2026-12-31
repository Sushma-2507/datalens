/**
 * DataLens dashboard controller.
 *
 * Uploaded files and audit results live only in this page's memory. Nothing is
 * written to localStorage, sessionStorage, cookies, or a backend database.
 */

import { AuditApiError, requestAudit } from "./api.mjs";
import { ChartManager } from "./charts.mjs";
import { formatFileSize } from "./format.mjs";
import { clearDashboardData, renderDashboard } from "./render.mjs";
import {
    buildDownloadFilename,
    buildJsonExport,
    buildReportHtml,
} from "./report.mjs";
import { validateSelectedFile } from "./validation.mjs";

const INITIAL_TITLE = "DataLens — Data Quality Auditor";

function requireElement(id) {
    const element = document.getElementById(id);
    if (!element) {
        throw new Error(`DataLens page is missing required element #${id}.`);
    }
    return element;
}

const elements = {
    uploadSection: requireElement("upload-section"),
    uploadHeading: requireElement("upload-heading"),
    uploadForm: requireElement("upload-form"),
    dropzone: requireElement("dropzone"),
    fileInput: requireElement("file-input"),
    fileSelection: requireElement("file-selection"),
    selectedFilename: requireElement("selected-filename"),
    selectedFilesize: requireElement("selected-filesize"),
    removeFileButton: requireElement("remove-file-button"),
    uploadError: requireElement("upload-error"),
    uploadErrorMessage: requireElement("upload-error-message"),
    analyzeButton: requireElement("analyze-button"),
    analyzeButtonLabel: requireElement("analyze-button-label"),
    uploadStatus: requireElement("upload-status"),
    headerResetButton: requireElement("header-reset-button"),
    dashboardSection: requireElement("dashboard-section"),
    dashboardHeading: requireElement("dashboard-heading"),
    downloadReportButton: requireElement("download-report-button"),
    downloadJsonButton: requireElement("download-json-button"),
    dashboardResetButton: requireElement("dashboard-reset-button"),
    toast: requireElement("toast"),
};

const chartManager = new ChartManager(
    globalThis.Chart,
    {
        missing: {
            canvas: requireElement("missing-chart"),
            empty: requireElement("missing-chart-empty"),
            wrap: requireElement("missing-chart-wrap"),
            note: requireElement("missing-chart-note"),
        },
        category: {
            canvas: requireElement("category-chart"),
            empty: requireElement("category-chart-empty"),
            wrap: requireElement("category-chart-wrap"),
            note: requireElement("category-chart-note"),
        },
        outliers: {
            canvas: requireElement("outlier-chart"),
            empty: requireElement("outlier-chart-empty"),
            wrap: requireElement("outlier-chart-wrap"),
            note: requireElement("outlier-chart-note"),
        },
    },
    {
        reducedMotion: Boolean(
            globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches,
        ),
    },
);

const configuredMaxBytes = Number.parseInt(
    document.body?.dataset?.maxFileSizeBytes ?? "",
    10,
);
const uploadOptions =
    Number.isFinite(configuredMaxBytes) && configuredMaxBytes > 0
        ? { maxBytes: configuredMaxBytes }
        : {};

let selectedFile = null;
let currentResult = null;
let busy = false;
let toastTimer = null;

function setUploadError(message) {
    const text = typeof message === "string" ? message.trim() : "";
    elements.uploadErrorMessage.textContent = text;
    elements.uploadError.hidden = !text;
}

function setStatus(message) {
    elements.uploadStatus.textContent = message;
}

function updateControls() {
    const hasFile = Boolean(selectedFile);

    elements.dropzone.hidden = hasFile;
    elements.fileSelection.hidden = !hasFile;

    elements.analyzeButton.disabled = busy || !hasFile;
    elements.analyzeButton.classList.toggle("is-loading", busy);
    elements.analyzeButtonLabel.textContent = busy ? "Analyzing…" : "Analyze dataset";

    elements.dropzone.classList.toggle("is-disabled", busy);
    elements.dropzone.setAttribute("aria-disabled", busy ? "true" : "false");
    elements.uploadForm.setAttribute("aria-busy", busy ? "true" : "false");

    elements.removeFileButton.disabled = busy;
    elements.fileInput.disabled = busy;
    elements.headerResetButton.disabled = busy;
    elements.dashboardResetButton.disabled = busy;
    elements.downloadReportButton.disabled = busy;
    elements.downloadJsonButton.disabled = busy;
}

function clearSelectedFile() {
    selectedFile = null;
    elements.fileInput.value = "";
}

function rejectFileSelection(message) {
    clearSelectedFile();
    setStatus("");
    updateControls();
    setUploadError(message);
}

function acceptFile(file) {
    if (busy) {
        return;
    }

    setUploadError("");
    clearSelectedFile();

    const validation = validateSelectedFile(file, uploadOptions);
    if (!validation.valid) {
        setStatus("");
        updateControls();
        setUploadError(validation.message);
        return;
    }

    selectedFile = file;
    elements.selectedFilename.textContent = file.name;
    elements.selectedFilesize.textContent = `${formatFileSize(file.size)} · CSV file`;
    updateControls();
    setStatus(`Ready to analyze ${file.name}.`);
}

function setBusy(nextBusy) {
    busy = Boolean(nextBusy);
    updateControls();
}

function showDashboard(result) {
    renderDashboard(result, document);
    elements.uploadSection.hidden = true;
    elements.dashboardSection.hidden = false;
    elements.headerResetButton.hidden = false;

    chartManager.render(result);

    document.title = `${result.dataset.filename} — DataLens`;
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
    elements.dashboardHeading.focus({ preventScroll: true });
}

function resetAudit({ focusUpload = true } = {}) {
    if (busy) {
        return;
    }

    chartManager.destroy();
    clearDashboardData(document);

    currentResult = null;
    clearSelectedFile();
    setUploadError("");
    setStatus("");
    hideToast();

    elements.dashboardSection.hidden = true;
    elements.uploadSection.hidden = false;
    elements.headerResetButton.hidden = true;
    document.title = INITIAL_TITLE;

    updateControls();
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
    if (focusUpload) {
        elements.uploadHeading.focus({ preventScroll: true });
    }
}

async function handleAnalyze(event) {
    event.preventDefault();

    if (busy) {
        return;
    }
    if (!selectedFile) {
        setUploadError("Choose a CSV file before starting the audit.");
        return;
    }

    const file = selectedFile;
    setUploadError("");
    setStatus(`Analyzing ${file.name} in memory…`);
    setBusy(true);

    try {
        const result = await requestAudit(file);
        if (selectedFile !== file) {
            return;
        }
        showDashboard(result);
        currentResult = result;
        setStatus("Audit complete.");
    } catch (error) {
        if (error?.name === "AbortError") {
            return;
        }
        const message =
            error instanceof AuditApiError
                ? error.message
                : "An unexpected error occurred while analyzing the file. Please try again.";
        setUploadError(message);
        setStatus("Audit failed. Review the error and try again.");
    } finally {
        setBusy(false);
    }
}

function showToast(message) {
    elements.toast.textContent = message;
    elements.toast.hidden = false;
    if (toastTimer !== null) {
        window.clearTimeout(toastTimer);
    }
    toastTimer = window.setTimeout(() => {
        elements.toast.hidden = true;
        elements.toast.textContent = "";
        toastTimer = null;
    }, 4500);
}

function hideToast() {
    if (toastTimer !== null) {
        window.clearTimeout(toastTimer);
        toastTimer = null;
    }
    elements.toast.hidden = true;
    elements.toast.textContent = "";
}

function downloadFile(content, mimeType, filename) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.rel = "noopener";
    anchor.style.display = "none";
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function handleDownloadReport() {
    if (!currentResult || busy) {
        return;
    }
    try {
        const generatedAt = new Date();
        const html = buildReportHtml(currentResult, { generatedAt });
        const filename = buildDownloadFilename(currentResult, "html", generatedAt);
        downloadFile(html, "text/html;charset=utf-8", filename);
        showToast("HTML report downloaded. It may contain uploaded dataset values.");
    } catch {
        showToast("Could not generate the HTML report. Please try again.");
    }
}

function handleDownloadJson() {
    if (!currentResult || busy) {
        return;
    }
    try {
        const generatedAt = new Date();
        const json = buildJsonExport(currentResult);
        const filename = buildDownloadFilename(currentResult, "json", generatedAt);
        downloadFile(json, "application/json;charset=utf-8", filename);
        showToast("JSON result downloaded. It may contain uploaded dataset values.");
    } catch {
        showToast("Could not generate the JSON export. Please try again.");
    }
}

// --- Upload interactions -------------------------------------------------

elements.fileInput.addEventListener("change", () => {
    const file = elements.fileInput.files?.[0];
    if (file) {
        acceptFile(file);
    }
});

elements.dropzone.addEventListener("click", (event) => {
    if (busy || event.target === elements.fileInput) {
        return;
    }
    elements.fileInput.click();
});

elements.dropzone.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") {
        return;
    }
    event.preventDefault();
    if (!busy) {
        elements.fileInput.click();
    }
});

elements.removeFileButton.addEventListener("click", () => {
    if (busy) {
        return;
    }
    clearSelectedFile();
    setUploadError("");
    setStatus("");
    updateControls();
    elements.dropzone.focus();
});

const hasDraggedFiles = (event) =>
    Array.from(event.dataTransfer?.types ?? []).includes("Files");

for (const eventName of ["dragenter", "dragover"]) {
    elements.dropzone.addEventListener(eventName, (event) => {
        event.preventDefault();
        if (busy) {
            return;
        }
        if (event.dataTransfer) {
            event.dataTransfer.dropEffect = "copy";
        }
        elements.dropzone.classList.add("is-dragging");
    });
}

elements.dropzone.addEventListener("dragleave", (event) => {
    if (!elements.dropzone.contains(event.relatedTarget)) {
        elements.dropzone.classList.remove("is-dragging");
    }
});

elements.dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    elements.dropzone.classList.remove("is-dragging");
    if (busy) {
        return;
    }

    const files = Array.from(event.dataTransfer?.files ?? []);
    if (files.length === 0) {
        return;
    }
    if (files.length > 1) {
        rejectFileSelection("Upload exactly one CSV file at a time.");
        return;
    }
    acceptFile(files[0]);
});

// Prevent the browser from navigating away when files are dropped outside the
// dropzone. The dropzone's own drop handler above performs the actual upload.
window.addEventListener("dragover", (event) => {
    if (hasDraggedFiles(event)) {
        event.preventDefault();
    }
});
window.addEventListener("drop", (event) => {
    if ((event.dataTransfer?.files?.length ?? 0) > 0) {
        event.preventDefault();
    }
});

elements.uploadForm.addEventListener("submit", handleAnalyze);
elements.headerResetButton.addEventListener("click", () => resetAudit());
elements.dashboardResetButton.addEventListener("click", () => resetAudit());
elements.downloadReportButton.addEventListener("click", handleDownloadReport);
elements.downloadJsonButton.addEventListener("click", handleDownloadJson);

updateControls();
