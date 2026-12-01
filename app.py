"""
app.py — unified FastAPI web server (PaddleOCR + Gemini for images AND PDFs).

  GET  /         -> the upload page
  POST /analyze  -> upload a report (image or PDF), get normalized JSON back
                    Requires header:  X-API-Key: <OCR_API_KEY>

One PaddleOCR instance and one Gemini extractor handle every file type, so
there is no routing gateway and no second backend anymore.
"""
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

from src.ocr import get_ocr, run_ocr
from src.llm import extract, MODEL
from src.postprocess import postprocess
from src.di_fields import build_di_fields

ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
MAX_MB = 10
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


def require_api_key(x_api_key: str | None = Header(default=None)):
    """Only callers that send the correct X-API-Key header may use /analyze."""
    expected = os.getenv("OCR_API_KEY", "")
    if not expected:
        if os.getenv("ALLOW_NO_API_KEY") == "1":   # local testing only
            return
        raise HTTPException(503, "Server API key is not configured")
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(401, "Invalid or missing API key")


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading OCR models (once)...")
    get_ocr()                       # warm up, so the first upload isn't slow
    if not os.getenv("OCR_API_KEY"):
        print("WARNING: OCR_API_KEY is not set - /analyze will refuse requests "
              "(set ALLOW_NO_API_KEY=1 for local testing)")
    print("Ready ✅")
    yield


app = FastAPI(title="Lab Report Extractor – PaddleOCR + Gemini", lifespan=lifespan)


@app.get("/")
def home():
    return FileResponse("static/index.html")


def _normalize(report, pages, filename, timing, processing_seconds, di_fields, unmapped):
    """Flatten the LabReport + OCR pages into the shape the upload page expects."""
    data = report.model_dump()
    raw_text = "\n\n".join("\n".join(p.get("rows") or []) for p in pages)
    confidences = [p["avg_confidence"] for p in pages if p.get("rows")]
    return {
        "engine": "paddleocr+gemini",
        "ocr_confidence": round(sum(confidences) / len(confidences) * 100, 1) if confidences else None,
        "filename": filename,
        "processing_seconds": processing_seconds,
        "timing": timing,
        "patient": {
            "name": data.get("patient_name"),
            "age": data.get("age"),
            "sex": data.get("sex"),
        },
        "report": {
            "report_type": data.get("report_title"),
            "lab_name": data.get("lab_name"),
            "sample_collection_date": data.get("sample_collection_date"),
            "report_date": data.get("report_date"),
            "sample_type": data.get("sample_type"),
            "method": data.get("method"),
            "model": MODEL,
        },
        "tests": [
            {
                "name": t.get("test_name"),
                "field_id": t.get("field_id"),
                "value": t.get("value"),
                "unit": t.get("unit"),
                "reference_range": t.get("reference_range"),
                "flag": t.get("flag"),
            }
            for t in (data.get("tests") or [])
        ],
        "notes": None,
        "other_findings": [
            {"name": f.get("name"), "field_id": f.get("field_id"), "result": f.get("result")}
            for f in (data.get("other_findings") or [])
        ],
        "di_fields": di_fields,     # ready to save: {"cbc": {"hemoglobin": 13.5, ...}, ...}
        "unmapped": unmapped,       # results NOT saved, each with a reason
        "raw_text": raw_text,
    }


@app.post("/analyze", dependencies=[Depends(require_api_key)])
def analyze_report(file: UploadFile = File(...)):
    # 1) Validate file type
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"Unsupported file type {ext}. Use: {', '.join(sorted(ALLOWED))}")

    # 2) Validate size
    content = file.file.read()
    if len(content) > MAX_MB * 1024 * 1024:
        raise HTTPException(400, f"File too large (max {MAX_MB} MB)")

    # 3) Save with a random name, process, then always delete
    temp_path = UPLOAD_DIR / f"{uuid.uuid4()}{ext}"
    temp_path.write_bytes(content)
    t0 = time.time()
    try:
        pages = run_ocr(str(temp_path))
        if not any(p["rows"] for p in pages):
            raise HTTPException(422, "No text found – check image quality")
        t1 = time.time()
        report = postprocess(extract(pages))
        di_fields, unmapped = build_di_fields(report)
        t2 = time.time()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Processing failed: {e}")
    finally:
        os.remove(temp_path)        # never keep patient files on disk

    timing = {"ocr_seconds": round(t1 - t0, 1), "llm_seconds": round(t2 - t1, 1)}
    return _normalize(report, pages, file.filename, timing, round(t2 - t0, 1), di_fields, unmapped)
