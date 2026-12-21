"""Offline Firecrawl adapters and saved section evidence. No live credentials."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import retrieval, runs
from test_quote_replay import FIX, fixtures
from test_runs import run_cmd


class Retrieval(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "response.json"
        self.data = dict(fixtures())["json"]["structured"]
        self.source.write_text(self.data["text"], encoding="utf-8")
        # Bytes [27290:37315] of the same IETF snapshot as the frozen JSON answer.
        self.html = (FIX.parent / "rfc8259-sections.html").read_bytes()[:-1]
        self.assertEqual(hashlib.sha256(self.html).hexdigest(),
                         "c6abf2067be1f2438543e22aceba3826fc05fe4009ee27bf8d0897a72c17cdbf")
        # Both slice boundaries are inside an RFC page's preformatted block.
        self.html = b"<pre>" + self.html + b"</pre>"
        self.payload = dict(markdown=self.data["passage"], html=self.html.decode())

    def replay(self):
        run = Path(run_cmd("import", self.source, "--vault", self.root, "--adapter", "structured-json").strip())

        def response(request, **kwargs):
            body = json.loads(request.data)
            self.assertEqual(body["formats"], ["markdown", "html"])
            self.assertEqual(body["url"], self.data["url"])
            return io.BytesIO(json.dumps(dict(data=self.payload)).encode())

        with patch.object(runs.urllib.request, "urlopen", response), contextlib.redirect_stderr(io.StringIO()):
            runs.fetch_run(str(run), 10, fetcher=runs.firecrawl_rest_fetch, pace=0)
        run_cmd("locate", run)
        return run

    def test_rfc_replay_and_offsets(self):
        run = self.replay()
        raw = run / "raw/sources/C-001.md.raw"
        self.assertEqual(raw.read_bytes(), self.payload["markdown"].encode())
        sidecar = Path(str(raw) + ".structure.json")
        doc = json.loads(sidecar.read_text())
        self.assertNotIn("html", doc)
        self.assertEqual(doc["html_sha256"], hashlib.sha256(self.html).hexdigest())
        self.assertIn("## 4. Objects", doc["text"])
        self.assertIn("## 5. Arrays", doc["text"])
        checks = json.loads((run / "quote-checks.json").read_text())
        self.assertEqual(len(checks), 4)
        for check in checks.values():
            self.assertEqual(check["status"], "quote-elsewhere")
            loc = check["section"]
            self.assertEqual(loc["found"], ["section 1"])
            self.assertEqual(loc["source"], sidecar.name)
            for page, span in [(doc["text"], loc["span"]), (self.payload["markdown"], check["spans"][0])]:
                self.assertEqual(page[span["start"]:span["end"]], span["text"])
        claims = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
        self.assertTrue(all(c["Verdict"] == "unjudged" for c in claims))

        for key in ("url", "markdown_sha256", "html_sha256", "text"):
            sidecar.write_text(json.dumps({**doc, key: "changed"}))
            run_cmd("locate", run)
            stale = json.loads((run / "quote-checks.json").read_text())
            self.assertTrue(all(x["section"]["status"] == "unknown" for x in stale.values()))

    def test_no_html_and_conflicting_headings(self):
        del self.payload["html"]
        run = self.replay()
        checks = json.loads((run / "quote-checks.json").read_text())
        self.assertTrue(all(c["status"] == "quote-located" for c in checks.values()))
        self.payload["html"] = self.html.decode()
        self.payload["markdown"] = "## 4. Objects\n" + self.data["passage"] + "\n## 5. Arrays\nOther text."
        run = self.replay()
        checks = json.loads((run / "quote-checks.json").read_text())
        self.assertEqual(checks["O-001"]["section"]["status"], "in-section")

    def test_cli_one_scrape_and_no_metadata_leak(self):
        out = self.root / "page.md.raw"
        self.payload["metadata"] = {"unrelated": "not for storage"}
        with patch.object(runs.subprocess, "run") as scrape:
            scrape.return_value.returncode = 0
            scrape.return_value.stdout = json.dumps(self.payload)
            self.assertTrue(runs.firecrawl_cli_fetch(self.data["url"], out))
            scrape.assert_called_once()
            argv = scrape.call_args.args[0]
            self.assertIn("markdown,html", argv)
            self.assertEqual(argv[-2:], ["--", self.data["url"]])
        self.assertNotIn("not for storage", Path(str(out) + ".structure.json").read_text())
        self.assertEqual(out.read_text(), self.payload["markdown"])

    def test_only_structural_markup_creates_headings(self):
        text = retrieval.HeadedText().render(
            '<nav><h1>Contents</h1></nav><script>hidden</script><div hidden>hidden</div>'
            '<h2>Chapter <i>II</i></h2><p>A &amp; B.</p><pre><span class="h3">3. Detail</span></pre>'
            '<p>## fake</p><div role="heading" aria-level="4">4. Notes</div>')
        self.assertEqual(text, "## Chapter II\n\nA & B.\n\n### 3. Detail\n\n\\## fake\n\n#### 4. Notes")

    def test_disagreeing_renderings_abstain(self):
        quote = "An object is an unordered collection of zero"
        self.payload["html"] += "<p>" + quote + "</p>"
        run = self.replay()
        checks = json.loads((run / "quote-checks.json").read_text())
        self.assertEqual(checks["O-001"]["section"]["status"], "unknown")
        self.assertEqual(checks["O-003"]["section"]["status"], "elsewhere")

    def test_stale_and_malformed_sidecars(self):
        out = self.root / "page.md.raw"
        url = self.data["url"]
        quote = "An object is an unordered collection of zero"
        args = (out, url, self.payload["markdown"], "Section 4", quote)
        retrieval.save(url, out, self.payload)
        self.assertEqual(retrieval.supplement(*args)["status"], "elsewhere")
        self.assertIsNone(retrieval.supplement(out, url, quote, "Section 4", quote))
        Path(str(out) + ".structure.json").write_text("{")
        self.assertIsNone(retrieval.supplement(*args))
        retrieval.save(url, out, {"markdown": self.payload["markdown"], "html": "<h2>Unfinished"})
        self.assertIsNone(retrieval.supplement(*args))
        self.assertFalse(retrieval.save(url, out, {"html": "No Markdown"}))

    def test_wrapped_cli_and_provider_failure(self):
        out = self.root / "page.md.raw"
        with patch.object(runs.subprocess, "run") as scrape:
            scrape.return_value.returncode = 0
            scrape.return_value.stdout = json.dumps(dict(success=False, data=self.payload))
            self.assertFalse(runs.firecrawl_cli_fetch(self.data["url"], out))
            self.assertFalse(out.exists())
            scrape.return_value.stdout = json.dumps(dict(success=True, data=self.payload))
            self.assertTrue(runs.firecrawl_cli_fetch(self.data["url"], out))
            self.assertEqual(out.read_text(), self.payload["markdown"])

    def test_nested_heading_and_hidden_pre(self):
        text = retrieval.HeadedText().render(
            '<div role="heading" aria-level="2"><div>Section 1</div> Title</div>'
            '<pre><aside><pre>Hidden</pre></aside><span class="h2">Section 2</span></pre>')
        self.assertEqual(text, "## Section 1 Title\n\n## Section 2")
