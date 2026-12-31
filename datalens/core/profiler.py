"""Dataset profiling: summary, preview, conservative type inference, missing stats.

Type inference is intentionally conservative. Each non-missing value is
classified independently as boolean, integer, decimal, date, or text. A type
is inferred only when it accounts for at least 80% of the non-missing values.
Otherwise the column is labelled ``mixed`` and marked uncertain for review.
Values with leading zeros (for example ``00123``) are treated as text so that
identifiers are never mistaken for numbers.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from .loader import LoadedDataset
from .missing import (
    DEFAULT_MISSING_TOKENS,
    MissingSummary,
    detect_missing,
    missing_mask,
)

TYPE_DOMINANCE_THRESHOLD = 0.8
TYPE_ORDER: tuple[str, ...] = ("boolean", "integer", "decimal", "date", "text")

_INTEGER_PATTERN = re.compile(r"^[+-]?\d+$")
_DECIMAL_PATTERN = re.compile(
    r"^[+-]?(?:(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)$"
)

# Shapes are checked before parsing so loose strptime behaviour (for example
# accepting a one-digit month for %m) does not widen the supported formats.
# Each shape maps to (strptime format, format family). Day-first/month-first
# shapes have two candidates; both matching means the date is ambiguous.
_DATE_SPECS: tuple[
    tuple[re.Pattern[str], tuple[tuple[str, str], ...]],
    ...,
] = (
    (
        re.compile(r"^\d{4}-\d{2}-\d{2}$"),
        (("%Y-%m-%d", "iso_dash"),),
    ),
    (
        re.compile(r"^\d{4}/\d{2}/\d{2}$"),
        (("%Y/%m/%d", "iso_slash"),),
    ),
    (
        re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$"),
        (("%d/%m/%Y", "slash_dmy"), ("%m/%d/%Y", "slash_mdy")),
    ),
    (
        re.compile(r"^\d{1,2}-\d{1,2}-\d{4}$"),
        (("%d-%m-%Y", "dash_dmy"), ("%m-%d-%Y", "dash_mdy")),
    ),
    (
        re.compile(r"^\d{1,2}\.\d{1,2}\.\d{4}$"),
        (("%d.%m.%Y", "dot_dmy"), ("%m.%d.%Y", "dot_mdy")),
    ),
)


@dataclass(frozen=True)
class DateFormatInfo:
    """Recognized date format family and whether day/month order is ambiguous."""

    family: str
    ambiguous: bool


def classify_date_format(value: str) -> DateFormatInfo | None:
    """Return the date format family, or None if the value is not a date.

    A value such as ``01/02/2024`` parses as both day-first and month-first.
    It is reported with an ``*_ambiguous`` family instead of guessing an order.
    """
    text = str(value).strip()
    for shape, candidates in _DATE_SPECS:
        if not shape.fullmatch(text):
            continue
        matched_families: list[str] = []
        for date_format, family in candidates:
            try:
                datetime.strptime(text, date_format)
            except ValueError:
                continue
            matched_families.append(family)
        if not matched_families:
            continue
        if len(matched_families) == 1:
            return DateFormatInfo(family=matched_families[0], ambiguous=False)
        separator = matched_families[0].split("_", 1)[0]
        return DateFormatInfo(family=f"{separator}_ambiguous", ambiguous=True)
    return None


def classify_value(value: str) -> str:
    """Classify one non-missing raw value into a conservative type."""
    text = str(value).strip()
    lowered = text.casefold()

    if lowered in {"true", "false"}:
        return "boolean"

    if _INTEGER_PATTERN.fullmatch(text):
        digits = text.lstrip("+-")
        # Zero-padded values are much more likely to be identifiers/codes.
        if len(digits) > 1 and digits.startswith("0"):
            return "text"
        return "integer"

    if _DECIMAL_PATTERN.fullmatch(text):
        return "decimal"

    if classify_date_format(text) is not None:
        return "date"

    return "text"


@dataclass(frozen=True)
class TypeInference:
    """Result of conservative type inference for one column."""

    inferred_type: str
    confidence: float
    uncertain: bool
    type_counts: dict[str, int]

    def to_dict(self) -> dict[str, object]:
        return {
            "inferred_type": self.inferred_type,
            "confidence": self.confidence,
            "uncertain": self.uncertain,
            "type_counts": dict(self.type_counts),
        }


def _infer_from_clean_values(
    values: pd.Series,
    *,
    dominance_threshold: float,
) -> TypeInference:
    counts = Counter(classify_value(value) for value in values)
    observed = sum(counts.values())
    type_counts = {label: int(counts.get(label, 0)) for label in TYPE_ORDER}

    if observed == 0:
        return TypeInference(
            inferred_type="empty",
            confidence=0.0,
            uncertain=False,
            type_counts=type_counts,
        )

    # TYPE_ORDER resolves ties deterministically; a tie can never meet the
    # threshold because the threshold is greater than 0.5.
    dominant_type = max(TYPE_ORDER, key=lambda label: type_counts[label])
    share = type_counts[dominant_type] / observed
    confidence = round(share, 3)

    if share >= dominance_threshold:
        return TypeInference(
            inferred_type=dominant_type,
            confidence=confidence,
            uncertain=False,
            type_counts=type_counts,
        )

    return TypeInference(
        inferred_type="mixed",
        confidence=confidence,
        uncertain=True,
        type_counts=type_counts,
    )


def infer_column_type(
    series: pd.Series,
    *,
    missing_tokens=DEFAULT_MISSING_TOKENS,
    dominance_threshold: float = TYPE_DOMINANCE_THRESHOLD,
) -> TypeInference:
    """Infer a column type without modifying raw values.

    ``confidence`` is the share of non-missing values matching the dominant
    type. If no type reaches ``dominance_threshold``, the inferred type is
    ``"mixed"`` and ``uncertain`` is True.
    """
    if not 0 < dominance_threshold <= 1:
        raise ValueError("dominance_threshold must be greater than 0 and at most 1.")

    mask = missing_mask(series, missing_tokens)
    return _infer_from_clean_values(
        series[~mask],
        dominance_threshold=dominance_threshold,
    )


@dataclass(frozen=True)
class ColumnProfile:
    """Summary information for one column."""

    name: str
    inferred_type: str
    type_confidence: float
    type_uncertain: bool
    type_counts: dict[str, int]
    missing_count: int
    missing_percentage: float

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "inferred_type": self.inferred_type,
            "type_confidence": self.type_confidence,
            "type_uncertain": self.type_uncertain,
            "type_counts": dict(self.type_counts),
            "missing_count": self.missing_count,
            "missing_percentage": self.missing_percentage,
        }


@dataclass(frozen=True)
class Preview:
    """A limited, JSON-friendly view of the first rows."""

    rows: tuple[tuple[str, ...], ...]
    rows_shown: int
    total_rows: int
    truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "rows": [list(row) for row in self.rows],
            "rows_shown": self.rows_shown,
            "total_rows": self.total_rows,
            "truncated": self.truncated,
        }


@dataclass(frozen=True)
class ProfileResult:
    """Structured, JSON-serializable dataset profile."""

    filename: str
    encoding: str
    row_count: int
    column_count: int
    column_names: tuple[str, ...]
    columns: tuple[ColumnProfile, ...]
    preview: Preview
    missing: MissingSummary

    def to_dict(self) -> dict[str, object]:
        return {
            "dataset": {
                "filename": self.filename,
                "encoding": self.encoding,
                "row_count": self.row_count,
                "column_count": self.column_count,
                "column_names": list(self.column_names),
            },
            "columns": [column.to_dict() for column in self.columns],
            "preview": self.preview.to_dict(),
            "missing": self.missing.to_dict(),
        }


def build_profile(
    dataset: LoadedDataset,
    *,
    preview_rows: int = 10,
    missing_tokens=DEFAULT_MISSING_TOKENS,
) -> ProfileResult:
    """Build the M1 dataset summary from a LoadedDataset."""
    if preview_rows < 0:
        raise ValueError("preview_rows must be zero or greater.")

    frame = dataset.frame
    token_tuple = tuple(missing_tokens)
    row_count = len(frame)
    column_count = frame.shape[1]
    column_names = tuple(str(name) for name in frame.columns)

    missing = detect_missing(frame, tokens=token_tuple)
    if len(missing.columns) != column_count:
        raise ValueError("Missing-value summary does not match the dataset columns.")

    columns: list[ColumnProfile] = []
    for position, name in enumerate(column_names):
        series = frame.iloc[:, position]
        inference = infer_column_type(series, missing_tokens=token_tuple)
        missing_stats = missing.columns[position]
        columns.append(
            ColumnProfile(
                name=name,
                inferred_type=inference.inferred_type,
                type_confidence=inference.confidence,
                type_uncertain=inference.uncertain,
                type_counts=inference.type_counts,
                missing_count=missing_stats.missing_count,
                missing_percentage=missing_stats.missing_percentage,
            )
        )

    preview_data = tuple(
        tuple(str(cell) for cell in row)
        for row in frame.head(preview_rows).itertuples(index=False, name=None)
    )
    preview = Preview(
        rows=preview_data,
        rows_shown=len(preview_data),
        total_rows=row_count,
        truncated=row_count > preview_rows,
    )

    return ProfileResult(
        filename=dataset.filename,
        encoding=dataset.encoding,
        row_count=row_count,
        column_count=column_count,
        column_names=column_names,
        columns=tuple(columns),
        preview=preview,
        missing=missing,
    )
