import json

import pytest

from datalens.core import (
    DEFAULT_MAX_COLUMN_RECOMMENDATIONS,
    DEFAULT_MAX_EXAMPLES,
    SEVERITY_ORDER,
    audit_dataset,
    generate_recommendations,
    load_csv,
)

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

OUTLIER_CSV = (
    "category,value\n"
    + "\n".join(
        f"{'A' if index % 2 else 'B'},{value}"
        for index, value in enumerate([*range(1, 11), 100, 101], start=1)
    )
    + "\n"
).encode("utf-8")

MANY_OUTLIERS_CSV = (
    "category,value\n"
    + "\n".join(
        f"A,{value}"
        for value in [*range(1, 21), 1000, 1001, 1002, 1003, 1004]
    )
    + "\n"
).encode("utf-8")

UNCERTAIN_CSV = (
    "mixed\n"
    "1\n"
    "2\n"
    "3\n"
    "4\n"
    "5\n"
    "alpha\n"
    "beta\n"
    "gamma\n"
    "delta\n"
    "epsilon\n"
).encode("utf-8")

MISSING_SEVERITY_CSV = (
    "id,all_missing,half,some,clean\n"
    + "\n".join(
        (
            f"{index:03d},"
            f"{'NA' if index <= 10 else 'ok'},"
            f"{'NA' if index <= 3 else 'ok'},"
            f"{'NA' if index <= 1 else 'ok'},"
            f"value-{index}"
        )
        for index in range(1, 11)
    )
    + "\n"
).encode("utf-8")


def by_code_and_column(recommendations):
    return {
        (recommendation.code, recommendation.column): recommendation
        for recommendation in recommendations
    }


def test_messy_findings_produce_accurate_non_repetitive_recommendations():
    result = audit_dataset(load_csv(MESSY_CSV, "recommendations.csv"))
    recommendations = result.recommendations

    assert len(recommendations) == 5
    assert len({(rec.code, rec.column) for rec in recommendations}) == len(
        recommendations
    )
    assert [
        SEVERITY_ORDER.index(rec.severity) for rec in recommendations
    ] == sorted(SEVERITY_ORDER.index(rec.severity) for rec in recommendations)

    keyed = by_code_and_column(recommendations)

    duplicate_rec = keyed[("duplicate_rows", None)]
    assert duplicate_rec.category == "uniqueness"
    assert duplicate_rec.severity == "medium"
    assert duplicate_rec.issue == "Exact duplicate rows detected"
    assert duplicate_rec.count == 2
    assert duplicate_rec.denominator == 12
    assert duplicate_rec.percentage == 16.67
    assert duplicate_rec.unit == "rows"
    assert duplicate_rec.examples_shown == 2
    assert duplicate_rec.examples_truncated is False
    assert duplicate_rec.examples[0]["row_numbers"] == [1, 11]
    assert duplicate_rec.examples[0]["extra_row_numbers"] == [11]
    assert "duplicate" in duplicate_rec.potential_impact.lower()
    assert "source" in duplicate_rec.suggested_action.lower()
    assert "delete" not in duplicate_rec.suggested_action.lower()
    assert "drop" not in duplicate_rec.suggested_action.lower()
    assert "remove" not in duplicate_rec.suggested_action.lower()

    amount_mismatch = keyed[("consistency_mismatch", "amount")]
    assert amount_mismatch.category == "consistency"
    assert amount_mismatch.severity == "medium"
    assert "decimal" in amount_mismatch.issue
    assert amount_mismatch.count == 1
    assert amount_mismatch.denominator == 11
    assert amount_mismatch.percentage == 9.09
    assert amount_mismatch.unit == "cells"
    assert amount_mismatch.examples[0]["row_number"] == 3
    assert amount_mismatch.examples[0]["value"] == "not-a-number"
    assert amount_mismatch.examples[0]["reason"] == "type_mismatch"

    when_mismatch = keyed[("consistency_mismatch", "when")]
    assert when_mismatch.severity == "medium"
    assert when_mismatch.issue == "Mixed date formats in column 'when'"
    assert when_mismatch.count == 1
    assert when_mismatch.denominator == 12
    assert when_mismatch.percentage == 8.33
    assert when_mismatch.examples[0]["row_number"] == 3
    assert when_mismatch.examples[0]["value"] == "31/12/2024"
    assert when_mismatch.examples[0]["date_format_family"] == "slash_dmy"

    missing_amount = keyed[("missing_values", "amount")]
    assert missing_amount.category == "completeness"
    assert missing_amount.severity == "low"
    assert missing_amount.count == 1
    assert missing_amount.denominator == 12
    assert missing_amount.percentage == 8.33
    assert "blank" in missing_amount.suggested_action.lower()

    missing_status = keyed[("missing_values", "status")]
    assert missing_status.severity == "low"
    assert missing_status.count == 1
    assert missing_status.percentage == 8.33

    for recommendation in recommendations:
        payload = recommendation.to_dict()
        assert payload["issue"]
        assert payload["severity"] in SEVERITY_ORDER
        assert isinstance(payload["count"], int)
        assert isinstance(payload["denominator"], int)
        assert 0 <= payload["percentage"] <= 100
        assert payload["potential_impact"]
        assert payload["suggested_action"]
        action = payload["suggested_action"].lower()
        assert "automatically delete" not in action
        assert "automatically remove" not in action


