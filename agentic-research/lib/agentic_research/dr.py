"""Explicit paid API dispatch and assisted subscription handoffs."""

import json
import os
import re
from pathlib import Path

from . import apps, openrouter, transport

API = "https://api.openai.com/v1/responses"


def auth():
    return {"Authorization": "Bearer " + transport.key("OPENAI_API_KEY")}


def start(a):
    prompt = a.prompt.read_text(encoding="utf-8")
    if not prompt.strip():
        raise ValueError("empty prompt")
    if a.provider == "openrouter":
        return openrouter.start(a, prompt)
    if a.profile:
        raise ValueError("--profile requires --provider openrouter")
    model = os.getenv("DEEP_RESEARCH_MODEL", "").strip() or "gpt-5.6-sol"
    if not a.yes:
        print(f"{model}, {len(prompt)} characters. Paid OpenAI request. Nothing sent. Use --yes to submit.")
        return
    headers = auth()
    body = dict(
        model=model,
        input=prompt,
        tools=[{"type": "web_search"}],
        background=True,
        include=["web_search_call.action.sources"],
    )
    a.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (a.out / "request.json").open("x", encoding="utf8") as file:
        json.dump(body, file, indent=2)
    with (a.out / "response-id.txt").open("x", encoding="utf8") as file:
        response = transport.request(API, body, headers)
        rid = response.get("id")
        if not isinstance(rid, str) or not re.fullmatch(r"[\w-]+", rid):
            raise ValueError("missing response ID. Check provider history before retrying.")
        file.write(rid + "\n")
    print(rid)


def retrieve(a):
    if not re.fullmatch(r"[\w-]+", a.id):
        raise ValueError("invalid response ID")
    response = transport.request(API + "/" + a.id, headers=auth())
    status = response.get("status")
    if not status:
        raise ValueError("missing response status")
    if a.action == "status":
        print(status)
        return
    if status != "completed":
        raise ValueError(f"response is {status}")
    with a.output.open("x", encoding="utf8") as file:
        json.dump(response, file, ensure_ascii=False)
    print(a.output)


def register(sub):
    ops = sub.add_parser("dr", help="Deep Research API or assisted app export").add_subparsers(
        dest="action", required=True
    )
    p = ops.add_parser("start", help="preview a paid request")
    p.add_argument("--provider", choices=("openai", "openrouter"), default="openai")
    p.add_argument("--profile", choices=tuple(openrouter.PROFILES), help="OpenRouter only (default: standard)")
    p.add_argument("--prompt", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--yes", action="store_true", help="submit a billable request")
    p.set_defaults(fn=start)
    for action in ("status", "save"):
        p = ops.add_parser(action)
        p.add_argument("id")
        if action == "save":
            p.add_argument("output", type=Path)
        p.set_defaults(fn=retrieve)
    apps.register(ops)
