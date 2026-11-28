"""LLM extraction: invoice text -> JSON, cached per model.

Usage:  python -m src.extract --model gemini-3.8-flash --limit 3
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

SYSTEM_PROMPT = """You extract data from German invoices.
Return one JSON object that follows the JSON schema below.
Rules:
- Copy values exactly as printed. Never invent a value; use null if a field is not on the invoice.
- Amounts and quantities: plain numbers with a dot as decimal separator (1.234,56 -> 1234.56).
- Dates: ISO format YYYY-MM-DD (25.11.2026 -> 2026-11-25).
- IBAN and VAT IDs without spaces.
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
            ),
        )
        usage = resp.usage_metadata
        return resp.text, usage.prompt_token_count or 0, usage.candidates_token_count or 0

    resp = _groq_client().chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
    )
    return resp.choices[0].message.content, resp.usage.prompt_tokens, resp.usage.completion_tokens


def extract(example: Example, model: str, retries: int = 3) -> Result:
    cache = CACHE_DIR / model.replace("/", "_") / f"{example.id}.json"
    if cache.exists():
        return Result(**json.loads(cache.read_text(encoding="utf-8")))

    system = SYSTEM_PROMPT.format(schema=compact_schema())
    user = f"Invoice text:\n\n{example.text}"

    for attempt in range(retries):
        try:
            start = time.perf_counter()
            raw, tokens_in, tokens_out = call_llm(model, system, user)
            latency = time.perf_counter() - start
            break
        except Exception as e:                      # rate limits, timeouts
            if attempt == retries - 1:
                raise
            wait = 20 * (attempt + 1)
            print(f"  {type(e).__name__}: retrying in {wait}s")
            time.sleep(wait)

    data, error = None, None
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as e:
        error = f"invalid JSON: {e}"

    result = Result(example.id, model, raw, data, error, tokens_in, tokens_out, round(latency, 2))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()

    examples = load_examples()[: args.limit]
    valid, tokens, latencies = 0, 0, []
    for ex in examples:
        r = extract(ex, args.model)
        tokens += r.input_tokens + r.output_tokens
        latencies.append(r.latency_s)
        if r.data is None:
            print(f"{ex.id} [{ex.layout}]  NO JSON  {r.error}")
            continue
        try:
            Invoice.model_validate(r.data)
            status = "valid"
            valid += 1
        except ValidationError as e:
            status = f"invalid ({e.error_count()} errors)"
        number_ok = r.data.get("number") == ex.truth.number
        print(f"{ex.id} [{ex.layout}]  {status}  number {'OK' if number_ok else 'WRONG'}  "
              f"{r.latency_s}s  {r.input_tokens}+{r.output_tokens} tokens")

    print(f"\n{args.model}: {valid}/{len(examples)} pass schema validation, "
          f"{tokens} tokens total, avg latency {sum(latencies) / len(latencies):.1f}s")


if __name__ == "__main__":
    main()