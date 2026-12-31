import json

import pandas as pd
import pytest

from datalens.core import analyze_consistency, load_csv


def by_name(summary):
    return {column.column: column for column in summary.columns}


def test_detects_type_inconsistencies_in_confident_columns():
    raw = (
        "id,amount,count\n"
        "001,10.50,1\n"
        "002,20.00,2\n"
        "003,N/A,3\n"
        "004,not a number,4\n"
        "005,30.25,3.5\n"
        "006,40.00,5\n"
        "007,50.75,6\n"
    ).encode("utf-8")
    dataset = load_csv(raw, "transactions.csv")
    before = dataset.frame.copy(deep=True)

    summary = analyze_consistency(dataset.frame)
    columns = by_name(summary)

    assert summary.applicable is True
    assert summary.total_rows == 7
    assert summary.total_columns == 3
    assert summary.evaluated_column_count == 3
    assert summary.evaluated_cell_count == 20
    assert summary.inconsistent_cell_count == 2
    assert summary.inconsistent_percentage == 10.0
    assert summary.type_inconsistent_cell_count == 2
    assert summary.format_inconsistent_cell_count == 0
    assert summary.uncertain_column_count == 0
    assert summary.uncertain_columns == ()
    assert summary.empty_columns == ()

    assert set(columns) == {"id", "amount", "count"}
    assert columns["id"].inferred_type == "text"
    assert columns["id"].inconsistent_cell_count == 0
    assert columns["amount"].inferred_type == "decimal"
    assert columns["amount"].type_confidence == 0.833
    assert columns["amount"].evaluated_value_count == 6
    assert columns["amount"].inconsistent_cell_count == 1
    assert columns["amount"].inconsistent_percentage == 16.67
    assert columns["amount"].type_inconsistent_count == 1
    assert columns["amount"].format_inconsistent_count == 0
    assert columns["amount"].dominant_date_format is None
    assert columns["amount"].date_format_counts == {}
    assert columns["amount"].examples_shown == 1
    assert columns["amount"].examples_truncated is False
    assert columns["amount"].examples[0].to_dict() == {
        "row_number": 4,
        "value": "not a number",
        "value_truncated": False,
        "reason": "type_mismatch",
        "observed_type": "text",
    }
    assert columns["count"].inferred_type == "integer"
    assert columns["count"].evaluated_value_count == 7
    assert columns["count"].inconsistent_cell_count == 1
    assert columns["count"].inconsistent_percentage == 14.29
    assert columns["count"].examples[0].row_number == 5
    assert columns["count"].examples[0].value == "3.5"
    assert columns["count"].examples[0].observed_type == "decimal"

    pd.testing.assert_frame_equal(dataset.frame, before)


def test_integer_values_are_compatible_with_decimal_dominant_column():
    raw = (
        "ratio\n1.5\n2.5\n3.5\n4.5\n5.5\n6.5\n7.5\n8.5\n4\n"
    ).encode("utf-8")
    dataset = load_csv(raw, "ratios.csv")

    summary = analyze_consistency(dataset.frame)
    column = by_name(summary)["ratio"]

    assert column.inferred_type == "decimal"
    assert column.type_confidence == 0.889
    assert column.evaluated_value_count == 9
    assert column.inconsistent_cell_count == 0
    assert summary.inconsistent_cell_count == 0
    assert summary.inconsistent_percentage == 0.0


def test_text_column_flags_minority_typed_value_but_not_zero_padded_ids():
    raw = (
        "id,label\n"
        "001,alpha\n"
        "002,beta\n"
        "003,gamma\n"
        "004,delta\n"
        "005,epsilon\n"
        "006,zeta\n"
        "007,eta\n"
        "008,42\n"
    ).encode("utf-8")

    summary = analyze_consistency(load_csv(raw, "labels.csv").frame)
    columns = by_name(summary)

    assert columns["id"].inferred_type == "text"
    assert columns["id"].inconsistent_cell_count == 0
    assert columns["label"].inferred_type == "text"
    assert columns["label"].inconsistent_cell_count == 1
    assert columns["label"].examples[0].row_number == 8
    assert columns["label"].examples[0].value == "42"
    assert columns["label"].examples[0].observed_type == "integer"
    assert summary.evaluated_cell_count == 16
    assert summary.inconsistent_cell_count == 1
    assert summary.inconsistent_percentage == 6.25


