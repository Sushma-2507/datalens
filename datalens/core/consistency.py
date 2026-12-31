"""Conservative type and date-format consistency checks.

Each column is evaluated only when M1 type inference found a confident
dominant type (at least 80% of non-missing values by default). Columns with no
clear dominant type are listed separately as uncertain and contribute no
inconsistent cells. Missing cells are excluded using M1 missing-value rules.

Inconsistencies are review flags, not confirmed data-entry errors. In
particular:

- Zero-padded identifiers and other identifier-like text are never forced into
  a numeric type. A zero-padded value inside a numeric-dominant column is
  treated as identifier-like ambiguity and is not counted as an inconsistency.
- Integer values are compatible with a decimal-dominant column.
- A date is flagged for format only when a different *unambiguous* date family
  covers at least 80% of the unambiguous dates and the date itself is not
  ambiguous (for example ``01/02/2024``). A tie never produces a dominant
  format, even with a custom lower threshold.
- Each cell is counted at most once: it is either a type mismatch or a date
  format mismatch, never both.

Row numbers in examples are 1-based data rows (row 1 is the first row after the
header).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import pandas as pd

from .identifiers import is_zero_padded_integer_text
from .missing import DEFAULT_MISSING_TOKENS, missing_mask
from .profiler import (
    TYPE_DOMINANCE_THRESHOLD,
    DateFormatInfo,
    classify_date_format,
    classify_value,
    infer_column_type,
)

DATE_FORMAT_DOMINANCE_THRESHOLD = 0.8
CONSISTENCY_EXAMPLE_VALUE_MAX_LENGTH = 80


def _percentage(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((count / total) * 100, 2)


def _truncate_example(value: str, max_length: int) -> tuple[str, bool]:
    if len(value) <= max_length:
        return value, False
    return value[:max_length] + "...", True


@dataclass(frozen=True)
class UncertainColumn:
    """A column whose type inference did not produce a confident dominant type."""

    column: str
    inferred_type: str
    confidence: float
    type_counts: dict[str, int]
    non_missing_count: int
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "column": self.column,
            "inferred_type": self.inferred_type,
            "confidence": self.confidence,
            "type_counts": dict(self.type_counts),
            "non_missing_count": self.non_missing_count,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ConsistencyExample:
    """A limited example of one inconsistent cell."""

    row_number: int
    value: str
    value_truncated: bool
    reason: str
    observed_type: str | None = None
    date_format_family: str | None = None

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "row_number": self.row_number,
            "value": self.value,
            "value_truncated": self.value_truncated,
            "reason": self.reason,
        }
        if self.observed_type is not None:
            payload["observed_type"] = self.observed_type
        if self.date_format_family is not None:
            payload["date_format_family"] = self.date_format_family
        return payload


@dataclass(frozen=True)
class ConsistencyColumnResult:
    """Consistency statistics for one confidently typed, non-empty column."""

    column: str
    inferred_type: str
    type_confidence: float
    evaluated_value_count: int
    inconsistent_cell_count: int
    inconsistent_percentage: float
    type_inconsistent_count: int
    format_inconsistent_count: int
    dominant_date_format: str | None
    format_confidence: float | None
    format_uncertain: bool
    ambiguous_date_count: int
    date_format_counts: dict[str, int]
    examples: tuple[ConsistencyExample, ...]
    examples_shown: int
    examples_truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "column": self.column,
            "inferred_type": self.inferred_type,
            "type_confidence": self.type_confidence,
            "evaluated_value_count": self.evaluated_value_count,
            "inconsistent_cell_count": self.inconsistent_cell_count,
            "inconsistent_percentage": self.inconsistent_percentage,
            "type_inconsistent_count": self.type_inconsistent_count,
            "format_inconsistent_count": self.format_inconsistent_count,
            "dominant_date_format": self.dominant_date_format,
            "format_confidence": self.format_confidence,
            "format_uncertain": self.format_uncertain,
            "ambiguous_date_count": self.ambiguous_date_count,
            "date_format_counts": dict(self.date_format_counts),
            "examples_shown": self.examples_shown,
            "examples_truncated": self.examples_truncated,
            "examples": [example.to_dict() for example in self.examples],
        }


@dataclass(frozen=True)
class ConsistencySummary:
    """Dataset-level consistency counts and per-column details."""

    applicable: bool
    total_rows: int
    total_columns: int
    evaluated_column_count: int
    evaluated_cell_count: int
    inconsistent_cell_count: int
    inconsistent_percentage: float
    type_inconsistent_cell_count: int
    format_inconsistent_cell_count: int
    uncertain_column_count: int
    uncertain_columns: tuple[UncertainColumn, ...]
    empty_columns: tuple[str, ...]
    max_examples_per_column: int
    date_format_dominance_threshold: float
    columns: tuple[ConsistencyColumnResult, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "applicable": self.applicable,
            "total_rows": self.total_rows,
            "total_columns": self.total_columns,
            "evaluated_column_count": self.evaluated_column_count,
            "evaluated_cell_count": self.evaluated_cell_count,
            "inconsistent_cell_count": self.inconsistent_cell_count,
            "inconsistent_percentage": self.inconsistent_percentage,
            "type_inconsistent_cell_count": self.type_inconsistent_cell_count,
            "format_inconsistent_cell_count": self.format_inconsistent_cell_count,
            "uncertain_column_count": self.uncertain_column_count,
            "uncertain_columns": [
                column.to_dict() for column in self.uncertain_columns
            ],
            "empty_columns": list(self.empty_columns),
            "max_examples_per_column": self.max_examples_per_column,
            "date_format_dominance_threshold": (
                self.date_format_dominance_threshold
            ),
            "columns": [column.to_dict() for column in self.columns],
        }


def _dominant_format_family(
    format_counts: Counter[str],
    threshold: float,
) -> tuple[str | None, float | None, bool]:
    """Return (dominant family, confidence, uncertain) for unambiguous dates."""
    unambiguous = {
        family: count
        for family, count in format_counts.items()
        if not family.endswith("_ambiguous")
    }
    total = sum(unambiguous.values())
    if total == 0:
        return None, None, True

    highest_count = max(unambiguous.values())
    tied_families = sorted(
        family
        for family, count in unambiguous.items()
        if count == highest_count
    )
    confidence = round(highest_count / total, 3)
    # A tie is never a dominant family, even if a custom threshold is lowered
    # to 0.5 or below. Otherwise alphabetical ordering would silently pick one.
    if len(tied_families) == 1 and confidence >= threshold:
        return tied_families[0], confidence, False
    return None, confidence, True


def _is_type_consistent(inferred_type: str, observed_type: str) -> bool:
    if inferred_type == "decimal":
        # Whole numbers are valid values in a decimal-dominant column.
        return observed_type in {"integer", "decimal"}
    return observed_type == inferred_type


def analyze_consistency(
    frame: pd.DataFrame,
    *,
    missing_tokens=DEFAULT_MISSING_TOKENS,
    dominance_threshold: float = TYPE_DOMINANCE_THRESHOLD,
    date_format_dominance_threshold: float = DATE_FORMAT_DOMINANCE_THRESHOLD,
    max_examples_per_column: int = 5,
    example_value_max_length: int = CONSISTENCY_EXAMPLE_VALUE_MAX_LENGTH,
) -> ConsistencySummary:
    """Analyse type and date-format consistency without modifying ``frame``.

    Counts in the returned summary are complete; examples are capped per
    evaluated column. When no non-missing values are eligible for evaluation,
    ``applicable`` is False and percentages are ``0.0``.
    """
    if not 0 < dominance_threshold <= 1:
        raise ValueError("dominance_threshold must be greater than 0 and at most 1.")
    if not 0 < date_format_dominance_threshold <= 1:
        raise ValueError(
            "date_format_dominance_threshold must be greater than 0 and at most 1."
        )
    if max_examples_per_column < 0:
        raise ValueError("max_examples_per_column must be zero or greater.")
    if example_value_max_length < 1:
        raise ValueError("example_value_max_length must be at least 1.")

    token_tuple = tuple(missing_tokens)
    total_rows = len(frame)
    total_columns = frame.shape[1]
    evaluated_rows: list[ConsistencyColumnResult] = []
    uncertain_columns: list[UncertainColumn] = []
    empty_columns: list[str] = []

    for position in range(total_columns):
        name = str(frame.columns[position])
        series = frame.iloc[:, position]
        missing = missing_mask(series, token_tuple)
        non_missing_count = int((~missing).sum())
        inference = infer_column_type(
            series,
            missing_tokens=token_tuple,
            dominance_threshold=dominance_threshold,
        )

        if inference.uncertain:
            uncertain_columns.append(
                UncertainColumn(
                    column=name,
                    inferred_type=inference.inferred_type,
                    confidence=inference.confidence,
                    type_counts=dict(inference.type_counts),
                    non_missing_count=non_missing_count,
                    reason="no_clear_dominant_type",
                )
            )
            continue

        if inference.inferred_type == "empty":
            empty_columns.append(name)
            continue

        type_mismatches: list[tuple[int, str, str]] = []
        format_counts: Counter[str] = Counter()
        date_cells: list[tuple[int, str, DateFormatInfo]] = []
        ambiguous_date_count = 0

        for row_position, raw_value in enumerate(series.tolist()):
            if bool(missing.iloc[row_position]):
                continue

            raw_text = str(raw_value)
            observed_type = classify_value(raw_value)
            row_number = row_position + 1

            if not _is_type_consistent(inference.inferred_type, observed_type):
                # A zero-padded integer (for example ``00123``) inside a
                # numeric-dominant column is identifier-like ambiguity, not a
                # confirmed inconsistency. Only numeric-dominant columns get
                # this exemption; other confident types still flag the cell.
                if (
                    inference.inferred_type in {"integer", "decimal"}
                    and is_zero_padded_integer_text(raw_value)
                ):
                    continue
                type_mismatches.append((row_number, raw_text, observed_type))
                continue

            if inference.inferred_type == "date":
                date_info = classify_date_format(raw_value)
                if date_info is None:  # Defensive: date classification says date.
                    continue
                date_cells.append((row_number, raw_text, date_info))
                format_counts[date_info.family] += 1
                if date_info.ambiguous:
                    ambiguous_date_count += 1

        dominant_date_format: str | None = None
        format_confidence: float | None = None
        format_uncertain = False
        format_mismatches: list[tuple[int, str, str]] = []

        if inference.inferred_type == "date":
            (
                dominant_date_format,
                format_confidence,
                format_uncertain,
            ) = _dominant_format_family(
                format_counts,
                date_format_dominance_threshold,
            )
            if dominant_date_format is not None:
                for row_number, raw_text, date_info in date_cells:
                    if date_info.ambiguous:
                        continue
                    if date_info.family != dominant_date_format:
                        format_mismatches.append(
                            (row_number, raw_text, date_info.family)
                        )

        # Both lists are disjoint because format checks run only on cells that
        # matched the dominant type. Sorting restores row order for examples.
        example_candidates: list[tuple[int, str, str, str | None, str | None]] = []
        for row_number, raw_text, observed_type in type_mismatches:
            example_candidates.append(
                (row_number, raw_text, "type_mismatch", observed_type, None)
            )
        for row_number, raw_text, family in format_mismatches:
            example_candidates.append(
                (row_number, raw_text, "date_format_mismatch", None, family)
            )
        example_candidates.sort(key=lambda item: item[0])

        examples: list[ConsistencyExample] = []
        for row_number, raw_text, reason, observed_type, family in (
            example_candidates[:max_examples_per_column]
        ):
            display_value, was_truncated = _truncate_example(
                raw_text,
                example_value_max_length,
            )
            examples.append(
                ConsistencyExample(
                    row_number=row_number,
                    value=display_value,
                    value_truncated=was_truncated,
                    reason=reason,
                    observed_type=observed_type,
                    date_format_family=family,
                )
            )

        type_inconsistent_count = len(type_mismatches)
        format_inconsistent_count = len(format_mismatches)
        inconsistent_cell_count = (
            type_inconsistent_count + format_inconsistent_count
        )

        evaluated_rows.append(
            ConsistencyColumnResult(
                column=name,
                inferred_type=inference.inferred_type,
                type_confidence=inference.confidence,
                evaluated_value_count=non_missing_count,
                inconsistent_cell_count=inconsistent_cell_count,
                inconsistent_percentage=_percentage(
                    inconsistent_cell_count,
                    non_missing_count,
                ),
                type_inconsistent_count=type_inconsistent_count,
                format_inconsistent_count=format_inconsistent_count,
                dominant_date_format=dominant_date_format,
                format_confidence=format_confidence,
                format_uncertain=format_uncertain,
                ambiguous_date_count=ambiguous_date_count,
                date_format_counts={
                    family: int(count)
                    for family, count in sorted(format_counts.items())
                },
                examples=tuple(examples),
                examples_shown=len(examples),
                examples_truncated=(
                    inconsistent_cell_count > len(examples)
                ),
            )
        )

    evaluated_cell_count = sum(
        column.evaluated_value_count for column in evaluated_rows
    )
    inconsistent_cell_count = sum(
        column.inconsistent_cell_count for column in evaluated_rows
    )
    type_inconsistent_cell_count = sum(
        column.type_inconsistent_count for column in evaluated_rows
    )
    format_inconsistent_cell_count = sum(
        column.format_inconsistent_count for column in evaluated_rows
    )

    return ConsistencySummary(
        applicable=evaluated_cell_count > 0,
        total_rows=total_rows,
        total_columns=total_columns,
        evaluated_column_count=len(evaluated_rows),
        evaluated_cell_count=evaluated_cell_count,
        inconsistent_cell_count=inconsistent_cell_count,
        inconsistent_percentage=_percentage(
            inconsistent_cell_count,
            evaluated_cell_count,
        ),
        type_inconsistent_cell_count=type_inconsistent_cell_count,
        format_inconsistent_cell_count=format_inconsistent_cell_count,
        uncertain_column_count=len(uncertain_columns),
        uncertain_columns=tuple(uncertain_columns),
        empty_columns=tuple(empty_columns),
        max_examples_per_column=max_examples_per_column,
        date_format_dominance_threshold=date_format_dominance_threshold,
        columns=tuple(evaluated_rows),
    )
