"""One replaceable JSON transport for the research APIs."""

import json
import os
from urllib import request as http
from urllib.error import HTTPError

from .routes import has_key


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # Never forward credentials.


def key(name):
    if not has_key(os.environ, name):
        raise ValueError(f"set {name} (see ar routes)")
    return os.environ[name].strip()


def request(url, body=None, headers=None, *, expect_list=False, timeout=60, snapshot=None):
    data = None if body is None else json.dumps(body).encode()
    req = http.Request(
        url, data, {"User-Agent": "agentic-research/0.1", "Accept": "application/json", **(headers or {})}
    )
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with http.build_opener(NoRedirect).open(req, timeout=timeout) as response:
            raw = response.read() if req.host == "api.openai.com" else response.read(8_000_001)
            if req.host != "api.openai.com" and len(raw) > 8_000_000:
                raise OverflowError
            if snapshot is not None:
                snapshot.write(raw)
            result = json.loads(raw)
    except OverflowError:
        raise ValueError("response exceeds 8 MB, narrow the request") from None
    except HTTPError as exc:
        raise ValueError(f"{req.host} HTTP {exc.code}") from None
    except TimeoutError:
        raise ValueError(f"{req.host} timed out") from None
    except (OSError, ValueError):
        raise ValueError(f"{req.host} request failed or returned invalid JSON") from None
    if expect_list and isinstance(result, list):
        return result
    if expect_list or not isinstance(result, dict) or result.get("error"):
        raise ValueError(f"{req.host} returned an error")
    return result