def test_zero_padded_value_in_numeric_column_is_not_flagged_as_inconsistency():
    raw = (
        "id,score\n"
        "001,1\n"
        "002,2\n"
        "003,3\n"
        "004,4\n"
        "005,5\n"
        "006,6\n"
        "007,7\n"
        "008,8\n"
        "009,9\n"
        "0010,010\n"
    ).encode("utf-8")

    summary = analyze_consistency(load_csv(raw, "padded-score.csv").frame)
    columns = by_name(summary)

    # score is confidently integer; the zero-padded value is identifier-like
    # ambiguity rather than a confirmed type inconsistency.
    assert columns["score"].inferred_type == "integer"
    assert columns["score"].type_confidence == 0.9
    assert columns["score"].evaluated_value_count == 10
    assert columns["score"].inconsistent_cell_count == 0
    assert columns["score"].examples == ()

    # A zero-padded text column is confidently text and has nothing to flag.
    assert columns["id"].inferred_type == "text"
    assert columns["id"].inconsistent_cell_count == 0
    assert summary.inconsistent_cell_count == 0


def test_decimal_value_in_integer_dominant_column_is_flagged_as_type_mismatch():
    raw = (
        "count\n1\n2\n3\n4\n5\n6\n7\n8\n9\n3.5\n"
    ).encode("utf-8")

    column = by_name(analyze_consistency(load_csv(raw, "half.csv").frame))["count"]

    assert column.inferred_type == "integer"
    assert column.type_confidence == 0.9
    assert column.type_inconsistent_count == 1
    assert column.format_inconsistent_count == 0
    assert column.inconsistent_cell_count == 1
    assert column.examples[0].row_number == 10
    assert column.examples[0].value == "3.5"
    assert column.examples[0].observed_type == "decimal"


def test_uncertain_columns_are_reported_separately_and_not_counted():
    raw = (
        "id,mixed\n"
        "001,1\n"
        "002,2\n"
        "003,3\n"
        "004,4\n"
        "005,5\n"
        "006,alpha\n"
        "007,beta\n"
        "008,gamma\n"
        "009,delta\n"
        "010,epsilon\n"
    ).encode("utf-8")
    dataset = load_csv(raw, "mixed.csv")
    before = dataset.frame.copy(deep=True)

    summary = analyze_consistency(dataset.frame)

    assert summary.applicable is True
    assert summary.evaluated_column_count == 1
    assert [column.column for column in summary.columns] == ["id"]
    assert summary.evaluated_cell_count == 10
    assert summary.inconsistent_cell_count == 0
    assert summary.uncertain_column_count == 1
    uncertain = summary.uncertain_columns[0]
    assert uncertain.to_dict() == {
        "column": "mixed",
        "inferred_type": "mixed",
        "confidence": 0.5,
        "type_counts": {
            "boolean": 0,
            "integer": 5,
            "decimal": 0,
            "date": 0,
            "text": 5,
        },
        "non_missing_count": 10,
        "reason": "no_clear_dominant_type",
    }
    pd.testing.assert_frame_equal(dataset.frame, before)


def test_only_uncertain_columns_makes_category_not_applicable():
    dataset = load_csv(
        b"mixed\n1\n2\nalpha\nbeta\n",
        "all-uncertain.csv",
    )

    summary = analyze_consistency(dataset.frame)

    assert summary.applicable is False
    assert summary.evaluated_column_count == 0
    assert summary.evaluated_cell_count == 0
    assert summary.inconsistent_cell_count == 0
    assert summary.inconsistent_percentage == 0.0
    assert summary.uncertain_column_count == 1
    assert summary.columns == ()


def test_eighty_percent_boundary_is_confident_but_seventy_five_is_uncertain():
    confident = load_csv(
        (
            "value\n1\n2\n3\n4\n5\n6\n7\n8\noops\nbad\n"
        ).encode("utf-8"),
        "boundary.csv",
    ).frame
    uncertain = load_csv(
        b"value\n1\n2\n3\n4\n5\n6\n7\noops\nbad\nbad\n",
        "below.csv",
    ).frame

    confident_summary = analyze_consistency(confident)
    uncertain_summary = analyze_consistency(uncertain)

    assert confident_summary.evaluated_column_count == 1
    assert confident_summary.inconsistent_cell_count == 2
    assert confident_summary.columns[0].inferred_type == "integer"
    assert confident_summary.columns[0].type_confidence == 0.8
    assert confident_summary.uncertain_column_count == 0

    assert uncertain_summary.evaluated_column_count == 0
    assert uncertain_summary.inconsistent_cell_count == 0
    assert uncertain_summary.uncertain_column_count == 1
    assert uncertain_summary.uncertain_columns[0].confidence == 0.7


