"""
response_v1.py - the public, generic JSON format for /v1/extract and /public/extract.

Unlike /analyze (mygastro format with "di_fields"), this format is neutral:
every result has a standard "code" (our field id), the standardised value + unit,
and what the report actually printed (value_on_report / unit_on_report).
"""
import uuid
from datetime import datetime, timezone
from src.loinc import loinc_for

from src.di_fields import UNIT_RULES, to_standard
from src.fields import FIELDS

ENGINE_VERSION = "2026-12-08"


def build_v1(report, pages, unmapped, tier, model_used, timing, include_patient=False):
    tests = []
    for t in report.tests:
        if not t.field_id:
            continue                                   # listed in "unmapped"
        value, reason = to_standard(t.field_id, t.value, t.unit)
        if reason:
            continue                                   # listed in "unmapped" with the reason
        tests.append({
            "code": t.field_id,
            "name": FIELDS[t.field_id][0],
            "group": FIELDS[t.field_id][1],
            "name_on_report": t.test_name,
            "value": value,
            "unit": UNIT_RULES[t.field_id][0],
            "value_on_report": t.value,
            "unit_on_report": t.unit,
            "reference_range": t.reference_range,
            "flag": t.flag,
        })

    findings = [{
        "code": f.field_id,
        "name": FIELDS[f.field_id][0] if f.field_id else None,
        "group": FIELDS[f.field_id][1] if f.field_id else None,
        "name_on_report": f.name,
        "result": f.result,
    } for f in report.other_findings]

    confidences = [p["avg_confidence"] for p in pages if p.get("rows")]
    out = {
        "id": f"ext_{uuid.uuid4().hex[:20]}",
        "object": "extraction",
        "type": "lab_report",
        "tier": tier,
        "engine_version": ENGINE_VERSION,
        "model": model_used,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "document": {
            "pages": len(pages),
            "source": sorted({p.get("source") for p in pages}),
            "ocr_confidence": round(sum(confidences) / len(confidences) * 100, 1) if confidences else None,
        },
        "report": {
            "title": report.report_title,
            "lab_name": report.lab_name,
            "report_date": report.report_date,
            "sample_collection_date": report.sample_collection_date,
            "sample_type": report.sample_type,
            "method": report.method,
        },
        "tests": tests,
        "findings": findings,
        "unmapped": [{
            "code": u["field_id"],
            "name_on_report": u["name"],
            "value_on_report": u["value"],
            "unit_on_report": u["unit"],
            "reason": u["reason"],
        } for u in unmapped],
        "timing": timing,
        "usage": {"pages": len(pages)},
    }
    if include_patient:
        out["patient"] = {"name": report.patient_name, "age": report.age, "sex": report.sex}
    return out
