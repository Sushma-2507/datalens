import json

import numpy as np
import pandas as pd
import pytest

from datalens.core import (
    IQR_MULTIPLIER,
    MIN_NUMERIC_VALUES,
    QUANTILE_METHOD,
    analyze_outliers,
    is_identifier_name,
    load_csv,
)


def frame_from_values(values, column="value"):
    raw = (column + "\n" + "\n".join(str(value) for value in values) + "\n").encode(
        "utf-8"
    )
    return load_csv(raw, "numbers.csv").frame


def test_iqr_statistics_outliers_and_examples_for_one_numeric_column():
    frame = frame_from_values([*range(1, 11), 100])
    before = frame.copy(deep=True)

    summary = analyze_outliers(frame)

    assert MIN_NUMERIC_VALUES == 10
    assert IQR_MULTIPLIER == 1.5
    assert QUANTILE_METHOD == "linear"
    assert summary.applicable is True
    assert summary.total_rows == 11
    assert summary.total_columns == 1
    assert summary.minimum_values_required == 10
    assert summary.iqr_multiplier == 1.5
    assert summary.quantile_method == "linear"
    assert summary.evaluated_column_count == 1
    assert summary.evaluated_numeric_cell_count == 11
    assert summary.outlier_cell_count == 1
    assert summary.outlier_percentage == 9.09
    assert summary.lower_outlier_count == 0
    assert summary.upper_outlier_count == 1
    assert summary.non_finite_excluded_count == 0
    assert summary.non_numeric_excluded_count == 0
    assert summary.skipped_column_count == 0
    assert summary.skipped_columns == ()

    column = summary.columns[0]
    assert column.column == "value"
    assert column.inferred_type == "integer"
    assert column.type_confidence == 1.0
    assert column.valid_numeric_count == 11
    assert column.lower_outlier_count == 0
    assert column.upper_outlier_count == 1
    assert column.outlier_count == 1
    assert column.outlier_percentage == 9.09
    assert column.q1 == 3.5
    assert column.q3 == 8.5
    assert column.iqr == 5.0
    assert column.lower_fence == -4.0
    assert column.upper_fence == 16.0
    assert column.examples_shown == 1
    assert column.examples_truncated is False
    assert column.examples[0].to_dict() == {
        "row_number": 11,
        "value": 100.0,
        "raw_value": "100",
    }
    pd.testing.assert_frame_equal(frame, before)


def test_values_exactly_on_iqr_fences_are_not_outliers():
    at_fence = analyze_outliers(frame_from_values([*range(1, 11), 16]))
    beyond_fence = analyze_outliers(frame_from_values([*range(1, 11), 17]))

    at_column = at_fence.columns[0]
    assert at_column.q1 == 3.5
    assert at_column.q3 == 8.5
    assert at_column.iqr == 5.0
    assert at_column.lower_fence == -4.0
    assert at_column.upper_fence == 16.0
    assert at_column.outlier_count == 0
    assert at_column.examples == ()

    beyond_column = beyond_fence.columns[0]
    assert beyond_column.upper_fence == 16.0
    assert beyond_column.outlier_count == 1
    assert beyond_column.upper_outlier_count == 1
    assert beyond_column.examples[0].row_number == 11
    assert beyond_column.examples[0].value == 17.0


def test_reports_lower_and_upper_extremes_with_row_references():
    summary = analyze_outliers(frame_from_values([-100, *range(1, 11), 100]))
    column = summary.columns[0]

    assert column.valid_numeric_count == 12
    assert column.q1 == 2.75
    assert column.q3 == 8.25
    assert column.iqr == 5.5
    assert column.lower_fence == -5.5
    assert column.upper_fence == 16.5
    assert column.outlier_count == 2
    assert column.outlier_percentage == 16.67
    assert column.lower_outlier_count == 1
    assert column.upper_outlier_count == 1
    assert [(example.row_number, example.value) for example in column.examples] == [
        (1, -100.0),
        (12, 100.0),
    ]
    assert summary.outlier_cell_count == 2
    assert summary.lower_outlier_count == 1
    assert summary.upper_outlier_count == 1
    assert summary.outlier_percentage == 16.67


