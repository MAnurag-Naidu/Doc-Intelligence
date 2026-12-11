"""
app.py - Doc Intelligence API (PaddleOCR + Gemini) for lab reports.

One shared OCR engine, two Gemini tiers (see architecture diagram):

  POST /analyze          mygastro-web (internal)   X-API-Key: <OCR_API_KEY>   paid Gemini   mygastro format (di_fields)
  POST /v1/extract       developer API             Authorization: Bearer <key> paid Gemini   generic v1 format
  POST /public/extract   online extractor          no key, rate-limited       FREE Gemini   generic v1 format,
                                                                               patient rows removed before Gemini
  GET  /v1/fields        field catalog (codes, names, groups, standard units)
  GET  /v1/health        health check

TEMPORARY (until the keys + usage DB is built): /v1/extract accepts the same
key as /analyze (OCR_API_KEY), sent as a Bearer token.
"""
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from src.loinc import add_loinc, loinc_for

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from src.checks import run_checks
from src.di_fields import UNIT_RULES, build_di_fields
from src.fields import FIELDS
from src.llm import TierNotConfigured, extract
from src.ocr import get_ocr, run_ocr
from src.postprocess import postprocess
from src.privacy import strip_identifying_rows
from src.response_v1 import ENGINE_VERSION, build_v1

ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
MAX_MB = 10
MAX_PAGES = int(os.getenv("MAX_PAGES", "30"))
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# Free online extractor limits (per container - good enough until we add a shared store)
PUBLIC_PER_MINUTE = int(os.getenv("PUBLIC_PER_MINUTE", "3"))
PUBLIC_PER_DAY = int(os.getenv("PUBLIC_PER_DAY", "20"))
PUBLIC_GLOBAL_PER_DAY = int(os.getenv("PUBLIC_GLOBAL_PER_DAY", "300"))


# ---------------------------------------------------------------- errors
class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status, code, message):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "status": status}})


_STATUS_CODES = {400: "invalid_request", 401: "invalid_api_key", 403: "forbidden", 404: "not_found",
                 413: "payload_too_large", 422: "unprocessable", 429: "rate_limited",
                 500: "extraction_failed", 503: "service_unavailable"}


# ---------------------------------------------------------------- auth
def _key_ok(given: str | None) -> bool:
    expected = os.getenv("OCR_API_KEY", "")
    if not expected:
        if os.getenv("ALLOW_NO_API_KEY") == "1":       # local testing only
            return True
        raise ApiError(503, "service_unavailable", "Server API key is not configured")
    return bool(given) and secrets.compare_digest(given, expected)


def require_api_key(x_api_key: str | None = Header(default=None)):
    """Internal: mygastro-web -> /analyze."""
    if not _key_ok(x_api_key.strip() if x_api_key else None):
        raise ApiError(401, "invalid_api_key", "Invalid or missing API key")


def require_bearer(authorization: str | None = Header(default=None)):
    """Developer API -> /v1/*. TEMPORARY: same key as /analyze until the keys DB exists."""
    token = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else None
    if not _key_ok(token):
        raise ApiError(401, "invalid_api_key", "Send your key as: Authorization: Bearer <key>")


# ---------------------------------------------------------------- free-tier rate limit
class _RateLimiter:
    def __init__(self):
        self.lock = threading.Lock()
        self.minute = defaultdict(deque)
        self.day = defaultdict(deque)
        self.global_day = deque()

    @staticmethod
    def _trim(q, window, now):
        while q and now - q[0] > window:
            q.popleft()

    def check(self, ip):
        now = time.time()
        with self.lock:
            m, d = self.minute[ip], self.day[ip]
            for q, w in ((m, 60), (d, 86400), (self.global_day, 86400)):
                self._trim(q, w, now)
            if len(self.global_day) >= PUBLIC_GLOBAL_PER_DAY:
                raise ApiError(429, "service_busy", "The free extractor is busy today. Please try again tomorrow.")
            if len(m) >= PUBLIC_PER_MINUTE:
                raise ApiError(429, "rate_limited", f"Max {PUBLIC_PER_MINUTE} documents per minute. Please wait a moment.")
            if len(d) >= PUBLIC_PER_DAY:
                raise ApiError(429, "daily_limit_reached", f"Max {PUBLIC_PER_DAY} documents per day on the free extractor.")
            m.append(now); d.append(now); self.global_day.append(now)


