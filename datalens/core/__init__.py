"""Core data ingestion and profiling logic, independent of Flask."""

from .errors import DatasetValidationError
from .loader import LoadedDataset, load_csv
from .missing import (
    DEFAULT_MISSING_TOKENS,
    MissingColumnStats,
    MissingSummary,
    detect_missing,
    missing_mask,
)
from .profiler import (
    TYPE_DOMINANCE_THRESHOLD,
    ColumnProfile,
    Preview,
    ProfileResult,
    TypeInference,
    build_profile,
    infer_column_type,
)

__all__ = [
    "DEFAULT_MISSING_TOKENS",
    "TYPE_DOMINANCE_THRESHOLD",
    "ColumnProfile",
    "DatasetValidationError",
    "LoadedDataset",
    "MissingColumnStats",
    "MissingSummary",
    "Preview",
    "ProfileResult",
    "TypeInference",
    "build_profile",
    "detect_missing",
    "infer_column_type",
    "load_csv",
    "missing_mask",
]
