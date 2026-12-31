"""Exact full-row duplicate detection.

Row references are 1-based data row numbers: row 1 is the first row after the
header. Detection is read-only and never drops or reorders records.

For a duplicate group, every row in the group "participates", but only the
occurrences after the first are *extra* duplicate rows. A group of three
identical rows therefore contributes three participating rows and two extra
rows if deduplication were performed later.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

_MISSING_KEY = object()


def _percentage(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((count / total) * 100, 2)


def _cell_key(value):
    """Make missing scalar values comparable while leaving raw text untouched."""
    try:
        if pd.isna(value):
            return _MISSING_KEY
    except (TypeError, ValueError):
        pass
    return value


@dataclass(frozen=True)
class DuplicateGroup:
    """One set of exact duplicate rows."""

    occurrence_count: int
    extra_count: int
    row_numbers: tuple[int, ...]
    extra_row_numbers: tuple[int, ...]
    row_numbers_truncated: bool
    extra_row_numbers_truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "occurrence_count": self.occurrence_count,
            "extra_count": self.extra_count,
            "row_numbers": list(self.row_numbers),
            "extra_row_numbers": list(self.extra_row_numbers),
            "row_numbers_truncated": self.row_numbers_truncated,
            "extra_row_numbers_truncated": self.extra_row_numbers_truncated,
        }


@dataclass(frozen=True)
class DuplicateSummary:
    """Structured duplicate counts plus limited group examples."""

    total_rows: int
    duplicate_group_count: int
    rows_in_duplicate_groups: int
    extra_duplicate_rows: int
    extra_duplicate_percentage: float
    rows_in_duplicate_groups_percentage: float
    groups_shown: int
    groups_truncated: bool
    max_row_references: int
    groups: tuple[DuplicateGroup, ...]
    applicable: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "applicable": self.applicable,
            "total_rows": self.total_rows,
            "duplicate_group_count": self.duplicate_group_count,
            "rows_in_duplicate_groups": self.rows_in_duplicate_groups,
            "extra_duplicate_rows": self.extra_duplicate_rows,
            "extra_duplicate_percentage": self.extra_duplicate_percentage,
            "rows_in_duplicate_groups_percentage": (
                self.rows_in_duplicate_groups_percentage
            ),
            "groups_shown": self.groups_shown,
            "groups_truncated": self.groups_truncated,
            "max_row_references": self.max_row_references,
            "groups": [group.to_dict() for group in self.groups],
        }


def analyze_duplicates(
    frame: pd.DataFrame,
    *,
    max_groups: int = 100,
    max_row_references: int = 5,
) -> DuplicateSummary:
    """Find exact full-row duplicates without modifying the DataFrame.

    ``max_groups`` limits how many duplicate groups are returned, and
    ``max_row_references`` limits row numbers inside each group. Totals always
    cover the complete dataset, even when examples are truncated.
    """
    if max_groups < 0:
        raise ValueError("max_groups must be zero or greater.")
    if max_row_references < 0:
        raise ValueError("max_row_references must be zero or greater.")

    total_rows = len(frame)
    positions_by_key: dict[tuple[object, ...], list[int]] = {}

    for row_number, row in enumerate(
        frame.itertuples(index=False, name=None),
        start=1,
    ):
        # Raw values are used as-is. In particular, "NA" and "" are different;
        # missing-token rules belong to the missing-value analysis.
        key = tuple(_cell_key(value) for value in row)
        positions_by_key.setdefault(key, []).append(row_number)

    duplicate_group_count = 0
    rows_in_duplicate_groups = 0
    extra_duplicate_rows = 0
    groups: list[DuplicateGroup] = []

    for positions in positions_by_key.values():
        occurrence_count = len(positions)
        if occurrence_count < 2:
            continue

        duplicate_group_count += 1
        extra_count = occurrence_count - 1
        rows_in_duplicate_groups += occurrence_count
        extra_duplicate_rows += extra_count

        if len(groups) < max_groups:
            groups.append(
                DuplicateGroup(
                    occurrence_count=occurrence_count,
                    extra_count=extra_count,
                    row_numbers=tuple(positions[:max_row_references]),
                    extra_row_numbers=tuple(
                        positions[1 : 1 + max_row_references]
                    ),
                    row_numbers_truncated=occurrence_count > max_row_references,
                    extra_row_numbers_truncated=extra_count > max_row_references,
                )
            )

    return DuplicateSummary(
        total_rows=total_rows,
        duplicate_group_count=duplicate_group_count,
        rows_in_duplicate_groups=rows_in_duplicate_groups,
        extra_duplicate_rows=extra_duplicate_rows,
        extra_duplicate_percentage=_percentage(extra_duplicate_rows, total_rows),
        rows_in_duplicate_groups_percentage=_percentage(
            rows_in_duplicate_groups,
            total_rows,
        ),
        groups_shown=len(groups),
        groups_truncated=duplicate_group_count > len(groups),
        max_row_references=max_row_references,
        groups=tuple(groups),
        applicable=total_rows > 0,
    )