_limiter = _RateLimiter()


def public_rate_limit(request: Request):
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")
    _limiter.check(ip)


# ---------------------------------------------------------------- app
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading OCR models (once)...")
    get_ocr()                       # warm up, so the first upload isn't slow
    for env in ("OCR_API_KEY", "GEMINI_API_KEY", "GEMINI_FREE_API_KEY"):
        if not os.getenv(env):
            print(f"WARNING: {env} is not set")
    print("Ready ✅")
    yield


app = FastAPI(title="Doc Intelligence API – lab reports", version=ENGINE_VERSION, lifespan=lifespan)


@app.exception_handler(ApiError)
async def _api_error(_, exc: ApiError):
    return _error(exc.status, exc.code, exc.message)


@app.exception_handler(HTTPException)
async def _http_error(_, exc: HTTPException):
    return _error(exc.status_code, _STATUS_CODES.get(exc.status_code, "error"), str(exc.detail))


@app.exception_handler(RequestValidationError)
async def _validation_error(_, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(x) for x in first.get("loc", [])[1:]) or "request"
    return _error(400, "invalid_request", f"{field}: {first.get('msg', 'invalid')}")


# ---------------------------------------------------------------- shared pipeline
def _count_pdf_pages(content: bytes) -> int:
    import fitz  # PyMuPDF
    with fitz.open(stream=content, filetype="pdf") as doc:
        return doc.page_count


def run_pipeline(file: UploadFile, tier: str, strip_pii: bool):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise ApiError(400, "unsupported_file_type", f"Unsupported file type '{ext or 'none'}'. Use: {', '.join(sorted(ALLOWED))}")

    content = file.file.read()
    if not content:
        raise ApiError(400, "empty_file", "The uploaded file is empty")
    if len(content) > MAX_MB * 1024 * 1024:
        raise ApiError(413, "file_too_large", f"File too large (max {MAX_MB} MB)")
    if ext == ".pdf":
        try:
            n = _count_pdf_pages(content)
        except Exception:
            raise ApiError(400, "invalid_pdf", "Could not open the PDF")
        if n > MAX_PAGES:
            raise ApiError(413, "too_many_pages", f"PDF has {n} pages (max {MAX_PAGES})")

    temp_path = UPLOAD_DIR / f"{uuid.uuid4()}{ext}"
    temp_path.write_bytes(content)
    t0 = time.time()
    try:
        pages = run_ocr(str(temp_path))
        if not any(p["rows"] for p in pages):
            raise ApiError(422, "no_text_found", "No text found – check image quality")
        t1 = time.time()
        llm_pages, removed = strip_identifying_rows(pages) if strip_pii else (pages, 0)
        report, model_used = extract(llm_pages, tier=tier)
        report = postprocess(report)
        t2 = time.time()
    except ApiError:
        raise
    except TierNotConfigured as e:
        print(f"[{tier}] not configured: {e}")
        raise ApiError(503, "service_unavailable", f"The {tier} extraction tier is not configured")
    except Exception as e:
        print(f"[{tier}] extraction failed: {type(e).__name__}: {e}")
        raise ApiError(500, "extraction_failed", "Extraction failed. Safe to retry.")
    finally:
        os.remove(temp_path)        # never keep files on disk

    timing = {"ocr_seconds": round(t1 - t0, 1), "llm_seconds": round(t2 - t1, 1), "total_seconds": round(t2 - t0, 1)}
    return report, pages, timing, model_used, removed


