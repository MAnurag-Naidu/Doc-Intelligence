"""
di_fields.py - turn the post-processed LabReport into ready-to-save DI fields.

Output of build_di_fields(report):
  di_fields: {"cbc": {"hemoglobin": 13.5, "platelets": 280000}, "hepatitis_serology": {"hbsag": "Non Reactive"}}
             (group name = the di_<group> table in mygastro-web, values already in the standard unit)
  unmapped : list of results NOT saved, each with a reason - nothing is guessed.

Rule: a number is only saved if its unit is one we know how to convert to the
field's standard unit. Unknown unit, "<5"-style values or duplicates -> unmapped.
"""
import re

from src.fields import FIELDS


def norm_unit(unit):
    """Normalise a unit string so different spellings compare equal."""
    if not unit:
        return ""
    u = unit.lower().strip().rstrip(".")
    for a, b in [("µ", "u"), ("μ", "u"), ("mcg", "ug"), ("mcmol", "umol"), ("³", "^3"), ("×", "x"),
                 ("cu.mm", "cumm"), ("cu mm", "cumm"), ("mm3", "cumm"), ("10*3", "10^3"), ("10*6", "10^6"),
                 ("seconds", "sec"), ("secs", "sec"), ("units", "u"), ("gms", "g"), ("gm", "g"),
                 ("lakhs", "lakh"), ("millions", "mill"), ("million", "mill")]:
        u = u.replace(a, b)
    u = re.sub(r"\s+", "", u)
    # every way of writing "cubic millimetre" (= microlitre) -> "cumm"
    u = re.sub(r"(?<![a-z])(c\.?mm|cu\.?mm|mm\^?3)", "cumm", u)
    u = u.replace("/1sthr", "/hr").replace("/hour", "/hr").replace("/h", "/hr").replace("/hrr", "/hr")
    return u


# ---- unit families: standard unit + {normalised alias: multiplier to reach the standard unit}
PER_UL = ("/uL", {"/ul": 1, "/cumm": 1, "cells/cumm": 1, "cells/ul": 1, "/cmm": 1,
                  "10^3/ul": 1000, "x10^3/ul": 1000, "10^3/cumm": 1000, "x10^3/cumm": 1000,
                  "thou/ul": 1000, "thou/cumm": 1000, "thousand/cumm": 1000, "k/ul": 1000, "10^9/l": 1000, "x10^9/l": 1000,
                  "lakh/cumm": 100000, "lakh/ul": 100000, "lakh": 100000})
MILL_UL = ("million/uL", {"mil/cumm": 1, "mil/ul": 1, "mill/cumm": 1, "mill/ul": 1, "10^6/ul": 1, "x10^6/ul": 1, "10^12/l": 1, "x10^12/l": 1})
PCT = ("%", {"%": 1, "vol%": 1, "": 1})                   # % fields: a missing unit is accepted
G_DL = ("g/dL", {"g/dl": 1, "g%": 1, "g/l": 0.1})
MG_DL = ("mg/dL", {"mg/dl": 1, "mg%": 1})
MG_DL_GL = ("mg/dL", {"mg/dl": 1, "mg%": 1, "g/l": 100})
U_L = ("U/L", {"u/l": 1, "iu/l": 1})
U_ML = ("U/mL", {"u/ml": 1, "iu/ml": 1})
MEQ_L = ("mEq/L", {"meq/l": 1, "mmol/l": 1})
SEC = ("sec", {"sec": 1, "s": 1})
UG_DL = ("ug/dL", {"ug/dl": 1})
NG_ML = ("ng/mL", {"ng/ml": 1, "ug/l": 1})
PG_ML = ("pg/mL", {"pg/ml": 1, "ng/l": 1})
NG_DL = ("ng/dL", {"ng/dl": 1})
UG_G = ("ug/g", {"ug/g": 1, "mg/kg": 1})
NONE = (None, None)                              # unitless (INR, ratios, pH...): accept as-is

