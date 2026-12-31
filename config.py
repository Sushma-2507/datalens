"""Application configuration for DataLens."""


class Config:
    """Default settings shared by local development and deployment."""

    # Approved MVP limits. Enforcement is added with the upload workflow.
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB
    MAX_ROWS = 50_000
    MAX_COLUMNS = 50
    SCORE_VERSION = "score-v1"
