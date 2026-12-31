"""Application configuration for DataLens."""


class Config:
    """Default settings shared by local development and deployment."""

    # Production runs through Gunicorn with debug explicitly disabled. Local
    # debugging can opt in with `flask --app app run --debug`.
    DEBUG = False

    # Approved MVP limits.
    MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB for the CSV file itself
    # Flask limits the whole multipart request, so allow a little room for
    # form boundaries and headers while the loader enforces the file limit.
    MAX_CONTENT_LENGTH = MAX_FILE_SIZE_BYTES + 64 * 1024
    MAX_ROWS = 50_000
    MAX_COLUMNS = 50
    SCORE_VERSION = "score-v1"
