import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
    AuditApiError,
    isValidAuditPayload,
    requestAudit,
} from "../../datalens/static/js/api.mjs";

const fixturesDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");
const cleanFixture = JSON.parse(readFileSync(path.join(fixturesDir, "clean.json"), "utf8"));

function csvFile(name = "clean.csv") {
    return new File(["id,amount\n001,1\n"], name, { type: "text/csv" });
}

function jsonResponse(payload, { ok = true, status = 200 } = {}) {
    return {
        ok,
        status,
        async json() {
            return payload;
        },
    };
}

test("payload guard accepts the real API shape and rejects incomplete or non-object values", () => {
    assert.equal(isValidAuditPayload(cleanFixture), true);
    for (const value of [null, undefined, [], "text", 42]) {
        assert.equal(isValidAuditPayload(value), false);
    }

    for (const key of [
        "dataset",
        "profile",
        "missing",
        "duplicates",
        "consistency",
        "outliers",
        "score",
        "recommendations",
    ]) {
        const clone = structuredClone(cleanFixture);
        delete clone[key];
        assert.equal(isValidAuditPayload(clone), false, `missing ${key} should fail`);
    }

    const badScore = structuredClone(cleanFixture);
    badScore.score.categories = {};
    assert.equal(isValidAuditPayload(badScore), false);

    const badPreview = structuredClone(cleanFixture);
    badPreview.profile.preview.rows = null;
    assert.equal(isValidAuditPayload(badPreview), false);
});

test("requestAudit sends one CSV in the existing file field and returns the API result", async () => {
    const calls = [];
    const file = csvFile("my data.csv");
    const result = await requestAudit(file, {
        fetchImpl: async (url, options) => {
            calls.push({ url, options });
            return jsonResponse(cleanFixture);
        },
    });

    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/audit");
    assert.equal(calls[0].options.method, "POST");
    assert.equal(calls[0].options.headers.Accept, "application/json");
    assert.equal(calls[0].options.body instanceof FormData, true);
    const uploaded = calls[0].options.body.get("file");
    assert.equal(uploaded.name, "my data.csv");
    assert.equal(await uploaded.text(), "id,amount\n001,1\n");
    assert.equal(result, cleanFixture);
});

test("structured API error envelopes become AuditApiError with their message and code", async () => {
    await assert.rejects(
        () =>
            requestAudit(csvFile("bad.txt"), {
                fetchImpl: async () =>
                    jsonResponse(
                        {
                            error: {
                                code: "invalid_extension",
                                message: "File name must end in .csv.",
                                details: {},
                            },
                        },
                        { ok: false, status: 400 },
                    ),
            }),
        (error) => {
            assert.equal(error instanceof AuditApiError, true);
            assert.equal(error.name, "AuditApiError");
            assert.equal(error.code, "invalid_extension");
            assert.equal(error.status, 400);
            assert.equal(error.message, "File name must end in .csv.");
            return true;
        },
    );
});

test("non-JSON and malformed error responses use safe fallback messages", async () => {
    const htmlError = {
        ok: false,
        status: 500,
        async json() {
            throw new SyntaxError("Unexpected token < in HTML");
        },
    };
    await assert.rejects(
        () => requestAudit(csvFile(), { fetchImpl: async () => htmlError }),
        (error) => {
            assert.equal(error instanceof AuditApiError, true);
            assert.equal(error.code, "http_error");
            assert.equal(error.status, 500);
            assert.match(error.message, /could not complete the audit/i);
            assert.doesNotMatch(error.message, /Unexpected token|SyntaxError/);
            return true;
        },
    );

    const tooLarge = {
        ok: false,
        status: 413,
        async json() {
            throw new Error("not json");
        },
    };
    await assert.rejects(
        () => requestAudit(csvFile(), { fetchImpl: async () => tooLarge }),
        (error) => {
            assert.equal(error.code, "http_error");
            assert.match(error.message, /5 MB or smaller/);
            return true;
        },
    );

    const envelopeWithoutMessage = jsonResponse(
        { error: { code: "bad_request", message: "  ", details: {} } },
        { ok: false, status: 400 },
    );
    await assert.rejects(
        () => requestAudit(csvFile(), { fetchImpl: async () => envelopeWithoutMessage }),
        (error) => {
            assert.equal(error.code, "bad_request");
            assert.match(error.message, /HTTP 400/);
            return true;
        },
    );
});

test("network failures and malformed success payloads are reported safely", async () => {
    await assert.rejects(
        () =>
            requestAudit(csvFile(), {
                fetchImpl: async () => {
                    throw new TypeError("Failed to fetch secret internal address");
                },
            }),
        (error) => {
            assert.equal(error instanceof AuditApiError, true);
            assert.equal(error.code, "network_error");
            assert.match(error.message, /Could not reach the server/);
            assert.doesNotMatch(error.message, /secret|TypeError/);
            return true;
        },
    );

    const abort = new Error("aborted");
    abort.name = "AbortError";
    await assert.rejects(
        () =>
            requestAudit(csvFile(), {
                fetchImpl: async () => {
                    throw abort;
                },
            }),
        (error) => error === abort,
    );

    await assert.rejects(
        () => requestAudit(csvFile(), { fetchImpl: async () => jsonResponse({ ok: true }) }),
        (error) => {
            assert.equal(error.code, "invalid_response");
            assert.match(error.message, /unexpected response/);
            return true;
        },
    );

    await assert.rejects(
        () =>
            requestAudit(csvFile(), {
                fetchImpl: async () => ({
                    ok: true,
                    status: 200,
                    async json() {
                        return null;
                    },
                }),
            }),
        (error) => error.code === "invalid_response",
    );

    await assert.rejects(
        () => requestAudit(csvFile(), { fetchImpl: null }),
        (error) => error.code === "unknown_error",
    );
});