def test_fewer_than_ten_numeric_values_are_skipped_with_reason():
    summary = analyze_outliers(frame_from_values(range(1, 10)))

    assert summary.applicable is False
    assert summary.evaluated_column_count == 0
    assert summary.evaluated_numeric_cell_count == 0
    assert summary.outlier_cell_count == 0
    assert summary.outlier_percentage == 0.0
    assert summary.columns == ()
    assert summary.skipped_column_count == 1
    skipped = summary.skipped_columns[0]
    assert skipped.column == "value"
    assert skipped.reason == "insufficient_numeric_values"
    assert skipped.inferred_type == "integer"
    assert skipped.valid_numeric_count == 9
    assert "9 finite numeric values" in skipped.detail
    assert "at least 10" in skipped.detail


def test_exactly_ten_numeric_values_are_eligible():
    summary = analyze_outliers(frame_from_values(range(1, 11)))
    column = summary.columns[0]

    assert summary.applicable is True
    assert summary.evaluated_numeric_cell_count == 10
    assert column.valid_numeric_count == 10
    assert column.q1 == 3.25
    assert column.q3 == 7.75
    assert column.iqr == 4.5
    assert column.lower_fence == -3.5
    assert column.upper_fence == 14.5
    assert column.outlier_count == 0


@pytest.mark.parametrize(
    "values",
    [
        [5] * 10,
        [0] * 9 + [1_000_000],
    ],
)
def test_zero_iqr_columns_are_skipped(values):
    summary = analyze_outliers(frame_from_values(values))

    assert summary.applicable is False
    assert summary.evaluated_column_count == 0
    assert summary.outlier_cell_count == 0
    assert summary.columns == ()
    skipped = summary.skipped_columns[0]
    assert skipped.reason == "zero_iqr"
    assert skipped.detail.startswith("IQR is zero")
    assert skipped.valid_numeric_count == 10


def test_non_finite_numeric_values_are_excluded_from_statistics():
    values = [*range(1, 21), 100, "NaN", "inf", "-Infinity", "1e999"]
    summary = analyze_outliers(frame_from_values(values))
    column = summary.columns[0]

    assert column.inferred_type == "integer"
    assert column.valid_numeric_count == 21
    assert column.non_finite_excluded_count == 3
    assert column.non_numeric_excluded_count == 0
    assert column.q1 == 6.0
    assert column.q3 == 16.0
    assert column.iqr == 10.0
    assert column.lower_fence == -9.0
    assert column.upper_fence == 31.0
    assert column.outlier_count == 1
    assert column.outlier_percentage == 4.76
    assert column.examples[0].row_number == 21
    assert column.examples[0].raw_value == "100"
    assert summary.evaluated_numeric_cell_count == 21
    assert summary.non_finite_excluded_count == 3
    assert summary.non_numeric_excluded_count == 0


def test_non_numeric_values_in_numeric_column_are_not_treated_as_numbers():
    values = [*range(1, 19), "oops", "bad"]
    summary = analyze_outliers(frame_from_values(values))
    column = summary.columns[0]

    assert column.inferred_type == "integer"
    assert column.valid_numeric_count == 18
    assert column.non_numeric_excluded_count == 2
    assert column.non_finite_excluded_count == 0
    assert column.q1 == 5.25
    assert column.q3 == 13.75
    assert column.iqr == 8.5
    assert column.lower_fence == -7.5
    assert column.upper_fence == 26.5
    assert column.outlier_count == 0
    assert summary.evaluated_numeric_cell_count == 18
    assert summary.non_numeric_excluded_count == 2


def test_non_finite_values_can_make_a_column_fall_below_minimum():
    values = [*range(1, 10), "inf", "1e999"]
    summary = analyze_outliers(frame_from_values(values))

    assert summary.applicable is False
    assert summary.skipped_columns[0].reason == "insufficient_numeric_values"
    assert summary.skipped_columns[0].valid_numeric_count == 9
    assert summary.skipped_columns[0].non_finite_excluded_count == 2
    assert summary.non_finite_excluded_count == 2
    assert summary.evaluated_numeric_cell_count == 0


