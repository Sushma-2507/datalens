"""End-to-end core audit orchestration.

``audit_dataset`` runs each analysis exactly once, reuses the missing-value
summary already produced by profiling, calculates the score from those results,
and builds recommendations from the same findings. The loaded DataFrame is
treated as read-only throughout.
"""

from __future__ import annotations

from dataclasses import dataclass

from .consistency import (
    DATE_FORMAT_DOMINANCE_THRESHOLD,
    ConsistencySummary,
    analyze_consistency,
)
from .duplicates import DuplicateSummary, analyze_duplicates
from .loader import LoadedDataset
from .missing import DEFAULT_MISSING_TOKENS
from .outliers import OutlierSummary, analyze_outliers
from .profiler import (
    TYPE_DOMINANCE_THRESHOLD,
    ProfileResult,
    build_profile,
)
from .recommendations import (
    DEFAULT_MAX_COLUMN_RECOMMENDATIONS,
    DEFAULT_MAX_EXAMPLES,
    Recommendation,
    generate_recommendations,
)
from .scoring import ScoreResult, calculate_score


@dataclass(frozen=True)
class AuditResult:
    """Complete, strictly JSON-serializable core audit result."""

    filename: str
    encoding: str
    row_count: int
    column_count: int
    column_names: tuple[str, ...]
    profile: ProfileResult
    duplicates: DuplicateSummary
    consistency: ConsistencySummary
    outliers: OutlierSummary
    score: ScoreResult
    recommendations: tuple[Recommendation, ...]

    def to_dict(self) -> dict[str, object]:
        missing = self.profile.missing
        return {
            "dataset": {
                "filename": self.filename,
                "encoding": self.encoding,
                "row_count": self.row_count,
                "column_count": self.column_count,
                "column_names": list(self.column_names),
            },
            "profile": {
                "columns": [
                    column.to_dict() for column in self.profile.columns
                ],
                "preview": self.profile.preview.to_dict(),
            },
            "missing": missing.to_dict(),
            "duplicates": self.duplicates.to_dict(),
            "consistency": self.consistency.to_dict(),
            "outliers": self.outliers.to_dict(),
            "score": self.score.to_dict(),
            "recommendations": [
                recommendation.to_dict()
                for recommendation in self.recommendations
            ],
            "recommendation_count": len(self.recommendations),
        }


def audit_dataset(
    dataset: LoadedDataset,
    *,
    preview_rows: int = 10,
    missing_tokens=DEFAULT_MISSING_TOKENS,
    dominance_threshold: float = TYPE_DOMINANCE_THRESHOLD,
    date_format_dominance_threshold: float = DATE_FORMAT_DOMINANCE_THRESHOLD,
    max_duplicate_groups: int = 100,
    max_row_references: int = 5,
    max_examples: int = 5,
    max_recommendation_examples: int = DEFAULT_MAX_EXAMPLES,
    max_column_recommendations: int = DEFAULT_MAX_COLUMN_RECOMMENDATIONS,
) -> AuditResult:
    """Run the complete M3 audit pipeline on a loaded dataset.

    Each analysis is invoked once and its structured result is reused by the
    scorer and recommendation engine. The source DataFrame is never modified.
    """
    frame = dataset.frame

    profile = build_profile(
        dataset,
        preview_rows=preview_rows,
        missing_tokens=missing_tokens,
    )
    duplicates = analyze_duplicates(
        frame,
        max_groups=max_duplicate_groups,
        max_row_references=max_row_references,
    )
    consistency = analyze_consistency(
        frame,
        missing_tokens=missing_tokens,
        dominance_threshold=dominance_threshold,
        date_format_dominance_threshold=date_format_dominance_threshold,
        max_examples_per_column=max_examples,
    )
    outliers = analyze_outliers(
        frame,
        missing_tokens=missing_tokens,
        dominance_threshold=dominance_threshold,
        max_examples=max_examples,
    )

    # Reuse profile.missing rather than running missing-value detection again.
    score = calculate_score(
        missing=profile.missing,
        duplicates=duplicates,
        consistency=consistency,
        outliers=outliers,
    )
    recommendations = generate_recommendations(
        profile=profile,
        duplicates=duplicates,
        consistency=consistency,
        outliers=outliers,
        score=score,
        max_examples=max_recommendation_examples,
        max_column_recommendations=max_column_recommendations,
    )

    return AuditResult(
        filename=dataset.filename,
        encoding=dataset.encoding,
        row_count=dataset.row_count,
        column_count=len(dataset.column_names),
        column_names=dataset.column_names,
        profile=profile,
        duplicates=duplicates,
        consistency=consistency,
        outliers=outliers,
        score=score,
        recommendations=recommendations,
    )
