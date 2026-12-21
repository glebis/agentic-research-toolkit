"""Optional synchronous research via OpenRouter's Responses API."""

import json
import time

from . import transport

API = "https://openrouter.ai/api/v1/responses"
FLASH = "google/gemini-3.1-flash-lite"
PROFILES = {
    "quick": (FLASH, "parallel", "fast", 2),
    "standard": (FLASH, "exa", "auto", 5),
    "deep": ("perplexity/sonar-deep-research", "native", None, None),
}


def save(path, data):
    with path.open("x", encoding="utf8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def start(a, prompt):
    profile = a.profile or "standard"
    model, engine, mode, limit = PROFILES[profile]
    body = dict(model=model, input=prompt, stream=False)
    if limit is not None:  # Sonar already performs its own searches.
        params = dict(engine=engine, mode=mode, max_uses=limit, max_results=5)
        body["tools"] = [{"type": "openrouter:web_search", "parameters": params}]
    if not a.yes:
        searches = f"up to {limit} searches" if limit else "provider-controlled searches"
        print(f"OpenRouter {profile}: {model}, {engine}, {searches}, {len(prompt)} characters. "
              "Paid request. External services may receive queries. Nothing sent. Use --yes to submit.")
        return
    headers = {"Authorization": "Bearer " + transport.key("OPENROUTER_API_KEY")}
    # Reserve a fresh directory before billing. Never mix responses from separate runs.
    a.out.mkdir(parents=True, mode=0o700)
    save(a.out / "request.json", body)
    path = a.out / "response.json"
    record = dict(profile=profile, requested_model=model, requested_engine=engine,
                  reported_model=None, observed_engine=None, usage=None, cost_usd=None, status="unknown")
    started = time.monotonic()
    try:
        with path.open("xb") as file:
            response = transport.request(API, body, headers, timeout=600, snapshot=file)
        usage = response.get("usage")
        record.update(reported_model=response.get("model"), status=response.get("status") or "unknown",
                      usage=usage, cost_usd=usage.get("cost") if isinstance(usage, dict) else None)
    except (ValueError, OSError) as exc:
        raise ValueError(f"{exc}. Execution unknown. Check OpenRouter activity before retrying.") from None
    finally:
        record["duration_seconds"] = round(time.monotonic() - started, 3)
        save(a.out / "execution.json", record)
    if record["status"] != "completed" or not response.get("output"):
        raise ValueError("No complete report. Check response.json and OpenRouter activity before retrying.")
    print(path)
