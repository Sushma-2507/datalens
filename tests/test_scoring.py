import json
from types import SimpleNamespace

import pytest

from datalens.core import (
    ORIGINAL_WEIGHTS,
    OUTLIER_RATE_TOLERANCE,
    ROUNDING_TOLERANCE,
    SCORE_VERSION,
    calculate_score,
    score_band,
)


def make_summaries(
    *,
    total_missing=0,
    total_cells=100,
    extra_duplicate_rows=0,
    total_rows=50,
    inconsistent_cell_count=0,
    evaluated_cell_count=80,
    outlier_cell_count=0,
    evaluated_numeric_cell_count=40,
):
    return {
        "missing": SimpleNamespace(
            total_missing=total_missing,
            total_cells=total_cells,
        ),
        "duplicates": SimpleNamespace(
            total_rows=total_rows,
            extra_duplicate_rows=extra_duplicate_rows,
        ),
        "consistency": SimpleNamespace(
            inconsistent_cell_count=inconsistent_cell_count,
            evaluated_cell_count=evaluated_cell_count,
        ),
        "outliers": SimpleNamespace(
            outlier_cell_count=outlier_cell_count,
            evaluated_numeric_cell_count=evaluated_numeric_cell_count,
        ),
    }


def categories_by_key(result):
    return {category.key: category for category in result.categories}


def test_exact_expected_quality_scores_weights_contributions_and_losses():
    result = calculate_score(
        **make_summaries(
            total_missing=5,
            total_cells=100,
            extra_duplicate_rows=10,
            total_rows=50,
            inconsistent_cell_count=4,
            evaluated_cell_count=80,
            outlier_cell_count=2,
            evaluated_numeric_cell_count=40,
        )
    )

    assert result.score_version == "score-v1" == SCORE_VERSION
    assert result.overall_score == 89.0
    assert result.band == "Good"
    assert result.original_weight_total == 1.0
    assert result.included_original_weight_total == 1.0
    assert result.effective_weight_total == 1.0
    assert result.weighted_contribution_total == 89.0
    assert result.total_points_lost == 11.0
    assert result.rounding_tolerance == ROUNDING_TOLERANCE == 0.05
    assert result.excluded_categories == ()

    categories = categories_by_key(result)
    assert list(categories) == [
        "completeness",
        "uniqueness",
        "consistency",
        "outlier_health",
    ]

    expected = {
        "completeness": {
            "label": "Completeness",
            "score": 95.0,
            "original_weight": 0.30,
            "effective_weight": 0.30,
            "weighted_contribution": 28.5,
            "points_lost": 1.5,
            "issue_count": 5,
            "denominator": 100,
            "count_label": "missing cells",
            "denominator_label": "total cells",
        },
        "uniqueness": {
            "label": "Uniqueness",
            "score": 80.0,
            "original_weight": 0.20,
            "effective_weight": 0.20,
            "weighted_contribution": 16.0,
            "points_lost": 4.0,
            "issue_count": 10,
            "denominator": 50,
            "count_label": "extra duplicate rows",
            "denominator_label": "total rows",
        },
        "consistency": {
            "label": "Consistency",
            "score": 95.0,
            "original_weight": 0.35,
            "effective_weight": 0.35,
            "weighted_contribution": 33.25,
            "points_lost": 1.75,
            "issue_count": 4,
            "denominator": 80,
            "count_label": "inconsistent cells",
            "denominator_label": "evaluated non-missing cells",
        },
        "outlier_health": {
            "label": "Outlier health",
            "score": 75.0,
            "original_weight": 0.15,
            "effective_weight": 0.15,
            "weighted_contribution": 11.25,
            "points_lost": 3.75,
            "issue_count": 2,
            "denominator": 40,
            "count_label": "outlier cells",
            "denominator_label": "evaluated numeric cells",
        },
    }
    for key, values in expected.items():
        category = categories[key]
        assert category.included is True
        assert category.exclusion_reason is None
        assert category.exclusion_detail is None
        for field, value in values.items():
            assert getattr(category, field) == value

    assert sum(category.weighted_contribution for category in result.categories) == (
        pytest.approx(result.overall_score, abs=ROUNDING_TOLERANCE)
    )
    assert sum(category.points_lost for category in result.categories) == (
        pytest.approx(result.total_points_lost)
    )
    assert (
        sum(category.weighted_contribution for category in result.categories)
        + sum(category.points_lost for category in result.categories)
        == pytest.approx(100.0)
    )
    assert ORIGINAL_WEIGHTS == {
        "completeness": 0.30,
        "uniqueness": 0.20,
        "consistency": 0.35,
        "outlier_health": 0.15,
    }
    assert OUTLIER_RATE_TOLERANCE == 0.20


