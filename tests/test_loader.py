import codecs

import pandas as pd
import pytest

from datalens.core import DatasetValidationError, load_csv


def test_loads_valid_csv_and_preserves_raw_cells():
    raw = (
        "id,code,amount,active,created,note\n"
        "00123,001,10.50,true,2024-01-05,\"first, record\"\n"
        "00456,002,20.00,false,2024-01-06,  spaced  \n"
    ).encode("utf-8")

    dataset = load_csv(raw, "people.csv")

    assert dataset.filename == "people.csv"
    assert dataset.encoding == "utf-8"
    assert dataset.row_count == 2
    assert dataset.column_names == ("id", "code", "amount", "active", "created", "note")
    assert all(dtype == object for dtype in dataset.frame.dtypes)
    assert dataset.frame["id"].tolist() == ["00123", "00456"]
    assert dataset.frame["code"].tolist() == ["001", "002"]
    assert dataset.frame["amount"].tolist() == ["10.50", "20.00"]
    assert dataset.frame["note"].tolist() == ["first, record", "  spaced  "]


def test_accepts_uppercase_extension_and_display_only_base_name():
    dataset = load_csv(b"id\n001\n", r"C:\Users\student\Desktop\people.CSV")

    assert dataset.filename == "people.CSV"
    assert dataset.frame["id"].tolist() == ["001"]


@pytest.mark.parametrize("filename", [None, "", "   ", r"C:\folder\\", "/tmp/"])
def test_rejects_missing_filename(filename):
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id\n1\n", filename)

    assert error.value.code == "invalid_filename"


@pytest.mark.parametrize("filename", ["data.txt", "data.csv.exe", ".csv", "data"])
def test_rejects_non_csv_extension(filename):
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id\n1\n", filename)

    assert error.value.code == "invalid_extension"


@pytest.mark.parametrize("raw", [b"", codecs.BOM_UTF8, b" \n\t\r\n"])
def test_rejects_empty_file(raw):
    with pytest.raises(DatasetValidationError) as error:
        load_csv(raw, "empty.csv")

    assert error.value.code == "empty_file"


def test_decodes_utf8_with_bom_and_removes_bom_from_header():
    raw = codecs.BOM_UTF8 + b"id,city\n001,Kochi\n"

    dataset = load_csv(raw, "cities.csv")

    assert dataset.encoding == "utf-8-sig"
    assert dataset.column_names == ("id", "city")
    assert dataset.frame["city"].tolist() == ["Kochi"]


def test_falls_back_to_cp1252_for_excel_style_text():
    raw = "name,city\nJosé,São Paulo\n".encode("cp1252")

    dataset = load_csv(raw, "cities.csv")

    assert dataset.encoding == "cp1252"
    assert dataset.frame["name"].tolist() == ["José"]
    assert dataset.frame["city"].tolist() == ["São Paulo"]


def test_rejects_bytes_that_are_neither_utf8_nor_cp1252():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"name\n\x81\n", "binary.csv")

    assert error.value.code == "unsupported_encoding"


def test_rejects_nul_bytes_as_unsupported_encoding():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id,value\n1,a\x00b\n", "nul.csv")

    assert error.value.code == "unsupported_encoding"


def test_rejects_file_larger_than_limit_and_accepts_exact_limit():
    raw = b"id,value\n1,A\n2,B\n"

    with pytest.raises(DatasetValidationError) as error:
        load_csv(raw, "limits.csv", max_bytes=len(raw) - 1)

    assert error.value.code == "file_too_large"
    assert error.value.details == {"size_bytes": len(raw), "max_bytes": len(raw) - 1}

    dataset = load_csv(raw, "limits.csv", max_bytes=len(raw))
    assert dataset.row_count == 2


def test_rejects_duplicate_headers():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id,name,name\n1,Asha,Ravi\n", "duplicate.csv")

    assert error.value.code == "duplicate_header"
    assert error.value.details["duplicates"] == [
        {"name": "name", "first_position": 2, "duplicate_position": 3}
    ]


def test_rejects_duplicate_headers_after_surrounding_whitespace_only():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id, name, name \n1,Asha,Ravi\n", "duplicate.csv")

    assert error.value.code == "duplicate_header"
    assert error.value.details["duplicates"][0]["name"] == "name"


def test_header_duplicate_detection_is_case_sensitive():
    dataset = load_csv(b"Name,name\nAsha,Ravi\n", "names.csv")

    assert dataset.column_names == ("Name", "name")


