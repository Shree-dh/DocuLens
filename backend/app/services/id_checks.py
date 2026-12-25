"""Structural checks for Indian identity numbers.

Pure functions with no app dependencies, so they can be reused as-is when this
is merged into the DSA loan software. They catch OCR misreads and mismatched
documents; they do not prove a number was actually issued.
"""

import re

# --------------------------------------------------------------------------- #
# Aadhaar: Verhoeff check digit
# --------------------------------------------------------------------------- #

_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def verhoeff_valid(number: str) -> bool:
    """True if the digit string passes the Verhoeff checksum."""
    if not number or not number.isdigit():
        return False
    check = 0
    for index, digit in enumerate(reversed(number)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[index % 8][int(digit)]]
    return check == 0


def aadhaar_valid(number: str) -> bool:
    """12 digits, not starting with 0 or 1, and a valid Verhoeff check digit."""
    digits = re.sub(r"[ -]", "", number or "")
    return bool(re.fullmatch(r"[2-9]\d{11}", digits)) and verhoeff_valid(digits)


# --------------------------------------------------------------------------- #
# PAN: holder type (4th character)
# --------------------------------------------------------------------------- #

PAN_PATTERN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")

# 4th character of a PAN -> holder (taxpayer) status, per the Income Tax Department.
PAN_HOLDER_TYPES = {
    "P": "Individual",
    "C": "Company",
    "H": "Hindu Undivided Family (HUF)",
    "F": "Firm / LLP",
    "A": "Association of Persons (AOP)",
    "T": "Trust",
    "B": "Body of Individuals (BOI)",
    "L": "Local Authority",
    "J": "Artificial Juridical Person",
    "G": "Government Agency",
}

# Words that are not the start of an entity's name ("M/S ABC TRADERS").


def pan_holder_type(pan: str) -> tuple[str, str] | None:
    """(code, label) for a structurally valid PAN, else None."""
    pan = (pan or "").strip().upper()
    if not PAN_PATTERN.fullmatch(pan):
        return None
    code = pan[3]
    label = PAN_HOLDER_TYPES.get(code)
    return (code, label) if label else None