def test_intermediate_values_are_not_prematurely_rounded():
    result = calculate_score(
        **make_summaries(
            total_missing=1,
            total_cells=3,
            extra_duplicate_rows=2,
            total_rows=7,
            inconsistent_cell_count=1,
            evaluated_cell_count=6,
            outlier_cell_count=1,
            evaluated_numeric_cell_count=11,
        )
    )

    categories = categories_by_key(result)
    assert categories["completeness"].score == 66.67
    assert categories["uniqueness"].score == 71.43
    assert categories["consistency"].score == 83.33
    assert categories["outlier_health"].score == 54.55

    # Raw fractions: 20 + 14.285714... + 29.166666... + 8.181818... = 71.634199...
    assert result.overall_score == 71.63
    assert result.band == "Needs review"
    assert categories["completeness"].weighted_contribution == 20.0
    assert categories["uniqueness"].weighted_contribution == 14.29
    assert categories["consistency"].weighted_contribution == 29.17
    assert categories["outlier_health"].weighted_contribution == 8.18

    displayed_sum = sum(
        category.weighted_contribution for category in result.categories
    )
    assert displayed_sum == 71.64
    assert abs(displayed_sum - result.overall_score) == pytest.approx(0.01)
    assert abs(displayed_sum - result.overall_score) <= result.rounding_tolerance


def test_outlier_health_reaches_zero_at_twenty_percent_and_stays_bounded():
    low_rate = calculate_score(
        **make_summaries(outlier_cell_count=5, evaluated_numeric_cell_count=100)
    )
    at_cap = calculate_score(
        **make_summaries(outlier_cell_count=20, evaluated_numeric_cell_count=100)
    )
    far_over_cap = calculate_score(
        **make_summaries(outlier_cell_count=100, evaluated_numeric_cell_count=100)
    )

    # 5% outlier rate is one quarter of the 20% tolerance: 100 * (1 - 0.25).
    assert categories_by_key(low_rate)["outlier_health"].score == 75.0
    assert categories_by_key(at_cap)["outlier_health"].score == 0.0
    assert categories_by_key(far_over_cap)["outlier_health"].score == 0.0


def test_scores_stay_within_zero_to_one_hundred_for_extreme_counts():
    result = calculate_score(
        **make_summaries(
            total_missing=150,
            total_cells=100,
            extra_duplicate_rows=80,
            total_rows=50,
            inconsistent_cell_count=120,
            evaluated_cell_count=100,
            outlier_cell_count=100,
            evaluated_numeric_cell_count=10,
        )
    )

    assert result.overall_score == 0.0
    assert result.band == "Critical"
    assert all(
        category.score == 0.0
        for category in result.categories
        if category.included
    )
    assert result.total_points_lost == 100.0
    assert 0.0 <= result.overall_score <= 100.0


def test_excluded_categories_are_renormalized_and_reported():
    result = calculate_score(
        **make_summaries(
            total_missing=2,
            total_cells=20,
            extra_duplicate_rows=1,
            total_rows=10,
            inconsistent_cell_count=0,
            evaluated_cell_count=0,
            outlier_cell_count=0,
            evaluated_numeric_cell_count=0,
        )
    )

    categories = categories_by_key(result)
    assert result.overall_score == 90.0
    assert result.band == "Good"
    assert result.original_weight_total == 1.0
    assert result.included_original_weight_total == 0.5
    assert result.effective_weight_total == 1.0
    assert [item.key for item in result.excluded_categories] == [
        "consistency",
        "outlier_health",
    ]
    assert result.excluded_categories[0].reason == "no_evaluated_cells"
    assert result.excluded_categories[1].reason == (
        "no_eligible_numeric_columns"
    )
    assert all(item.detail for item in result.excluded_categories)

    assert categories["completeness"].included is True
    assert categories["completeness"].score == 90.0
    assert categories["completeness"].effective_weight == pytest.approx(0.6)
    assert categories["completeness"].weighted_contribution == 54.0
    assert categories["completeness"].points_lost == 6.0

    assert categories["uniqueness"].included is True
    assert categories["uniqueness"].score == 90.0
    assert categories["uniqueness"].effective_weight == pytest.approx(0.4)
    assert categories["uniqueness"].weighted_contribution == 36.0
    assert categories["uniqueness"].points_lost == 4.0

    for key in ("consistency", "outlier_health"):
        category = categories[key]
        assert category.included is False
        assert category.score is None
        assert category.effective_weight == 0.0
        assert category.weighted_contribution == 0.0
        assert category.points_lost == 0.0
        assert category.exclusion_reason
        assert category.exclusion_detail