def test_custom_dominance_threshold_can_evaluate_a_mixed_column():
    frame = load_csv(b"value\n1\n2\n3\noops\n", "custom.csv").frame

    default_summary = analyze_consistency(frame)
    custom_summary = analyze_consistency(frame, dominance_threshold=0.7)

    assert default_summary.evaluated_column_count == 0
    assert default_summary.uncertain_column_count == 1
    assert custom_summary.evaluated_column_count == 1
    assert custom_summary.inconsistent_cell_count == 1
    assert custom_summary.columns[0].type_confidence == 0.75
    assert custom_summary.columns[0].examples[0].value == "oops"


def test_empty_columns_are_reported_separately_from_uncertain_columns():
    dataset = load_csv(
        b"id,blank\n001,\n002,N/A\n",
        "blank.csv",
    )

    summary = analyze_consistency(dataset.frame)

    assert summary.empty_columns == ("blank",)
    assert summary.uncertain_columns == ()
    assert summary.evaluated_column_count == 1
    assert [column.column for column in summary.columns] == ["id"]
    assert summary.evaluated_cell_count == 2


def test_zero_row_frame_avoids_division_by_zero_and_marks_not_applicable():
    frame = pd.DataFrame(
        {
            "a": pd.Series(dtype="object"),
            "b": pd.Series(dtype="object"),
        }
    )

    summary = analyze_consistency(frame)

    assert summary.applicable is False
    assert summary.total_rows == 0
    assert summary.evaluated_cell_count == 0
    assert summary.inconsistent_percentage == 0.0
    assert summary.empty_columns == ("a", "b")
    assert summary.columns == ()


def test_custom_missing_tokens_change_consistency_exactly_like_m1():
    dataset = load_csv(
        b"score\n1.5\n2.5\n3.5\n4.5\n5.5\n6.5\n7.5\n8.5\n9.5\nNA\n",
        "scores.csv",
    ).frame

    default_summary = analyze_consistency(dataset)
    custom_summary = analyze_consistency(dataset, missing_tokens=("",))

    default_column = default_summary.columns[0]
    custom_column = custom_summary.columns[0]

    assert default_column.evaluated_value_count == 9
    assert default_column.inconsistent_cell_count == 0
    assert custom_column.evaluated_value_count == 10
    assert custom_column.inconsistent_cell_count == 1
    assert custom_column.examples[0].row_number == 10
    assert custom_column.examples[0].value == "NA"
    assert dataset.loc[9, "score"] == "NA"


def test_detects_minority_unambiguous_date_format_and_ignores_ambiguous_dates():
    raw = (
        "when\n"
        "2024-01-01\n"
        "2024-01-02\n"
        "2024-01-03\n"
        "2024-01-04\n"
        "2024-01-05\n"
        "2024-01-06\n"
        "2024-01-07\n"
        "2024-01-08\n"
        "2024-01-09\n"
        "31/12/2024\n"
        "01/02/2024\n"
    ).encode("utf-8")
    dataset = load_csv(raw, "dates.csv")
    before = dataset.frame.copy(deep=True)

    summary = analyze_consistency(dataset.frame)
    column = by_name(summary)["when"]

    assert column.inferred_type == "date"
    assert column.evaluated_value_count == 11
    assert column.inconsistent_cell_count == 1
    assert column.inconsistent_percentage == 9.09
    assert column.type_inconsistent_count == 0
    assert column.format_inconsistent_count == 1
    assert column.dominant_date_format == "iso_dash"
    assert column.format_confidence == 0.9
    assert column.format_uncertain is False
    assert column.ambiguous_date_count == 1
    assert column.date_format_counts == {
        "iso_dash": 9,
        "slash_ambiguous": 1,
        "slash_dmy": 1,
    }
    assert column.examples_shown == 1
    assert column.examples[0].to_dict() == {
        "row_number": 10,
        "value": "31/12/2024",
        "value_truncated": False,
        "reason": "date_format_mismatch",
        "date_format_family": "slash_dmy",
    }
    assert summary.format_inconsistent_cell_count == 1
    pd.testing.assert_frame_equal(dataset.frame, before)

    payload = json.loads(json.dumps(summary.to_dict(), allow_nan=False))
    assert payload["columns"][0]["dominant_date_format"] == "iso_dash"
    assert payload["columns"][0]["examples"][0]["reason"] == "date_format_mismatch"