def test_overflowing_iqr_fences_are_skipped_without_non_finite_json():
    values = ["-1e308"] * 5 + ["1e308"] * 5
    summary = analyze_outliers(frame_from_values(values))

    assert summary.applicable is False
    assert summary.evaluated_column_count == 0
    assert summary.columns == ()
    skipped = summary.skipped_columns[0]
    assert skipped.reason == "non_finite_statistics"
    assert skipped.valid_numeric_count == 10
    assert summary.outlier_percentage == 0.0
    json.dumps(summary.to_dict(), allow_nan=False)


@pytest.mark.parametrize(
    "name",
    [
        "id",
        "ID",
        "customer_id",
        "Customer ID",
        "phone_number",
        "postal_code",
        "zip",
        "user_uuid",
        "product_code",
        "mobile_no",
        "id_number",
    ],
)
def test_identifier_like_column_names_are_recognized(name):
    assert is_identifier_name(name) is True


@pytest.mark.parametrize(
    "name",
    ["value", "valid_count", "grid", "paid_amount", "candidate_score", "mobile_usage"],
)
def test_measurement_column_names_are_not_misclassified_as_identifiers(name):
    assert is_identifier_name(name) is False


def test_numeric_column_named_like_an_identifier_is_skipped_by_name():
    summary = analyze_outliers(
        frame_from_values([*range(1, 11), 100], column="customer_id")
    )
    skipped = summary.skipped_columns[0]

    assert summary.applicable is False
    assert summary.columns == ()
    assert skipped.column == "customer_id"
    assert skipped.reason == "identifier_column"
    assert skipped.inferred_type == "integer"
    assert skipped.valid_numeric_count == 0


def test_zero_padded_identifier_values_are_skipped_as_identifier_like():
    values = [f"{value:03d}" for value in range(1, 13)]
    summary = analyze_outliers(frame_from_values(values, column="reference"))
    skipped = summary.skipped_columns[0]

    assert summary.applicable is False
    assert skipped.column == "reference"
    assert skipped.reason == "identifier_like"
    assert skipped.inferred_type == "text"
    assert summary.evaluated_numeric_cell_count == 0


def test_reports_all_skip_reasons_clearly():
    rows = ["row_id,reference,name,active,joined,mixed,blank,value"]
    words = [
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
    ]
    names = ["Asha", "Ravi", "Meera", "John", "Sara", "Dev", "Nila", "Arun", "Kiran", "Tara"]
    for index in range(1, 11):
        mixed = str(index) if index <= 5 else words[index - 6]
        rows.append(
            ",".join(
                [
                    f"{index:03d}",
                    f"{index:03d}",
                    names[index - 1],
                    "true" if index % 2 else "false",
                    f"2024-01-{index:02d}",
                    mixed,
                    "",
                    str(index),
                ]
            )
        )
    raw = ("\n".join(rows) + "\n").encode("utf-8")
    summary = analyze_outliers(load_csv(raw, "many-columns.csv").frame)

    reasons = {column.column: column.reason for column in summary.skipped_columns}
    assert reasons == {
        "row_id": "identifier_column",
        "reference": "identifier_like",
        "name": "not_numeric",
        "active": "not_numeric",
        "joined": "not_numeric",
        "mixed": "uncertain_type",
        "blank": "empty_column",
    }
    assert all(column.detail for column in summary.skipped_columns)
    assert summary.skipped_column_count == 7
    assert summary.evaluated_column_count == 1
    assert [column.column for column in summary.columns] == ["value"]
    assert summary.evaluated_numeric_cell_count == 10
    assert summary.outlier_cell_count == 0
    assert summary.applicable is True


