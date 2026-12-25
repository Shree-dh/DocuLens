"""Find where on the page each extracted field was read from.

Adds `location: {"page": n, "box": [x0, y0, x1, y1]}` to each field, with the
box as fractions of the page size (0-1), so the review screen can highlight it
on the original document at any size. The box is the OCR line containing the
value, which may be a little wider than the value itself.
"""

import re

# Normalised values longer than this are matched on their first part only
# (e.g. an address that wraps onto several lines).
MAX_MATCH_CHARS = 18


def _norm(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def _union(a: list[float], b: list[float]) -> list[float]:
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def _candidates(pages: list[dict]):
    """(page, normalised text, raw text, box) for every line and adjacent pair."""
    for page in pages:
        lines = page.get("lines") or []
        for line in lines:
            yield page["page"], _norm(line["text"]), line["text"], line["box"]
        # A value split across two OCR boxes ("RAVI" | "KUMAR").
        for first, second in zip(lines, lines[1:]):
            yield (
                page["page"],
                _norm(first["text"] + second["text"]),
                first["text"] + " " + second["text"],
                _union(first["box"], second["box"]),
            )


def _best_match(pages: list[dict], needle: str):
    best = None
    for page_number, normalised, _, box in _candidates(pages):
        if needle and needle in normalised:
            # Prefer the tightest line: least extra text around the value.
            score = len(normalised) - len(needle)
            if best is None or score < best[0]:
                best = (score, page_number, box)
    return best


def _aadhaar_match(pages: list[dict], last4: str):
    pattern = re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?" + re.escape(last4) + r"(?!\d)")
    for page_number, _, raw, box in _candidates(pages):
        if pattern.search(raw):
            return 0, page_number, box
    return None


def locate_fields(fields: dict, pages: list[dict]) -> dict:
    """Add a `location` to each field that can be found; returns `fields`."""
    if not any(page.get("lines") for page in pages):
        return fields

    for key, field in fields.items():
        if not isinstance(field, dict):
            continue
        value = field.get("value")

        if key == "aadhaar_last4":
            digits = re.sub(r"\D", "", str(value or ""))[-4:]
            match = _aadhaar_match(pages, digits) if len(digits) == 4 else None
        elif key == "pan_holder_type":
            continue  # shares the PAN's location, set below
        elif isinstance(value, (str, int, float)):
            needle = _norm(value)[:MAX_MATCH_CHARS]
            match = _best_match(pages, needle) if len(needle) >= 2 else None
        else:
            continue  # tables (e.g. transaction rows) have no single location

        if match:
            _, page_number, box = match
            field["location"] = {"page": page_number, "box": box}

    pan_location = (fields.get("pan_number") or {}).get("location")
    if pan_location and isinstance(fields.get("pan_holder_type"), dict):
        fields["pan_holder_type"]["location"] = pan_location

    return fields
