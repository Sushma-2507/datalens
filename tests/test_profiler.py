import json

import pandas as pd
import pytest

from datalens.core import (
    DEFAULT_MISSING_TOKENS,
    TYPE_DOMINANCE_THRESHOLD,
    build_profile,
    infer_column_type,
    load_csv,
)


def make_people_csv(row_count=12):
    rows = ["id,count,ratio,active,joined,name,note"]
    for index in range(1, row_count + 1):
        rows.append(
            ",".join(
                [
                    f"{index:05d}",
                    str(index),
                    f"{index}.5",
                    "true" if index % 2 else "false",
                    f"2024-01-{index:02d}",
                    f"Name {index}",
                    "N/A" if index % 3 == 0 else "ok",
                ]
            )
        )
    return ("\n".join(rows) + "\n").encode("utf-8")


def test_builds_dataset_summary_types_preview_and_missing_stats():
    dataset = load_csv(make_people_csv(), "people.csv")
    before = dataset.frame.copy(deep=True)

    profile = build_profile(dataset)
    payload = profile.to_dict()

    assert payload["dataset"] == {
        "filename": "people.csv",
        "encoding": "utf-8",
        "row_count": 12,
        "column_count": 7,
        "column_names": ["id", "count", "ratio", "active", "joined", "name", "note"],
    }
    columns = {column["name"]: column for column in payload["columns"]}
    assert columns["id"]["inferred_type"] == "text"
    assert columns["id"]["type_confidence"] == 1.0
    assert columns["id"]["type_uncertain"] is False
    assert columns["count"]["inferred_type"] == "integer"
    assert columns["ratio"]["inferred_type"] == "decimal"
    assert columns["active"]["inferred_type"] == "boolean"
    assert columns["joined"]["inferred_type"] == "date"
    assert columns["name"]["inferred_type"] == "text"
    assert columns["note"]["inferred_type"] == "text"
    assert columns["note"]["missing_count"] == 4
    assert columns["note"]["missing_percentage"] == 33.33
    assert payload["preview"]["rows_shown"] == 10
    assert payload["preview"]["total_rows"] == 12
    assert payload["preview"]["truncated"] is True
    assert payload["preview"]["rows"][0] == [
        "00001",
        "1",
        "1.5",
        "true",
        "2024-01-01",
        "Name 1",
        "ok",
    ]
    assert payload["preview"]["rows"][-1][0] == "00010"
    assert payload["missing"]["total_missing"] == 4
    assert payload["missing"]["total_cells"] == 84
    assert payload["missing"]["overall_percentage"] == 4.76
    assert payload["missing"]["tokens"] == list(DEFAULT_MISSING_TOKENS)
    pd.testing.assert_frame_equal(dataset.frame, before)


def test_profile_result_is_strictly_json_serializable():
    profile = build_profile(load_csv(make_people_csv(3), "people.csv"))

    text = json.dumps(profile.to_dict(), allow_nan=False)
    payload = json.loads(text)

    assert payload["dataset"]["row_count"] == 3
    assert payload["preview"]["truncated"] is False


def test_preview_limit_and_truncation_flag():
    dataset = load_csv(b"id,name\n001,Asha\n002,Ravi\n003,Meera\n", "people.csv")

    two_rows = build_profile(dataset, preview_rows=2)
    assert two_rows.preview.rows == (("001", "Asha"), ("002", "Ravi"))
    assert two_rows.preview.rows_shown == 2
    assert two_rows.preview.truncated is True

    all_rows = build_profile(dataset, preview_rows=10)
    assert all_rows.preview.rows_shown == 3
    assert all_rows.preview.truncated is False

    no_rows = build_profile(dataset, preview_rows=0)
    assert no_rows.preview.rows == ()
    assert no_rows.preview.rows_shown == 0
    assert no_rows.preview.truncated is True


def test_negative_preview_row_limit_is_rejected():
    dataset = load_csv(b"id\n001\n", "people.csv")

    with pytest.raises(ValueError, match="preview_rows"):
        build_profile(dataset, preview_rows=-1)


def test_preview_preserves_zero_padding_spacing_and_missing_tokens():
    raw = b"id,code,note\n00123, 001 ,N/A\n00456,002,  keep me  \n"
    profile = build_profile(load_csv(raw, "raw.csv"))

    assert profile.preview.rows == (
        ("00123", " 001 ", "N/A"),
        ("00456", "002", "  keep me  "),
    )
    by_column = {column.name: column for column in profile.columns}
    assert by_column["id"].inferred_type == "text"
    assert by_column["code"].missing_count == 0
    assert by_column["note"].missing_count == 1


