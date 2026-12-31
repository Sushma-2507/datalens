import json
from collections import Counter

import pandas as pd

import datalens.core.audit as audit_module
import datalens.core.profiler as profiler_module
from datalens.core import audit_dataset, load_csv

CLEAN_CSV = (
    "id,amount\n"
    + "\n".join(f"{index:03d},{index}" for index in range(1, 11))
    + "\n"
).encode("utf-8")

MESSY_CSV = (
    "id,name,amount,when,status\n"
    "001,Asha,10.50,2024-01-01,active\n"
    "002,Ravi,,2024-01-02,active\n"
    "003,Meera,not-a-number,31/12/2024,inactive\n"
    "004,John,30.25,01/02/2024,active\n"
    "005,Sara,40.00,2024-01-04,\n"
    "006,Dev,50.00,2024-01-05,active\n"
    "007,Nila,60.00,2024-01-06,inactive\n"
    "008,Arun,70.00,2024-01-07,active\n"
    "009,Kiran,80.00,2024-01-08,active\n"
    "010,Tara,90.00,2024-01-09,active\n"
    "001,Asha,10.50,2024-01-01,active\n"
    "007,Nila,60.00,2024-01-06,inactive\n"
).encode("utf-8")

ALL_MISSING_COLUMN_CSV = (
    "id,notes\n"
    + "\n".join(f"{index:03d},NA" for index in range(1, 11))
    + "\n"
).encode("utf-8")

ALL_MISSING_ONLY_CSV = b"notes\nNA\nN/A\nmissing\n"

CONSTANT_NUMERIC_CSV = (
    "id,value\n"
    + "\n".join(f"{index:03d},5" for index in range(1, 11))
    + "\n"
).encode("utf-8")

NO_NUMERIC_CSV = (
    "id,name\n"
    "001,Asha\n"
    "002,Ravi\n"
    "003,Meera\n"
    "004,John\n"
    "005,Sara\n"
).encode("utf-8")


def categories_by_key(score):
    return {category.key: category for category in score.categories}


def test_clean_dataset_audit_produces_full_marks_and_no_recommendations():
    dataset = load_csv(CLEAN_CSV, "clean.csv")
    before = dataset.frame.copy(deep=True)

    result = audit_dataset(dataset)

    assert result.filename == "clean.csv"
    assert result.encoding == "utf-8"
    assert result.row_count == 10
    assert result.column_count == 2
    assert result.column_names == ("id", "amount")
    assert result.profile.preview.rows_shown == 10
    assert result.profile.preview.rows[0] == ("001", "1")
    assert result.profile.missing.total_missing == 0
    assert result.duplicates.extra_duplicate_rows == 0
    assert result.consistency.evaluated_cell_count == 20
    assert result.consistency.inconsistent_cell_count == 0
    assert result.outliers.evaluated_column_count == 1
    assert result.outliers.evaluated_numeric_cell_count == 10
    assert result.outliers.outlier_cell_count == 0

    assert result.score.overall_score == 100.0
    assert result.score.band == "Good"
    assert result.score.excluded_categories == ()
    assert result.recommendations == ()

    categories = categories_by_key(result.score)
    assert categories["completeness"].score == 100.0
    assert categories["uniqueness"].score == 100.0
    assert categories["consistency"].score == 100.0
    assert categories["outlier_health"].score == 100.0
    assert [
        category.weighted_contribution for category in result.score.categories
    ] == [30.0, 20.0, 35.0, 15.0]
    assert all(
        category.points_lost == 0.0 for category in result.score.categories
    )

    pd.testing.assert_frame_equal(dataset.frame, before)

    payload = json.loads(json.dumps(result.to_dict(), allow_nan=False))
    assert payload["dataset"] == {
        "filename": "clean.csv",
        "encoding": "utf-8",
        "row_count": 10,
        "column_count": 2,
        "column_names": ["id", "amount"],
    }
    assert payload["missing"]["total_missing"] == 0
    assert payload["duplicates"]["extra_duplicate_rows"] == 0
    assert payload["consistency"]["inconsistent_cell_count"] == 0
    assert payload["outliers"]["outlier_cell_count"] == 0
    assert payload["score"]["overall_score"] == 100.0
    assert payload["recommendations"] == []
    assert payload["recommendation_count"] == 0
    assert set(payload["profile"]) == {"columns", "preview"}
    assert len(payload["profile"]["columns"]) == 2
    assert len(payload["profile"]["preview"]["rows"]) == 10


