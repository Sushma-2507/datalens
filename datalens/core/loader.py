"""In-memory CSV validation and loading.

This module reads bytes supplied by the caller and never writes uploaded data
to disk. Every cell is kept as its original string value, so identifiers such
as ``00123`` are not converted to numbers.
"""

from __future__ import annotations

import codecs
import csv
import io
from dataclasses import dataclass

import pandas as pd

from config import Config

from .errors import DatasetValidationError

_UTF8_BOM = codecs.BOM_UTF8


@dataclass(frozen=True)
class LoadedDataset:
    """A validated CSV held in memory.

    The DataFrame contains only raw strings (dtype ``object``). Type inference
    is a separate profiling step and never changes these values.
    """

    filename: str
    encoding: str
    frame: pd.DataFrame

    @property
    def row_count(self) -> int:
        return len(self.frame)

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(str(name) for name in self.frame.columns)


def _format_bytes(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.2f} MB"
    if size >= 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size} bytes"


def _validated_filename(filename: str | None) -> str:
    """Check the name and return a display-only base name."""
    if not isinstance(filename, str) or not filename.strip():
        raise DatasetValidationError(
            "invalid_filename",
            "No file name was provided. Choose a .csv file to upload.",
        )

    # Treat both slash styles as path separators so this also works when a
    # browser or Windows client sends a path rather than just a base name.
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name:
        raise DatasetValidationError(
            "invalid_filename",
            "No file name was provided. Choose a .csv file to upload.",
        )
    if not name.lower().endswith(".csv") or name.lower() == ".csv":
        raise DatasetValidationError(
            "invalid_extension",
            "Only .csv files are supported. Choose a file whose name ends in .csv.",
            details={"filename": name},
        )
    return name


def _decode_csv_bytes(data: bytes) -> tuple[str, str]:
    """Decode UTF-8 (with optional BOM) or fall back to strict cp1252."""
    if b"\x00" in data:
        raise DatasetValidationError(
            "unsupported_encoding",
            "The file contains NUL bytes and does not look like a supported "
            "text CSV. Save it as UTF-8 or Windows-1252 (cp1252).",
        )

    if data.startswith(_UTF8_BOM):
        try:
            return data.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeDecodeError as exc:
            raise DatasetValidationError(
                "unsupported_encoding",
                "The file has a UTF-8 byte-order mark but contains invalid "
                "UTF-8 data. Re-save it as UTF-8 or Windows-1252 (cp1252).",
            ) from exc

    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError as utf8_error:
        try:
            # cp1252 is a common Excel export encoding. It is strict, so
            # undefined byte values still produce a clear validation error.
            return data.decode("cp1252"), "cp1252"
        except UnicodeDecodeError as cp1252_error:
            raise DatasetValidationError(
                "unsupported_encoding",
                "The file could not be decoded as UTF-8 or Windows-1252 "
                "(cp1252). Re-save it using one of those encodings.",
            ) from cp1252_error


def _validated_headers(
    headers: list[str],
    *,
    max_columns: int,
) -> list[str]:
    """Validate the raw header row before any normalization or renaming."""
    if not headers:
        raise DatasetValidationError(
            "empty_header",
            "The header row is blank. The first row must contain column names.",
        )

    if len(headers) > max_columns:
        raise DatasetValidationError(
            "too_many_columns",
            f"The file has {len(headers)} columns, but the limit is "
            f"{max_columns}.",
            details={"column_count": len(headers), "max_columns": max_columns},
        )

    empty_positions = [
        position
        for position, header in enumerate(headers, start=1)
        if not header.strip()
    ]
    if empty_positions:
        positions = ", ".join(str(position) for position in empty_positions)
        raise DatasetValidationError(
            "empty_header",
            f"Column header is empty at column {positions}. "
            "Give every column a non-empty name.",
            details={"positions": empty_positions},
        )

    first_positions: dict[str, int] = {}
    duplicates: list[dict[str, object]] = []
    for position, header in enumerate(headers, start=1):
        # Ignore surrounding whitespace only for detecting collisions. The
        # original header text is kept as the column label.
        key = header.strip()
        if key in first_positions:
            duplicates.append(
                {
                    "name": key,
                    "first_position": first_positions[key],
                    "duplicate_position": position,
                }
            )
        else:
            first_positions[key] = position

    if duplicates:
        first = duplicates[0]
        raise DatasetValidationError(
            "duplicate_header",
            f"Duplicate column header {first['name']!r} at columns "
            f"{first['first_position']} and {first['duplicate_position']}. "
            "Rename each column uniquely.",
            details={"duplicates": duplicates},
        )

    return headers