@pytest.mark.parametrize(
    ("values", "expected_type", "expected_confidence", "expected_uncertain"),
    [
        (["1", "2", "-3", "+4", "0"], "integer", 1.0, False),
        (["00123", "00456", "00789"], "text", 1.0, False),
        (["1", "2", "00123", "00456"], "mixed", 0.5, True),
        (["1.5", "2.0", ".5", "1e3", "-2E-2"], "decimal", 1.0, False),
        (["true", "FALSE", "True"], "boolean", 1.0, False),
        (["true", "false", "1", "0"], "mixed", 0.5, True),
        (["2024-01-01", "2024-02-29", "2023-12-31"], "date", 1.0, False),
        (["31/12/2024", "01/02/2024"], "date", 1.0, False),
        (["2024-01-01", "01/02/2024"], "date", 1.0, False),
        (["2024-02-30", "2024-01-01"], "mixed", 0.5, True),
        (["Asha", "Ravi", "Meera"], "text", 1.0, False),
        (["", "N/A", " null "], "empty", 0.0, False),
        (["1", "2", "NA"], "integer", 1.0, False),
    ],
)
def test_conservative_type_inference_cases(
    values, expected_type, expected_confidence, expected_uncertain
):
    result = infer_column_type(pd.Series(values, dtype="object"))

    assert result.inferred_type == expected_type
    assert result.confidence == expected_confidence
    assert result.uncertain is expected_uncertain


def test_type_inference_requires_eighty_percent_dominance():
    at_threshold = pd.Series(
        ["1", "2", "3", "4", "5", "6", "7", "8", "oops", "bad"],
        dtype="object",
    )
    below_threshold = pd.Series(
        ["1", "2", "3", "4", "5", "6", "7", "oops", "bad", "bad"],
        dtype="object",
    )

    confident = infer_column_type(at_threshold)
    uncertain = infer_column_type(below_threshold)

    assert TYPE_DOMINANCE_THRESHOLD == 0.8
    assert confident.inferred_type == "integer"
    assert confident.confidence == 0.8
    assert confident.uncertain is False
    assert confident.type_counts == {
        "boolean": 0,
        "integer": 8,
        "decimal": 0,
        "date": 0,
        "text": 2,
    }
    assert uncertain.inferred_type == "mixed"
    assert uncertain.confidence == 0.7
    assert uncertain.uncertain is True
    assert uncertain.type_counts["integer"] == 7
    assert uncertain.type_counts["text"] == 3


def test_zero_padded_identifiers_are_never_treated_as_integers():
    identifiers = pd.Series(["001", "0002", "0", "10"], dtype="object")
    result = infer_column_type(identifiers)

    assert result.inferred_type == "mixed"
    assert result.uncertain is True
    assert result.type_counts["text"] == 2
    assert result.type_counts["integer"] == 2


@pytest.mark.parametrize("threshold", [0, -0.2, 1.01])
def test_invalid_dominance_threshold_is_rejected(threshold):
    with pytest.raises(ValueError, match="dominance_threshold"):
        infer_column_type(
            pd.Series(["1", "2"], dtype="object"),
            dominance_threshold=threshold,
        )


def test_custom_dominance_threshold_can_be_used():
    result = infer_column_type(
        pd.Series(["1", "2", "oops"], dtype="object"),
        dominance_threshold=0.6,
    )

    assert result.inferred_type == "integer"
    assert result.confidence == 0.667
    assert result.uncertain is False


def test_all_missing_column_is_empty_without_division_by_zero():
    dataset = load_csv(b"id,blank\n001,\n002,N/A\n", "blank.csv")

    profile = build_profile(dataset)
    by_column = {column.name: column for column in profile.columns}

    assert by_column["blank"].inferred_type == "empty"
    assert by_column["blank"].type_confidence == 0.0
    assert by_column["blank"].type_uncertain is False
    assert by_column["blank"].missing_count == 2
    assert by_column["blank"].missing_percentage == 100.0
    assert all(count == 0 for count in by_column["blank"].type_counts.values())


def test_custom_missing_tokens_flow_through_profile_and_type_inference():
    dataset = load_csv(b"id,value\n001,NA\n002,\n", "tokens.csv")

    default_profile = build_profile(dataset)
    custom_profile = build_profile(dataset, missing_tokens=("",))
    default_columns = {column.name: column for column in default_profile.columns}
    custom_columns = {column.name: column for column in custom_profile.columns}

    assert default_columns["value"].missing_count == 2
    assert default_columns["value"].inferred_type == "empty"
    assert custom_columns["value"].missing_count == 1
    assert custom_columns["value"].inferred_type == "text"
    assert custom_columns["value"].type_confidence == 1.0
    assert custom_profile.missing.tokens == ("",)
