import io
import json
import logging

import pytest

from config import Config
from datalens import create_app
from datalens.core import audit_dataset, load_csv
import datalens.api as api_module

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

CLEAN_CSV = (
    "id,amount\n"
    + "\n".join(f"{index:03d},{index}" for index in range(1, 11))
    + "\n"
).encode("utf-8")

ERROR_ENVELOPE_KEYS = {"code", "message", "details"}


def reject_json_constant(value):
    raise AssertionError(f"Invalid JSON constant found: {value}")


def parse_strict_json(response):
    return json.loads(
        response.get_data(as_text=True),
        parse_constant=reject_json_constant,
    )


def post_file(
    client,
    content=CLEAN_CSV,
    *,
    filename="sample.csv",
    field="file",
):
    return client.post(
        "/api/audit",
        data={field: (io.BytesIO(content), filename)},
        content_type="multipart/form-data",
    )


def assert_error(response, *, status, code):
    assert response.status_code == status
    assert response.mimetype == "application/json"
    assert response.headers["Cache-Control"] == "no-store"

    payload = parse_strict_json(response)
    assert set(payload) == {"error"}
    error = payload["error"]
    assert set(error) == ERROR_ENVELOPE_KEYS
    assert error["code"] == code
    assert isinstance(error["message"], str)
    assert error["message"].strip()
    assert isinstance(error["details"], dict)
    return error


def test_successful_complete_audit_returns_the_core_result_as_strict_json():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = post_file(client, MESSY_CSV, filename="messy.csv")

    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.headers["Cache-Control"] == "no-store"
    payload = parse_strict_json(response)

    expected = audit_dataset(load_csv(MESSY_CSV, "messy.csv")).to_dict()
    assert payload == expected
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
    assert payload["dataset"] == {
        "filename": "messy.csv",
        "encoding": "utf-8",
        "row_count": 12,
        "column_count": 5,
        "column_names": ["id", "name", "amount", "when", "status"],
    }
    assert payload["score"]["score_version"] == "score-v1"
    assert payload["score"]["overall_score"] == 94.46
    assert payload["score"]["band"] == "Good"
    assert payload["recommendation_count"] == 5
    assert len(payload["recommendations"]) == 5
    assert len(payload["profile"]["preview"]["rows"]) == 10


def test_clean_csv_audit_succeeds_with_zero_recommendations():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = post_file(client, CLEAN_CSV, filename="clean.csv")

    assert response.status_code == 200
    payload = parse_strict_json(response)
    assert payload["dataset"]["filename"] == "clean.csv"
    assert payload["score"]["overall_score"] == 100.0
    assert payload["recommendations"] == []
    assert payload["recommendation_count"] == 0


def test_audit_route_delegates_to_loader_and_audit_with_configured_limits(
    monkeypatch,
):
    class CustomConfig(Config):
        MAX_FILE_SIZE_BYTES = 1024
        MAX_CONTENT_LENGTH = 4096
        MAX_ROWS = 10
        MAX_COLUMNS = 5

    calls = {}
    loaded_datasets = []
    real_load_csv = api_module.load_csv
    real_audit_dataset = api_module.audit_dataset

    def tracked_load_csv(data, filename, **kwargs):
        calls["load"] = (data, filename, kwargs)
        dataset = real_load_csv(data, filename, **kwargs)
        loaded_datasets.append(dataset)
        return dataset

    def tracked_audit_dataset(dataset):
        calls["audit"] = dataset
        return real_audit_dataset(dataset)

    monkeypatch.setattr(api_module, "load_csv", tracked_load_csv)
    monkeypatch.setattr(api_module, "audit_dataset", tracked_audit_dataset)

    app = create_app(CustomConfig)
    app.config.update(TESTING=True)
    client = app.test_client()

    response = post_file(client, CLEAN_CSV, filename="delegated.csv")

    assert response.status_code == 200
    assert calls["load"] == (
        CLEAN_CSV,
        "delegated.csv",
        {"max_bytes": 1024, "max_rows": 10, "max_columns": 5},
    )
    assert len(loaded_datasets) == 1
    assert calls["audit"] is loaded_datasets[0]
    assert parse_strict_json(response)["dataset"]["filename"] == "delegated.csv"


def test_missing_file_and_wrong_field_return_the_same_error_shape():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    no_file = client.post(
        "/api/audit",
        data={},
        content_type="multipart/form-data",
    )
    assert_error(no_file, status=400, code="missing_file")

    wrong_field = post_file(client, field="dataset")
    assert_error(wrong_field, status=400, code="missing_file")

    empty_filename = client.post(
        "/api/audit",
        data={"file": (io.BytesIO(CLEAN_CSV), "")},
        content_type="multipart/form-data",
    )
    assert_error(empty_filename, status=400, code="missing_file")

    text_only_field = client.post(
        "/api/audit",
        data={"file": "not a file"},
        content_type="multipart/form-data",
    )
    assert_error(text_only_field, status=400, code="missing_file")


