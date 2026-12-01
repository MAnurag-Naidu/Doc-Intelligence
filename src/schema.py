from typing import List, Literal, Optional
from pydantic import BaseModel, field_validator

from src.fields import FIELD_IDS


def _known_field(v):
    """Keep a field_id only if it is in our canonical list - never trust an invented one."""
    if v is None:
        return None
    v = v.strip().lower()
    return v if v in FIELD_IDS else None


class LabTest(BaseModel):
    test_name: str
    field_id: Optional[str] = None          # canonical DI field id, e.g. "hemoglobin"
    value: str                              # REQUIRED now – model can't skip it
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    flag: Optional[Literal["high", "low", "normal"]] = None

    @field_validator("field_id")
    @classmethod
    def check_field_id(cls, v):
        return _known_field(v)


class Finding(BaseModel):
    name: str
    field_id: Optional[str] = None          # e.g. "hbsag"; null for smear notes etc.
    result: str

    @field_validator("field_id")
    @classmethod
    def check_field_id(cls, v):
        return _known_field(v)


class LabReport(BaseModel):
    report_title: Optional[str] = None
    lab_name: Optional[str] = None
    patient_name: Optional[str] = None
    age: Optional[str] = None
    sex: Optional[str] = None
    sample_collection_date: Optional[str] = None
    report_date: Optional[str] = None
    sample_type: Optional[str] = None
    method: Optional[str] = None
    tests: List[LabTest] = []
    other_findings: List[Finding] = []
