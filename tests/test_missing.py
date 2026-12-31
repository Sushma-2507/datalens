import json

import pandas as pd
import pytest

from datalens.core import (
    DEFAULT_MISSING_TOKENS,
    detect_missing,
    load_csv,
    missing_mask,
)

MISSING_CSV = (
    "id,name,age,score,note\n"
    "001,Asha,25,10.5,ok\n"
    "002,,N/A,NA,\n"
    "003,Ravi,30, null ,-\n"
    "004,Meera,?,nan,missing\n"
).encode("utf-8")


def test_default_missing_token_list_is_explicit():
    assert DEFAULT_MISSING_TOKENS == (
        "",
        "NA",
        "N/A",
        "NaN",
        "NULL",
        "None",
        "nil",
        "missing",
        "?",
        "-",
    )


def test_detects_missing_values_and_per_column_statistics():
    dataset = load_csv(MISSING_CSV, "people.csv")

    summary = detect_missing(dataset.frame)
    by_column = {column.column: column for column in summary.columns}

    assert summary.total_cells == 20
    assert summary.total_missing == 9
    assert summary.overall_percentage == 45.0
    assert by_column["id"].missing_count == 0
    assert by_column["id"].missing_percentage == 0.0
    assert by_column["name"].missing_count == 1
    assert by_column["name"].missing_percentage == 25.0
    assert by_column["age"].missing_count == 2
    assert by_column["age"].missing_percentage == 50.0
    assert by_column["score"].missing_count == 3
    assert by_column["score"].missing_percentage == 75.0
    assert by_column["note"].missing_count == 3
    assert by_column["note"].missing_percentage == 75.0
    assert summary.tokens == DEFAULT_MISSING_TOKENS


def test_detection_does_not_modify_raw_cells():
    dataset = load_csv(MISSING_CSV, "people.csv")
    before = dataset.frame.copy(deep=True)

    detect_missing(dataset.frame)

    pd.testing.assert_frame_equal(dataset.frame, before)
    assert dataset.frame.loc[1, "age"] == "N/A"
    assert dataset.frame.loc[2, "score"] == " null "
    assert dataset.frame.loc[1, "note"] == ""
    assert dataset.frame.loc[2, "note"] == "-"


def test_matching_is_case_insensitive_and_trims_surrounding_whitespace():
    frame = pd.DataFrame(
        {
            "value": [" n/a ", "Null", "  ", "-", " NONE ", "ok"],
            "other": ["N/A note", "N/A.", "not available", "nil", "?", "none"],
        }
    )

    mask = missing_mask(frame["value"])

    assert mask.tolist() == [True, True, True, True, True, False]


def test_only_whole_cells_match_tokens():
    dataset = load_csv(
        b"id,note\n1,N/A note\n2,N/A.\n3,not available\n4, none \n",
        "notes.csv",
    )

    summary = detect_missing(dataset.frame)
    by_column = {column.column: column for column in summary.columns}

    assert by_column["note"].missing_count == 1
    assert by_column["note"].missing_percentage == 25.0
    assert by_column["note"].missing_count != 4


def test_custom_tokens_replace_defaults():
    frame = pd.DataFrame({"value": ["", "NA", "unknown", "UNKNOWN ", "ok"]})

    summary = detect_missing(frame, tokens=("", "unknown"))

    assert summary.total_missing == 3
    assert summary.columns[0].missing_percentage == 60.0
    assert summary.tokens == ("", "unknown")


def test_custom_token_iterable_is_consumed_once_for_all_columns():
    frame = pd.DataFrame({"a": ["", "x"], "b": ["unknown", "y"]})
    tokens = (token for token in ("", "unknown"))

    summary = detect_missing(frame, tokens=tokens)

    assert summary.total_missing == 2
    assert [column.missing_count for column in summary.columns] == [1, 1]


def test_empty_dataframe_avoids_division_by_zero():
    frame = pd.DataFrame(
        {
            "a": pd.Series(dtype="object"),
            "b": pd.Series(dtype="object"),
        }
    )

    summary = detect_missing(frame)

    assert summary.total_cells == 0
    assert summary.total_missing == 0
    assert summary.overall_percentage == 0.0
    assert [column.missing_count for column in summary.columns] == [0, 0]
    assert [column.missing_percentage for column in summary.columns] == [0.0, 0.0]


def test_column_where_every_value_is_missing():
    frame = pd.DataFrame({"a": ["", "N/A", " null "]})

    summary = detect_missing(frame)

    assert summary.total_missing == 3
    assert summary.columns[0].missing_percentage == 100.0


def test_actual_pandas_missing_values_are_treated_as_missing():
    frame = pd.DataFrame({"a": ["ok", None, float("nan")]})

    summary = detect_missing(frame)

    assert summary.total_missing == 2


def test_missing_summary_is_json_serializable_without_nan_values():
    summary = detect_missing(load_csv(MISSING_CSV, "people.csv").frame)

    payload = json.loads(json.dumps(summary.to_dict(), allow_nan=False))

    assert payload["total_missing"] == 9
    assert payload["overall_percentage"] == 45.0
    assert payload["columns"][1] == {
        "column": "name",
        "missing_count": 1,
        "missing_percentage": 25.0,
    }


def test_invalid_series_input_is_not_mutated():
    series = pd.Series([" N/A ", "", "ok"], dtype="object")
    original = series.copy(deep=True)

    result = missing_mask(series)

    assert result.dtype == bool
    pd.testing.assert_series_equal(series, original)