def test_messy_dataset_audit_has_exact_scores_and_all_sections():
    dataset = load_csv(MESSY_CSV, "messy.csv")
    before = dataset.frame.copy(deep=True)

    result = audit_dataset(dataset)

    assert result.profile.missing.total_missing == 2
    assert result.profile.missing.total_cells == 60
    assert result.duplicates.extra_duplicate_rows == 2
    assert result.duplicates.total_rows == 12
    assert result.consistency.evaluated_cell_count == 58
    assert result.consistency.inconsistent_cell_count == 2
    assert result.consistency.type_inconsistent_cell_count == 1
    assert result.consistency.format_inconsistent_cell_count == 1
    assert result.outliers.evaluated_numeric_cell_count == 10
    assert result.outliers.outlier_cell_count == 0

    assert result.score.overall_score == 94.46
    assert result.score.band == "Good"
    assert result.score.total_points_lost == 5.54
    assert result.score.excluded_categories == ()

    categories = categories_by_key(result.score)
    assert categories["completeness"].score == 96.67
    assert categories["completeness"].weighted_contribution == 29.0
    assert categories["completeness"].points_lost == 1.0
    assert categories["completeness"].issue_count == 2
    assert categories["completeness"].denominator == 60

    assert categories["uniqueness"].score == 83.33
    assert categories["uniqueness"].weighted_contribution == 16.67
    assert categories["uniqueness"].points_lost == 3.33
    assert categories["uniqueness"].issue_count == 2
    assert categories["uniqueness"].denominator == 12

    assert categories["consistency"].score == 96.55
    assert categories["consistency"].weighted_contribution == 33.79
    assert categories["consistency"].points_lost == 1.21
    assert categories["consistency"].issue_count == 2
    assert categories["consistency"].denominator == 58

    assert categories["outlier_health"].score == 100.0
    assert categories["outlier_health"].weighted_contribution == 15.0
    assert categories["outlier_health"].points_lost == 0.0

    displayed_total = sum(
        category.weighted_contribution for category in result.score.categories
    )
    assert abs(displayed_total - result.score.overall_score) <= (
        result.score.rounding_tolerance
    )

    assert len(result.recommendations) == 5
    assert {
        (recommendation.code, recommendation.column)
        for recommendation in result.recommendations
    } == {
        ("missing_values", "amount"),
        ("missing_values", "status"),
        ("duplicate_rows", None),
        ("consistency_mismatch", "amount"),
        ("consistency_mismatch", "when"),
    }

    pd.testing.assert_frame_equal(dataset.frame, before)


def test_all_missing_column_is_excluded_from_consistency_and_outliers():
    dataset = load_csv(ALL_MISSING_COLUMN_CSV, "all-missing-column.csv")

    result = audit_dataset(dataset)

    assert result.profile.missing.total_missing == 10
    assert result.profile.missing.total_cells == 20
    assert result.consistency.empty_columns == ("notes",)
    assert result.consistency.evaluated_column_count == 1
    assert result.consistency.evaluated_cell_count == 10
    assert result.outliers.evaluated_numeric_cell_count == 0
    assert result.outliers.skipped_column_count == 2

    assert result.score.overall_score == 82.35
    assert result.score.band == "Needs review"
    assert [item.key for item in result.score.excluded_categories] == [
        "outlier_health"
    ]
    categories = categories_by_key(result.score)
    assert categories["completeness"].score == 50.0
    assert categories["uniqueness"].score == 100.0
    assert categories["consistency"].score == 100.0
    assert categories["outlier_health"].included is False
    assert categories["outlier_health"].score is None

    assert categories["completeness"].effective_weight == 0.30 / 0.85
    assert categories["uniqueness"].effective_weight == 0.20 / 0.85
    assert categories["consistency"].effective_weight == 0.35 / 0.85
    assert result.score.included_original_weight_total == 0.85
    assert result.score.effective_weight_total == 1.0

    missing_rec = next(
        rec for rec in result.recommendations if rec.code == "missing_values"
    )
    assert missing_rec.column == "notes"
    assert missing_rec.severity == "high"
    assert missing_rec.count == 10
    assert missing_rec.percentage == 100.0
    assert missing_rec.denominator == 10