def _parse_csv_text(
    text: str,
    *,
    max_rows: int,
    max_columns: int,
) -> tuple[list[str], list[list[str]]]:
    """Parse comma-separated text with strict, raw-value-preserving rules."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)

    try:
        headers = next(reader)
    except StopIteration as exc:
        raise DatasetValidationError(
            "empty_file",
            "The file is empty. Upload a CSV with a header row and data rows.",
        ) from exc
    except csv.Error as exc:
        raise DatasetValidationError(
            "malformed_csv",
            f"The CSV header is malformed near line {reader.line_num}: {exc}.",
            details={"line_number": reader.line_num},
        ) from exc

    headers = _validated_headers(headers, max_columns=max_columns)
    expected_fields = len(headers)
    data_rows: list[list[str]] = []
    row_number = 0

    while True:
        try:
            row = next(reader)
        except StopIteration:
            break
        except csv.Error as exc:
            raise DatasetValidationError(
                "malformed_csv",
                f"The CSV is malformed near line {reader.line_num}: {exc}.",
                details={"line_number": reader.line_num},
            ) from exc

        # A completely blank physical line is not a data record. Rows such as
        # ",," still contain fields and are validated normally below.
        if not row:
            continue

        row_number += 1
        if len(row) != expected_fields:
            raise DatasetValidationError(
                "malformed_csv",
                f"CSV record {row_number} near line {reader.line_num} has "
                f"{len(row)} fields, but the header defines {expected_fields}.",
                details={
                    "row_number": row_number,
                    "line_number": reader.line_num,
                    "expected_fields": expected_fields,
                    "actual_fields": len(row),
                },
            )

        if row_number > max_rows:
            raise DatasetValidationError(
                "too_many_rows",
                f"The file has more than {max_rows:,} data rows, which is the limit.",
                details={"max_rows": max_rows, "row_number": row_number},
            )

        data_rows.append(row)

    if not data_rows:
        raise DatasetValidationError(
            "no_data_rows",
            "The file has a header row but no data rows. Add at least one data row.",
        )

    return headers, data_rows


def load_csv(
    data: bytes,
    filename: str | None,
    *,
    max_bytes: int = Config.MAX_FILE_SIZE_BYTES,
    max_rows: int = Config.MAX_ROWS,
    max_columns: int = Config.MAX_COLUMNS,
) -> LoadedDataset:
    """Validate and load CSV bytes into a raw-string DataFrame.

    Validation order: file name/extension, byte size, emptiness, encoding,
    header shape, record shape, row/column limits, and presence of data.

    Raises:
        DatasetValidationError: with a stable ``code`` and user-safe message.
    """
    display_name = _validated_filename(filename)

    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("CSV data must be supplied as bytes.")
    raw = bytes(data)

    if len(raw) > max_bytes:
        raise DatasetValidationError(
            "file_too_large",
            f"The file is {_format_bytes(len(raw))}, which exceeds the "
            f"{_format_bytes(max_bytes)} limit.",
            details={"size_bytes": len(raw), "max_bytes": max_bytes},
        )
    if not raw:
        raise DatasetValidationError(
            "empty_file",
            "The file is empty. Upload a CSV with a header row and data rows.",
        )

    text, encoding = _decode_csv_bytes(raw)
    if not text.strip():
        raise DatasetValidationError(
            "empty_file",
            "The file is empty. Upload a CSV with a header row and data rows.",
        )

    headers, data_rows = _parse_csv_text(
        text,
        max_rows=max_rows,
        max_columns=max_columns,
    )

    # dtype=object keeps each parsed value as a plain string. We deliberately
    # do not pass the data through pandas' numeric or missing-value inference.
    frame = pd.DataFrame(data_rows, columns=headers, dtype=object)
    return LoadedDataset(filename=display_name, encoding=encoding, frame=frame)
