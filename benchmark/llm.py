"""
One small function to talk to the AI model: ask_json(system, prompt) -> dict.

The provider is a setting, so the benchmark can run on another model later
without touching the analysts. Today only Google Gemini (free tier) is wired up.

Settings (in .env or the shell):
    GEMINI_API_KEY   your key from aistudio.google.com/apikey  (never commit it)
    BENCH_MODEL      which model to use (default: gemini-3.8-flash)
"""

import json
import os
import re
import time

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

MODEL = os.environ.get("BENCH_MODEL", "gemini-3.8-flash")
MAX_RATE_LIMIT_RETRIES = 6

_client = None


class DailyQuotaExceeded(Exception):
    """The free tier's requests-per-day limit is used up. Waiting a few seconds won't help."""


def _gemini():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client()
    return _client


def parse_json(text):
    """Models sometimes wrap JSON in ```json fences; strip them before parsing."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    # strict=False accepts raw newlines/tabs inside strings (common in multi-line SQL)
    return json.loads(text, strict=False)


def ask_json(system, prompt):
    """Ask the model and return (answer as a dict, token usage)."""
    from google.genai import errors, types

    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        temperature=0,
    )
    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            response = _gemini().models.generate_content(model=MODEL, contents=prompt, config=config)
            break
        except errors.APIError as e:
            # 429 = too many requests (free-tier limit), 5xx = Google busy: wait and try again
            code = getattr(e, "code", None)
            if code == 429 and "PerDay" in str(e):
                raise DailyQuotaExceeded(f"Daily free-tier limit reached for {MODEL}.") from e
            if (code == 429 or (code and code >= 500)) and attempt < MAX_RATE_LIMIT_RETRIES:
                wait = 20 * (attempt + 1)
                print(f"    (rate limit or server busy, waiting {wait}s)")
                time.sleep(wait)
                continue
            raise
    usage = response.usage_metadata
    tokens = {"input": usage.prompt_token_count or 0, "output": usage.candidates_token_count or 0}
    return parse_json(response.text or "{}"), tokens
