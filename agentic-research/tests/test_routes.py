import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from agentic_research import routes  # noqa: E402


def no_which(_name):
    return None


def by_id(rows):
    return {r["id"]: r for r in rows}


class RoutesTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())

    def detect(self, env=None, which=no_which):
        return by_id(routes.detect(env or {}, which, self.home))

    def test_optional_openrouter_host_declared(self):
        from urllib.parse import urlsplit
        from agentic_research import openrouter
        manifest = Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json"
        hosts = json.loads(manifest.read_text())["network"]["hosts"]
        self.assertEqual(hosts.count(urlsplit(openrouter.API).hostname), 1)
        self.assertEqual(urlsplit(openrouter.API).scheme, "https")
        self.assertFalse(any("*" in host for host in hosts))

    def test_fresh_machine(self):
        r = self.detect()
        self.assertEqual(r["web-builtin"]["status"], "built-in")
        self.assertEqual(r["papers-openalex"]["status"], "ready")
        self.assertEqual(r["papers-crossref"]["status"], "ready")
        for rid in ("search-tavily", "search-exa", "fetch-firecrawl", "dr-openai-api"):
            self.assertEqual(r[rid]["status"], "needs-key", rid)
        for app in ("chatgpt", "gemini", "claude", "perplexity"):
            self.assertEqual(r[f"dr-app-{app}"]["status"], "assisted", app)
        self.assertEqual(r["firsthand-last30days"]["status"], "not-installed")
        self.assertTrue(all(row["how"] for row in r.values()), "every route says how to enable or use it")

    def test_keys_and_cli_make_routes_ready(self):
        env = {"TAVILY_API_KEY": "tvly-secret", "EXA_API_KEY": "exa-secret", "OPENAI_API_KEY": "sk-secret"}
        r = self.detect(env, which=lambda n: "/usr/local/bin/firecrawl" if n == "firecrawl" else None)
        for rid in ("search-tavily", "search-exa", "dr-openai-api", "fetch-firecrawl"):
            self.assertEqual(r[rid]["status"], "ready", rid)

    def test_firecrawl_key_without_cli_is_ready(self):
        self.assertEqual(self.detect({"FIRECRAWL_API_KEY": "fc-x"})["fetch-firecrawl"]["status"], "ready")

    def test_empty_key_counts_as_missing(self):
        """A stale empty variable must not look like a configured key."""
        self.assertEqual(self.detect({"OPENAI_API_KEY": "  "})["dr-openai-api"]["status"], "needs-key")

    def test_installed_last30days_is_found(self):
        skill = self.home / ".agents" / "skills" / "last30days"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: last30days\n---\n")
        r = self.detect()["firsthand-last30days"]
        self.assertEqual(r["status"], "ready")
        self.assertIn(str(skill), r["how"])

    def test_cli_never_prints_key_values(self):
        p = argparse.ArgumentParser()
        sub = p.add_subparsers()
        routes.register(sub)
        env = {"TAVILY_API_KEY": "tvly-SECRET123", "OPENAI_API_KEY": "sk-SECRET456"}
        for extra in ([], ["--json"]):
            a = p.parse_args(["routes", *extra])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                routes.cmd_routes(a, env=env, which=no_which, home=self.home)
            text = out.getvalue()
            self.assertNotIn("SECRET", text)
            if extra:
                self.assertNotIn(routes.READY_NOTE, text)
                self.assertEqual(len(json.loads(text)["routes"]), len(routes.ROUTES))
            else:
                self.assertIn("needs-key", text)
                self.assertIn(routes.READY_NOTE, text)

    def test_routes_help_explains_ready(self):
        parser = argparse.ArgumentParser()
        routes.register(parser.add_subparsers())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as result:
            parser.parse_args(["routes", "--help"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn(routes.READY_NOTE, " ".join(out.getvalue().split()))


if __name__ == "__main__":
    unittest.main()
