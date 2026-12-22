import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from test_research_cli import cli
from agentic_research import images

PAGE = "https://shop.example.org/models/braun-52-n1200s"
PIC = "https://cdn.example.org/models/52-n1200s.webp"
NIGHTINGALE = "https://commons.wikimedia.org/wiki/File:Nightingale-mortality.jpg"
NIGHTINGALE_PIC = "https://upload.wikimedia.org/wikipedia/commons/test/diagram.jpg"


class ImageCLI(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"FIRECRAWL_API_KEY": "fire", "BRAVE_SEARCH_API_KEY": "brave",
                                     "SERPAPI_API_KEY": "serp"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        t = patch("agentic_research.transport.request")
        self.request = t.start()
        self.addCleanup(t.stop)

    def cli(self, *args, status=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(list(args)), status, err.getvalue())
        return json.loads(out.getvalue()) if status == 0 else err.getvalue()

    def test_exact_model_brave_does_not_confuse_proxy_with_original(self):
        self.request.return_value = {"results": [
            {"url": PAGE, "title": "Braun 52-N1200S",
             "thumbnail": {"src": "https://proxy.brave.com/52"},
             "properties": {"url": PIC, "width": 900, "height": 1200}},
            {"url": PAGE, "thumbnail": {"src": PIC}},  # No original; never promotes thumbnail.
        ]}
        result = self.cli("images", "search", "Braun 52-N1200S", "--provider", "brave",
                          "--role", "evidence")["results"]
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["image_url"], PIC)
        self.assertEqual(result[0]["source_url"], PAGE)
        self.assertEqual(result[0]["source_status"], "lead")
        self.assertEqual(result[0]["role"], "evidence")
        self.assertIn("Reuse rights unknown.", result[0]["citation"])
        self.assertEqual(self.request.call_args.kwargs["headers"], {"X-Subscription-Token": "brave"})

    def test_firecrawl_and_serpapi_map_distinct_source_and_asset(self):
        self.request.return_value = {"data": {"images": [{"title": "Exact model", "url": PAGE,
                                                         "imageUrl": PIC, "imageWidth": 900}]}}
        a = self.cli("images", "search", "exact", "--provider", "firecrawl")["results"][0]
        self.assertEqual((a["image_url"], a["source_url"], a["width"]), (PIC, PAGE, 900))
        self.assertEqual(self.request.call_args.args[1]["sources"], ["images"])
        self.request.return_value = {"images_results": [{"title": "Reference", "link": PAGE,
                                                          "original": PIC, "license": "unknown"}]}
        a = self.cli("images", "search", "reference", "--provider", "serpapi")["results"][0]
        self.assertEqual(a["rights"]["status"], "unknown")
        q = parse_qs(urlsplit(self.request.call_args.args[0]).query)
        self.assertEqual(q["engine"], ["google_images"])
        self.assertNotIn("api_key", json.dumps(a))

    def test_openverse_metadata_stays_reported(self):
        self.request.return_value = {"results": [{"foreign_landing_url": NIGHTINGALE, "url": NIGHTINGALE_PIC,
            "creator": "Florence Nightingale", "title": "Diagram of the causes of mortality",
            "source": "wikimedia", "license": "pdm", "license_version": "1.0",
            "license_url": "https://creativecommons.org/publicdomain/mark/1.0/"}]}
        row = self.cli("images", "search", "nightingale", "--provider", "openverse")["results"][0]
        self.assertIn("Florence Nightingale", row["citation"])
        self.assertIn(NIGHTINGALE, row["citation"])
        self.assertEqual(row["rights"]["status"], "reported")

    def test_commons_reads_creator_and_date_not_markup(self):
        self.request.return_value = {"query": {"pages": [{"title": "File:Diagram of mortality.jpg",
            "imageinfo": [{"url": NIGHTINGALE_PIC, "descriptionurl": NIGHTINGALE, "extmetadata": {
                "Artist": {"value": "<a href='https://example.org'>Florence Nightingale</a>"},
                "DateTimeOriginal": {"value": "1858"}, "LicenseShortName": {"value": "Public domain"}}}]}]}}
        row = self.cli("images", "search", "File:Nightingale-mortality.jpg", "--provider", "commons")["results"][0]
        self.assertIn("titles=File%3ANightingale-mortality.jpg", self.request.call_args.args[0])
        self.assertTrue(row["citation"].startswith("Florence Nightingale, Diagram of mortality.jpg (1858)."))
        self.assertEqual(row["rights"]["status"], "reported")

    def test_crawl_stays_on_requested_origin_and_budget(self):
        next_url = "https://shop.example.org/more"
        self.request.side_effect = [
            {"data": {"metadata": {"sourceURL": PAGE}, "images": [PIC, PIC, "data:image/png;base64,xxxx"],
                      "imageDetails": [{"url": PIC, "alt": "Exact model"}],
                      "links": ["https://other.example.org", next_url, "/not-visited", PAGE]}},
            {"data": {"metadata": {"sourceURL": next_url}, "images": ["/second.png"]}},
        ]
        result = self.cli("images", "crawl", PAGE, "--pages", "2")
        self.assertEqual([x["source_url"] for x in result["results"]], [PAGE, next_url])
        self.assertEqual(result["results"][0]["alt"], "Exact model")
        self.assertEqual(result["results"][0]["source_status"], "page-read")
        self.assertEqual(self.request.call_count, 2)

    def test_quote_exact_and_never_grants_rights(self):
        r = images.image_record("brave", PAGE, PIC, title="Model")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "index.json")
            f.write_text(json.dumps({"schema": images.SCHEMA, "results": [r]}))
            self.request.return_value = {"data": {"metadata": {"sourceURL": PAGE},
                                                  "markdown": "Figure 1. This is the exact caption."}}
            row = self.cli("images", "cite", str(f), "--quote", "This is the exact caption.",
                           "--locator", "Figure 1", "--creator", "A. Creator")
            self.assertEqual(row["quotations"][0]["text"], "This is the exact caption.")
            self.assertIn("A. Creator", row["citation"])
            self.assertEqual(row["rights"]["status"], "unknown")
            err = self.cli("images", "cite", str(f), "--quote", "this is the exact caption.",
                           "--locator", "Figure 1", status=1)
            self.assertIn("verbatim", err)

    def test_local_input_and_missing_keys_fail_closed(self):
        for url in ("http://127.0.0.1/p", "http://127.1/p", "https://service.internal",
                    "https://u:pw@example.org", "https://example.org:8080/a"):
            self.assertIn("public HTTP", self.cli("images", "crawl", url, status=1))
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn("BRAVE_SEARCH_API_KEY",
                          self.cli("images", "search", "topic", "--provider", "brave", status=1))
        self.request.assert_not_called()
