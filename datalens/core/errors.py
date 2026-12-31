"""Validation errors raised by the Flask-independent core."""

from typing import Any


class DatasetValidationError(ValueError):
    """A user-correctable problem with an uploaded dataset.

    ``code`` is a stable machine-readable identifier. ``message`` is safe to
    show to the user, and ``details`` carries optional structured context.
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation for the API layer."""
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
        }
