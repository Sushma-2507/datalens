"""Transparent ``score-v1`` quality scoring.

The score is a weighted summary of four observable quality signals. It is a
project-specific decision aid, not an industry standard and not proof that a
dataset is fit for any particular use.

Methodology (all category scores are on a 0-100 scale):

- Completeness (30%): ``100 * (1 - missing_cells / total_cells)``.
- Uniqueness (20%): ``100 * (1 - extra_duplicate_rows / total_rows)``.
- Consistency (35%): ``100 * (1 - inconsistent_cells / evaluated_cells)``.
- Outlier health (15%):
  ``100 * (1 - min(1, outlier_rate / 0.20))`` where ``outlier_rate`` is
  ``outlier_cells / evaluated_numeric_cells``.

A category with a zero denominator is excluded and its original weight is
redistributed proportionally across the remaining categories. If every
category is excluded, the fallback overall score is 0.0 with band ``Critical``.

Intermediate calculations use unrounded floats. Displayed category scores,
weighted contributions, and points lost are rounded to two decimals; the final
overall score is rounded once at the end. The sum of displayed contributions
can therefore differ from the overall score by at most
``ROUNDING_TOLERANCE`` (0.05 points). Bands are applied to the final displayed
overall score.
"""

from __future__ import annotations

from dataclasses import dataclass

from config import Config

from .consistency import ConsistencySummary
from .duplicates import DuplicateSummary
from .missing import MissingSummary
from .outliers import OutlierSummary

SCORE_VERSION = Config.SCORE_VERSION
OUTLIER_RATE_TOLERANCE = 0.20
ROUNDING_TOLERANCE = 0.05

ORIGINAL_WEIGHTS: dict[str, float] = {
    "completeness": 0.30,
    "uniqueness": 0.20,
    "consistency": 0.35,
    "outlier_health": 0.15,
}
CATEGORY_LABELS: dict[str, str] = {
    "completeness": "Completeness",
    "uniqueness": "Uniqueness",
    "consistency": "Consistency",
    "outlier_health": "Outlier health",
}
CATEGORY_ORDER: tuple[str, ...] = (
    "completeness",
    "uniqueness",
    "consistency",
    "outlier_health",
)
SCORE_BANDS: tuple[tuple[float, str], ...] = (
    (85.0, "Good"),
    (70.0, "Needs review"),
    (50.0, "Poor"),
    (0.0, "Critical"),
)

_EXCLUSION_DETAILS: dict[str, str] = {
    "completeness": "No cells are available, so completeness has no denominator.",
    "uniqueness": "No rows are available, so uniqueness has no denominator.",
    "consistency": (
        "No non-missing cells belong to confidently typed columns, so "
        "consistency has no denominator."
    ),
    "outlier_health": (
        "No numeric column met the outlier screening requirements, so outlier "
        "health has no denominator."
    ),
}


def score_band(score: float) -> str:
    """Return the M3 score band for a 0-100 score."""
    for minimum, label in SCORE_BANDS:
        if score >= minimum:
            return label
    return "Critical"


def _bounded_score(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 100.0:
        return 100.0
    return value


@dataclass(frozen=True)
class ScoreCategory:
    """One weighted scoring category, including excluded categories."""

    key: str
    label: str
    included: bool
    score: float | None
    original_weight: float
    effective_weight: float
    weighted_contribution: float
    points_lost: float
    issue_count: int
    denominator: int
    count_label: str
    denominator_label: str
    exclusion_reason: str | None = None
    exclusion_detail: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "label": self.label,
            "included": self.included,
            "score": self.score,
            "original_weight": self.original_weight,
            "effective_weight": self.effective_weight,
            "weighted_contribution": self.weighted_contribution,
            "points_lost": self.points_lost,
            "issue_count": self.issue_count,
            "denominator": self.denominator,
            "count_label": self.count_label,
            "denominator_label": self.denominator_label,
            "exclusion_reason": self.exclusion_reason,
            "exclusion_detail": self.exclusion_detail,
        }


@dataclass(frozen=True)
class ExcludedCategory:
    """A scoring category that had no eligible denominator."""

    key: str
    label: str
    reason: str
    detail: str
    original_weight: float

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "label": self.label,
            "reason": self.reason,
            "detail": self.detail,
            "original_weight": self.original_weight,
        }


