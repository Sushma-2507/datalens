/**
 * Lightweight preflight checks for the file picker.
 *
 * These checks mirror the published upload limits for quick feedback only.
 * The server always validates the upload again and remains the source of
 * truth for every ingestion error.
 */

import { formatFileSize } from "./format.mjs";

export const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024;

function byteLimit(options) {
    const candidate = options?.maxBytes;
    return Number.isFinite(candidate) && candidate > 0 ? candidate : MAX_FILE_SIZE_BYTES;
}

function formatLimit(bytes) {
    if (bytes >= 1024 * 1024) {
        const megabytes = bytes / (1024 * 1024);
        return `${Number.isInteger(megabytes) ? megabytes.toFixed(0) : megabytes.toFixed(1)} MB`;
    }
    if (bytes >= 1024) {
        const kilobytes = bytes / 1024;
        return `${Number.isInteger(kilobytes) ? kilobytes.toFixed(0) : kilobytes.toFixed(1)} KB`;
    }
    return `${bytes} bytes`;
}

export function validateSelectedFile(file, options = {}) {
    if (!file) {
        return { valid: false, message: "Choose a CSV file before starting the audit." };
    }

    const rawName = typeof file.name === "string" ? file.name.trim() : "";
    const baseName = rawName.replace(/^.*[\\/]/, "");

    if (!baseName) {
        return { valid: false, message: "Choose a CSV file before starting the audit." };
    }

    if (!baseName.toLowerCase().endsWith(".csv") || baseName.length <= 4) {
        return {
            valid: false,
            message: "Choose a file whose name ends in .csv. Other file types are not supported.",
        };
    }

    const size = file.size;
    if (Number.isFinite(size) && size <= 0) {
        return {
            valid: false,
            message: "This file is empty. Choose a CSV file with a header and at least one data row.",
        };
    }

    const maxBytes = byteLimit(options);
    if (Number.isFinite(size) && size > maxBytes) {
        return {
            valid: false,
            message:
                `This file is ${formatFileSize(size)}. CSV files must be ` +
                `${formatLimit(maxBytes)} or smaller.`,
        };
    }

    return { valid: true, message: "" };
}
