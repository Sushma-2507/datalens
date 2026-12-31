import test from "node:test";
import assert from "node:assert/strict";

import {
    MAX_FILE_SIZE_BYTES,
    validateSelectedFile,
} from "../../datalens/static/js/validation.mjs";

test("accepts a non-empty CSV under the default limit", () => {
    assert.deepEqual(validateSelectedFile({ name: "sales.csv", size: 1024 }), {
        valid: true,
        message: "",
    });
    assert.deepEqual(validateSelectedFile({ name: "SALES.CSV", size: 10 }), {
        valid: true,
        message: "",
    });
    assert.deepEqual(validateSelectedFile({ name: "folder/report.csv", size: 10 }), {
        valid: true,
        message: "",
    });
});

test("rejects missing files, non-CSV names, empty files, and oversize files", () => {
    assert.equal(validateSelectedFile(null).valid, false);
    assert.match(validateSelectedFile(undefined).message, /Choose a CSV file/);

    for (const name of ["data.txt", "data.csv.txt", ".csv", "folder/.csv"]) {
        const result = validateSelectedFile({ name, size: 10 });
        assert.equal(result.valid, false, `expected ${JSON.stringify(name)} to be rejected`);
        assert.match(result.message, /ends in \.csv/);
    }
    assert.match(validateSelectedFile({ name: "   ", size: 10 }).message, /Choose a CSV file/);

    const empty = validateSelectedFile({ name: "empty.csv", size: 0 });
    assert.equal(empty.valid, false);
    assert.match(empty.message, /file is empty/);

    const tooLarge = validateSelectedFile({
        name: "large.csv",
        size: MAX_FILE_SIZE_BYTES + 1,
    });
    assert.equal(tooLarge.valid, false);
    assert.match(tooLarge.message, /5 MB or smaller/);
    assert.match(tooLarge.message, /This file is 5\.00 MB\./);
});

test("uses a configured byte limit when provided", () => {
    const custom = validateSelectedFile(
        { name: "custom.csv", size: 2049 },
        { maxBytes: 2048 },
    );
    assert.equal(custom.valid, false);
    assert.match(custom.message, /This file is 2\.0 KB\. CSV files must be 2 KB or smaller\./);

    assert.equal(
        validateSelectedFile({ name: "custom.csv", size: 2048 }, { maxBytes: 2048 }).valid,
        true,
    );
    assert.equal(
        validateSelectedFile(
            { name: "x.csv", size: MAX_FILE_SIZE_BYTES + 1 },
            { maxBytes: -1 },
        ).valid,
        false,
    );
});
