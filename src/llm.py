"""
llm.py — Gemini extraction (replaces the former Ollama backend).

Turns the OCR'd, row-reconstructed text of a lab report into a structured
LabReport. The same Gemini extractor is used for both images and PDFs.

Flags are intentionally left to Python (see postprocess.compute_flag), so the
model only has to transcribe, not do maths.

Each test / finding is also tagged with a canonical DI field_id (see
src/fields.py) so mygastro-web can save it into the right di_ table column.
"""
import os

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from src.fields import field_list_for_prompt
from src.schema import LabReport

load_dotenv()  # reads GEMINI_API_KEY / GEMINI_MODEL / GEMINI_FALLBACK_MODEL from .env

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.7-flash")

# Two Gemini "tiers" (see the architecture diagram):
#   paid -> mygastro-web (/analyze) + developer API (/v1/extract). Billed project: prompts not used for training.
#   free -> public online extractor (/public/extract). Separate NO-billing project: Google may use the data,
#           so only PII-stripped text is sent (see src/privacy.py).
TIERS = {
    "paid": {
        "key_env": "GEMINI_API_KEY",
        "models": [os.getenv("GEMINI_MODEL", "gemini-3.7-flash"), os.getenv("GEMINI_FALLBACK_MODEL")],
    },
    "free": {
        "key_env": "GEMINI_FREE_API_KEY",
        "models": [os.getenv("GEMINI_FREE_MODEL", os.getenv("GEMINI_MODEL", "gemini-3.7-flash")),
                   os.getenv("GEMINI_FREE_FALLBACK_MODEL", os.getenv("GEMINI_FALLBACK_MODEL"))],
    },
}


class TierNotConfigured(RuntimeError):
    """The Gemini key for this tier is not set on the server."""


TIMEOUT_MS = int(float(os.getenv("GEMINI_TIMEOUT", "40")) * 1000)   # per model, in seconds

SYSTEM_PROMPT = """You extract data from OCR text of Indian hospital lab reports.

Input format:
- Each line is one row of the page; cells are separated by ' | '.
- A reference range may be split across lines, e.g. '(M) ...' on the test's row and '(F) ...' on the next line. Combine them into one reference_range like "(M) 13.5-18.0 gms%; (F) 11.5-16.0 gms%".

Rules:
- value = the FIRST number after the test name that is NOT part of a reference range (e.g. '01-06', '40-70%', '4000-11000'). If the row has no separate value (the value cell is missing or unreadable), leave that test out completely - never use a reference-range number as the value. Ignore any extra numbers on that row.
- Copy values exactly as written. Never guess, calculate or convert units.
- Fix obvious OCR slips in units only (e.g. '/%' -> '%').
- If a field is not in the text, use null. Do not invent patient details.
- lab_name = the laboratory / hospital name printed in the header. sample_collection_date = the collection date if printed.
- One item in "tests" per numeric lab test row. Skip headers like INVESTIGATION/VALUE/UNITS.
- Text results (e.g. peripheral smear: RBCs, WBCs, PLATELETS) go in "other_findings", not "tests".
- flag: "high" or "low" if the value is outside the reference range, "normal" if inside.
  If the range differs by sex and sex is unknown, use null.

field_id rules (for every item in "tests" AND "other_findings"):
- Choose the matching id from the ALLOWED FIELD IDS list below. Match by MEANING, not spelling.
  Examples: Hb / HGB / Haemoglobin -> hemoglobin; TLC / Total WBC Count -> wbc; PCV -> hematocrit;
  PLT / Platelet Count -> platelets; SGPT -> alt; SGOT -> ast; S. Creatinine -> creatinine;
  HBsAg -> hbsag; Blood Group -> blood_group.
- Differential counts (neutrophils, lymphocytes, eosinophils, monocytes, basophils):
  unit '%' -> the *_pct id; an absolute count (/cumm, /uL, x10^3/uL, cells) -> the *_abs id.
- Use only ids from the list, copied exactly. If the test is not in the list, or you are not sure, use null.
  Never force a match. Peripheral smear notes (RBC/WBC morphology, 'platelets adequate') get null.

ALLOWED FIELD IDS (id: name (group)):
""" + field_list_for_prompt()


def thinking_for(model):
    """Gemini 2.5 and Gemini 3+ use different 'thinking' settings."""
    if model.startswith("gemini-2.5"):
        return types.ThinkingConfig(thinking_budget=0)      # 2.5: turn thinking off
    return types.ThinkingConfig(thinking_level="low")       # 3.x: minimal thinking


def extract(pages, tier="paid"):
    """Returns (LabReport, model_that_answered). tier = "paid" or "free"."""
    cfg = TIERS[tier]
    api_key = os.getenv(cfg["key_env"])
    if not api_key:
        raise TierNotConfigured(f"{cfg['key_env']} is not set")

    ocr_text = "\n\n".join(
        f"--- Page {p['page']} ---\n" + "\n".join(p["rows"]) for p in pages
    )

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=TIMEOUT_MS,                                # an overloaded model can hang; fail over instead
            retry_options=types.HttpRetryOptions(attempts=1),  # no retry: the fallback model is faster than a retry
        ),
    )

    last_error = None
    models = [m for m in cfg["models"] if m]
    for i, model in enumerate(models):
        try:
            response = client.models.generate_content(
                model=model,
                contents=SYSTEM_PROMPT + "\n\nInput rows:\n" + ocr_text,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=LabReport,     # pydantic schema -> structured output
                    temperature=0,
                    thinking_config=thinking_for(model),
                ),
            )
            print(f"LLM ({tier}) answered using: {model}")
            return LabReport.model_validate_json(response.text), model
        except (errors.APIError, httpx.TimeoutException) as e:  # busy (5xx), not allowed (4xx) or timed out
            nxt = f", trying {models[i + 1]}..." if i + 1 < len(models) else ""
            print(f"{model} ({tier}) failed ({getattr(e, 'code', None) or type(e).__name__}){nxt}")
            last_error = e

    raise last_error   # every model failed