def test_nullable_pandas_values_and_empty_frame_do_not_crash():
    frame = pd.DataFrame({"value": pd.Series(dtype="object")})

    summary = analyze_outliers(frame)

    assert summary.applicable is False
    assert summary.evaluated_numeric_cell_count == 0
    assert summary.outlier_percentage == 0.0
    assert summary.skipped_columns[0].reason == "empty_column"


def test_examples_are_limited_while_counts_remain_exact():
    values = [*range(1, 21), 1000, 1001, 1002, 1003, 1004]
    frame = frame_from_values(values)

    two_examples = analyze_outliers(frame, max_examples=2)
    column = two_examples.columns[0]
    assert column.valid_numeric_count == 25
    assert column.upper_outlier_count == 5
    assert column.outlier_count == 5
    assert column.outlier_percentage == 20.0
    assert column.examples_shown == 2
    assert column.examples_truncated is True
    assert [example.row_number for example in column.examples] == [21, 22]
    assert [example.value for example in column.examples] == [1000.0, 1001.0]
    assert two_examples.outlier_cell_count == 5
    assert two_examples.evaluated_numeric_cell_count == 25

    no_examples = analyze_outliers(frame, max_examples=0)
    column = no_examples.columns[0]
    assert column.outlier_count == 5
    assert column.examples == ()
    assert column.examples_shown == 0
    assert column.examples_truncated is True


def test_negative_example_limit_is_rejected():
    frame = pd.DataFrame({"value": ["1", "2"]})

    with pytest.raises(ValueError, match="max_examples"):
        analyze_outliers(frame, max_examples=-1)


def test_missing_tokens_from_m1_are_excluded_and_customizable():
    frame = frame_from_values([*range(1, 11), "NA"])

    default_summary = analyze_outliers(frame)
    custom_summary = analyze_outliers(frame, missing_tokens=("",))

    assert default_summary.evaluated_numeric_cell_count == 10
    assert default_summary.columns[0].non_numeric_excluded_count == 0
    assert custom_summary.evaluated_numeric_cell_count == 10
    assert custom_summary.columns[0].non_numeric_excluded_count == 1
    assert custom_summary.columns[0].outlier_count == 0
    assert frame.loc[10, "value"] == "NA"


def test_decimal_column_accepts_integer_values_and_uses_float_math():
    values = ["1.5", "2.0", "3.5", "4.5", "5.5", "6.5", "7.5", "8.5", "9.5", "10.5", 11]
    summary = analyze_outliers(frame_from_values(values))
    column = summary.columns[0]

    assert column.inferred_type == "decimal"
    assert column.valid_numeric_count == 11
    assert column.non_numeric_excluded_count == 0
    assert column.outlier_count == 0
    assert np.isfinite(column.q1)
    assert np.isfinite(column.q3)


def test_decimal_value_in_integer_dominant_column_stays_in_iqr_screen():
    values = [*range(1, 10), "9.5", 100, "001"]
    summary = analyze_outliers(frame_from_values(values))
    column = summary.columns[0]

    assert column.inferred_type == "integer"
    # The decimal 9.5 is a valid numeric value; the zero-padded 001 is an
    # identifier-like text value and is excluded as non-numeric.
    assert column.valid_numeric_count == 11
    assert column.non_numeric_excluded_count == 1
    assert column.non_finite_excluded_count == 0
    assert column.outlier_count == 1
    assert column.examples[0].row_number == 11
    assert column.examples[0].raw_value == "100"
    assert column.examples[0].value == 100.0


def test_summary_is_strictly_json_serializable():
    values = [-100, *range(1, 11), 100]
    summary = analyze_outliers(frame_from_values(values))

    payload = json.loads(json.dumps(summary.to_dict(), allow_nan=False))

    assert payload["applicable"] is True
    assert payload["evaluated_numeric_cell_count"] == 12
    assert payload["outlier_cell_count"] == 2
    assert payload["outlier_percentage"] == 16.67
    assert payload["quantile_method"] == "linear"
    assert payload["columns"][0]["lower_fence"] == -5.5
    assert payload["columns"][0]["upper_fence"] == 16.5
    assert payload["columns"][0]["examples"][0]["row_number"] == 1
