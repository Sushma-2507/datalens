"""Shared, deliberately simple heuristics for identifier-like data.

These helpers reduce false positives in consistency and outlier checks. They
are name/text patterns, not proof that a column is an identifier; reports keep
the reason visible so a reviewer can judge each case.
"""

from __future__ import annotations

import re

_DIGIT_TEXT_PATTERN = re.compile(r"^[+-]?\d+$")
_IDENTIFIER_NAME_PATTERN = re.compile(
    r"(^|_)(id|identifier|uuid|guid|code|zip|zipcode|postcode|postalcode|"
    r"phone|telephone|mobile)(_number|_no)?$"
)


def is_identifier_name(name: object) -> bool:
    """Return True when a column name looks identifier-like.

    Examples: ``id``, ``customer_id``, ``Customer ID``, ``phone_number``,
    ``postal_code``, ``product_code``, or ``mobile_no``. Names such as
    ``valid_count`` and ``grid`` are intentionally not matched.
    """
    normalized = re.sub(r"[^a-z0-9]+", "_", str(name).casefold()).strip("_")
    return bool(_IDENTIFIER_NAME_PATTERN.search(normalized))


def is_zero_padded_integer_text(value: object) -> bool:
    """Return True for an integer-shaped string with leading zeros (``00123``)."""
    text = str(value).strip()
    if not _DIGIT_TEXT_PATTERN.fullmatch(text):
        return False
    digits = text.lstrip("+-")
    return len(digits) > 1 and digits.startswith("0")


def looks_like_zero_padded_identifier_values(series, missing) -> bool:
    """Return True if non-missing values are digit strings and one is zero-padded."""
    found_value = False
    saw_leading_zero = False
    for position, raw_value in enumerate(series.tolist()):
        if bool(missing.iloc[position]):
            continue
        found_value = True
        text = str(raw_value).strip()
        if not _DIGIT_TEXT_PATTERN.fullmatch(text):
            return False
        if is_zero_padded_integer_text(raw_value):
            saw_leading_zero = True
    return found_value and saw_leading_zero