@dataclass(frozen=True)
class ScoreResult:
    """Structured result of the ``score-v1`` methodology."""

    score_version: str
    overall_score: float
    band: str
    categories: tuple[ScoreCategory, ...]
    excluded_categories: tuple[ExcludedCategory, ...]
    original_weight_total: float
    included_original_weight_total: float
    effective_weight_total: float
    weighted_contribution_total: float
    total_points_lost: float
    rounding_tolerance: float

    def to_dict(self) -> dict[str, object]:
        return {
            "score_version": self.score_version,
            "overall_score": self.overall_score,
            "band": self.band,
            "original_weight_total": self.original_weight_total,
            "included_original_weight_total": self.included_original_weight_total,
            "effective_weight_total": self.effective_weight_total,
            "weighted_contribution_total": self.weighted_contribution_total,
            "total_points_lost": self.total_points_lost,
            "rounding_tolerance": self.rounding_tolerance,
            "categories": [category.to_dict() for category in self.categories],
            "excluded_categories": [
                category.to_dict() for category in self.excluded_categories
            ],
        }


def _raw_metrics(
    *,
    missing: MissingSummary,
    duplicates: DuplicateSummary,
    consistency: ConsistencySummary,
    outliers: OutlierSummary,
) -> list[dict[str, object]]:
    metrics: list[dict[str, object]] = []

    total_cells = int(missing.total_cells)
    total_missing = int(missing.total_missing)
    if total_cells > 0:
        metrics.append(
            {
                "key": "completeness",
                "included": True,
                "raw_score": _bounded_score(
                    100.0 * (1.0 - total_missing / total_cells)
                ),
                "issue_count": total_missing,
                "denominator": total_cells,
                "count_label": "missing cells",
                "denominator_label": "total cells",
                "exclusion_reason": None,
                "exclusion_detail": None,
            }
        )
    else:
        metrics.append(
            {
                "key": "completeness",
                "included": False,
                "raw_score": None,
                "issue_count": total_missing,
                "denominator": total_cells,
                "count_label": "missing cells",
                "denominator_label": "total cells",
                "exclusion_reason": "no_cells",
                "exclusion_detail": _EXCLUSION_DETAILS["completeness"],
            }
        )

    total_rows = int(duplicates.total_rows)
    extra_rows = int(duplicates.extra_duplicate_rows)
    if total_rows > 0:
        metrics.append(
            {
                "key": "uniqueness",
                "included": True,
                "raw_score": _bounded_score(
                    100.0 * (1.0 - extra_rows / total_rows)
                ),
                "issue_count": extra_rows,
                "denominator": total_rows,
                "count_label": "extra duplicate rows",
                "denominator_label": "total rows",
                "exclusion_reason": None,
                "exclusion_detail": None,
            }
        )
    else:
        metrics.append(
            {
                "key": "uniqueness",
                "included": False,
                "raw_score": None,
                "issue_count": extra_rows,
                "denominator": total_rows,
                "count_label": "extra duplicate rows",
                "denominator_label": "total rows",
                "exclusion_reason": "no_rows",
                "exclusion_detail": _EXCLUSION_DETAILS["uniqueness"],
            }
        )

    evaluated_cells = int(consistency.evaluated_cell_count)
    inconsistent_cells = int(consistency.inconsistent_cell_count)
    if evaluated_cells > 0:
        metrics.append(
            {
                "key": "consistency",
                "included": True,
                "raw_score": _bounded_score(
                    100.0 * (1.0 - inconsistent_cells / evaluated_cells)
                ),
                "issue_count": inconsistent_cells,
                "denominator": evaluated_cells,
                "count_label": "inconsistent cells",
                "denominator_label": "evaluated non-missing cells",
                "exclusion_reason": None,
                "exclusion_detail": None,
            }
        )
    else:
        metrics.append(
            {
                "key": "consistency",
                "included": False,
                "raw_score": None,
                "issue_count": inconsistent_cells,
                "denominator": evaluated_cells,
                "count_label": "inconsistent cells",
                "denominator_label": "evaluated non-missing cells",
                "exclusion_reason": "no_evaluated_cells",
                "exclusion_detail": _EXCLUSION_DETAILS["consistency"],
            }
        )

    evaluated_numeric_cells = int(outliers.evaluated_numeric_cell_count)
    outlier_cells = int(outliers.outlier_cell_count)
    if evaluated_numeric_cells > 0:
        outlier_rate = outlier_cells / evaluated_numeric_cells
        capped_risk = min(1.0, outlier_rate / OUTLIER_RATE_TOLERANCE)
        metrics.append(
            {
                "key": "outlier_health",
                "included": True,
                "raw_score": _bounded_score(100.0 * (1.0 - capped_risk)),
                "issue_count": outlier_cells,
                "denominator": evaluated_numeric_cells,
                "count_label": "outlier cells",
                "denominator_label": "evaluated numeric cells",
                "exclusion_reason": None,
                "exclusion_detail": None,
            }
        )
    else:
        metrics.append(
            {
                "key": "outlier_health",
                "included": False,
                "raw_score": None,
                "issue_count": outlier_cells,
                "denominator": evaluated_numeric_cells,
                "count_label": "outlier cells",
                "denominator_label": "evaluated numeric cells",
                "exclusion_reason": "no_eligible_numeric_columns",
                "exclusion_detail": _EXCLUSION_DETAILS["outlier_health"],
            }
        )

    return metrics


