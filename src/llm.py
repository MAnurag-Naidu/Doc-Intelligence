"""
llm.py — Gemini extraction (replaces the former Ollama backend).

Turns the OCR'd, row-reconstructed text of a lab report into a structured
LabReport. The same Gemini extractor is used for both images and PDFs.

Flags are intentionally left to Python (see postprocess.compute_flag), so the
model only has to transcribe, not do maths.
"""
import os

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from src.schema import LabReport

load_dotenv()  # reads GEMINI_API_KEY / GEMINI_MODEL / GEMINI_FALLBACK_MODEL from .env

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.7-flash")
TIMEOUT_MS = int(float(os.getenv("GEMINI_TIMEOUT", "20")) * 1000)   # per model, in seconds

SYSTEM_PROMPT = """You extract data from OCR text of Indian hospital lab reports.

Input format:
- Each line is one row of the page; cells are separated by ' | '.
- A reference range may be split across lines, e.g. '(M) ...' on the test's row and '(F) ...' on the next line. Combine them into one reference_range like "(M) 13.5-18.0 gms%; (F) 11.5-16.0 gms%".

Rules:
- value = the FIRST number after the test name. Ignore any extra numbers on that row.
- Copy values exactly as written. Never guess, calculate or convert units.
- Fix obvious OCR slips in units only (e.g. '/%' -> '%').
- If a field is not in the text, use null. Do not invent patient details.
- One item in "tests" per numeric lab test row. Skip headers like INVESTIGATION/VALUE/UNITS.
- Text results (e.g. peripheral smear: RBCs, WBCs, PLATELETS) go in "other_findings", not "tests".
- flag: "high" or "low" if the value is outside the reference range, "normal" if inside.
  If the range differs by sex and sex is unknown, use null."""


def thinking_for(model):
    """Gemini 2.5 and Gemini 3+ use different 'thinking' settings."""
    if model.startswith("gemini-2.5"):
        return types.ThinkingConfig(thinking_budget=0)      # 2.5: turn thinking off
    return types.ThinkingConfig(thinking_level="low")       # 3.x: minimal thinking


def extract(pages):
    ocr_text = "\n\n".join(
        f"--- Page {p['page']} ---\n" + "\n".join(p["rows"]) for p in pages
    )

    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options=types.HttpOptions(
            timeout=TIMEOUT_MS,                                # an overloaded model can hang; fail over instead
            retry_options=types.HttpRetryOptions(attempts=1),  # no retry: the fallback model is faster than a retry
        ),
    )
    models = [os.environ.get("GEMINI_MODEL"), os.environ.get("GEMINI_FALLBACK_MODEL")]

    last_error = None
    for model in [m for m in models if m]:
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
            print(f"LLM answered using: {model}")
            return LabReport.model_validate_json(response.text)
        except (errors.APIError, httpx.TimeoutException) as e:  # busy (5xx), not allowed (4xx) or timed out
            print(f"{model} failed ({getattr(e, 'code', None) or type(e).__name__}), trying next model...")
            last_error = e

    raise last_error   # every model failed
