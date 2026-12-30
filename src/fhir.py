"""
fhir.py - the same extraction as a FHIR R4 Bundle (alongside our JSON format).

    build_fhir_bundle(out)  -> FHIR R4 Bundle (type "collection") built from a v1 response:

      Bundle
      ├── DiagnosticReport   the report: LOINC 11502-2 "Laboratory report", lab, dates, links to results
      ├── Observation ...    one per test: LOINC code + our field code, value with UCUM unit,
      │                      reference range (as printed), interpretation H / L / N
      ├── Observation ...    text results (urine "ABSENT", smear notes) as valueString
      └── Patient            only when the caller asked for patient details (include_patient)

Notes
  * status is "preliminary": values were read automatically and not yet checked by a person.
  * "Not standardised" rows are NOT put in FHIR (their unit/value could not be trusted);
    they stay in the JSON "unmapped" list.
  * Dates printed without a timezone are taken as India time (+05:30).
"""
import re
import uuid
from datetime import datetime

from src.loinc import LOINC_VERSION, loinc_for

FHIR_VERSION = "4.0.1"
LOINC_SYSTEM = "http://loinc.org"
UCUM_SYSTEM = "http://unitsofmeasure.org"
DI_CODE_SYSTEM = "https://mygastro.ai/fhir/CodeSystem/di-fields"   # our own field codes (hemoglobin, wbc, ...)
IST = "+05:30"

# our standard unit -> UCUM code (units without a UCUM form are sent as plain text)
UCUM = {
    "%": "%", "/uL": "/uL", "million/uL": "10*6/uL", "fL": "fL", "pg": "pg", "sec": "s",
    "g/dL": "g/dL", "mg/dL": "mg/dL", "mg/L": "mg/L", "ug/dL": "ug/dL", "ng/dL": "ng/dL",
    "ng/mL": "ng/mL", "pg/mL": "pg/mL", "ug/mL": "ug/mL", "ug/g": "ug/g",
    "mmol/L": "mmol/L", "umol/L": "umol/L", "mEq/L": "meq/L",
    "U/L": "U/L", "U/mL": "U/mL", "mIU/mL": "m[IU]/mL", "uIU/mL": "u[IU]/mL",
    "mm/hr": "mm/h", "mL/min/1.73m2": "mL/min/{1.73_m2}",
    "mg/24h": "mg/(24.h)", "ug/24h": "ug/(24.h)",
}

INTERPRETATION = {
    "high": ("H", "High"),
    "low": ("L", "Low"),
    "normal": ("N", "Normal"),
}

DATE_FORMATS = [
    "%d-%b-%Y %H:%M", "%d-%b-%Y %I:%M %p", "%d-%b-%Y",
    "%d %b %Y %H:%M", "%d %b %Y",
    "%d-%m-%Y %H:%M", "%d-%m-%Y",
    "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M %p", "%d/%m/%Y",
    "%d.%m.%Y %H:%M", "%d.%m.%Y",
    "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d",
]


def fhir_datetime(text):
    """'12-Jun-2026 17:25' -> '2026-06-12T17:25:00+05:30'; '12/06/2026' -> '2026-06-12'; unknown -> None."""
    if not text:
        return None
    t = re.sub(r"\s+", " ", str(text).strip())
    for fmt in DATE_FORMATS:
        try:
            d = datetime.strptime(t, fmt)
        except ValueError:
            continue
        if "%H" in fmt or "%I" in fmt:
            return d.strftime("%Y-%m-%dT%H:%M:00") + IST
        return d.strftime("%Y-%m-%d")
    return None


def _ref(uid):
    return f"urn:uuid:{uid}"


def _code(field_id, name, name_on_report):
    """CodeableConcept: LOINC (when we have one) + our own field code; text = as printed."""
    coding = []
    loinc, _alts = loinc_for(field_id)
    if loinc:
        coding.append({"system": LOINC_SYSTEM, "version": LOINC_VERSION, "code": loinc, "display": name})
    if field_id:
        coding.append({"system": DI_CODE_SYSTEM, "code": field_id, "display": name})
    concept = {"text": name_on_report or name or "Unknown test"}
    if coding:
        concept["coding"] = coding
    return concept


def _quantity(value, unit):
    q = {"value": value}
    if unit:
        q["unit"] = unit
        if unit in UCUM:
            q["system"] = UCUM_SYSTEM
            q["code"] = UCUM[unit]
    return q


def _observation(code, subject_ref, effective, value_key, value):
    obs = {
        "resourceType": "Observation",
        "status": "preliminary",
        "category": [{"coding": [{
            "system": "http://terminology.hl7.org/CodeSystem/observation-category",
            "code": "laboratory", "display": "Laboratory"}]}],
        "code": code,
        value_key: value,
    }
    if subject_ref:
        obs["subject"] = {"reference": subject_ref}
    if effective:
        obs["effectiveDateTime"] = effective
    return obs


