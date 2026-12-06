import argparse
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from agentic_research import cli, ledger, runs  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "runs"


def run_cmd(*argv):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    runs.register(sub)
    a = p.parse_args(["run", *map(str, argv)])
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        a.fn(a)
    return out.getvalue()


def fake_fetcher(url, out):
    if "example.net" in url:
        return False
    Path(out).write_text((FIX / "snapshot.md").read_text(), encoding="utf-8")
    return True


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.vault = self.tmp / "vault"
        self.vault.mkdir()
        self.run = Path(run_cmd("import", FIX / "report.md", "--vault", self.vault).strip())

    def cits(self):
        return runs.parse_table((self.run / "citations.md").read_text(), "citations", runs.CIT_COLS)

    def occs(self):
        return runs.parse_table((self.run / "claims.md").read_text(), "claims", runs.CLM_COLS)

    def fetch(self):
        runs.fetch_run(str(self.run), 20, fetcher=fake_fetcher, pace=0)

    def test_import_parses_citations_and_quotes(self):
        cits, occs = self.cits(), self.occs()
        self.assertEqual(len(occs), 6)
        self.assertEqual(len(cits), 6)  # 5 cited URLs + 1 list-only
        self.assertEqual(cits[-1]["Occurrences"], "list only")
        self.assertEqual(occs[0]["Quote"], "cut review time by 40%")
        self.assertEqual(occs[5]["Quote check"], "no-quote")
        self.assertTrue((self.run / "raw" / "report.md.raw").exists())

    def test_fetch_uses_injected_fetcher(self):
        calls = []

        def f(url, out):
            calls.append(url)
            return fake_fetcher(url, out)
        runs.fetch_run(str(self.run), 20, fetcher=f, pace=0)
        self.assertEqual(len(calls), 6)
        status = {c["URL"]: c["Status"] for c in self.cits()}
        self.assertEqual(status["https://example.net/other"], "retrieval-failed")
        self.assertEqual(status["https://example.com/study"], "retrieved")
        self.assertTrue((self.run / "raw/sources/C-001.md.raw").exists())

    def test_locate_statuses(self):
        self.fetch()
        run_cmd("locate", self.run)
        checks = {o["ID"]: o["Quote check"] for o in self.occs()}
        self.assertEqual(checks["O-001"], "quote-located")
        self.assertEqual(checks["O-002"], "quote-weak")  # present but under 15 characters
        self.assertEqual(checks["O-003"], "not-checked")  # retrieval failed
        self.assertEqual(checks["O-004"], "quote-missing")
        self.assertEqual(checks["O-006"], "no-quote")

    def test_judge_rejects_bad_by_and_verdict(self):
        with self.assertRaises(ValueError):
            run_cmd("judge", self.run, "O-001", "supports", "--by", "claude")
        with self.assertRaises(ValueError):
            run_cmd("judge", self.run, "O-001", "great", "--by", "agent:x")
        with self.assertRaises(ValueError):
            run_cmd("judge", self.run, "O-099", "supports", "--by", "agent:x")
        run_cmd("judge", self.run, "O-001", "supports", "--by", "agent:t1", "--note", "ok")
        self.assertTrue(self.occs()[0]["Judged by"].startswith("agent:t1 "))

    def test_to_ledger_maps_verdicts(self):
        self.fetch()
        run_cmd("locate", self.run)
        for o, v in [("O-001", "supports"), ("O-002", "partial"), ("O-004", "not-found"),
                     ("O-006", "off-topic")]:
            run_cmd("judge", self.run, o, v, "--by", "agent:t1", "--note", "n")
        run_cmd("judge", self.run, "O-005", "contradicts", "--by", "agent:t1")  # source not retrieved
        out = self.tmp / "ledger.json"
        run_cmd("to-ledger", self.run, out, "--question", "Do agents help?")
        data = json.loads(out.read_text())
        ledger.validate(data)
        rid = self.run.name
        claims = {c["id"]: c for c in data["claims"]}
        self.assertEqual(data["decision_claim_ids"], [])
        c1 = claims[f"{rid}-O-001"]
        self.assertEqual(c1["status"], "supported")
        self.assertEqual(c1["reviewed_by"], "agent:t1")
        self.assertEqual(c1["evidence"][0]["locator"], f"{rid}/O-001 (quote-located)")
        self.assertEqual(c1["evidence"][0]["excerpt"], "cut review time by 40%")
        c2 = claims[f"{rid}-O-002"]
        self.assertEqual((c2["status"], c2["note"]), ("unverified", "Partial support: n"))
        self.assertTrue(c2["evidence"])
        self.assertEqual(claims[f"{rid}-O-004"]["evidence"], [])
        self.assertEqual(claims[f"{rid}-O-003"]["note"], "Not yet judged against the cited source")
        self.assertIn("not retrieved", claims[f"{rid}-O-005"]["note"])
        st = {s["url"]: s["status"] for s in data["sources"]}
        self.assertEqual(st["https://example.net/other"], "blocked")
        self.assertEqual(st["https://example.com/study"], "read")

    def test_to_ledger_contradicts_and_conflicting(self):
        self.fetch()
        # the second fetch retries failed citations and succeeds
        runs.fetch_run(str(self.run), 20, fetcher=lambda u, o: Path(o).write_text("review time rose by 10%") or True, pace=0)
        run_cmd("locate", self.run)
        run_cmd("judge", self.run, "O-001", "supports", "--by", "human:g")
        run_cmd("judge", self.run, "O-005", "contradicts", "--by", "human:g")
        run_cmd("judge", self.run, "O-004", "contradicts", "--by", "human:g")
        out = self.tmp / "l.json"
        run_cmd("to-ledger", self.run, out)
        data = json.loads(out.read_text())
        ledger.validate(data)
        rid = self.run.name
        claims = {c["id"]: c for c in data["claims"]}
        merged = claims[f"{rid}-O-001"]
        self.assertEqual(merged["status"], "conflicting")
        self.assertEqual({e["position"] for e in merged["evidence"]}, {"supports", "contradicts"})
        self.assertNotIn(f"{rid}-O-005", claims)
        lone = claims[f"{rid}-O-004"]
        self.assertEqual(lone["status"], "unverified")
        self.assertEqual(lone["evidence"][0]["position"], "contradicts")
        self.assertEqual(lone["note"], "Cited source contradicts the report")

    def test_cli_registers_run(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["run", "status", str(self.run)]), 0)
        self.assertIn("Occurrences: 6", out.getvalue())


if __name__ == "__main__":
    unittest.main()