# ---------------------------------------------------------------- routes
@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/v1/health")
def health():
    return {"status": "ok", "engine_version": ENGINE_VERSION}


@app.get("/v1/fields")
def fields(type: str = "lab_report"):
    if type != "lab_report":
        raise ApiError(400, "invalid_type", "Only type=lab_report is supported in v1")
    return {"type": type, "count": len(FIELDS), "fields": [
        {"code": code,
         "loinc": loinc_for(code)[0],
         "loinc_alt": loinc_for(code)[1],
         "name": name, "group": group, "kind": kind,
         "unit": (UNIT_RULES.get(code) or (None,))[0] if kind == "num" else None}
        for code, (name, group, kind) in FIELDS.items()
    ]}


def _normalize(report, pages, filename, timing, processing_seconds, di_fields, unmapped, model_used):
    """mygastro format for /analyze (unchanged shape)."""
    data = report.model_dump()
    raw_text = "\n\n".join("\n".join(p.get("rows") or []) for p in pages)
    confidences = [p["avg_confidence"] for p in pages if p.get("rows")]
    return {
        "engine": "paddleocr+gemini",
        "ocr_confidence": round(sum(confidences) / len(confidences) * 100, 1) if confidences else None,
        "filename": filename,
        "processing_seconds": processing_seconds,
        "timing": timing,
        "patient": {"name": data.get("patient_name"), "age": data.get("age"), "sex": data.get("sex")},
        "report": {
            "report_type": data.get("report_title"),
            "lab_name": data.get("lab_name"),
            "sample_collection_date": data.get("sample_collection_date"),
            "report_date": data.get("report_date"),
            "sample_type": data.get("sample_type"),
            "method": data.get("method"),
            "model": model_used,
        },
        "tests": [
            {"name": t.get("test_name"), "field_id": t.get("field_id"), "value": t.get("value"),
             "unit": t.get("unit"), "reference_range": t.get("reference_range"), "flag": t.get("flag")}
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
    """mygastro-web (internal) - paid Gemini - mygastro format."""
    report, pages, timing, model_used, _ = run_pipeline(file, tier="paid", strip_pii=False)
    di_fields, unmapped = build_di_fields(report)
    out = _normalize(report, pages, file.filename, timing, timing["total_seconds"], di_fields, unmapped, model_used)
    out["checks"] = run_checks(di_fields, report)      # consistency warnings for the review screen
    return out


@app.post("/v1/extract", dependencies=[Depends(require_bearer)])
def v1_extract(file: UploadFile = File(...), type: str = Form("lab_report"), include_patient: bool = Form(False)):
    """Developer API - paid Gemini - generic v1 format."""
    if type != "lab_report":
        raise ApiError(400, "invalid_type", "Only type=lab_report is supported in v1")
    report, pages, timing, model_used, _ = run_pipeline(file, tier="paid", strip_pii=False)
    di_fields, unmapped = build_di_fields(report)
    out = build_v1(report, pages, unmapped, "paid", model_used, timing, include_patient=include_patient)
    out["checks"] = run_checks(di_fields, report)
    add_loinc(out)
    return out


@app.post("/public/extract", dependencies=[Depends(public_rate_limit)])
def public_extract(file: UploadFile = File(...)):
    """Online extractor - FREE Gemini - patient rows removed before Gemini - no patient data returned."""
    report, pages, timing, model_used, removed = run_pipeline(file, tier="free", strip_pii=True)
    di_fields, unmapped = build_di_fields(report)
    out = build_v1(report, pages, unmapped, "free", model_used, timing, include_patient=False)
    out["checks"] = run_checks(di_fields, report)
    add_loinc(out)
    out["privacy"] = {"identifying_rows_removed": removed,
                      "notice": "Free tier: text may be processed by Google to improve its services. "
                                "Do not upload documents with personal details."}
    return out
