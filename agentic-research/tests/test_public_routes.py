import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import cli

DOI = "10.1234/abc"
DATA = {
    "id": ["geo", "time"],
    "size": [2, 2],
    "dimension": {
        "geo": {"category": {"index": {"FR": 1, "DE": 0}}},
        "time": {"category": {"index": ["2022", "2023"]}},
    },
    "value": {"0": 0, "3": 3},
    "status": {"1": "u"},
}


class PublicRoutes(unittest.TestCase):
    def setUp(self):
        mock = patch("agentic_research.transport.request")
        self.request = mock.start()
        self.addCleanup(mock.stop)

    def call(self, *args, fail=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        self.assertEqual(code, int(fail), err.getvalue())
        if not fail:
            return json.loads(out.getvalue())

    def test_graph(self):
        self.request.return_value = {
            "data": [
                {
                    "citingPaper": {"title": "Other", "paperId": "a"},
                    "contexts": ["used here"],
                    "isInfluential": False,
                }
            ],
            "next": 1,
        }
        result = self.call("papers", "citations", DOI)
        self.assertEqual(result["results"][0]["contexts"], ["used here"])
        self.assertTrue(result["partial"])
        self.assertIn("api.semanticscholar.org", result["url"])

    def test_related(self):
        self.request.return_value = {"recommendedPapers": [{"paperId": "a", "title": "Other"}]}
        self.assertEqual(self.call("papers", "related", DOI)["results"][0]["role"], "lead")

    def test_retractions(self):
        for updates, expected in [
            ([], "no-notice-found"),
            ([{"type": "correction"}], "other-update"),
            (
                [{"type": "retraction", "source": "retraction-watch", "DOI": "10.1234/n"}],
                "retraction-reported",
            ),
        ]:
            self.request.return_value = {"message": {"DOI": DOI, "updated-by": updates}}
            self.assertEqual(self.call("papers", "retractions", DOI)["status"], expected)

    def test_wrong_record(self):
        self.request.return_value = {"message": {"DOI": "10.1234/other"}}
        self.call("papers", "retractions", DOI, fail=True)

    def test_eurostat(self):
        self.request.return_value = DATA
        result = self.call(
            "stats",
            "compare",
            "demo_pjan",
            "--countries",
            "DE,FR",
            "--filter",
            "sex=T",
            "--years",
            "2022:2023",
        )
        rows = result["results"]
        self.assertEqual([r["value"] for r in rows], [0, None, None, 3])
        self.assertEqual(rows[1]["status"], "u")
        self.assertEqual(rows[2]["dimensions"]["geo"], "FR")
        self.assertEqual(parse_qs(urlsplit(result["url"]).query)["geo"], ["DE", "FR"])

    def test_bad_shape(self):
        for data in (dict(DATA, size=[2, 10001]), dict(DATA, value=[1]), dict(DATA, id=["geo", "geo"]), {}):
            self.request.return_value = data
            self.call("stats", "compare", "demo_pjan", "--countries", "DE", fail=True)

    def test_bank(self):
        fixture = [
            {"pages": 1},
            [
                {"country": {"id": "DE"}, "indicator": {"id": "SP.POP.TOTL"}, "date": "2022", "value": 0},
                {"country": {"id": "FR"}, "indicator": {"id": "SP.POP.TOTL"}, "date": "2022", "value": None},
            ],
        ]
        self.request.side_effect = [[fixture[0], [r]] for r in fixture[1]]
        result = self.call(
            "stats",
            "compare",
            "SP.POP.TOTL",
            "--provider",
            "worldbank",
            "--countries",
            "DE,FR",
            "--years",
            "2022",
        )
        self.assertIn("/DE/", result["urls"]["DE"])
        self.assertIn("/FR/", result["urls"]["FR"])
        self.assertTrue(result["partial"])
        self.assertEqual(result["missing_countries"], ["FR"])
        self.assertEqual([r["value"] for r in result["results"]], [0, None])

    def test_bank_error(self):
        self.request.return_value = [{"message": [{"value": "invalid"}]}]
        self.call(
            "stats", "compare", "SP.POP.TOTL", "--provider", "worldbank", "--countries", "DE", fail=True
        )

    def test_github(self):
        self.request.return_value = {
            "incomplete_results": False,
            "total_count": 8,
            "items": [
                {
                    "html_url": "https://github.com/x/y/issues/1",
                    "title": "bug",
                    "state": "open",
                    "created_at": "2020",
                }
            ],
        }
        result = self.call("firsthand", "search", "bug & crash", "--source", "github", "--repo", "x/y")
        self.assertIn("repo:x/y", parse_qs(urlsplit(result["url"]).query)["q"][0])
        self.assertTrue(result["partial"])
        self.assertEqual(result["results"][0]["role"], "lead")

    def test_wayback(self):
        self.request.return_value = {
            "archived_snapshots": {
                "closest": {
                    "available": True,
                    "status": "200",
                    "timestamp": "20240501000000",
                    "url": "http://web.archive.org/web/20240501000000/https://example.org/",
                }
            }
        }
        result = self.call("history", "url", "https://example.org", "--at", "2024-01")
        self.assertEqual(result["status"], "nearby")
        self.assertTrue(result["snapshot"]["url"].startswith("https://web.archive.org/"))
        self.request.return_value = {"archived_snapshots": {}}
        self.assertEqual(
            self.call("history", "url", "https://example.org", "--at", "2024")["status"], "unknown"
        )

    def test_reject_bad_inputs_before_network(self):
        for args in [
            ("history", "url", "https://u:p@example.org", "--at", "2024"),
            ("history", "url", "https://example.org", "--at", "2024-02-31"),
            ("papers", "citations", "../test"),
            ("stats", "compare", "x", "--countries", "DE", "--filter", "geo=FR"),
            ("stats", "compare", "x", "--countries", "DE", "--years", "2025:2019"),
        ]:
            self.call(*args, fail=True)
        self.request.assert_not_called()

    def test_plan_and_catalogue(self):
        for query, want in [
            ("AI adoption in Europe", "stats-eurostat"),
            ("Статья 10.1234/abc отозвана?", "papers-retractions"),
            ("GitHub complaints", "firsthand-github"),
            ("Референсы для плаката", "visual-references"),
            ("Historical price https://example.org", "history-wayback"),
        ]:
            plan = self.call("plan", query, "--json")
            self.assertIn(want, [s["route"] for s in plan["steps"]])
            self.assertFalse(plan["executed"])
        self.assertTrue(self.call("stats", "search", "AI")["results"])
        self.request.assert_not_called()

    def test_scoped_plan(self):
        plan = self.call("plan", "Внедрение ИИ в компаниях Германии в 2023–2024", "--json")
        cmd = next(r["command"] for r in plan["steps"] if r["route"] == "stats-eurostat")
        self.assertIn("--countries DE", cmd)
        self.assertIn("2023:2024", cmd)
        self.request.assert_not_called()

    def test_dense_and_missing(self):
        self.request.return_value = dict(DATA, value=[None, 0, 1, 2], status="p")
        result = self.call("stats", "compare", "demo_pjan", "--countries", "DE,FR")
        self.assertEqual(result["results"][1]["value"], 0)
        self.assertEqual(result["results"][1]["status"], "p")

    def test_routes(self):
        ids = {r["id"] for r in self.call("routes", "--json")["routes"]}
        self.assertTrue(
            {
                "stats-worldbank",
                "stats-eurostat",
                "papers-semantic",
                "papers-retractions",
                "firsthand-github",
                "history-wayback",
            }
            <= ids
        )
        self.request.assert_not_called()

    def test_no_forged_snapshot(self):
        self.request.return_value = {
            "archived_snapshots": {
                "closest": {
                    "available": True,
                    "status": "200",
                    "url": "https://other.example/test",
                    "timestamp": "20240501000000",
                }
            }
        }
        self.call("history", "url", "https://example.org", "--at", "2024", fail=True)

    def test_partial_timeout(self):
        self.request.side_effect = [
            [{"pages": 1}, [{"date": "2022", "indicator": {"id": "X"}, "value": 0}]],
            ValueError("timeout"),
        ]
        result = self.call(
            "stats", "compare", "X", "--provider", "worldbank", "--countries", "DE,FRA", "--years", "2022"
        )
        self.assertTrue(result["partial"])
        self.assertEqual(result["failures"], {"FRA": "timeout"})
        self.assertEqual(result["results"][0]["value"], 0)

    def test_failed_series(self):
        self.request.side_effect = ValueError("timeout")
        self.call("stats", "compare", "X", "--provider", "worldbank", "--countries", "DE", fail=True)