@pytest.mark.parametrize(
    "raw",
    [
        b"id,,name\n1,x,Asha\n",
        b"id,   ,name\n1,x,Asha\n",
        b"\nid,name\n1,Asha\n",
    ],
)
def test_rejects_empty_headers(raw):
    with pytest.raises(DatasetValidationError) as error:
        load_csv(raw, "empty-header.csv")

    assert error.value.code == "empty_header"


def test_reports_empty_header_position():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id,,name\n1,x,Asha\n", "empty-header.csv")

    assert error.value.details["positions"] == [2]


def test_rejects_row_with_too_many_fields():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id,name\n1,Asha,extra\n", "wide.csv")

    assert error.value.code == "malformed_csv"
    assert error.value.details == {
        "row_number": 1,
        "line_number": 2,
        "expected_fields": 2,
        "actual_fields": 3,
    }


def test_rejects_row_with_too_few_fields():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id,name\n1,Asha\n2\n", "narrow.csv")

    assert error.value.code == "malformed_csv"
    assert error.value.details["row_number"] == 2
    assert error.value.details["line_number"] == 3
    assert error.value.details["expected_fields"] == 2
    assert error.value.details["actual_fields"] == 1


def test_rejects_unclosed_quote():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b'id,note\n1,"unterminated\n', "quotes.csv")

    assert error.value.code == "malformed_csv"


def test_rejects_characters_after_closing_quote():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b'id,note\n1,"ok"junk\n', "quotes.csv")

    assert error.value.code == "malformed_csv"


def test_rejects_malformed_header():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b'"id,name\n1,Asha\n', "header.csv")

    assert error.value.code == "malformed_csv"


def test_rejects_too_many_columns():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id,name,city\n1,Asha,Kochi\n", "wide.csv", max_columns=2)

    assert error.value.code == "too_many_columns"
    assert error.value.details == {"column_count": 3, "max_columns": 2}


def test_accepts_dataset_at_exact_column_limit():
    dataset = load_csv(b"id,name\n1,Asha\n", "two-columns.csv", max_columns=2)
    assert dataset.column_names == ("id", "name")


def test_rejects_too_many_rows():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id\n1\n2\n3\n", "long.csv", max_rows=2)

    assert error.value.code == "too_many_rows"
    assert error.value.details == {"max_rows": 2, "row_number": 3}


def test_accepts_dataset_at_exact_row_limit():
    dataset = load_csv(b"id\n1\n2\n", "two-rows.csv", max_rows=2)
    assert dataset.row_count == 2


@pytest.mark.parametrize("raw", [b"id,name\n", b"id,name\n\n\n"])
def test_rejects_header_only_file(raw):
    with pytest.raises(DatasetValidationError) as error:
        load_csv(raw, "header-only.csv")

    assert error.value.code == "no_data_rows"


def test_ignores_completely_blank_lines_between_records():
    dataset = load_csv(b"id,name\n1,Asha\n\n2,Ravi\n\n", "blank-lines.csv")

    assert dataset.row_count == 2
    assert dataset.frame["name"].tolist() == ["Asha", "Ravi"]


def test_row_of_empty_fields_is_real_data_not_a_blank_line():
    dataset = load_csv(b"id,name\n001,\n", "empty-fields.csv")

    assert dataset.row_count == 1
    assert dataset.frame["id"].tolist() == ["001"]
    assert dataset.frame["name"].tolist() == [""]


def test_quoted_newline_and_comma_are_preserved():
    raw = b'id,note\n001,"line one\nline two, with comma"\n'

    dataset = load_csv(raw, "quoted.csv")

    assert dataset.row_count == 1
    assert dataset.frame.loc[0, "note"] == "line one\nline two, with comma"


def test_windows_crlf_line_endings_do_not_leak_into_values():
    raw = b"id,name\r\n001,Asha\r\n002,Ravi\r\n"

    dataset = load_csv(raw, "crlf.csv")

    assert dataset.column_names == ("id", "name")
    assert dataset.frame["id"].tolist() == ["001", "002"]
    assert dataset.frame["name"].tolist() == ["Asha", "Ravi"]


def test_single_column_csv_is_supported():
    dataset = load_csv(b"id\n001\n002\n", "single.csv")

    assert dataset.column_names == ("id",)
    assert dataset.frame["id"].tolist() == ["001", "002"]


def test_validation_error_is_json_friendly():
    with pytest.raises(DatasetValidationError) as error:
        load_csv(b"id\n1\n2\n", "long.csv", max_rows=1)

    payload = error.value.to_dict()
    assert payload["code"] == "too_many_rows"
    assert payload["details"] == {"max_rows": 1, "row_number": 2}