UNIT_RULES = {
    # CBC
    "hemoglobin": G_DL, "wbc": PER_UL, "platelets": PER_UL, "rbc_count": MILL_UL,
    "neutrophils_pct": PCT, "lymphocytes_pct": PCT, "eosinophils_pct": PCT, "monocytes_pct": PCT, "basophils_pct": PCT,
    "neutrophils_abs": PER_UL, "lymphocytes_abs": PER_UL, "eosinophils_abs": PER_UL, "monocytes_abs": PER_UL,
    "basophils_abs": PER_UL, "mcv": ("fL", {"fl": 1, "cu.micron": 1}), "mch": ("pg", {"pg": 1}),
    "mchc": G_DL, "hematocrit": PCT, "rdw": PCT, "reticulocyte_count": PCT, "mpv": ("fL", {"fl": 1}),
    # Coagulation
    "pt": SEC, "inr": NONE, "aptt": SEC, "fibrinogen": MG_DL_GL,
    # Inflammatory
    "esr": ("mm/hr", {"mm/hr": 1}), "crp": ("mg/L", {"mg/l": 1, "mg/dl": 10}),
    "hs_crp": ("mg/L", {"mg/l": 1, "mg/dl": 10}), "fecal_calprotectin": UG_G,
    # Iron
    "serum_iron": UG_DL, "ferritin": NG_ML, "tibc": UG_DL, "uibc": UG_DL, "tsat": PCT,
    # Vitamins & minerals
    "vitamin_b12": PG_ML, "folate_serum": NG_ML, "folate_rbc": NG_ML,
    "vitamin_d_25oh": ("ng/mL", {"ng/ml": 1, "nmol/l": 0.4006}), "zinc": UG_DL, "magnesium": MG_DL,
    "calcium_total": MG_DL, "calcium_ionized": ("mmol/L", {"mmol/l": 1, "mg/dl": 0.25}),
    # LFT + scores
    "bilirubin_total": MG_DL, "bilirubin_direct": MG_DL, "bilirubin_indirect": MG_DL,
    "ast": U_L, "alt": U_L, "alp": U_L, "ggt": U_L,
    "albumin": G_DL, "total_protein": G_DL, "globulin": G_DL, "ag_ratio": NONE, "apri": NONE, "fib4": NONE,
    # Hepatitis
    "anti_hbs": ("mIU/mL", {"miu/ml": 1, "iu/l": 1}),
    # Liver autoimmune & metabolic
    "serum_igg": MG_DL_GL, "ceruloplasmin": MG_DL_GL, "alpha1_antitrypsin": MG_DL_GL,
    "urine_copper_24h": ("ug/24h", {"ug/24h": 1, "ug/24hr": 1, "ug/24hrs": 1, "ug/day": 1}),
    "ammonia": ("umol/L", {"umol/l": 1, "ug/dl": 0.587}),
    # RFT
    "creatinine": MG_DL, "blood_urea": MG_DL, "bun": MG_DL, "uric_acid": MG_DL, "phosphorus": MG_DL,
    "egfr": ("mL/min/1.73m2", {"ml/min/1.73m2": 1, "ml/min/1.73m^2": 1, "ml/min": 1}),
    # Electrolytes
    "sodium": MEQ_L, "potassium": MEQ_L, "chloride": MEQ_L, "bicarbonate": MEQ_L,
    # Glucose
    "glucose": MG_DL, "glucose_pp": MG_DL, "hba1c": PCT,
    # Lipids
    "total_cholesterol": MG_DL, "hdl": MG_DL, "ldl": MG_DL, "triglycerides": MG_DL, "vldl": MG_DL,
    "non_hdl_cholesterol": MG_DL, "tc_hdl_ratio": NONE, "ldl_hdl_ratio": NONE,
    # Thyroid
    "tsh": ("uIU/mL", {"uiu/ml": 1, "miu/l": 1, "mu/l": 1}), "free_t4": NG_DL, "free_t3": PG_ML,
    "total_t4": UG_DL, "total_t3": ("ng/dL", {"ng/dl": 1, "ng/ml": 100}),
    # Pancreas
    "amylase": U_L, "lipase": U_L, "fecal_elastase": UG_G, "igg4": MG_DL_GL,
    # Celiac
    "ttg_iga": U_ML, "total_iga": MG_DL_GL, "dgp_igg": U_ML,
    # Pharmacogenomics / drug levels
    "tpmt_activity": ("U/mL RBC", {"u/ml": 1, "u/mlrbc": 1, "eu/ml": 1}),
    "tgn_6": ("pmol/8x10^8 RBC", {"pmol/8x10^8rbc": 1, "pmol/8x10^8rbcs": 1}),
    "mmp_6": ("pmol/8x10^8 RBC", {"pmol/8x10^8rbc": 1, "pmol/8x10^8rbcs": 1}),
    "drug_trough": ("ug/mL", {"ug/ml": 1}),
    # Stomach
    "gastrin": PG_ML, "pepsinogen_1": NG_ML, "pepsinogen_2": NG_ML, "pg_ratio": NONE,
    # Tumour markers
    "cea": NG_ML, "ca19_9": U_ML, "afp": NG_ML, "chromogranin_a": NG_ML,
    "urine_5hiaa": ("mg/24h", {"mg/24h": 1, "mg/24hr": 1, "mg/24hrs": 1, "mg/day": 1}),
    # Urinalysis
    "urine_specific_gravity": NONE, "urine_ph": NONE,
    # Ascitic fluid
    "ascitic_albumin": G_DL, "ascitic_total_protein": G_DL, "saag": G_DL,
    "ascitic_cell_count": PER_UL, "ascitic_neutrophils": PER_UL, "ascitic_ada": U_L,
}


