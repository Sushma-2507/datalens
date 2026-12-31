"""HTTP API routes and safe JSON error handling for DataLens.

The API layer only handles HTTP concerns: extracting one uploaded file,
forwarding configured limits to the existing CSV loader, and returning the
result of the existing audit orchestration. No analysis logic is duplicated
here, and uploaded bytes are never written to permanent storage.
"""

from __future__ import annotations

import json
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, request
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from config import Config

from .core import DatasetValidationError, audit_dataset, load_csv

api = Blueprint("api", __name__)

_UPLOAD_FIELD = "file"
_INTERNAL_ERROR_MESSAGE = (
    "An unexpected server error occurred while processing the request. "
    "Please try again later."
)


class StrictJSONProvider(DefaultJSONProvider):
    """JSON provider that rejects NaN and Infinity in API responses."""

    def dumps(self, obj: Any, **kwargs: Any) -> str:
        kwargs.setdefault("allow_nan", False)
        return super().dumps(obj, **kwargs)


def _format_bytes(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.2f} MB"
    if size >= 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size} bytes"


def _error_response(
    code: str,
    message: str,
    status: int,
    details: dict[str, Any] | None = None,
) -> Response:
    """Build the single error envelope used by every API failure."""
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": dict(details or {}),
        }
    }
    response = jsonify(body)
    response.status_code = status
    return response


def _dataset_error_response(error: DatasetValidationError) -> Response:
    """Translate a core validation error into the API error envelope."""
    if error.code == "file_too_large":
        status = 413
    else:
        status = 400

    if error.code == "duplicate_header":
        # Header names are user data. Report only the conflicting positions,
        # not the header text itself, in the HTTP response.
        positions = [
            {
                "first_position": item.get("first_position"),
                "duplicate_position": item.get("duplicate_position"),
            }
            for item in error.details.get("duplicates", [])
            if isinstance(item, dict)
        ]
        if positions:
            first = positions[0]
            message = (
                f"The file has duplicate column headers at columns "
                f"{first['first_position']} and {first['duplicate_position']}. "
                "Rename each column uniquely."
            )
        else:
            message = (
                "The file has duplicate column headers. Rename each column "
                "uniquely."
            )
        return _error_response(
            error.code,
            message,
            status,
            {"duplicates": positions},
        )

    return _error_response(
        error.code,
        error.message,
        status,
        error.details,
    )


@api.get("/healthz")
def healthz() -> Response:
    """Return a minimal health response without system details."""
    return jsonify({"status": "ok"})


@api.post("/api/audit")
def audit_csv() -> Response:
    """Validate one uploaded CSV, run the core audit, and return its JSON."""
    uploads = request.files
    file_parts = uploads.getlist(_UPLOAD_FIELD)
    other_file_parts = sum(
        1 for key, _ in uploads.items(multi=True) if key != _UPLOAD_FIELD
    )

    if not file_parts:
        return _error_response(
            "missing_file",
            "No file was uploaded. Send exactly one CSV file in the "
            "'file' field.",
            400,
        )
    if len(file_parts) > 1 or other_file_parts:
        return _error_response(
            "multiple_files",
            "Upload exactly one CSV file in the 'file' field.",
            400,
        )

    upload = file_parts[0]
    if not upload.filename or not upload.filename.strip():
        return _error_response(
            "missing_file",
            "No file was selected. Choose a CSV file in the 'file' field.",
            400,
        )

    config = current_app.config
    try:
        dataset = load_csv(
            upload.read(),
            upload.filename,
            max_bytes=int(config["MAX_FILE_SIZE_BYTES"]),
            max_rows=int(config["MAX_ROWS"]),
            max_columns=int(config["MAX_COLUMNS"]),
        )
    except DatasetValidationError as error:
        return _dataset_error_response(error)

    return jsonify(audit_dataset(dataset).to_dict())


def register_api(app: Any) -> None:
    """Attach the API routes, strict JSON provider, and error handlers."""
    app.json = StrictJSONProvider(app)
    app.register_blueprint(api)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_request_too_large(error: RequestEntityTooLarge) -> Response:
        max_bytes = int(
            current_app.config.get(
                "MAX_FILE_SIZE_BYTES",
                Config.MAX_FILE_SIZE_BYTES,
            )
        )
        return _error_response(
            "file_too_large",
            f"The upload is too large. CSV files must be "
            f"{_format_bytes(max_bytes)} or smaller.",
            413,
            {"max_bytes": max_bytes},
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException) -> Response:
        status = error.code or 500
        if status == 400:
            code = "bad_request"
            message = (
                "The request could not be understood. Send one CSV file as "
                "multipart/form-data in the 'file' field."
            )
            details: dict[str, Any] = {}
        elif status == 404:
            code = "not_found"
            message = "The requested endpoint was not found."
            details = {}
        elif status == 405:
            code = "method_not_allowed"
            message = "This HTTP method is not allowed for this endpoint."
            details = {}
        elif status >= 500:
            code = "internal_error"
            message = _INTERNAL_ERROR_MESSAGE
            details = {}
        else:
            code = "http_error"
            message = "The request could not be completed."
            details = {}

        response = _error_response(code, message, status, details)
        if status == 405:
            allowed = getattr(error, "valid_methods", None)
            if allowed:
                response.headers["Allow"] = ", ".join(allowed)
        return response

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception) -> Response:
        # Return only a generic message. The exception, stack trace, request
        # data, and internal paths are deliberately not included in the
        # response or logged by this handler.
        return _error_response("internal_error", _INTERNAL_ERROR_MESSAGE, 500)

    @app.after_request
    def add_no_store_headers(response: Response) -> Response:
        if request.path.startswith("/api/") or request.path == "/healthz":
            response.headers["Cache-Control"] = "no-store"
        return response