def test_ambiguous_dates_are_not_flagged_against_dmy_dominance():
    raw = (
        "when\n"
        "31/01/2024\n"
        "29/02/2024\n"
        "31/03/2024\n"
        "30/04/2024\n"
        "31/05/2024\n"
        "30/06/2024\n"
        "31/07/2024\n"
        "31/08/2024\n"
        "01/02/2024\n"
        "02/03/2024\n"
    ).encode("utf-8")

    column = by_name(
        analyze_consistency(load_csv(raw, "dmy.csv").frame)
    )["when"]

    assert column.inferred_type == "date"
    assert column.dominant_date_format == "slash_dmy"
    assert column.format_confidence == 1.0
    assert column.format_uncertain is False
    assert column.ambiguous_date_count == 2
    assert column.format_inconsistent_count == 0
    assert column.inconsistent_cell_count == 0
    assert column.date_format_counts == {
        "slash_ambiguous": 2,
        "slash_dmy": 8,
    }


def test_all_ambiguous_dates_leave_format_undetermined_without_flags():
    raw = (
        "when\n"
        "01/02/2024\n"
        "02/03/2024\n"
        "03/04/2024\n"
        "04/05/2024\n"
        "05/06/2024\n"
    ).encode("utf-8")

    column = by_name(
        analyze_consistency(load_csv(raw, "ambiguous.csv").frame)
    )["when"]

    assert column.inferred_type == "date"
    assert column.dominant_date_format is None
    assert column.format_confidence is None
    assert column.format_uncertain is True
    assert column.ambiguous_date_count == 5
    assert column.date_format_counts == {"slash_ambiguous": 5}
    assert column.inconsistent_cell_count == 0


def test_date_format_dominance_uses_eighty_percent_threshold():
    confident_values = [
        "2024-01-01",
        "2024-01-02",
        "2024-01-03",
        "2024-01-04",
        "2024-01-05",
        "2024-01-06",
        "2024-01-07",
        "2024-01-08",
        "31/12/2024",
        "30/12/2024",
    ]
    uncertain_values = [
        "2024-01-01",
        "2024-01-02",
        "2024-01-03",
        "2024-01-04",
        "2024-01-05",
        "2024-01-06",
        "2024-01-07",
        "31/12/2024",
        "30/12/2024",
        "29/12/2024",
    ]
    confident = by_name(
        analyze_consistency(
            load_csv(
                ("when\n" + "\n".join(confident_values) + "\n").encode("utf-8"),
                "format-boundary.csv",
            ).frame
        )
    )["when"]
    uncertain = by_name(
        analyze_consistency(
            load_csv(
                ("when\n" + "\n".join(uncertain_values) + "\n").encode("utf-8"),
                "format-below.csv",
            ).frame
        )
    )["when"]

    assert confident.dominant_date_format == "iso_dash"
    assert confident.format_confidence == 0.8
    assert confident.format_uncertain is False
    assert confident.format_inconsistent_count == 2
    assert confident.inconsistent_cell_count == 2

    assert uncertain.dominant_date_format is None
    assert uncertain.format_confidence == 0.7
    assert uncertain.format_uncertain is True
    assert uncertain.format_inconsistent_count == 0
    assert uncertain.inconsistent_cell_count == 0


def test_date_format_tie_stays_uncertain_even_with_low_custom_threshold():
    values = [
        "31/01/2024",
        "29/02/2024",
        "31/03/2024",
        "30/04/2024",
        "31/05/2024",
        "01/31/2024",
        "02/29/2024",
        "03/31/2024",
        "04/30/2024",
        "05/31/2024",
    ]
    raw = ("when\n" + "\n".join(values) + "\n").encode("utf-8")

    column = by_name(
        analyze_consistency(
            load_csv(raw, "format-tie.csv").frame,
            date_format_dominance_threshold=0.5,
        )
    )["when"]

    assert column.inferred_type == "date"
    assert column.dominant_date_format is None
    assert column.format_confidence == 0.5
    assert column.format_uncertain is True
    assert column.format_inconsistent_count == 0
    assert column.date_format_counts == {"slash_dmy": 5, "slash_mdy": 5}


def test_split_unambiguous_date_families_leave_format_undetermined():
    values = [
        "31/01/2024",
        "29/02/2024",
        "31/03/2024",
        "30/04/2024",
        "31/05/2024",
        "01/31/2024",
        "02/29/2024",
        "03/31/2024",
        "04/30/2024",
        "05/31/2024",
        "01/02/2024",
        "02/03/2024",
    ]
    raw = ("when\n" + "\n".join(values) + "\n").encode("utf-8")

    column = by_name(
        analyze_consistency(load_csv(raw, "split-formats.csv").frame)
    )["when"]

    assert column.inferred_type == "date"
    assert column.dominant_date_format is None
    assert column.format_confidence == 0.5
    assert column.format_uncertain is True
    assert column.ambiguous_date_count == 2
    assert column.date_format_counts == {
        "slash_ambiguous": 2,
        "slash_dmy": 5,
        "slash_mdy": 5,
    }
    assert column.format_inconsistent_count == 0
    assert column.inconsistent_cell_count == 0