def _patient(p):
    patient = {"resourceType": "Patient"}
    if p.get("name"):
        patient["name"] = [{"text": p["name"]}]
    sex = (p.get("sex") or "").strip().lower()
    if sex[:1] in ("m", "f"):
        patient["gender"] = "male" if sex.startswith("m") else "female"
    if p.get("age"):
        patient["extension"] = [{
            "url": "https://mygastro.ai/fhir/StructureDefinition/age-on-report",
            "valueString": str(p["age"]),
        }]
    return patient


def build_fhir_bundle(out):
    """Turn a v1 extraction response (dict) into a FHIR R4 Bundle (dict)."""
    report = out.get("report") or {}
    collected = fhir_datetime(report.get("sample_collection_date"))
    reported = fhir_datetime(report.get("report_date"))

    entries = []

    def add(resource):
        uid = str(uuid.uuid4())
        resource["id"] = uid
        entries.append({"fullUrl": _ref(uid), "resource": resource})
        return _ref(uid)

    # Patient (only when the caller asked for patient details)
    patient_ref = add(_patient(out["patient"])) if out.get("patient") else None
    effective = collected or reported

    # One Observation per standardised test
    result_refs = []
    for t in out.get("tests", []):
        obs = _observation(
            _code(t.get("code"), t.get("name"), t.get("name_on_report")),
            patient_ref, effective, "valueQuantity", _quantity(t.get("value"), t.get("unit")),
        )
        if t.get("reference_range"):
            # printed range, in the report's own unit -> kept as text
            obs["referenceRange"] = [{"text": str(t["reference_range"])}]
        if t.get("flag") in INTERPRETATION:
            code, display = INTERPRETATION[t["flag"]]
            obs["interpretation"] = [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": code, "display": display}]}]
        printed = " ".join(str(x) for x in (t.get("value_on_report"), t.get("unit_on_report")) if x)
        if printed:
            obs["note"] = [{"text": f"As printed on report: {printed}"}]
        result_refs.append(add(obs))

    # Text results (urine "ABSENT", "Microcytic hypochromic", ...)
    for f in out.get("findings", []):
        if not f.get("result"):
            continue
        obs = _observation(
            _code(f.get("code"), f.get("name"), f.get("name_on_report")),
            patient_ref, effective, "valueString", str(f["result"]),
        )
        result_refs.append(add(obs))

    # The DiagnosticReport that ties everything together (placed first in the bundle)
    diagnostic = {
        "resourceType": "DiagnosticReport",
        "status": "preliminary",
        "category": [{"coding": [{
            "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
            "code": "LAB", "display": "Laboratory"}]}],
        "code": {
            "coding": [{"system": LOINC_SYSTEM, "code": "11502-2", "display": "Laboratory report"}],
            "text": report.get("title") or "Laboratory report",
        },
        "result": [{"reference": r} for r in result_refs],
    }
    if patient_ref:
        diagnostic["subject"] = {"reference": patient_ref}
    if effective:
        diagnostic["effectiveDateTime"] = effective
    if reported and "T" in reported:
        diagnostic["issued"] = reported          # 'issued' needs a full date-time
    if report.get("lab_name"):
        diagnostic["performer"] = [{"display": report["lab_name"]}]
    diagnostic_uid = str(uuid.uuid4())
    diagnostic["id"] = diagnostic_uid
    entries.insert(0, {"fullUrl": _ref(diagnostic_uid), "resource": diagnostic})

    return {
        "resourceType": "Bundle",
        "id": (out.get("id") or str(uuid.uuid4())).replace("_", "-"),   # FHIR ids: letters, digits, - and . only
        "identifier": {"system": "https://mygastro.ai/fhir/extraction-id", "value": out.get("id")},
        "meta": {"tag": [{
            "system": "https://mygastro.ai/fhir/CodeSystem/source",
            "code": "auto-extracted",
            "display": f"Read automatically by Doc Intelligence ({out.get('engine_version')})",
        }]},
        "type": "collection",
        "timestamp": out.get("created_at"),
        "entry": entries,
    }


FORMATS = ("json", "fhir", "both")


def format_response(out, fmt):
    """json -> our JSON (unchanged) | fhir -> FHIR Bundle only | both -> our JSON + "fhir" key."""
    if fmt == "fhir":
        from fastapi.responses import JSONResponse
        return JSONResponse(build_fhir_bundle(out), media_type="application/fhir+json")
    if fmt == "both":
        out["fhir"] = build_fhir_bundle(out)
    return out