def test_dataset_with_every_value_missing_has_safe_excluded_checks():
    dataset = load_csv(ALL_MISSING_ONLY_CSV, "all-missing.csv")

    result = audit_dataset(dataset)

    assert result.profile.missing.total_missing == 3
    assert result.consistency.evaluated_cell_count == 0
    assert result.consistency.empty_columns == ("notes",)
    assert result.outliers.evaluated_numeric_cell_count == 0

    assert result.score.overall_score == 40.0
    assert result.score.band == "Critical"
    assert [item.key for item in result.score.excluded_categories] == [
        "consistency",
        "outlier_health",
    ]
    categories = categories_by_key(result.score)
    assert categories["completeness"].score == 0.0
    assert categories["completeness"].effective_weight == 0.6
    assert categories["uniqueness"].score == 100.0
    assert categories["uniqueness"].effective_weight == 0.4
    assert categories["consistency"].score is None
    assert result.score.total_points_lost == 60.0

    codes = [rec.code for rec in result.recommendations]
    assert "missing_values" in codes
    assert "excluded_consistency_check" in codes
    assert "excluded_outlier_screen" in codes


def test_constant_numeric_column_is_skipped_without_false_outliers():
    dataset = load_csv(CONSTANT_NUMERIC_CSV, "constant.csv")

    result = audit_dataset(dataset)

    assert result.outliers.evaluated_column_count == 0
    assert result.outliers.skipped_column_count == 2
    skipped = {item.column: item.reason for item in result.outliers.skipped_columns}
    assert skipped == {"id": "identifier_column", "value": "zero_iqr"}
    assert [item.key for item in result.score.excluded_categories] == [
        "outlier_health"
    ]
    assert result.score.overall_score == 100.0
    assert result.score.band == "Good"
    assert [rec.code for rec in result.recommendations] == [
        "excluded_outlier_screen"
    ]


def test_dataset_without_eligible_numeric_columns_excludes_outlier_health():
    dataset = load_csv(NO_NUMERIC_CSV, "text-only.csv")

    result = audit_dataset(dataset)

    assert result.outliers.evaluated_column_count == 0
    assert result.outliers.evaluated_numeric_cell_count == 0
    assert {
        item.column: item.reason for item in result.outliers.skipped_columns
    } == {"id": "identifier_column", "name": "not_numeric"}
    assert [item.key for item in result.score.excluded_categories] == [
        "outlier_health"
    ]
    assert result.score.overall_score == 100.0
    assert result.score.band == "Good"
    assert result.recommendations[0].code == "excluded_outlier_screen"
    assert result.recommendations[0].severity == "info"


def test_audit_passes_missing_token_options_to_all_checks():
    dataset = load_csv(ALL_MISSING_COLUMN_CSV, "tokens.csv")

    default = audit_dataset(dataset)
    custom = audit_dataset(dataset, missing_tokens=("",))

    assert default.profile.missing.total_missing == 10
    assert default.consistency.empty_columns == ("notes",)
    assert custom.profile.missing.total_missing == 0
    assert custom.consistency.empty_columns == ()
    assert custom.consistency.evaluated_cell_count == 20
    assert {
        item.column: item.reason for item in default.outliers.skipped_columns
    } == {"id": "identifier_column", "notes": "empty_column"}
    assert {
        item.column: item.reason for item in custom.outliers.skipped_columns
    } == {"id": "identifier_column", "notes": "not_numeric"}
    assert dataset.frame.loc[0, "notes"] == "NA"