def test_excluding_only_outlier_health_uses_original_weight_total_for_each_share():
    result = calculate_score(
        **make_summaries(
            total_missing=20,
            total_cells=100,
            extra_duplicate_rows=0,
            total_rows=50,
            inconsistent_cell_count=0,
            evaluated_cell_count=80,
            outlier_cell_count=0,
            evaluated_numeric_cell_count=0,
        )
    )

    categories = categories_by_key(result)
    included_total = 0.30 + 0.20 + 0.35
    assert result.included_original_weight_total == pytest.approx(included_total)
    assert result.effective_weight_total == pytest.approx(1.0)
    assert categories["completeness"].effective_weight == pytest.approx(
        0.30 / included_total
    )
    assert categories["uniqueness"].effective_weight == pytest.approx(
        0.20 / included_total
    )
    assert categories["consistency"].effective_weight == pytest.approx(
        0.35 / included_total
    )
    assert categories["outlier_health"].effective_weight == 0.0
    assert result.overall_score == 92.94
    assert result.band == "Good"
    assert [
        category.key for category in result.excluded_categories
    ] == ["outlier_health"]


def test_all_categories_excluded_uses_safe_critical_fallback():
    result = calculate_score(
        **make_summaries(
            total_missing=0,
            total_cells=0,
            extra_duplicate_rows=0,
            total_rows=0,
            inconsistent_cell_count=0,
            evaluated_cell_count=0,
            outlier_cell_count=0,
            evaluated_numeric_cell_count=0,
        )
    )

    assert result.overall_score == 0.0
    assert result.band == "Critical"
    assert result.included_original_weight_total == 0.0
    assert result.effective_weight_total == 0.0
    assert result.total_points_lost == 0.0
    assert len(result.excluded_categories) == 4
    assert all(category.score is None for category in result.categories)
    assert all(
        category.effective_weight == 0.0 for category in result.categories
    )


@pytest.mark.parametrize(
    ("score", "band"),
    [
        (100.0, "Good"),
        (85.0, "Good"),
        (84.99, "Needs review"),
        (70.0, "Needs review"),
        (69.99, "Poor"),
        (50.0, "Poor"),
        (49.99, "Critical"),
        (0.0, "Critical"),
    ],
)
def test_score_band_boundaries(score, band):
    assert score_band(score) == band


@pytest.mark.parametrize(
    ("missing_cells", "expected_score", "expected_band"),
    [
        (1500, 85.0, "Good"),
        (1501, 84.99, "Needs review"),
        (3000, 70.0, "Needs review"),
        (3001, 69.99, "Poor"),
        (5000, 50.0, "Poor"),
        (5001, 49.99, "Critical"),
    ],
)
def test_score_result_applies_bands_to_final_displayed_score(
    missing_cells,
    expected_score,
    expected_band,
):
    # Only completeness is eligible: zero rows excludes uniqueness, and
    # consistency/outlier denominators are zero as well.
    result = calculate_score(
        **make_summaries(
            total_missing=missing_cells,
            total_cells=10000,
            extra_duplicate_rows=0,
            total_rows=0,
            inconsistent_cell_count=0,
            evaluated_cell_count=0,
            outlier_cell_count=0,
            evaluated_numeric_cell_count=0,
        )
    )

    assert result.overall_score == expected_score
    assert result.band == expected_band


def test_score_dict_is_strictly_json_serializable():
    result = calculate_score(
        **make_summaries(
            total_missing=2,
            total_cells=20,
            inconsistent_cell_count=0,
            evaluated_cell_count=0,
            outlier_cell_count=0,
            evaluated_numeric_cell_count=0,
        )
    )

    payload = json.loads(json.dumps(result.to_dict(), allow_nan=False))

    assert payload["score_version"] == "score-v1"
    assert payload["overall_score"] == 94.0
    assert payload["band"] == "Good"
    assert payload["rounding_tolerance"] == 0.05
    assert len(payload["categories"]) == 4
    assert payload["categories"][2]["included"] is False
    assert payload["categories"][2]["score"] is None
    assert payload["categories"][2]["exclusion_reason"] == "no_evaluated_cells"
    assert payload["excluded_categories"] == [
        {
            "key": "consistency",
            "label": "Consistency",
            "reason": "no_evaluated_cells",
            "detail": (
                "No non-missing cells belong to confidently typed columns, so "
                "consistency has no denominator."
            ),
            "original_weight": 0.35,
        },
        {
            "key": "outlier_health",
            "label": "Outlier health",
            "reason": "no_eligible_numeric_columns",
            "detail": (
                "No numeric column met the outlier screening requirements, so "
                "outlier health has no denominator."
            ),
            "original_weight": 0.15,
        },
    ]