def test_multiple_files_are_rejected_in_the_same_field_or_other_fields():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    same_field = client.post(
        "/api/audit",
        data={
            "file": [
                (io.BytesIO(CLEAN_CSV), "first.csv"),
                (io.BytesIO(CLEAN_CSV), "second.csv"),
            ]
        },
        content_type="multipart/form-data",
    )
    assert_error(same_field, status=400, code="multiple_files")

    extra_field = client.post(
        "/api/audit",
        data={
            "file": (io.BytesIO(CLEAN_CSV), "first.csv"),
            "other": (io.BytesIO(CLEAN_CSV), "second.csv"),
        },
        content_type="multipart/form-data",
    )
    assert_error(extra_field, status=400, code="multiple_files")


@pytest.mark.parametrize(
    ("content", "filename", "expected_code"),
    [
        (CLEAN_CSV, "data.txt", "invalid_extension"),
        (CLEAN_CSV, ".csv", "invalid_extension"),
        (b"", "empty.csv", "empty_file"),
        (b" \n\t\r\n", "blank.csv", "empty_file"),
        (b"id,name\n", "header-only.csv", "no_data_rows"),
        (b"id,name\n1\n", "too-few-fields.csv", "malformed_csv"),
        (b"id,name\n1,Asha,extra\n", "too-many-fields.csv", "malformed_csv"),
        (b'id,note\n1,"unterminated\n', "quotes.csv", "malformed_csv"),
        (
            b"id,value\n1,TOPSECRET,extra\n",
            "secret-row.csv",
            "malformed_csv",
        ),
        (b"id,name,name\n1,Asha,Ravi\n", "duplicate.csv", "duplicate_header"),
        (b"id,,name\n1,Asha,Kochi\n", "empty-header.csv", "empty_header"),
        (b"id\n\x81\n", "bad-encoding.csv", "unsupported_encoding"),
        (b"id,value\n1,TOPSECRET\x00\n", "nul.csv", "unsupported_encoding"),
    ],
)
def test_invalid_csv_inputs_return_consistent_errors_without_cell_leaks(
    content,
    filename,
    expected_code,
):
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = post_file(client, content, filename=filename)

    error = assert_error(response, status=400, code=expected_code)
    response_text = response.get_data(as_text=True)
    assert "/srv/" not in response_text
    assert "C:\\" not in response_text
    assert "Traceback" not in response_text
    assert "TOPSECRET" not in response_text
    assert error["message"]


def test_duplicate_header_error_does_not_echo_header_text():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = post_file(
        client,
        b"id,TOPSECRET,TOPSECRET\n1,a,b\n",
        filename="duplicate-secret.csv",
    )

    error = assert_error(response, status=400, code="duplicate_header")
    assert error["details"] == {
        "duplicates": [{"first_position": 2, "duplicate_position": 3}]
    }
    assert "TOPSECRET" not in response.get_data(as_text=True)
    assert "columns 2 and 3" in error["message"]


@pytest.mark.parametrize(
    "content_type",
    [
        "multipart/form-data",
        "multipart/form-data; boundary=missing-boundary",
    ],
)
def test_unparseable_multipart_requests_report_no_file_without_leaks(content_type):
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = client.post(
        "/api/audit",
        data=b"this is not a valid multipart body TOPSECRET",
        content_type=content_type,
    )

    # Werkzeug treats an unparseable multipart body as having no file parts,
    # which is reported as a missing upload rather than an internal error.
    assert_error(response, status=400, code="missing_file")
    assert "TOPSECRET" not in response.get_data(as_text=True)


def test_file_larger_than_file_limit_returns_413_before_auditing(monkeypatch):
    class SmallFileConfig(Config):
        MAX_FILE_SIZE_BYTES = 64
        MAX_CONTENT_LENGTH = 4096

    app = create_app(SmallFileConfig)
    app.config.update(TESTING=True)
    client = app.test_client()

    oversized = b"id,value\n" + b"1,TOPSECRETVALUE\n" * 20
    assert len(oversized) > SmallFileConfig.MAX_FILE_SIZE_BYTES

    called = []
    monkeypatch.setattr(
        api_module,
        "audit_dataset",
        lambda dataset: called.append(dataset),
    )

    response = post_file(client, oversized, filename="too-big.csv")

    error = assert_error(response, status=413, code="file_too_large")
    assert error["details"] == {
        "size_bytes": len(oversized),
        "max_bytes": SmallFileConfig.MAX_FILE_SIZE_BYTES,
    }
    assert "TOPSECRETVALUE" not in response.get_data(as_text=True)
    assert called == []


