import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_runs import openai_report

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import cli, ledger

DATA = json.loads((Path(__file__).parent / "fixtures/routes/providers.json").read_text())


class ResearchCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prompt = self.root / "brief"
        self.prompt.write_text("A & B?")
        self.out = self.root / "run"
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.network = patch("agentic_research.transport.request")
        self.api = self.network.start()
        self.addCleanup(self.network.stop)

    def call(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = cli.main(list(map(str, args)))
        self.err = err.getvalue()
        self.assertEqual(result, code, self.err)
        return out.getvalue().strip()

    def test_doi_identity_against_request(self):
        for i, (oa, cr, expected) in enumerate([
            ("https://doi.org/10.1234/ABC", "10.1234/abc", ("match", "match")),
            ("doi: 10.1234/abc", "https://doi.org/10.1234%2Fabc", ("match", "match")),
            ("  ", "10.1234/abc", ("missing", "match")),
            ("https://doi.org/10.1234/%FF", "10.1234/abc", ("invalid", "match")),
            ("https://doi.org/10.1234/%ZZ", "10.1234/abc", ("invalid", "match")),
            (42, "10.1234/abc", ("invalid", "match")),
            ("10.1234/x", "10.1234/y", ("mismatch", "mismatch")),
            ("10.1234/x", "10.1234/x", ("mismatch", "mismatch")),
            (None, "10.1234/abc", ("missing", "match")),
            ("10.1234/abc", None, ("match", "missing")),
        ]):
            with self.subTest(oa=oa, cr=cr):
                self.api.side_effect = [dict(DATA["oa"], doi=oa),
                                        {"message": dict(DATA["cr"]["message"], DOI=cr, title=["Paper"])}]
                dest = self.root / str(i)
                result = json.loads(self.call("papers", "doi", "https://dx.doi.org/10.1234/ABC",
                                              "--ledger-sources", dest))
                self.assertEqual(result["disagreements"], [] if expected == ("match", "match") else ["doi"])
                self.assertEqual(result["doi_checks"], dict(zip(("openalex", "crossref"), expected)))
                self.assertEqual([s["status"] for s in json.loads(dest.read_text())],
                                 ["read" if state == "match" else "missing" for state in expected])

    def test_identity_and_metadata_disagreements(self):
        self.api.side_effect = [dict(DATA["oa"], doi="10.1234/other"), DATA["cr"]]
        result = json.loads(self.call("papers", "doi", "10.1234/abc"))
        self.assertEqual(result["disagreements"], ["doi", "title"])

    def test_papers(self):
        self.api.return_value = {"results": [DATA["oa"]]}
        hit = json.loads(self.call("papers", "search", "A B", "--from-year", 2024))[0]
        self.assertEqual(hit["role"], "lead")
        self.assertIn("2024", self.api.call_args.args[0])
        self.api.side_effect = [DATA["oa"], DATA["cr"]]
        result = json.loads(self.call("papers", "doi", "10.1234/abc", "--ledger-sources", self.out))
        self.assertEqual(result["disagreements"], ["title"])
        sources = json.loads(self.out.read_text())
        self.assertEqual(len(sources), 2)
        ledger.validate(
            dict(
                schema_version=1,
                decision_claim_ids=[],
                question="Title?",
                sources=sources,
                claims=[
                    dict(
                        id="C1",
                        statement="Paper",
                        status="supported",
                        evidence=[
                            dict(source_id=sources[0]["id"], locator=sources[0]["locator"], value="Paper")
                        ],
                    )
                ],
            )
        )

    def test_search(self):
        for provider in ("exa", "tavily"):
            self.call("search", "query", "--provider", provider, code=1)
            self.assertIn("ar routes", self.err)
            self.api.assert_not_called()
            with patch.dict(os.environ, {provider.upper() + "_API_KEY": "sentinel"}):
                self.api.return_value = DATA[provider]
                text = self.call("search", "query", "--provider", provider)
                self.assertNotIn("sentinel", text)
                self.assertEqual(json.loads(text)["results"][0]["snippet"], "Lead")
                self.assertIn(provider, self.api.call_args.args[0])
                self.api.reset_mock()

    def test_paid_roundtrip(self):
        args = ("dr", "start", "--prompt", self.prompt, "--out", self.out)
        self.assertIn("--yes", self.call(*args))
        self.api.assert_not_called()
        self.assertFalse(self.out.exists())
        os.environ["OPENAI_API_KEY"] = "sentinel"
        self.api.return_value = {"id": "resp_1"}
        self.assertEqual(self.call(*args, "--yes"), "resp_1")
        self.api.assert_called_once()
        self.assertNotIn("sentinel", (self.out / "request.json").read_text())
        self.assertEqual((self.out / "response-id.txt").read_text().strip(), "resp_1")
        self.api.return_value = {"status": "queued"}
        self.assertIn("queued", self.call("dr", "status", "resp_1"))
        dest = self.root / "report.json"
        self.call("dr", "save", "resp_1", dest, code=1)
        self.assertFalse(dest.exists())
        self.api.return_value = dict(json.loads(openai_report()), status="completed")
        self.call("dr", "save", "resp_1", dest)
        run = self.call("run", "import", dest, "--vault", self.root, "--adapter", "openai-json")
        self.assertIn("example.com", (Path(run) / "citations.md").read_text())

    @patch("subprocess.run")
    def test_assisted(self, execute):
        for app in ("gemini", "chatgpt", "claude", "perplexity"):
            out = self.root / app
            text = self.call(
                "dr", "open", "--app", app, "--prompt", self.prompt, "--out", out, "--print-only"
            )
            self.assertIn("ar run import", text)
            self.assertEqual((out / "prompt.txt").read_text(), "A & B?")
            self.assertEqual("%26" in json.loads((out / "app.json").read_text())["url"], app != "gemini")
        execute.assert_not_called()
        self.api.assert_not_called()

    def test_guard(self):
        for words in (300, 301):
            self.prompt.write_text("word " * words)
            self.call("run", "import", self.prompt, "--vault", self.root)
            self.assertEqual("lost" in self.err, words > 300)

    def test_firsthand(self):
        self.prompt.write_text(json.dumps(DATA["posts"]))
        result = json.loads(self.call("firsthand", "import", self.prompt, "--tool", "last30days"))
        ledger.validate(result)
        self.assertEqual(result["sources"][0]["status"], "missing")
        self.assertEqual(result["claims"][0]["status"], "unverified")
        self.assertIn("1", self.err)

    def test_long_url_uses_clipboard(self):
        self.prompt.write_text("ä" * 1500)
        with patch("agentic_research.apps.clipboard", return_value=True) as copy, patch(
            "agentic_research.browser.start"
        ) as launch:
            self.call(
                "dr",
                "open",
                "--app",
                "chatgpt",
                "--prompt",
                self.prompt,
                "--out",
                self.out,
                "--profile",
                "isolated",
            )
            copy.assert_called_once_with(self.prompt.read_text())
            launch.assert_called_once_with("isolated", "https://chatgpt.com/")
        self.api.assert_not_called()

    def test_profile_safety(self):
        from agentic_research import browser

        with patch.object(browser, "BASE", str(self.root)), patch.object(
            browser, "_argv"
        ) as argv, patch.object(browser.os, "kill") as kill, patch.object(
            browser.os, "pidfd_open", side_effect=OSError, create=True
        ):
            self.call("browser", "stop", "../unsafe", code=1)
            d = browser._dir("safe")
            profile = str(Path(d) / "profile")
            browser._write(d, dict(pid=123456, port=9234, user_data_dir=profile))
            args = ["chrome", "--user-data-dir=" + profile, "--remote-debugging-port=9234"]
            for wrong in (args[:2], args[::2], args[:2] + [args[2] + "0"], args + ["--type=renderer"], None):
                argv.return_value = wrong
                self.assertFalse(json.loads(self.call("browser", "stop", "safe"))["stopped"])
                kill.assert_not_called()
            argv.return_value = args
            self.assertTrue(json.loads(self.call("browser", "status", "safe"))["running"])
            argv.side_effect = [args, None, None]
            self.assertTrue(json.loads(self.call("browser", "stop", "safe"))["stopped"])
            kill.assert_called_once_with(123456, browser.signal.SIGTERM)

    def test_profile_start_and_reuse(self):
        from agentic_research import browser

        with patch.object(browser, "BASE", str(self.root)), patch.object(
            browser, "_chrome", return_value="chrome"
        ), patch.object(browser, "_free_port", return_value=9321), patch.object(
            browser.time, "sleep"
        ), patch.object(browser, "_matches", return_value=True), patch("subprocess.Popen") as popen, patch(
            "subprocess.run"
        ) as run:
            popen.return_value.pid = 123456
            popen.return_value.poll.return_value = None
            self.assertTrue(json.loads(self.call("browser", "start", "demo"))["started"])
            self.assertIn("--remote-debugging-port=9321", popen.call_args.args[0])
            browser.start("demo", "https://example.org")
            self.assertEqual(run.call_args.args[0][-1], "https://example.org")
            popen.assert_called_once()

    def test_unknown_export_rejected(self):
        self.prompt.write_text('{"schema_version":"1.1","kind":"discovery"}')
        self.call("firsthand", "import", self.prompt, "--tool", "last30days", code=1)

    def test_no_retry_or_downgrade(self):
        os.environ["EXA_API_KEY"] = "sentinel"
        self.api.side_effect = ValueError("HTTP 429")
        self.call("search", "query", "--provider", "exa", code=1)
        self.api.assert_called_once()
        self.assertNotIn("sentinel", self.err)

    def test_request_shape(self):
        os.environ["OPENAI_API_KEY"] = "sentinel"
        os.environ["DEEP_RESEARCH_MODEL"] = "chosen"
        self.api.return_value = {"id": "resp_1"}
        args = ("dr", "start", "--prompt", self.prompt, "--out", self.out, "--yes")
        self.call(*args)
        body = self.api.call_args.args[1]
        self.assertEqual(
            body,
            dict(
                model="chosen",
                input="A & B?",
                tools=[{"type": "web_search"}],
                background=True,
                include=["web_search_call.action.sources"],
            ),
        )
        self.call(*args, code=1)
        self.api.assert_called_once()

    def test_transport_redacts_http_error(self):
        from urllib.error import HTTPError
        from agentic_research import transport

        self.network.stop()

        with patch("urllib.request.build_opener") as build:
            build.return_value.open.side_effect = HTTPError("https://example.org", 401, "sentinel", {}, None)
            os.environ["TAVILY_API_KEY"] = "sentinel"
            with self.assertRaisesRegex(ValueError, "^api.tavily.com HTTP 401$"):
                transport.request(
                    "https://api.tavily.com/search", {"query": "topic"}, {"Authorization": "Bearer sentinel"}
                )
            req = build.return_value.open.call_args.args[0]
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(json.loads(req.data), {"query": "topic"})
            self.assertEqual(req.get_header("Authorization"), "Bearer sentinel")
            self.assertIsNone(build.call_args.args[0].redirect_request(None))

    def test_contact_opt_in(self):
        self.api.side_effect = [DATA["oa"], DATA["cr"]] * 2
        args = ("papers", "doi", "https://doi.org/10.1234/abc")
        self.call(*args)
        self.assertNotIn("mailto", self.api.call_args.args[0])
        os.environ["AR_CONTACT_EMAIL"] = "test@example.org"
        result = self.call(*args, "--ledger-sources", self.out)
        self.assertIn("mailto=test%40example.org", self.api.call_args.args[0])
        self.assertNotIn("mailto", result + self.out.read_text())

    def test_import_guard_preserves_cited_report(self):
        self.prompt.write_text("word " * 301 + "[source](https://example.org)")
        self.call("run", "import", self.prompt, "--vault", self.root)
        self.assertNotIn("lost", self.err)

    def test_paper_search_is_a_lead(self):
        self.api.return_value = {"results": [DATA["oa"]]}
        self.call("papers", "search", "topic", "--ledger-sources", self.out)
        row = json.loads(self.out.read_text())[0]
        self.assertEqual((row["status"], row["role"]), ("missing", "lead"))

    def test_open_does_not_dispatch_query(self):
        with patch("agentic_research.apps.clipboard", return_value=False), patch(
            "shutil.which", return_value="/bin/open"
        ), patch("subprocess.run") as launch:
            text = self.call("dr", "open", "--app", "perplexity", "--prompt", self.prompt, "--out", self.out)
            self.assertIn("Clipboard unavailable", text)
            self.assertEqual(launch.call_args.args[0], ["/bin/open", "https://www.perplexity.ai/search"])
            self.api.assert_not_called()
