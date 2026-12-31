"""IQR screening for potential numerical anomalies.

Outliers are *review candidates*, not confirmed errors: unusual values can be
genuine. A numeric column is eligible only when M1 type inference confidently
finds it integer/decimal, its name does not look like an identifier, at least
10 finite numeric values remain after exclusions, and its IQR is greater than
zero. Quartiles use NumPy's linear interpolation method, with fences at
``Q1 - 1.5 * IQR`` and ``Q3 + 1.5 * IQR``; values exactly on a fence are not
outliers.

Input values are never modified. Row numbers in examples are 1-based data rows.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .identifiers import (
    is_identifier_name,
    looks_like_zero_padded_identifier_values,
)
from .missing import DEFAULT_MISSING_TOKENS, missing_mask
from .profiler import TYPE_DOMINANCE_THRESHOLD, classify_value, infer_column_type

MIN_NUMERIC_VALUES = 10
IQR_MULTIPLIER = 1.5
QUANTILE_METHOD = "linear"


def _percentage(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((count / total) * 100, 2)


def _parse_numeric(
    raw_value,
    accepted_types: set[str],
) -> tuple[str, float | None]:
    """Return (status, value) where status is valid/non_finite/non_numeric."""
    text = str(raw_value).strip()
    try:
        numeric_value = float(text)
    except (TypeError, ValueError, OverflowError):
        return "non_numeric", None

    if not math.isfinite(numeric_value):
        return "non_finite", None

    # Guard against converting identifiers, zero-padded codes, or values whose
    # type is inconsistent with the confidently inferred numeric column.
    if classify_value(raw_value) not in accepted_types:
        return "non_numeric", None

    return "valid", numeric_value


@dataclass(frozen=True)
class OutlierExample:
    """One limited example of a potential numerical anomaly."""

    row_number: int
    value: float
    raw_value: str

    def to_dict(self) -> dict[str, object]:
        return {
            "row_number": self.row_number,
            "value": self.value,
            "raw_value": self.raw_value,
        }


@dataclass(frozen=True)
class NumericColumnOutliers:
    """IQR results for one eligible numeric column."""

    column: str
    inferred_type: str
    type_confidence: float
    valid_numeric_count: int
    non_finite_excluded_count: int
    non_numeric_excluded_count: int
    lower_outlier_count: int
    upper_outlier_count: int
    outlier_count: int
    outlier_percentage: float
    q1: float
    q3: float
    iqr: float
    lower_fence: float
    upper_fence: float
    examples: tuple[OutlierExample, ...]
    examples_shown: int
    examples_truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "column": self.column,
            "inferred_type": self.inferred_type,
            "type_confidence": self.type_confidence,
            "valid_numeric_count": self.valid_numeric_count,
            "non_finite_excluded_count": self.non_finite_excluded_count,
            "non_numeric_excluded_count": self.non_numeric_excluded_count,
            "lower_outlier_count": self.lower_outlier_count,
            "upper_outlier_count": self.upper_outlier_count,
            "outlier_count": self.outlier_count,
            "outlier_percentage": self.outlier_percentage,
            "q1": self.q1,
            "q3": self.q3,
            "iqr": self.iqr,
            "lower_fence": self.lower_fence,
            "upper_fence": self.upper_fence,
            "examples_shown": self.examples_shown,
            "examples_truncated": self.examples_truncated,
            "examples": [example.to_dict() for example in self.examples],
        }


@dataclass(frozen=True)
class SkippedColumn:
    """A column excluded from IQR screening and the reason why."""

    column: str
    reason: str
    detail: str
    inferred_type: str
    valid_numeric_count: int
    non_finite_excluded_count: int
    non_numeric_excluded_count: int

    def to_dict(self) -> dict[str, object]:
        return {
            "column": self.column,
            "reason": self.reason,
            "detail": self.detail,
            "inferred_type": self.inferred_type,
            "valid_numeric_count": self.valid_numeric_count,
            "non_finite_excluded_count": self.non_finite_excluded_count,
            "non_numeric_excluded_count": self.non_numeric_excluded_count,
        }


@dataclass(frozen=True)
class OutlierSummary:
    """Dataset-level IQR screening results and exclusion report."""

    applicable: bool
    total_rows: int
    total_columns: int
    minimum_values_required: int
    iqr_multiplier: float
    quantile_method: str
    evaluated_column_count: int
    evaluated_numeric_cell_count: int
    outlier_cell_count: int
    outlier_percentage: float
    lower_outlier_count: int
    upper_outlier_count: int
    non_finite_excluded_count: int
    non_numeric_excluded_count: int
    skipped_column_count: int
    skipped_columns: tuple[SkippedColumn, ...]
    max_examples: int
    columns: tuple[NumericColumnOutliers, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "applicable": self.applicable,
            "total_rows": self.total_rows,
            "total_columns": self.total_columns,
            "minimum_values_required": self.minimum_values_required,
            "iqr_multiplier": self.iqr_multiplier,
            "quantile_method": self.quantile_method,
            "evaluated_column_count": self.evaluated_column_count,
            "evaluated_numeric_cell_count": self.evaluated_numeric_cell_count,
            "outlier_cell_count": self.outlier_cell_count,
            "outlier_percentage": self.outlier_percentage,
            "lower_outlier_count": self.lower_outlier_count,
            "upper_outlier_count": self.upper_outlier_count,
            "non_finite_excluded_count": self.non_finite_excluded_count,
            "non_numeric_excluded_count": self.non_numeric_excluded_count,
            "skipped_column_count": self.skipped_column_count,
            "skipped_columns": [column.to_dict() for column in self.skipped_columns],
            "max_examples": self.max_examples,
            "columns": [column.to_dict() for column in self.columns],
        }


def _skipped(
    *,
    name: str,
    reason: str,
    detail: str,
    inferred_type: str,
    valid_numeric_count: int = 0,
    non_finite_excluded_count: int = 0,
    non_numeric_excluded_count: int = 0,
) -> SkippedColumn:
    return SkippedColumn(
        column=name,
        reason=reason,
        detail=detail,
        inferred_type=inferred_type,
        valid_numeric_count=valid_numeric_count,
        non_finite_excluded_count=non_finite_excluded_count,
        non_numeric_excluded_count=non_numeric_excluded_count,
    )


def analyze_outliers(
    frame: pd.DataFrame,
    *,
    missing_tokens=DEFAULT_MISSING_TOKENS,
    dominance_threshold: float = TYPE_DOMINANCE_THRESHOLD,
    max_examples: int = 5,
) -> OutlierSummary:
    """Screen confidently numeric columns with the IQR rule.

    Counts always cover all records; ``examples`` are capped per evaluated
    column. When no column is eligible, ``applicable`` is False and the
    outlier percentage is ``0.0``.
    """
    if not 0 < dominance_threshold <= 1:
        raise ValueError("dominance_threshold must be greater than 0 and at most 1.")
    if max_examples < 0:
        raise ValueError("max_examples must be zero or greater.")

    token_tuple = tuple(missing_tokens)
    total_rows = len(frame)
    total_columns = frame.shape[1]
    evaluated_columns: list[NumericColumnOutliers] = []
    skipped_columns: list[SkippedColumn] = []

    evaluated_numeric_cell_count = 0
    outlier_cell_count = 0
    lower_outlier_total = 0
    upper_outlier_total = 0
    non_finite_total = 0
    non_numeric_total = 0

    for position in range(total_columns):
        name = str(frame.columns[position])
        series = frame.iloc[:, position]
        missing = missing_mask(series, token_tuple)
        inference = infer_column_type(
            series,
            missing_tokens=token_tuple,
            dominance_threshold=dominance_threshold,
        )
        inferred_type = inference.inferred_type

        if is_identifier_name(name):
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="identifier_column",
                    detail=(
                        "Column name looks like an identifier; IQR screening "
                        "is not meaningful for identifier values."
                    ),
                    inferred_type=inferred_type,
                )
            )
            continue

        if inferred_type == "empty":
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="empty_column",
                    detail="No non-missing values are available.",
                    inferred_type=inferred_type,
                )
            )
            continue

        if inference.uncertain:
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="uncertain_type",
                    detail=(
                        "No numeric type confidently dominates the column, "
                        "so it was not evaluated."
                    ),
                    inferred_type=inferred_type,
                )
            )
            continue

        if inferred_type not in {"integer", "decimal"}:
            if (
                inferred_type == "text"
                and looks_like_zero_padded_identifier_values(series, missing)
            ):
                skipped_columns.append(
                    _skipped(
                        name=name,
                        reason="identifier_like",
                        detail=(
                            "Values look like zero-padded identifiers rather "
                            "than measurements."
                        ),
                        inferred_type=inferred_type,
                    )
                )
            else:
                skipped_columns.append(
                    _skipped(
                        name=name,
                        reason="not_numeric",
                        detail=(
                            f"Inferred type is {inferred_type}, not an integer "
                            "or decimal measurement."
                        ),
                        inferred_type=inferred_type,
                    )
                )
            continue

        # Decimal values are still finite numbers inside an integer-dominant
        # column (for example a handful of 3.5 entries among whole numbers).
        # They belong in the IQR screen even though consistency reports their
        # type mismatch separately. Zero-padded identifiers classify as text
        # and are excluded as non-numeric here.
        accepted_types = {"integer", "decimal"}
        valid_values: list[tuple[int, float, str]] = []
        non_finite_excluded_count = 0
        non_numeric_excluded_count = 0

        for row_position, raw_value in enumerate(series.tolist()):
            if bool(missing.iloc[row_position]):
                continue
            status, numeric_value = _parse_numeric(raw_value, accepted_types)
            if status == "non_finite":
                non_finite_excluded_count += 1
            elif status == "non_numeric":
                non_numeric_excluded_count += 1
            else:
                valid_values.append(
                    (row_position + 1, float(numeric_value), str(raw_value))
                )

        non_finite_total += non_finite_excluded_count
        non_numeric_total += non_numeric_excluded_count
        valid_numeric_count = len(valid_values)

        if valid_numeric_count < MIN_NUMERIC_VALUES:
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="insufficient_numeric_values",
                    detail=(
                        f"{valid_numeric_count} finite numeric values found; "
                        f"at least {MIN_NUMERIC_VALUES} are required."
                    ),
                    inferred_type=inferred_type,
                    valid_numeric_count=valid_numeric_count,
                    non_finite_excluded_count=non_finite_excluded_count,
                    non_numeric_excluded_count=non_numeric_excluded_count,
                )
            )
            continue

        numeric_array = np.asarray(
            [value for _, value, _ in valid_values],
            dtype=float,
        )
        q1_raw, q3_raw = np.quantile(
            numeric_array,
            [0.25, 0.75],
            method=QUANTILE_METHOD,
        )
        q1 = float(q1_raw)
        q3 = float(q3_raw)
        iqr = q3 - q1

        if not all(math.isfinite(value) for value in (q1, q3, iqr)):
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="non_finite_statistics",
                    detail=(
                        "Quartiles or IQR overflowed the finite numeric range, "
                        "so no reliable fences could be computed."
                    ),
                    inferred_type=inferred_type,
                    valid_numeric_count=valid_numeric_count,
                    non_finite_excluded_count=non_finite_excluded_count,
                    non_numeric_excluded_count=non_numeric_excluded_count,
                )
            )
            continue

        if iqr <= 0:
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="zero_iqr",
                    detail=(
                        "IQR is zero (the middle 50% of values are identical), "
                        "so IQR fences are not meaningful."
                    ),
                    inferred_type=inferred_type,
                    valid_numeric_count=valid_numeric_count,
                    non_finite_excluded_count=non_finite_excluded_count,
                    non_numeric_excluded_count=non_numeric_excluded_count,
                )
            )
            continue

        lower_fence = q1 - IQR_MULTIPLIER * iqr
        upper_fence = q3 + IQR_MULTIPLIER * iqr
        if not all(math.isfinite(value) for value in (lower_fence, upper_fence)):
            skipped_columns.append(
                _skipped(
                    name=name,
                    reason="non_finite_statistics",
                    detail=(
                        "IQR fences overflowed the finite numeric range, so no "
                        "reliable outlier screen could be computed."
                    ),
                    inferred_type=inferred_type,
                    valid_numeric_count=valid_numeric_count,
                    non_finite_excluded_count=non_finite_excluded_count,
                    non_numeric_excluded_count=non_numeric_excluded_count,
                )
            )
            continue

        outliers = [
            (row_number, numeric_value, raw_value)
            for row_number, numeric_value, raw_value in valid_values
            if numeric_value < lower_fence or numeric_value > upper_fence
        ]
        lower_count = sum(
            1 for _, numeric_value, _ in outliers if numeric_value < lower_fence
        )
        upper_count = len(outliers) - lower_count
        examples = tuple(
            OutlierExample(
                row_number=row_number,
                value=numeric_value,
                raw_value=raw_value,
            )
            for row_number, numeric_value, raw_value in outliers[:max_examples]
        )

        outlier_count = len(outliers)
        evaluated_columns.append(
            NumericColumnOutliers(
                column=name,
                inferred_type=inferred_type,
                type_confidence=inference.confidence,
                valid_numeric_count=valid_numeric_count,
                non_finite_excluded_count=non_finite_excluded_count,
                non_numeric_excluded_count=non_numeric_excluded_count,
                lower_outlier_count=lower_count,
                upper_outlier_count=upper_count,
                outlier_count=outlier_count,
                outlier_percentage=_percentage(outlier_count, valid_numeric_count),
                q1=q1,
                q3=q3,
                iqr=iqr,
                lower_fence=lower_fence,
                upper_fence=upper_fence,
                examples=examples,
                examples_shown=len(examples),
                examples_truncated=outlier_count > len(examples),
            )
        )
        evaluated_numeric_cell_count += valid_numeric_count
        outlier_cell_count += outlier_count
        lower_outlier_total += lower_count
        upper_outlier_total += upper_count

    return OutlierSummary(
        applicable=evaluated_numeric_cell_count > 0,
        total_rows=total_rows,
        total_columns=total_columns,
        minimum_values_required=MIN_NUMERIC_VALUES,
        iqr_multiplier=IQR_MULTIPLIER,
        quantile_method=QUANTILE_METHOD,
        evaluated_column_count=len(evaluated_columns),
        evaluated_numeric_cell_count=evaluated_numeric_cell_count,
        outlier_cell_count=outlier_cell_count,
        outlier_percentage=_percentage(
            outlier_cell_count,
            evaluated_numeric_cell_count,
        ),
        lower_outlier_count=lower_outlier_total,
        upper_outlier_count=upper_outlier_total,
        non_finite_excluded_count=non_finite_total,
        non_numeric_excluded_count=non_numeric_total,
        skipped_column_count=len(skipped_columns),
        skipped_columns=tuple(skipped_columns),
        max_examples=max_examples,
        columns=tuple(evaluated_columns),
    )
