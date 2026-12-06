"""LLM extraction: invoice text -> JSON, cached per prompt version and model.

Usage:  python -m src.extract --model gemini-3.8-flash --limit 3 --show-errors
"""
from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import ValidationError

from src.dataset import Example, load_examples
from src.schema import Invoice

load_dotenv()

CACHE_DIR = Path("data/cache")
PROMPT_VERSION = "v4"     # bump whenever the prompt, schema or model settings change
MAX_OUTPUT_TOKENS = 4096
RETRY_WAITS = [30, 60, 120]   # seconds; for 429 / 503 errors

SYSTEM_PROMPT = """You extract data from German invoices.
Return one JSON object that follows the JSON schema below.
Rules:
- Copy values exactly as printed. Never invent a value; use null if a field is not on the invoice.
- Amounts and quantities: plain numbers with a dot as decimal separator (1.234,56 -> 1234.56).
- Dates: ISO format YYYY-MM-DD (25.11.2026 -> 2026-11-25).
- IBAN and VAT IDs without spaces.
- vat_id is the USt-IdNr. (DE followed by 9 digits). tax_number is the Steuernummer
  (e.g. 12/345/67890, also printed as St.-Nr. or StNr). They are different fields.
- unit_code: UN/ECE codes (Stk. -> H87, Std. -> HUR, Tag(e) -> DAY, Einh./pausch. -> C62).
- One entry in "lines" per invoice line; one entry in "vat_breakdown" per VAT rate.
JSON schema:
{schema}"""


@dataclass
class Result:
    id: str
    model: str
    raw: str
    data: dict | None
    error: str | None
    input_tokens: int
    output_tokens: int
    latency_s: float


def compact_schema() -> str:
    """Invoice JSON schema without 'title' keys, to save tokens."""
    def strip(obj):
        if isinstance(obj, dict):
            return {k: strip(v) for k, v in obj.items() if k != "title"}
        if isinstance(obj, list):
            return [strip(v) for v in obj]
        return obj
    return json.dumps(strip(Invoice.model_json_schema()), separators=(",", ":"))


@lru_cache
def _gemini_client():
    from google import genai
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


@lru_cache
def _groq_client():
    from groq import Groq
    return Groq(api_key=os.environ["GROQ_API_KEY"])


def call_llm(model: str, system: str, user: str) -> tuple[str, int, int]:
    """Return (raw text, input tokens, output tokens)."""
    if model.startswith("gemini"):
        from google.genai import types
        resp = _gemini_client().models.generate_content(
            model=model,
            contents=user,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                temperature=0,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            ),
        )
        usage = resp.usage_metadata
        return resp.text, usage.prompt_token_count or 0, usage.candidates_token_count or 0

    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    resp = _groq_client().chat.completions.create(
        model=model,
        temperature=0,
        max_completion_tokens=MAX_OUTPUT_TOKENS,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        **extra,
    )
    return resp.choices[0].message.content, resp.usage.prompt_tokens, resp.usage.completion_tokens


def version_tag(text_method: str) -> str:
    """pdfplumber keeps the plain prompt version, so existing caches stay valid."""
    return PROMPT_VERSION if text_method == "pdfplumber" else f"{PROMPT_VERSION}-{text_method}"


def cache_path(model: str, example_id: str, text_method: str = "pdfplumber") -> Path:
    return CACHE_DIR / version_tag(text_method) / model.replace("/", "_") / f"{example_id}.json"


def extract_from_text(text: str, model: str, cache_key: str,
                      text_method: str = "pdfplumber", feedback: str | None = None) -> Result:
    """Run the LLM on invoice text. cache_key identifies the document (and attempt).

    feedback: optional extra message after the invoice text (used by the repair loop, step 5).
    """
    cache = cache_path(model, cache_key, text_method)
    if cache.exists():
        return Result(**json.loads(cache.read_text(encoding="utf-8")))

    system = SYSTEM_PROMPT.format(schema=compact_schema())
    user = f"Invoice text:\n\n{text}"
    if feedback:
        user += f"\n\n{feedback}"

    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            start = time.perf_counter()
            raw, tokens_in, tokens_out = call_llm(model, system, user)
            latency = time.perf_counter() - start
            break
        except (ImportError, KeyError):             # missing package or API key: retrying can't help
            raise
        except Exception as e:                      # rate limits, overload, timeouts
            if "per day" in str(e):                 # daily quota: retrying today is pointless
                raise
            if attempt == len(RETRY_WAITS):
                raise
            wait = RETRY_WAITS[attempt]
            print(f"  {cache_key}: {type(e).__name__}, retrying in {wait}s")
            time.sleep(wait)

    data, error = None, None
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as e:
        error = f"invalid JSON: {e}"

    result = Result(cache_key, model, raw, data, error, tokens_in, tokens_out, round(latency, 2))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def extract(example: Example, model: str) -> Result:
    """Evaluation entry point: same as extract_from_text, keyed by example id."""
    return extract_from_text(example.text, model, example.id, example.text_method)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--show-errors", action="store_true")
    parser.add_argument("--text", choices=["pdfplumber", "pymupdf"], default="pdfplumber")
    args = parser.parse_args()

    examples = load_examples(method=args.text)[: args.limit]
    valid, failed_api, tokens, latencies = 0, 0, 0, []

    for ex in examples:
        try:
            r = extract(ex, args.model)
        except Exception as e:
            failed_api += 1
            print(f"{ex.id} [{ex.layout}]  API FAILED  {type(e).__name__}: {str(e)[:120]}")
            continue

        tokens += r.input_tokens + r.output_tokens
        latencies.append(r.latency_s)
        if r.data is None:
            print(f"{ex.id} [{ex.layout}]  NO JSON  {r.error}")
            continue
        try:
            Invoice.model_validate(r.data)
            status, errors = "valid", []
            valid += 1
        except ValidationError as e:
            status, errors = f"invalid ({e.error_count()} errors)", e.errors()
        number_ok = r.data.get("number") == ex.truth.number
        print(f"{ex.id} [{ex.layout}]  {status}  number {'OK' if number_ok else 'WRONG'}  "
              f"{r.latency_s}s  {r.input_tokens}+{r.output_tokens} tokens")
        if args.show_errors:
            for err in errors[:5]:
                loc = ".".join(str(p) for p in err["loc"])
                print(f"      - {loc or '(invoice)'}: {err['msg'][:110]}")

    done = len(latencies)
    avg = sum(latencies) / done if done else 0
    print(f"\n{args.model}: {valid}/{len(examples)} valid, {failed_api} API failures, "
          f"{tokens} tokens, avg latency {avg:.1f}s")


if __name__ == "__main__":
    main()