def test_request_larger_than_content_limit_returns_413():
    class RequestLimitConfig(Config):
        MAX_FILE_SIZE_BYTES = 64
        MAX_CONTENT_LENGTH = 300

    app = create_app(RequestLimitConfig)
    app.config.update(TESTING=True)
    client = app.test_client()

    oversized = b"id,value\n" + b"1,TOPSECRETVALUE\n" * 100

    response = post_file(client, oversized, filename="request-too-big.csv")

    error = assert_error(response, status=413, code="file_too_large")
    assert error["details"] == {"max_bytes": 64}
    assert "TOPSECRETVALUE" not in response.get_data(as_text=True)


def test_dataset_row_and_column_limits_are_enforced_by_the_loader():
    class DatasetLimitConfig(Config):
        MAX_ROWS = 2
        MAX_COLUMNS = 2
        MAX_CONTENT_LENGTH = 4096

    app = create_app(DatasetLimitConfig)
    app.config.update(TESTING=True)
    client = app.test_client()

    too_many_rows = post_file(
        client,
        b"id,value\n1,a\n2,b\n3,c\n",
        filename="rows.csv",
    )
    row_error = assert_error(
        too_many_rows,
        status=400,
        code="too_many_rows",
    )
    assert row_error["details"]["max_rows"] == 2

    too_many_columns = post_file(
        client,
        b"id,value,extra\n1,a,b\n",
        filename="columns.csv",
    )
    column_error = assert_error(
        too_many_columns,
        status=400,
        code="too_many_columns",
    )
    assert column_error["details"] == {"column_count": 3, "max_columns": 2}

    at_limit = post_file(
        client,
        b"id,value\n1,a\n2,b\n",
        filename="at-limit.csv",
    )
    assert at_limit.status_code == 200
    assert parse_strict_json(at_limit)["dataset"]["row_count"] == 2
    assert parse_strict_json(at_limit)["dataset"]["column_count"] == 2


def test_health_endpoint_is_lightweight_and_has_no_store_header():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.headers["Cache-Control"] == "no-store"
    assert parse_strict_json(response) == {"status": "ok"}


def test_unknown_api_routes_and_methods_return_structured_errors():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    unknown = client.get("/api/does-not-exist")
    assert_error(unknown, status=404, code="not_found")

    wrong_method = client.post("/healthz")
    assert_error(wrong_method, status=405, code="method_not_allowed")
    assert "GET" in wrong_method.headers["Allow"]

    audit_get = client.get("/api/audit")
    assert_error(audit_get, status=405, code="method_not_allowed")
    assert "POST" in audit_get.headers["Allow"]


@pytest.mark.parametrize("testing", [True, False])
def test_unexpected_errors_return_generic_500_without_leaks_or_logs(
    monkeypatch,
    caplog,
    testing,
):
    app = create_app()
    app.config.update(TESTING=testing)
    client = app.test_client()

    def broken_audit(dataset):
        raise RuntimeError(
            "TOPSECRET row value at /srv/datalens/private/internal.py"
        )

    monkeypatch.setattr(api_module, "audit_dataset", broken_audit)

    with caplog.at_level(logging.DEBUG):
        response = post_file(client, CLEAN_CSV, filename="server-error.csv")

    error = assert_error(response, status=500, code="internal_error")
    assert error["details"] == {}
    assert error["message"] == (
        "An unexpected server error occurred while processing the request. "
        "Please try again later."
    )

    response_text = response.get_data(as_text=True)
    for secret in (
        "TOPSECRET",
        "/srv/datalens",
        "RuntimeError",
        "Traceback",
        "broken_audit",
    ):
        assert secret not in response_text
        assert secret not in caplog.text


def test_cache_control_no_store_applies_to_audit_errors_too():
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()

    response = post_file(client, b"", filename="empty.csv")

    assert response.status_code == 400
    assert response.headers["Cache-Control"] == "no-store"


def test_json_provider_refuses_nan_and_infinity():
    app = create_app()
    app.config.update(TESTING=True)

    with app.app_context():
        with pytest.raises(ValueError):
            app.json.dumps({"score": float("nan")})
        with pytest.raises(ValueError):
            app.json.dumps({"score": float("inf")})

    response = post_file(app.test_client(), CLEAN_CSV)
    payload = parse_strict_json(response)
    assert payload["score"]["overall_score"] == 100.0
    assert payload["score"]["band"] == "Good"