def test_outlier_recommendation_is_framed_as_potential_and_capped():
    default_result = audit_dataset(load_csv(OUTLIER_CSV, "outliers.csv"))
    recommendations = default_result.recommendations

    assert len(recommendations) == 1
    rec = recommendations[0]
    assert rec.code == "potential_outliers"
    assert rec.category == "outlier_health"
    assert rec.column == "value"
    assert rec.severity == "medium"
    assert rec.issue == "Potential numerical outliers in column 'value'"
    assert rec.count == 2
    assert rec.denominator == 12
    assert rec.percentage == 16.67
    assert rec.unit == "values"
    assert rec.examples_shown == 2
    assert [example["row_number"] for example in rec.examples] == [11, 12]
    assert [example["value"] for example in rec.examples] == [100.0, 101.0]
    assert "genuine" in rec.potential_impact.lower()
    assert "not confirmed errors" in rec.suggested_action.lower()
    assert "delete" not in rec.suggested_action.lower()
    assert "drop" not in rec.suggested_action.lower()
    assert "remove" not in rec.suggested_action.lower()

    limited = audit_dataset(
        load_csv(MANY_OUTLIERS_CSV, "many-outliers.csv"),
        max_recommendation_examples=2,
    )
    limited_rec = limited.recommendations[0]
    assert limited_rec.severity == "high"
    assert limited_rec.count == 5
    assert limited_rec.denominator == 25
    assert limited_rec.percentage == 20.0
    assert limited_rec.examples_shown == 2
    assert limited_rec.examples_truncated is True
    assert [example["value"] for example in limited_rec.examples] == [
        1000.0,
        1001.0,
    ]


def test_uncertain_column_and_excluded_checks_are_explained():
    result = audit_dataset(load_csv(UNCERTAIN_CSV, "uncertain.csv"))

    assert len(result.recommendations) == 3
    uncertain, excluded_consistency, excluded_outliers = result.recommendations

    assert uncertain.code == "uncertain_column_type"
    assert uncertain.column == "mixed"
    assert uncertain.severity == "low"
    assert "uncertain" in uncertain.issue.lower()
    assert "50.0%" in uncertain.issue
    assert uncertain.count == 5
    assert uncertain.denominator == 10
    assert uncertain.percentage == 50.0
    assert uncertain.unit == "values"
    assert "left out of consistency scoring" in uncertain.potential_impact
    assert "confirm the intended type" in uncertain.suggested_action

    assert excluded_consistency.code == "excluded_consistency_check"
    assert excluded_consistency.column is None
    assert excluded_consistency.severity == "info"
    assert excluded_consistency.issue == "Consistency check was not scored"
    assert excluded_consistency.count == 1
    assert excluded_consistency.denominator == 1
    assert excluded_consistency.percentage == 100.0
    assert excluded_consistency.unit == "columns"
    assert "35% original weight" in excluded_consistency.potential_impact
    assert "redistributed" in excluded_consistency.potential_impact

    assert excluded_outliers.code == "excluded_outlier_screen"
    assert excluded_outliers.column is None
    assert excluded_outliers.severity == "info"
    assert excluded_outliers.issue == "Outlier screening was not scored"
    assert excluded_outliers.count == 1
    assert excluded_outliers.denominator == 1
    assert excluded_outliers.percentage == 100.0
    assert excluded_outliers.unit == "columns"
    assert "15% original weight" in excluded_outliers.potential_impact
    assert excluded_outliers.examples == (
        {"column": "mixed", "reason": "uncertain_type"},
    )
    assert excluded_outliers.examples_truncated is False


def test_missing_value_severity_follows_column_missing_percentage():
    result = audit_dataset(load_csv(MISSING_SEVERITY_CSV, "severity.csv"))
    keyed = by_code_and_column(result.recommendations)

    all_missing = keyed[("missing_values", "all_missing")]
    half = keyed[("missing_values", "half")]
    some = keyed[("missing_values", "some")]

    assert all_missing.severity == "high"
    assert all_missing.percentage == 100.0
    assert "excluded from consistency scoring" in all_missing.potential_impact

    assert half.severity == "medium"
    assert half.count == 3
    assert half.percentage == 30.0

    assert some.severity == "low"
    assert some.count == 1
    assert some.percentage == 10.0

    assert ("missing_values", "clean") not in keyed


def test_duplicate_examples_are_capped_and_marked_truncated():
    result = audit_dataset(
        load_csv(MESSY_CSV, "duplicate-cap.csv"),
        max_recommendation_examples=1,
    )
    duplicate_rec = next(
        rec for rec in result.recommendations if rec.code == "duplicate_rows"
    )

    assert duplicate_rec.examples_shown == 1
    assert duplicate_rec.examples_truncated is True
    assert len(duplicate_rec.examples) == 1


def test_recommendation_defaults_and_invalid_options():
    assert DEFAULT_MAX_EXAMPLES == 3
    assert DEFAULT_MAX_COLUMN_RECOMMENDATIONS == 5
    result = audit_dataset(load_csv(OUTLIER_CSV, "defaults.csv"))

    base_kwargs = {
        "profile": result.profile,
        "duplicates": result.duplicates,
        "consistency": result.consistency,
        "outliers": result.outliers,
        "score": result.score,
    }
    assert generate_recommendations(**base_kwargs) == result.recommendations
    with pytest.raises(ValueError, match="max_examples"):
        generate_recommendations(**base_kwargs, max_examples=-1)
    with pytest.raises(ValueError, match="max_column_recommendations"):
        generate_recommendations(
            **base_kwargs,
            max_column_recommendations=-1,
        )


def test_recommendation_dict_is_strictly_json_serializable():
    result = audit_dataset(load_csv(MESSY_CSV, "json-recommendations.csv"))

    payload = json.loads(
        json.dumps(
            [recommendation.to_dict() for recommendation in result.recommendations],
            allow_nan=False,
        )
    )

    assert len(payload) == 5
    assert all("issue" in item for item in payload)
    assert all("examples" in item for item in payload)
