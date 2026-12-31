import json

import pandas as pd
import pytest

from datalens.core import analyze_duplicates, load_csv

DUPLICATE_CSV = (
    "id,name,city\n"
    "1,Asha,Kochi\n"
    "2,Ravi,Delhi\n"
    "1,Asha,Kochi\n"
    "1,Asha,Kochi\n"
    "2,Ravi,Delhi\n"
    "3,Meera,Chennai\n"
    "3,Meera,Chennai\n"
    "4,John,Mumbai\n"
).encode("utf-8")


def test_detects_groups_and_distinguishes_extra_from_participating_rows():
    dataset = load_csv(DUPLICATE_CSV, "people.csv")
    before = dataset.frame.copy(deep=True)

    summary = analyze_duplicates(dataset.frame)

    assert summary.applicable is True
    assert summary.total_rows == 8
    assert summary.duplicate_group_count == 3
    assert summary.rows_in_duplicate_groups == 7
    assert summary.extra_duplicate_rows == 4
    assert summary.extra_duplicate_percentage == 50.0
    assert summary.rows_in_duplicate_groups_percentage == 87.5
    assert summary.groups_shown == 3
    assert summary.groups_truncated is False
    assert summary.max_row_references == 5

    first, second, third = summary.groups
    assert first.occurrence_count == 3
    assert first.extra_count == 2
    assert first.row_numbers == (1, 3, 4)
    assert first.extra_row_numbers == (3, 4)
    assert first.row_numbers_truncated is False
    assert first.extra_row_numbers_truncated is False

    assert second.row_numbers == (2, 5)
    assert second.extra_row_numbers == (5,)
    assert third.row_numbers == (6, 7)
    assert third.extra_row_numbers == (7,)

    pd.testing.assert_frame_equal(dataset.frame, before)


def test_all_unique_rows_produce_no_duplicate_groups():
    dataset = load_csv(b"id,name\n001,Asha\n002,Ravi\n", "unique.csv")

    summary = analyze_duplicates(dataset.frame)

    assert summary.applicable is True
    assert summary.total_rows == 2
    assert summary.duplicate_group_count == 0
    assert summary.rows_in_duplicate_groups == 0
    assert summary.extra_duplicate_rows == 0
    assert summary.extra_duplicate_percentage == 0.0
    assert summary.rows_in_duplicate_groups_percentage == 0.0
    assert summary.groups == ()
    assert summary.groups_shown == 0
    assert summary.groups_truncated is False


def test_duplicates_are_exact_raw_row_matches_across_all_columns():
    dataset = load_csv(
        b"a,b\n1,NA\n1,\n 1,NA\n1, Asha\n1,Asha\n1,\n",
        "raw-exact.csv",
    )

    summary = analyze_duplicates(dataset.frame)

    assert summary.total_rows == 6
    assert summary.duplicate_group_count == 1
    assert summary.extra_duplicate_rows == 1
    assert summary.rows_in_duplicate_groups == 2
    assert summary.groups[0].row_numbers == (2, 6)
    assert summary.groups[0].extra_row_numbers == (6,)


def test_row_references_and_groups_are_limited_but_totals_are_complete():
    values = ["A"] * 10 + ["B"] * 5 + ["C"] * 2 + ["U"]
    raw = ("value\n" + "\n".join(values) + "\n").encode("utf-8")
    dataset = load_csv(raw, "many-duplicates.csv")

    summary = analyze_duplicates(
        dataset.frame,
        max_groups=2,
        max_row_references=2,
    )

    assert summary.total_rows == 18
    assert summary.duplicate_group_count == 3
    assert summary.rows_in_duplicate_groups == 17
    assert summary.extra_duplicate_rows == 14
    assert summary.extra_duplicate_percentage == 77.78
    assert summary.rows_in_duplicate_groups_percentage == 94.44
    assert summary.groups_shown == 2
    assert summary.groups_truncated is True

    first, second = summary.groups
    assert first.occurrence_count == 10
    assert first.extra_count == 9
    assert first.row_numbers == (1, 2)
    assert first.extra_row_numbers == (2, 3)
    assert first.row_numbers_truncated is True
    assert first.extra_row_numbers_truncated is True

    assert second.occurrence_count == 5
    assert second.extra_count == 4
    assert second.row_numbers == (11, 12)
    assert second.extra_row_numbers == (12, 13)
    assert second.row_numbers_truncated is True
    assert second.extra_row_numbers_truncated is True


def test_zero_limits_return_totals_without_references():
    dataset = load_csv(b"value\nA\nA\nB\n", "small.csv")

    summary = analyze_duplicates(
        dataset.frame,
        max_groups=0,
        max_row_references=0,
    )

    assert summary.duplicate_group_count == 1
    assert summary.extra_duplicate_rows == 1
    assert summary.groups == ()
    assert summary.groups_shown == 0
    assert summary.groups_truncated is True


@pytest.mark.parametrize(
    ("argument", "message"),
    [
        ({"max_groups": -1}, "max_groups"),
        ({"max_row_references": -1}, "max_row_references"),
    ],
)
def test_negative_limits_are_rejected(argument, message):
    frame = pd.DataFrame({"a": ["x", "x"]})

    with pytest.raises(ValueError, match=message):
        analyze_duplicates(frame, **argument)


def test_empty_frame_avoids_division_by_zero():
    frame = pd.DataFrame(
        {
            "a": pd.Series(dtype="object"),
            "b": pd.Series(dtype="object"),
        }
    )

    summary = analyze_duplicates(frame)

    assert summary.applicable is False
    assert summary.total_rows == 0
    assert summary.extra_duplicate_rows == 0
    assert summary.extra_duplicate_percentage == 0.0
    assert summary.rows_in_duplicate_groups_percentage == 0.0
    assert summary.groups == ()


def test_summary_is_strictly_json_serializable():
    summary = analyze_duplicates(load_csv(DUPLICATE_CSV, "people.csv").frame)

    payload = json.loads(json.dumps(summary.to_dict(), allow_nan=False))

    assert payload["total_rows"] == 8
    assert payload["rows_in_duplicate_groups"] == 7
    assert payload["extra_duplicate_rows"] == 4
    assert payload["groups_shown"] == 3
    assert payload["groups"][0] == {
        "occurrence_count": 3,
        "extra_count": 2,
        "row_numbers": [1, 3, 4],
        "extra_row_numbers": [3, 4],
        "row_numbers_truncated": False,
        "extra_row_numbers_truncated": False,
    }