def to_standard(field_id, value, unit):
    """Return (number in the standard unit, None) or (None, reason it can't be saved)."""
    v = (value or "").strip()
    if v[:1] in "<>":
        return None, f"value '{v}' is a limit, not an exact number"
    try:
        num = float(v.replace(",", ""))
    except ValueError:
        return None, f"value '{v}' is not a number"
    rule = UNIT_RULES.get(field_id)
    if rule is None:
        return None, "no unit rule for this field yet"
    std, aliases = rule
    if aliases is None:                       # unitless field
        return num, None
    factor = aliases.get(norm_unit(unit))
    if factor is None:
        return None, f"unit '{unit}' not recognised (expected {std})"
    return round(num * factor, 4), None


ABO_RE = re.compile(r"^(AB|A|B|O)\b", re.I)
RH_RE = re.compile(r"(positive|negative|\bpos\b|\bneg\b|\+ve|-ve|^\+$|^-$)", re.I)
PP_GLUCOSE_RE = re.compile(r"post\s*-?\s*prandial|\bppbs\b|\bppbg\b|\bpp\b|2\s*-?\s*h(ou)?rs?\b|after\s+meal", re.I)


def combine_blood_group(items):
    """ABO ("O") and Rh ("NEGATIVE") printed as two rows -> one value "O Negative".
    Returns the combined text, or None if the rows are not one ABO + one Rh."""
    abo = rh = None
    for value, *_ in items:
        v = str(value).strip().strip('"\'').strip()
        a, r = ABO_RE.match(v), RH_RE.search(v)
        if a and r:
            return None                       # a row already has both -> not a split pair
        if a and not abo:
            abo = a.group(1).upper()
        elif r and not rh:
            rh = "Positive" if r.group(1).lower() in ("positive", "pos", "+ve", "+") else "Negative"
        else:
            return None
    return f"{abo} {rh}" if abo and rh else None


def build_di_fields(report):
    candidates, unmapped = {}, []

    def skip(name, value, unit, field_id, reason):
        unmapped.append({"name": name, "value": value, "unit": unit, "field_id": field_id, "reason": reason})

    for t in report.tests:
        if not t.field_id:
            skip(t.test_name, t.value, t.unit, None, "not in DI field list")
            continue
        if t.field_id == "glucose" and PP_GLUCOSE_RE.search(t.test_name or ""):
            t.field_id = "glucose_pp"         # safety net if the model picked plain "glucose"
        num, reason = to_standard(t.field_id, t.value, t.unit)
        if reason:
            skip(t.test_name, t.value, t.unit, t.field_id, reason)
        else:
            candidates.setdefault(t.field_id, []).append((num, t.test_name, t.value, t.unit))

    for f in report.other_findings:
        if not f.field_id:
            continue                          # smear notes etc. - shown in other_findings only
        if FIELDS[f.field_id][2] != "text":
            skip(f.name, f.result, None, f.field_id, "numeric field but result is text")
            continue
        candidates.setdefault(f.field_id, []).append((f.result.strip(), f.name, f.result, None))

    di_fields = {}
    for field_id, items in candidates.items():
        if field_id == "blood_group" and len(items) > 1:
            combined = combine_blood_group(items)
            if combined:
                items = [(combined, "ABO + Rh", combined, None)]
        values = {i[0] for i in items}
        if len(values) > 1:                   # e.g. fasting + PP glucose both mapped to "glucose"
            for _, name, value, unit in items:
                skip(name, value, unit, field_id, "field appears more than once with different values")
            continue
        group = FIELDS[field_id][1]
        di_fields.setdefault(group, {})[field_id] = items[0][0]

    return di_fields, unmapped
