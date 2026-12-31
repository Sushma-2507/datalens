"""Rule-based recommendations generated from actual audit findings.

Recommendations are deterministic, deduplicated, and based only on the counts
and examples already produced by the analysis modules. They never modify data
and never recommend automatic deletion. Outliers and consistency mismatches are
described as review signals, not confirmed errors.

Every recommendation carries a detected issue, optional affected column, count,
denominator, percentage, severity, potential impact, suggested action, and a
bounded list of examples. Severity is one of ``high``, ``medium``, ``low``, or
``info``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .consistency import ConsistencySummary
from .duplicates import DuplicateSummary
from .outliers import OutlierSummary
from .profiler import ProfileResult
from .scoring import ScoreResult

DEFAULT_MAX_EXAMPLES = 3
DEFAULT_MAX_COLUMN_RECOMMENDATIONS = 5

SEVERITY_ORDER: tuple[str, ...] = ("high", "medium", "low", "info")
_CATEGORY_ORDER: tuple[str, ...] = (
    "completeness",
    "uniqueness",
    "consistency",
    "outlier_health",
)
_SEVERITY_RANK = {severity: rank for rank, severity in enumerate(SEVERITY_ORDER)}
_CATEGORY_RANK = {
    category: rank for rank, category in enumerate(_CATEGORY_ORDER)
}


@dataclass(frozen=True)
class Recommendation:
    """One actionable review recommendation derived from findings."""

    code: str
    category: str
    severity: str
    issue: str
    column: str | None
    count: int
    denominator: int
    percentage: float
    unit: str
    potential_impact: str
    suggested_action: str
    examples: tuple[dict[str, object], ...] = ()
    examples_shown: int = 0
    examples_truncated: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "category": self.category,
            "severity": self.severity,
            "issue": self.issue,
            "column": self.column,
            "count": self.count,
            "denominator": self.denominator,
            "percentage": self.percentage,
            "unit": self.unit,
            "potential_impact": self.potential_impact,
            "suggested_action": self.suggested_action,
            "examples_shown": self.examples_shown,
            "examples_truncated": self.examples_truncated,
            "examples": [dict(example) for example in self.examples],
        }


def _percentage(count: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((count / denominator) * 100.0, 2)


def _severity(
    percentage: float,
    *,
    high: float,
    medium: float,
) -> str:
    if percentage >= high:
        return "high"
    if percentage >= medium:
        return "medium"
    return "low"


def _cap_examples(
    items: Iterable[dict[str, object]],
    *,
    total_count: int,
    max_examples: int,
) -> tuple[tuple[dict[str, object], ...], int, bool]:
    examples = tuple(dict(item) for item in items)
    shown = examples[:max_examples]
    return shown, len(shown), total_count > len(shown)


def generate_recommendations(
    *,
    profile: ProfileResult,
    duplicates: DuplicateSummary,
    consistency: ConsistencySummary,
    outliers: OutlierSummary,
    score: ScoreResult,
    max_examples: int = DEFAULT_MAX_EXAMPLES,
    max_column_recommendations: int = DEFAULT_MAX_COLUMN_RECOMMENDATIONS,
) -> tuple[Recommendation, ...]:
    """Generate deduplicated, ordered recommendations from audit findings."""
    if max_examples < 0:
        raise ValueError("max_examples must be zero or greater.")
    if max_column_recommendations < 0:
        raise ValueError(
            "max_column_recommendations must be zero or greater."
        )

    recommendations: list[Recommendation] = []
    seen: set[tuple[str, str | None]] = set()

    def add(recommendation: Recommendation) -> None:
        key = (recommendation.code, recommendation.column)
        if key in seen:
            return
        seen.add(key)
        recommendations.append(recommendation)

    # --- Completeness: missing values -------------------------------------
    missing_columns = [
        column for column in profile.missing.columns if column.missing_count > 0
    ]
    missing_columns.sort(key=lambda column: -column.missing_count)
    shown_missing = missing_columns[:max_column_recommendations]
    for column in shown_missing:
        all_missing = column.missing_count >= profile.row_count
        impact = (
            "Incomplete values can bias counts, averages, and filters, or hide "
            "gaps in data collection."
        )
        if all_missing:
            impact = (
                "Every value in this column is missing, so the column is "
                "excluded from consistency scoring and may not be useful "
                "downstream."
            )
        add(
            Recommendation(
                code="missing_values",
                category="completeness",
                severity=_severity(
                    column.missing_percentage,
                    high=50.0,
                    medium=20.0,
                ),
                issue=f"Missing values in column '{column.column}'",
                column=column.column,
                count=column.missing_count,
                denominator=profile.row_count,
                percentage=column.missing_percentage,
                unit="cells",
                potential_impact=impact,
                suggested_action=(
                    "Confirm whether these blanks mean unknown, not applicable, "
                    "or a failed entry; document the meaning and correct values "
                    "at the source where appropriate."
                ),
            )
        )
    remaining_missing = missing_columns[len(shown_missing) :]
    if remaining_missing:
        remaining_count = sum(col.missing_count for col in remaining_missing)
        remaining_cells = profile.row_count * len(remaining_missing)
        remaining_percentage = _percentage(remaining_count, remaining_cells)
        add(
            Recommendation(
                code="missing_values_additional_columns",
                category="completeness",
                severity=_severity(
                    remaining_percentage,
                    high=50.0,
                    medium=20.0,
                ),
                issue=(
                    f"Missing values across {len(remaining_missing)} additional "
                    "columns"
                ),
                column=None,
                count=remaining_count,
                denominator=remaining_cells,
                percentage=remaining_percentage,
                unit="cells",
                potential_impact=(
                    "Incomplete values in additional columns can bias counts, "
                    "averages, and filters."
                ),
                suggested_action=(
                    "Review the missing-value breakdown for each remaining "
                    "column and confirm whether each gap is intentional."
                ),
            )
        )

    # --- Uniqueness: exact duplicate rows ---------------------------------
    if duplicates.extra_duplicate_rows > 0:
        duplicate_examples = [
            group.to_dict() for group in duplicates.groups
        ]
        examples, examples_shown, examples_truncated = _cap_examples(
            duplicate_examples,
            total_count=duplicates.duplicate_group_count,
            max_examples=max_examples,
        )
        add(
            Recommendation(
                code="duplicate_rows",
                category="uniqueness",
                severity=_severity(
                    duplicates.extra_duplicate_percentage,
                    high=20.0,
                    medium=5.0,
                ),
                issue="Exact duplicate rows detected",
                column=None,
                count=duplicates.extra_duplicate_rows,
                denominator=duplicates.total_rows,
                percentage=duplicates.extra_duplicate_percentage,
                unit="rows",
                potential_impact=(
                    "Duplicate records can overstate counts, totals, and "
                    "averages in downstream reports."
                ),
                suggested_action=(
                    "Review the flagged duplicate groups against the source "
                    "system and document any correction before analysis. "
                    "DataLens leaves the original data unchanged."
                ),
                examples=examples,
                examples_shown=examples_shown,
                examples_truncated=examples_truncated,
            )
        )

    # --- Consistency: type and date-format mismatches ---------------------
    mismatch_columns = [
        column
        for column in consistency.columns
        if column.inconsistent_cell_count > 0
    ]
    mismatch_columns.sort(key=lambda column: -column.inconsistent_cell_count)
    shown_mismatches = mismatch_columns[:max_column_recommendations]
    for column in shown_mismatches:
        has_type = column.type_inconsistent_count > 0
        has_format = column.format_inconsistent_count > 0
        if has_type and has_format:
            issue = (
                f"Type and date-format inconsistencies in column "
                f"'{column.column}'"
            )
        elif has_format:
            issue = f"Mixed date formats in column '{column.column}'"
        else:
            issue = (
                f"Values do not match the inferred {column.inferred_type} type "
                f"in column '{column.column}'"
            )
        source_examples = [example.to_dict() for example in column.examples]
        examples, examples_shown, examples_truncated = _cap_examples(
            source_examples,
            total_count=column.inconsistent_cell_count,
            max_examples=max_examples,
        )
        add(
            Recommendation(
                code="consistency_mismatch",
                category="consistency",
                severity=_severity(
                    column.inconsistent_percentage,
                    high=20.0,
                    medium=5.0,
                ),
                issue=issue,
                column=column.column,
                count=column.inconsistent_cell_count,
                denominator=column.evaluated_value_count,
                percentage=column.inconsistent_percentage,
                unit="cells",
                potential_impact=(
                    "Mixed representations can break parsing, sorting, "
                    "comparisons, and calculations that expect one format."
                ),
                suggested_action=(
                    "Compare the flagged values with the source system and "
                    "confirm the intended type or date format; correct values "
                    "during a reviewed cleaning step instead of assuming the "
                    "dominant format is always right."
                ),
                examples=examples,
                examples_shown=examples_shown,
                examples_truncated=examples_truncated,
            )
        )
    remaining_mismatches = mismatch_columns[len(shown_mismatches) :]
    if remaining_mismatches:
        remaining_count = sum(
            col.inconsistent_cell_count for col in remaining_mismatches
        )
        remaining_evaluated = sum(
            col.evaluated_value_count for col in remaining_mismatches
        )
        remaining_percentage = _percentage(remaining_count, remaining_evaluated)
        add(
            Recommendation(
                code="consistency_mismatch_additional_columns",
                category="consistency",
                severity=_severity(
                    remaining_percentage,
                    high=20.0,
                    medium=5.0,
                ),
                issue=(
                    f"Type or format inconsistencies across "
                    f"{len(remaining_mismatches)} additional columns"
                ),
                column=None,
                count=remaining_count,
                denominator=remaining_evaluated,
                percentage=remaining_percentage,
                unit="cells",
                potential_impact=(
                    "Mixed representations in additional columns can break "
                    "parsing and comparisons."
                ),
                suggested_action=(
                    "Review the per-column consistency counts and confirm the "
                    "intended type for each remaining column."
                ),
            )
        )

    # Uncertain columns are explained separately and excluded from scoring.
    uncertain_columns = list(consistency.uncertain_columns)
    uncertain_columns.sort(key=lambda column: -column.non_missing_count)
    shown_uncertain = uncertain_columns[:max_column_recommendations]
    for column in shown_uncertain:
        dominant_count = max(column.type_counts.values(), default=0)
        outside_dominant = max(0, column.non_missing_count - dominant_count)
        percentage = _percentage(outside_dominant, column.non_missing_count)
        add(
            Recommendation(
                code="uncertain_column_type",
                category="consistency",
                severity="low",
                issue=(
                    f"Type inference is uncertain for column '{column.column}' "
                    f"(top type covers {column.confidence * 100:.1f}%)"
                ),
                column=column.column,
                count=outside_dominant,
                denominator=column.non_missing_count,
                percentage=percentage,
                unit="values",
                potential_impact=(
                    "No type reached the dominance threshold, so this column "
                    "was left out of consistency scoring rather than guessed."
                ),
                suggested_action=(
                    "Inspect the mixed values and confirm the intended type; "
                    "align formats or provide explicit parsing rules before "
                    "relying on this column."
                ),
            )
        )
    remaining_uncertain = uncertain_columns[len(shown_uncertain) :]
    if remaining_uncertain:
        outside_counts = []
        evaluated_counts = []
        for column in remaining_uncertain:
            dominant_count = max(column.type_counts.values(), default=0)
            outside_counts.append(
                max(0, column.non_missing_count - dominant_count)
            )
            evaluated_counts.append(column.non_missing_count)
        remaining_count = sum(outside_counts)
        remaining_evaluated = sum(evaluated_counts)
        remaining_percentage = _percentage(remaining_count, remaining_evaluated)
        add(
            Recommendation(
                code="uncertain_column_type_additional_columns",
                category="consistency",
                severity="low",
                issue=(
                    f"Uncertain type inference across "
                    f"{len(remaining_uncertain)} additional columns"
                ),
                column=None,
                count=remaining_count,
                denominator=remaining_evaluated,
                percentage=remaining_percentage,
                unit="values",
                potential_impact=(
                    "These columns were excluded from consistency scoring "
                    "because no type reached the dominance threshold."
                ),
                suggested_action=(
                    "Review each uncertain column's type counts and confirm "
                    "the intended type before downstream use."
                ),
            )
        )

    # --- Outlier health: potential anomalies ------------------------------
    outlier_columns = [
        column for column in outliers.columns if column.outlier_count > 0
    ]
    outlier_columns.sort(key=lambda column: -column.outlier_count)
    shown_outliers = outlier_columns[:max_column_recommendations]
    for column in shown_outliers:
        source_examples = [example.to_dict() for example in column.examples]
        examples, examples_shown, examples_truncated = _cap_examples(
            source_examples,
            total_count=column.outlier_count,
            max_examples=max_examples,
        )
        add(
            Recommendation(
                code="potential_outliers",
                category="outlier_health",
                severity=_severity(
                    column.outlier_percentage,
                    high=20.0,
                    medium=10.0,
                ),
                issue=(
                    f"Potential numerical outliers in column '{column.column}'"
                ),
                column=column.column,
                count=column.outlier_count,
                denominator=column.valid_numeric_count,
                percentage=column.outlier_percentage,
                unit="values",
                potential_impact=(
                    "Unusually high or low values may reflect data-entry or "
                    "measurement problems, but they can also be genuine "
                    "extremes; averages and totals may be sensitive to them."
                ),
                suggested_action=(
                    "Inspect the flagged records against the source data and "
                    "domain context, and decide whether to keep, verify, or "
                    "handle them separately in analysis. These are potential "
                    "anomalies, not confirmed errors."
                ),
                examples=examples,
                examples_shown=examples_shown,
                examples_truncated=examples_truncated,
            )
        )
    remaining_outliers = outlier_columns[len(shown_outliers) :]
    if remaining_outliers:
        remaining_count = sum(col.outlier_count for col in remaining_outliers)
        remaining_valid = sum(
            col.valid_numeric_count for col in remaining_outliers
        )
        remaining_percentage = _percentage(remaining_count, remaining_valid)
        add(
            Recommendation(
                code="potential_outliers_additional_columns",
                category="outlier_health",
                severity=_severity(
                    remaining_percentage,
                    high=20.0,
                    medium=10.0,
                ),
                issue=(
                    f"Potential numerical outliers across "
                    f"{len(remaining_outliers)} additional columns"
                ),
                column=None,
                count=remaining_count,
                denominator=remaining_valid,
                percentage=remaining_percentage,
                unit="values",
                potential_impact=(
                    "Unusual values in additional columns may be genuine "
                    "extremes or possible data issues."
                ),
                suggested_action=(
                    "Review the per-column outlier examples and confirm them "
                    "against source records before deciding how to treat them."
                ),
            )
        )

    # --- Excluded scoring categories --------------------------------------
    for excluded in score.excluded_categories:
        original_percent = excluded.original_weight * 100.0
        if excluded.key == "consistency":
            excluded_columns = max(
                0,
                consistency.total_columns - consistency.evaluated_column_count,
            )
            count = excluded_columns
            denominator = consistency.total_columns
            percentage = _percentage(count, denominator)
            add(
                Recommendation(
                    code="excluded_consistency_check",
                    category="consistency",
                    severity="info",
                    issue="Consistency check was not scored",
                    column=None,
                    count=count,
                    denominator=denominator,
                    percentage=percentage,
                    unit="columns",
                    potential_impact=(
                        f"The consistency category ({original_percent:.0f}% "
                        "original weight) was excluded because no column had "
                        "eligible non-missing values; its weight was "
                        "redistributed to the remaining categories."
                    ),
                    suggested_action=(
                        "Review empty or uncertain columns, confirm their "
                        "intended types, and rerun the audit after correcting "
                        "the source data."
                    ),
                )
            )
        elif excluded.key == "outlier_health":
            count = outliers.skipped_column_count
            denominator = outliers.total_columns
            percentage = _percentage(count, denominator)
            skipped_examples = [
                {"column": column.column, "reason": column.reason}
                for column in outliers.skipped_columns
            ]
            examples, examples_shown, examples_truncated = _cap_examples(
                skipped_examples,
                total_count=outliers.skipped_column_count,
                max_examples=max_examples,
            )
            add(
                Recommendation(
                    code="excluded_outlier_screen",
                    category="outlier_health",
                    severity="info",
                    issue="Outlier screening was not scored",
                    column=None,
                    count=count,
                    denominator=denominator,
                    percentage=percentage,
                    unit="columns",
                    potential_impact=(
                        f"The outlier-health category ({original_percent:.0f}% "
                        "original weight) was excluded because no numeric "
                        "column met the screening requirements; its weight was "
                        "redistributed to the remaining categories."
                    ),
                    suggested_action=(
                        "Review the skipped-column reasons; IQR screening "
                        "needs at least 10 finite numeric values in a "
                        "non-constant measurement column that is not "
                        "identifier-like."
                    ),
                    examples=examples,
                    examples_shown=examples_shown,
                    examples_truncated=examples_truncated,
                )
            )
        else:
            add(
                Recommendation(
                    code=f"excluded_{excluded.key}_check",
                    category=excluded.key,
                    severity="info",
                    issue=f"{excluded.label} check was not scored",
                    column=None,
                    count=0,
                    denominator=0,
                    percentage=0.0,
                    unit="items",
                    potential_impact=(
                        f"The {excluded.label.lower()} category "
                        f"({original_percent:.0f}% original weight) had no "
                        "eligible denominator and was excluded from scoring."
                    ),
                    suggested_action=(
                        "Confirm the dataset contains enough rows and cells for "
                        "this category before relying on the overall score."
                    ),
                )
            )

    recommendations.sort(
        key=lambda recommendation: (
            _SEVERITY_RANK[recommendation.severity],
            _CATEGORY_RANK.get(recommendation.category, 99),
            -recommendation.count,
            recommendation.column is None,
            recommendation.column or "",
            recommendation.code,
        )
    )
    return tuple(recommendations)