def test_non_date_value_in_date_column_is_counted_once_as_type_mismatch():
    raw = (
        "when\n"
        "2024-01-01\n"
        "2024-01-02\n"
        "2024-01-03\n"
        "2024-01-04\n"
        "2024-01-05\n"
        "2024-01-06\n"
        "2024-01-07\n"
        "2024-01-08\n"
        "2024-01-09\n"
        "not-a-date\n"
    ).encode("utf-8")

    column = by_name(
        analyze_consistency(load_csv(raw, "bad-date.csv").frame)
    )["when"]

    assert column.inferred_type == "date"
    assert column.type_inconsistent_count == 1
    assert column.format_inconsistent_count == 0
    assert column.inconsistent_cell_count == 1
    assert column.dominant_date_format == "iso_dash"
    assert column.format_confidence == 1.0
    assert column.examples[0].row_number == 10
    assert column.examples[0].value == "not-a-date"
    assert column.examples[0].reason == "type_mismatch"
    assert column.examples[0].observed_type == "text"
    assert column.examples[0].date_format_family is None


def test_examples_are_limited_per_column_and_long_values_are_truncated():
    rows = [
        "1.5",
        "2.5",
        "3.5",
        "4.5",
        "x" * 120,
        *[f"{value}.5" for value in range(6, 20)],
        "oops",
    ]
    raw = ("value\n" + "\n".join(rows) + "\n").encode("utf-8")
    frame = load_csv(raw, "long-values.csv").frame

    one_example = analyze_consistency(frame, max_examples_per_column=1)
    column = by_name(one_example)["value"]

    assert column.inferred_type == "decimal"
    assert column.evaluated_value_count == 20
    assert column.inconsistent_cell_count == 2
    assert column.inconsistent_percentage == 10.0
    assert column.examples_shown == 1
    assert column.examples_truncated is True
    assert column.examples[0].row_number == 5
    assert column.examples[0].value == ("x" * 80) + "..."
    assert len(column.examples[0].value) == 83
    assert column.examples[0].value_truncated is True

    two_examples = analyze_consistency(frame, max_examples_per_column=2)
    column = by_name(two_examples)["value"]
    assert column.examples_shown == 2
    assert column.examples_truncated is False
    assert column.examples[1].row_number == 20
    assert column.examples[1].value == "oops"
    assert column.examples[1].value_truncated is False


def test_no_examples_still_returns_exact_counts():
    frame = load_csv(
        b"value\n1\n2\n3\n4\n5\n6\n7\n8\nalpha\n",
        "no-examples.csv",
    ).frame

    summary = analyze_consistency(frame, max_examples_per_column=0)
    column = summary.columns[0]

    assert column.inconsistent_cell_count == 1
    assert column.examples == ()
    assert column.examples_shown == 0
    assert column.examples_truncated is True


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"dominance_threshold": 0}, "dominance_threshold"),
        ({"dominance_threshold": 1.1}, "dominance_threshold"),
        (
            {"date_format_dominance_threshold": 0},
            "date_format_dominance_threshold",
        ),
        (
            {"date_format_dominance_threshold": 1.2},
            "date_format_dominance_threshold",
        ),
        ({"max_examples_per_column": -1}, "max_examples_per_column"),
        ({"example_value_max_length": 0}, "example_value_max_length"),
    ],
)
def test_invalid_options_are_rejected(kwargs, message):
    frame = pd.DataFrame({"value": ["1", "2"]})

    with pytest.raises(ValueError, match=message):
        analyze_consistency(frame, **kwargs)


def test_inconsistent_cell_total_always_equals_type_plus_format_counts():
    raw = (
        "when,value\n"
        "2024-01-01,1\n"
        "2024-01-02,2\n"
        "2024-01-03,3\n"
        "2024-01-04,4\n"
        "2024-01-05,5\n"
        "2024-01-06,6\n"
        "2024-01-07,7\n"
        "2024-01-08,8\n"
        "31/12/2024,9\n"
        "01/02/2024,10\n"
        "bad-date,oops\n"
    ).encode("utf-8")

    summary = analyze_consistency(load_csv(raw, "reconcile.csv").frame)

    assert summary.inconsistent_cell_count == 3
    assert summary.type_inconsistent_cell_count == 2
    assert summary.format_inconsistent_cell_count == 1
    assert summary.evaluated_cell_count == 22
    assert summary.inconsistent_percentage == 13.64