def test_audit_calls_each_analysis_once_and_reuses_profile_missing(monkeypatch):
    calls = Counter()
    score_missing = []

    def wrap(name, original):
        def wrapper(*args, **kwargs):
            calls[name] += 1
            return original(*args, **kwargs)

        return wrapper

    original_build_profile = audit_module.build_profile
    original_detect_missing = profiler_module.detect_missing
    original_duplicates = audit_module.analyze_duplicates
    original_consistency = audit_module.analyze_consistency
    original_outliers = audit_module.analyze_outliers
    original_score = audit_module.calculate_score
    original_recommendations = audit_module.generate_recommendations

    def wrapped_score(*args, **kwargs):
        calls["score"] += 1
        score_missing.append(kwargs["missing"])
        return original_score(*args, **kwargs)

    monkeypatch.setattr(
        profiler_module,
        "detect_missing",
        wrap("detect_missing", original_detect_missing),
    )
    monkeypatch.setattr(
        audit_module,
        "build_profile",
        wrap("profile", original_build_profile),
    )
    monkeypatch.setattr(
        audit_module,
        "analyze_duplicates",
        wrap("duplicates", original_duplicates),
    )
    monkeypatch.setattr(
        audit_module,
        "analyze_consistency",
        wrap("consistency", original_consistency),
    )
    monkeypatch.setattr(
        audit_module,
        "analyze_outliers",
        wrap("outliers", original_outliers),
    )
    monkeypatch.setattr(audit_module, "calculate_score", wrapped_score)
    monkeypatch.setattr(
        audit_module,
        "generate_recommendations",
        wrap("recommendations", original_recommendations),
    )

    dataset = load_csv(MESSY_CSV, "once.csv")
    result = audit_dataset(dataset)

    assert calls == {
        "profile": 1,
        "detect_missing": 1,
        "duplicates": 1,
        "consistency": 1,
        "outliers": 1,
        "score": 1,
        "recommendations": 1,
    }
    assert score_missing == [result.profile.missing]


def test_audit_options_limit_preview_and_displayed_examples():
    dataset = load_csv(MESSY_CSV, "options.csv")

    result = audit_dataset(
        dataset,
        preview_rows=2,
        max_duplicate_groups=0,
        max_examples=1,
        max_recommendation_examples=0,
        max_column_recommendations=1,
    )

    assert result.profile.preview.rows_shown == 2
    assert result.profile.preview.truncated is True
    assert result.duplicates.groups == ()
    assert result.duplicates.extra_duplicate_rows == 2

    duplicate_rec = next(
        rec for rec in result.recommendations if rec.code == "duplicate_rows"
    )
    assert duplicate_rec.examples == ()
    assert duplicate_rec.examples_shown == 0
    assert duplicate_rec.examples_truncated is True

    missing_recs = [
        rec
        for rec in result.recommendations
        if rec.code.startswith("missing_values")
    ]
    assert len(missing_recs) == 2
    assert missing_recs[0].code == "missing_values"
    assert missing_recs[1].code == "missing_values_additional_columns"
    assert missing_recs[1].column is None


def test_audit_result_is_strictly_json_serializable_end_to_end():
    dataset = load_csv(MESSY_CSV, "json.csv")

    result = audit_dataset(dataset)
    encoded = json.dumps(result.to_dict(), allow_nan=False)
    payload = json.loads(encoded)

    assert set(payload) == {
        "dataset",
        "profile",
        "missing",
        "duplicates",
        "consistency",
        "outliers",
        "score",
        "recommendations",
        "recommendation_count",
    }
    assert payload["score"]["score_version"] == "score-v1"
    assert payload["score"]["overall_score"] == 94.46
    assert payload["score"]["categories"][0]["effective_weight"] == 0.3
    assert payload["recommendation_count"] == len(payload["recommendations"]) == 5
    assert all(
        set(rec)
        == {
            "code",
            "category",
            "severity",
            "issue",
            "column",
            "count",
            "denominator",
            "percentage",
            "unit",
            "potential_impact",
            "suggested_action",
            "examples_shown",
            "examples_truncated",
            "examples",
        }
        for rec in payload["recommendations"]
    )
