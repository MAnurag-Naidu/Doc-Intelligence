"""
app.py — unified FastAPI web server (PaddleOCR + Gemini for images AND PDFs).

  GET  /         -> the upload page
  POST /analyze  -> upload a report (image or PDF), get normalized JSON back

One PaddleOCR instance and one Gemini extractor handle every file type, so
there is no routing gateway and no second backend anymore.
"""
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import FileResponse

from src.ocr import get_ocr, run_ocr
from src.llm import extract, MODEL
from src.postprocess import postprocess

ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
MAX_MB = 10
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading OCR models (once)...")
    get_ocr()                       # warm up, so the first upload isn't slow
    print("Ready ✅  Open http://localhost:8000")
    yield


app = FastAPI(title="Lab Report Extractor – PaddleOCR + Gemini", lifespan=lifespan)


@app.get("/")
def home():
    return FileResponse("static/index.html")


def _normalize(report, pages, filename, timing, processing_seconds):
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
            "report_date": data.get("report_date"),
            "sample_type": data.get("sample_type"),
            "method": data.get("method"),
            "model": MODEL,
        },
        "tests": [
            {
                "name": t.get("test_name"),
                "value": t.get("value"),
                "unit": t.get("unit"),
                "reference_range": t.get("reference_range"),
                "flag": t.get("flag"),
            }
            for t in (data.get("tests") or [])
        ],
        "notes": None,
        "other_findings": [
            {"name": f.get("name"), "result": f.get("result")}
            for f in (data.get("other_findings") or [])
        ],
        "raw_text": raw_text,
    }


@app.post("/analyze")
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
        t2 = time.time()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Processing failed: {e}")
    finally:
        os.remove(temp_path)        # never keep patient files on disk

    timing = {"ocr_seconds": round(t1 - t0, 1), "llm_seconds": round(t2 - t1, 1)}
    return _normalize(report, pages, file.filename, timing, round(t2 - t0, 1))