def calculate_score(
    *,
    missing: MissingSummary,
    duplicates: DuplicateSummary,
    consistency: ConsistencySummary,
    outliers: OutlierSummary,
) -> ScoreResult:
    """Calculate the transparent ``score-v1`` quality score.

    Categories with a zero denominator are excluded and the remaining original
    weights are renormalized to sum to 1. The function reads summary objects
    only and never modifies a DataFrame.
    """
    metrics = _raw_metrics(
        missing=missing,
        duplicates=duplicates,
        consistency=consistency,
        outliers=outliers,
    )
    included_original_weight = sum(
        ORIGINAL_WEIGHTS[metric["key"]]
        for metric in metrics
        if metric["included"]
    )

    if included_original_weight > 0:
        effective_weights = {
            metric["key"]: (
                ORIGINAL_WEIGHTS[metric["key"]] / included_original_weight
                if metric["included"]
                else 0.0
            )
            for metric in metrics
        }
    else:
        effective_weights = {metric["key"]: 0.0 for metric in metrics}

    raw_contributions: dict[str, float] = {}
    raw_points_lost: dict[str, float] = {}
    for metric in metrics:
        key = str(metric["key"])
        if metric["included"]:
            raw_score = float(metric["raw_score"])
            weight = effective_weights[key]
            raw_contributions[key] = raw_score * weight
            raw_points_lost[key] = (100.0 - raw_score) * weight
        else:
            raw_contributions[key] = 0.0
            raw_points_lost[key] = 0.0

    raw_overall = _bounded_score(sum(raw_contributions.values()))
    overall_score = round(raw_overall, 2)
    band = score_band(overall_score)

    categories: list[ScoreCategory] = []
    excluded_categories: list[ExcludedCategory] = []
    for metric in metrics:
        key = str(metric["key"])
        included = bool(metric["included"])
        raw_score = metric["raw_score"]
        category = ScoreCategory(
            key=key,
            label=CATEGORY_LABELS[key],
            included=included,
            score=round(float(raw_score), 2) if included else None,
            original_weight=ORIGINAL_WEIGHTS[key],
            effective_weight=effective_weights[key],
            weighted_contribution=round(raw_contributions[key], 2),
            points_lost=round(raw_points_lost[key], 2),
            issue_count=int(metric["issue_count"]),
            denominator=int(metric["denominator"]),
            count_label=str(metric["count_label"]),
            denominator_label=str(metric["denominator_label"]),
            exclusion_reason=metric["exclusion_reason"],
            exclusion_detail=metric["exclusion_detail"],
        )
        categories.append(category)
        if not included:
            excluded_categories.append(
                ExcludedCategory(
                    key=key,
                    label=CATEGORY_LABELS[key],
                    reason=str(metric["exclusion_reason"]),
                    detail=str(metric["exclusion_detail"]),
                    original_weight=ORIGINAL_WEIGHTS[key],
                )
            )

    return ScoreResult(
        score_version=SCORE_VERSION,
        overall_score=overall_score,
        band=band,
        categories=tuple(categories),
        excluded_categories=tuple(excluded_categories),
        original_weight_total=round(sum(ORIGINAL_WEIGHTS.values()), 10),
        included_original_weight_total=round(included_original_weight, 10),
        effective_weight_total=round(
            sum(effective_weights.values()) if included_original_weight > 0 else 0.0,
            10,
        ),
        weighted_contribution_total=overall_score,
        total_points_lost=round(sum(raw_points_lost.values()), 2),
        rounding_tolerance=ROUNDING_TOLERANCE,
    )
