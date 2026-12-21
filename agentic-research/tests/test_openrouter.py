"""Offline Responses API fixtures. No keys or live services required."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_runs import fake_fetcher

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import cli, runs


def report():
    text = "Спрос вырос на 12%."
    annotations = [
        dict(type="url_citation", url="https://example.com/study", start_index=0, end_index=len(text)),
        dict(type="url_citation", url="https://example.org/background", uncited=True, start_index=0, end_index=4),
        dict(type="url_citation", url="https://example.com/list", start_index=99, end_index=100),
    ]
    part = dict(type="output_text", text=text, annotations=annotations)
    return dict(status="completed", model="reported/model", output=[dict(type="message", content=[part])])


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "job"
        self.prompt = self.root / "brief"
        self.prompt.write_text("A public question?")
        self.args = ["dr", "start", "--provider", "openrouter", "--prompt", self.prompt, "--out", self.out]
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        opener = patch("agentic_research.transport.http.build_opener")
        self.network = opener.start().return_value.open
        self.addCleanup(opener.stop)

    def call(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = cli.main(list(map(str, args)))
        self.assertEqual(result, code, err.getvalue())
        return (err if code else out).getvalue().strip()

    def reply(self, data):
        os.environ["OPENROUTER_API_KEY"] = "mock-secret"
        raw = json.dumps(data, ensure_ascii=False, indent=3).encode()
        self.network.return_value = io.BytesIO(raw)
        return raw

    def test_optional_preview_and_missing_key(self):
        self.assertIn("Nothing sent", self.call(*self.args))
        self.assertIn("OPENROUTER_API_KEY", self.call(*self.args, "--yes", code=1))
        self.assertFalse(self.out.exists())
        self.reply(report())
        routes = self.call("routes", "--json")
        self.assertNotIn("mock-secret", routes)
        rows = {r["id"]: r["status"] for r in json.loads(routes)["routes"]}
        self.assertEqual(rows["dr-openrouter-api"], "ready")
        self.assertEqual(rows["dr-openai-api"], "needs-key")
        plan = self.call("plan", "deep research", "--json")
        self.assertIn("dr-openrouter-api", plan)
        self.assertNotIn("--yes", plan)
        self.network.assert_not_called()

    def test_standard_to_ledger(self):
        raw = self.reply(report())
        path = Path(self.call(*self.args, "--yes"))
        self.assertEqual(path.read_bytes(), raw)
        req = self.network.call_args.args[0]
        self.assertEqual(req.full_url, "https://openrouter.ai/api/v1/responses")
        self.assertEqual(req.get_header("Authorization"), "Bearer mock-secret")
        body = json.loads(req.data)
        self.assertEqual(body["tools"][0]["parameters"]["engine"], "exa")
        self.assertEqual(body, json.loads((self.out / "request.json").read_text()))
        meta = json.loads((self.out / "execution.json").read_text())
        self.assertIsNone(meta["cost_usd"])
        self.assertIsNone(meta["observed_engine"])
        self.assertEqual(meta["reported_model"], "reported/model")
        for file in self.out.iterdir():
            self.assertNotIn("mock-secret", file.read_text())
        run = Path(self.call("run", "import", path, "--adapter", "openrouter-json", "--vault", self.root))
        self.assertEqual((run / "raw/report.json.raw").read_bytes(), raw)
        self.assertIn("background", (run / "raw/consulted.json").read_text())
        self.assertNotIn("background", (run / "citations.md").read_text())
        self.assertIn("list only", (run / "citations.md").read_text())
        self.assertIn("Спрос", (run / "claims.md").read_text())
        runs.fetch_run(str(run), fetcher=fake_fetcher, pace=0)
        self.call("run", "locate", run)
        dest = self.root / "ledger.json"
        self.call("run", "to-ledger", run, dest)
        self.call("check", dest)
        claims = json.loads(dest.read_text())["claims"]
        self.assertEqual([c["status"] for c in claims], ["unverified"])

    def test_quick(self):
        self.reply(dict(report(), usage={"cost": 0.001}))
        self.call(*self.args, "--profile", "quick", "--yes")
        params = json.loads(self.network.call_args.args[0].data)["tools"][0]["parameters"]
        self.assertEqual((params["engine"], params["mode"], params["max_uses"]), ("parallel", "fast", 2))
        self.assertEqual(json.loads((self.out / "execution.json").read_text())["cost_usd"], 0.001)

    def test_deep_no_duplicate_search_or_resubmit(self):
        self.reply(report())
        self.call(*self.args, "--profile", "deep", "--yes")
        body = json.loads(self.network.call_args.args[0].data)
        self.assertEqual(body["model"], "perplexity/sonar-deep-research")
        self.assertNotIn("tools", body)
        self.call(*self.args, "--yes", code=1)
        self.network.assert_called_once()

    def test_timeout_unknown_no_retry(self):
        self.reply(report())
        self.network.side_effect = TimeoutError
        self.assertIn("Execution unknown", self.call(*self.args, "--yes", code=1))
        self.assertEqual(json.loads((self.out / "execution.json").read_text())["status"], "unknown")
        self.network.assert_called_once()

    def test_incomplete(self):
        self.reply(dict(report(), status="incomplete"))
        self.call(*self.args, "--yes", code=1)
        self.call("run", "import", self.out / "response.json", "--vault", self.root,
                  "--adapter", "openrouter-json", code=1)
        self.assertFalse(list(self.root.glob("research-runs/R-*")))

    def test_activity_is_separate_from_citations(self):
        data = report()
        data["output"].insert(0, dict(type="web_search_call", action=dict(
            type="search", query="example", sources=[dict(url="https://example.org/other")])))
        _, occ, listed, extra = runs.adapt_openrouter_json(data)
        self.assertEqual(len(occ), 1)
        self.assertEqual(listed, ["https://example.com/list"])
        self.assertEqual(runs.consulted_urls(extra["consulted"]),
                         ["https://example.org/other", "https://example.org/background"])

    def test_no_annotations_and_malformed_payload(self):
        data = report()
        part = data["output"][0]["content"][0]
        part["annotations"] = []
        with contextlib.redirect_stderr(io.StringIO()) as err:
            _, occ, listed, extra = runs.adapt_openrouter_json(data)
        self.assertIn("no usable citation", err.getvalue())
        self.assertEqual((occ, listed, extra["consulted"]), ([], [], None))
        part["annotations"] = [None]
        with self.assertRaises(ValueError):
            runs.adapt_openrouter_json(data)
