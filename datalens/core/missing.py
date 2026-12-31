"""Missing-value detection on raw string cells.

Default missing tokens are compared after trimming surrounding whitespace and
case-folding. Detection is read-only: raw cells are never replaced.

Limitations:
    Token matching cannot understand context. A legitimate value such as the
    name "None", the code "NA", or a lone "-" will be counted as missing when
    it matches a token. Callers can pass a custom ``missing_tokens`` tuple to
    analyse datasets that use these strings as real values.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd

# The empty string covers empty fields and whitespace-only fields because
# matching trims whitespace first. Keep this list documented in the README.
DEFAULT_MISSING_TOKENS: tuple[str, ...] = (
    "",
    "NA",
    "N/A",
    "NaN",
    "NULL",
    "None",
    "nil",
    "missing",
    "?",
    "-",
)


def _percentage(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((count / total) * 100, 2)


def missing_mask(
    series: pd.Series,
    tokens: Iterable[str] = DEFAULT_MISSING_TOKENS,
) -> pd.Series:
    """Return a boolean Series marking cells that match a missing token.

    The input Series is not modified. True pandas missing values (such as
    ``NaN``) are also treated as missing for defensive use outside the loader.
    """
    token_set = {str(token).strip().casefold() for token in tokens}
    normalized = series.astype("string").str.strip().str.casefold()
    mask = normalized.isna() | normalized.isin(token_set)
    return mask.fillna(False).astype(bool)


@dataclass(frozen=True)
class MissingColumnStats:
    """Missing-value counts for one column."""

    column: str
    missing_count: int
    missing_percentage: float

    def to_dict(self) -> dict[str, object]:
        return {
            "column": self.column,
            "missing_count": self.missing_count,
            "missing_percentage": self.missing_percentage,
        }


@dataclass(frozen=True)
class MissingSummary:
    """Missing-value totals and per-column statistics."""

    tokens: tuple[str, ...]
    total_missing: int
    total_cells: int
    overall_percentage: float
    columns: tuple[MissingColumnStats, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "tokens": list(self.tokens),
            "total_missing": self.total_missing,
            "total_cells": self.total_cells,
            "overall_percentage": self.overall_percentage,
            "columns": [column.to_dict() for column in self.columns],
        }


def detect_missing(
    frame: pd.DataFrame,
    *,
    tokens: Iterable[str] = DEFAULT_MISSING_TOKENS,
) -> MissingSummary:
    """Count missing values overall and for each column.

    Percentages are rounded to two decimal places. An empty DataFrame (zero
    rows or zero cells) returns zero counts and ``0.0`` percentages rather
    than dividing by zero.
    """
    token_tuple = tuple(tokens)
    row_count = len(frame)
    column_count = frame.shape[1]
    total_cells = row_count * column_count

    columns: list[MissingColumnStats] = []
    total_missing = 0

    for position in range(column_count):
        name = str(frame.columns[position])
        count = int(missing_mask(frame.iloc[:, position], token_tuple).sum())
        total_missing += count
        columns.append(
            MissingColumnStats(
                column=name,
                missing_count=count,
                missing_percentage=_percentage(count, row_count),
            )
        )

    return MissingSummary(
        tokens=token_tuple,
        total_missing=total_missing,
        total_cells=total_cells,
        overall_percentage=_percentage(total_missing, total_cells),
        columns=tuple(columns),
    )
