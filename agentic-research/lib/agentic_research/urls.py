"""One URL policy for every ledger, shortlist and renderer in the plugin."""
import re
from urllib.parse import urlsplit


def check_url(url, *, https_only=False):
    """Return None when `url` is a public HTTP(S) link, else a reason string.

    Links must carry a host, no user info, and no whitespace or ")" that would
    break a Markdown link. Renderers that publish links pass https_only=True.
    """
    if not isinstance(url, str) or not url.strip():
        return "URL required"
    if re.search(r"[\s)]", url):
        return "URL contains whitespace or ')'"
    parts = urlsplit(url)
    schemes = ("https",) if https_only else ("https", "http")
    if parts.scheme not in schemes:
        return "HTTPS URL required" if https_only else "HTTP(S) URL required"
    if not parts.hostname or parts.username or parts.password:
        return "URL needs a host and no user info"
    return None


def host(url):
    name = urlsplit(url).hostname or ""
    return name[4:] if name.startswith("www.") else name
