"""Core data ingestion, profiling, and quality-check logic, independent of Flask."""

from .consistency import (
    CONSISTENCY_EXAMPLE_VALUE_MAX_LENGTH,
    DATE_FORMAT_DOMINANCE_THRESHOLD,
    ConsistencyColumnResult,
    ConsistencyExample,
    ConsistencySummary,
    UncertainColumn,
    analyze_consistency,
)
from .duplicates import DuplicateGroup, DuplicateSummary, analyze_duplicates
from .errors import DatasetValidationError
from .identifiers import is_identifier_name, is_zero_padded_integer_text
from .loader import LoadedDataset, load_csv
from .missing import (
    DEFAULT_MISSING_TOKENS,
    MissingColumnStats,
    MissingSummary,
    detect_missing,
    missing_mask,
)
from .outliers import (
    IQR_MULTIPLIER,
    MIN_NUMERIC_VALUES,
    QUANTILE_METHOD,
    NumericColumnOutliers,
    OutlierExample,
    OutlierSummary,
    SkippedColumn,
    analyze_outliers,
)
from .profiler import (
    TYPE_DOMINANCE_THRESHOLD,
    ColumnProfile,
    DateFormatInfo,
    Preview,
    ProfileResult,
    TypeInference,
    build_profile,
    classify_date_format,
    classify_value,
    infer_column_type,
)

__all__ = [
    "CONSISTENCY_EXAMPLE_VALUE_MAX_LENGTH",
    "DEFAULT_MISSING_TOKENS",
    "DATE_FORMAT_DOMINANCE_THRESHOLD",
    "IQR_MULTIPLIER",
    "MIN_NUMERIC_VALUES",
    "QUANTILE_METHOD",
    "TYPE_DOMINANCE_THRESHOLD",
    "ColumnProfile",
    "ConsistencyColumnResult",
    "ConsistencyExample",
    "ConsistencySummary",
    "DatasetValidationError",
    "DateFormatInfo",
    "DuplicateGroup",
    "DuplicateSummary",
    "LoadedDataset",
    "MissingColumnStats",
    "MissingSummary",
    "NumericColumnOutliers",
    "OutlierExample",
    "OutlierSummary",
    "Preview",
    "ProfileResult",
    "SkippedColumn",
    "TypeInference",
    "UncertainColumn",
    "analyze_consistency",
    "analyze_duplicates",
    "analyze_outliers",
    "build_profile",
    "classify_date_format",
    "classify_value",
    "detect_missing",
    "infer_column_type",
    "is_identifier_name",
    "is_zero_padded_integer_text",
    "load_csv",
    "missing_mask",
]
