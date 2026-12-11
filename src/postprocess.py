import re
from src.fields import FIELDS
from src.schema import Finding

# a number like 11.8, 9,000, <5, .00
NUM_RE = re.compile(r"^\s*([<>]?\s*\d[\d,]*(?:\.\d+)?|\.\d+)\s*(.*)$")
# a range like 40-70, 4000-11000, .00-01
RANGE_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?|\.\d+)\s*-\s*(\d[\d,]*(?:\.\d+)?|\.\d+)")


def to_float(text):
    return float(text.replace(",", "").replace("<", "").replace(">", "").strip())


def looks_like_range(text):
    return bool(text and RANGE_RE.search(text))


def clean_unit(unit):
    """Fix small OCR slips in units: '/%' -> '%', 'Mill/Cumm..' -> 'Mill/Cumm'."""
    if not unit:
        return None
    unit = unit.strip().rstrip(".").replace("/%", "%")
    return unit or None


def pick_range(ref, sex):
    """For (M)/(F) ranges, pick the one matching the patient's sex."""
    if not ref:
        return None
    if "(M)" in ref or "(F)" in ref:
        if not sex:
            return None                      # sex unknown -> can't decide
        key = "(M)" if sex.strip().upper().startswith("M") else "(F)"
        for part in ref.split(";"):
            if key in part:
                return part
        return None
    return ref


# one-sided limits: "<200", "< 5", "<=1.0", "≤ 30", "up to 40", ">40", "≥ 60"
LIMIT_RE = re.compile(r"(<=|≤|=<|<|up\s*to|upto|>=|≥|=>|>)\s*(\d[\d,]*(?:\.\d+)?|\.\d+)", re.I)
LABEL_RE = re.compile(r"desirable|optimal|normal|negative|reference", re.I)


def pick_segment(part):
    """'Desirable: <200; Borderline: 200-239; High: >=240' -> 'Desirable: <200'."""
    segments = [s for s in re.split(r"[;\n]", part) if s.strip()]
    if len(segments) > 1:
        labelled = [s for s in segments if LABEL_RE.search(s)]
        if len(labelled) == 1:
            return labelled[0]
        return None                           # several bands, can't tell which is normal
    return part


def compute_flag(value, ref, sex):
    part = pick_range(ref, sex)
    if not part:
        return None
    part = pick_segment(part)
    if not part:
        return None
    try:
        v = to_float(value)
    except ValueError:
        return None
    m = RANGE_RE.search(part)
    if not m:
        lim = LIMIT_RE.search(part)
        if not lim:
            return None
        op, x = lim.group(1).lower().replace(" ", ""), to_float(lim.group(2))
        if op == "<":
            return "high" if v >= x else "normal"
        if op in ("<=", "≤", "=<", "upto"):
            return "high" if v > x else "normal"
        if op == ">":
            return "low" if v <= x else "normal"
        return "low" if v < x else "normal"   # >=, ≥, =>
    try:
        low, high = to_float(m.group(1)), to_float(m.group(2))
    except ValueError:
        return None
    if v < low:
        return "low"
    if v > high:
        return "high"
    return "normal"


def is_text_field(field_id):
    """True if this DI field is stored as text (e.g. hbsag, ana, hbv_dna)."""
    return bool(field_id) and FIELDS[field_id][2] == "text"


def postprocess(report):
    tests, findings = [], list(report.other_findings)

    for t in report.tests:
        # 0. DI text fields (e.g. HBsAg, ANA "1:80", HBV DNA "1200 IU/mL") keep the full
        #    original result as text - don't split them into number + unit.
        if is_text_field(t.field_id):
            result = " ".join(x for x in [t.value, t.unit] if x)
            findings.append(Finding(name=t.test_name, field_id=t.field_id, result=result))
            continue

        m = NUM_RE.match(t.value or "")

        # 1. Text results (e.g. "ADEQUATE") are findings, not numeric tests
        if not m:
            findings.append(Finding(name=t.test_name, field_id=t.field_id, result=t.value))
            continue

        number, rest = m.group(1).strip(), m.group(2).strip()

        # 2. Fix shifted cells: a range sitting in 'unit'
        if looks_like_range(t.unit) and not t.reference_range:
            t.reference_range, t.unit = t.unit, None

        # 3. Unit stuck to the value: "2.80 Lakhs/cumm"
        if rest and not t.unit:
            t.unit = rest

        t.value = number
        t.unit = clean_unit(t.unit)

        # 4. Calculate the flag in Python (reliable maths)
        t.flag = compute_flag(t.value, t.reference_range, report.sex)
        tests.append(t)

    report.tests, report.other_findings = tests, findings
    return report
