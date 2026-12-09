"""
privacy.py - remove patient-identifying rows from OCR text BEFORE it is sent to
the FREE Gemini tier (Google may use free-tier data and human reviewers may read it).

Only lab rows are needed to extract test values, so header rows like
"Patient Name: ...", "Age/Sex: ...", "UHID: ...", "Ref. Doctor: ..." and any row
with a phone number or e-mail address are dropped.

Side effect (accepted): without sex, (M)/(F) reference ranges can't be flagged.
"""
import re

# a row is dropped if its FIRST cell starts with one of these words
_ID_START = re.compile(
    r"^\s*(patient|pt\.?|name|mr\.?|mrs\.?|ms\.?|master|baby|age|sex|gender|dob|d\.o\.b|date of birth|"
    r"uhid|mrn|ip ?no|op ?no|reg(istration)?\.?|lab ?no|sample ?id|bill ?no|visit ?no|patient ?id|"
    r"abha|aadhaar|aadhar|phone|ph\.?|mobile|mob\.?|contact|address|addr\.?|e-?mail|"
    r"ref(erred)?\.?|ref\.? ?by|referring|consultant|dr\.?|doctor)\b",
    re.IGNORECASE,
)
_ANYWHERE = [
    re.compile(r"(?<!\d)(\+?91[\s-]?)?[6-9]\d{9}(?!\d)"),          # Indian mobile numbers
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),                          # e-mail addresses
    re.compile(r"\b(age\s*/\s*sex|age\s*:|sex\s*:|patient\s*name)\b", re.IGNORECASE),
]


def is_identifying(row: str) -> bool:
    first_cell = row.split("|", 1)[0]
    if _ID_START.match(first_cell):
        return True
    return any(p.search(row) for p in _ANYWHERE)


def strip_identifying_rows(pages):
    """Return a copy of the OCR pages without identifying rows, plus how many rows were removed."""
    cleaned, removed = [], 0
    for p in pages:
        rows = p.get("rows") or []
        keep = [r for r in rows if not is_identifying(r)]
        removed += len(rows) - len(keep)
        cleaned.append({**p, "rows": keep})
    return cleaned, removed
