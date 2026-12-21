"""Model-free tests of local generation and review boundaries."""
import json
import tempfile
import unittest
from pathlib import Path

from test_runs import run_cmd
from agentic_research import proposals, runs


class ProposalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "answer.json"
        self.data = dict(sources=[dict(id="S1", url="https://a.example")],
                         claims=[dict(text="The cost rose.", source_ids=["S1"]),
                                 dict(text="Unknown.", source_ids=[])])
        self.report = self.root / "text.md"
        self.report.write_text("Cost rose.\n```\nExample\n```\nReferences\n[1] https://a.example")
        self.ctx = json.loads(run_cmd("prepare", "--report", self.report))
        self.item = dict(line=1, claim="Cost rose.", source_id="S1")
        self.reply = dict(sha256=self.ctx["sha256"], inventory_sha256=self.ctx["inventory_sha256"],
                          proposals=[self.item])

    def test_import(self):
        self.assertEqual(json.loads(run_cmd("prepare"))["schema"], proposals.SCHEMA)
        self.file.write_text(json.dumps(self.data))
        run = Path(run_cmd("import", self.file, "--vault", self.root, "--adapter", "structured-json").strip())
        self.assertEqual((run / "raw/report.json.raw").read_bytes(), self.file.read_bytes())
        self.assertIn("[uncited]", (run / "report.md").read_text())
        self.assertIn("structured", (run / "raw/citation-origins.json").read_text())
        self.assertEqual([x["status"] for x in runs.build_ledger(run)["claims"]], ["unverified"])

    def test_invalid_import(self):
        for bad in (dict(self.data, verdict="supports"), dict(self.data, sources=self.data["sources"] * 2),
                    dict(self.data, sources=[dict(id="S1", url="file:///test")]),
                    dict(self.data, claims=[dict(text="x", source_ids=["S2"])]),
                    dict(self.data, claims=[dict(text="x", source_ids=["S1", "S1"])])):
            with self.assertRaises(ValueError):
                proposals.adapt(bad)
        self.file.write_text('{"sources":[],"sources":[],"claims":[]}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            run_cmd("import", self.file, "--vault", self.root, "--adapter", "structured-json")

    def test_review_only(self):
        self.file.write_text(json.dumps(self.reply))
        result = json.loads(run_cmd("review-proposals", self.report, self.file))
        self.assertTrue(result["review_only"])
        self.assertEqual(result["suggestions"][0]["url"], "https://a.example")
        self.assertEqual(set(self.root.iterdir()), {self.report, self.file})

    def test_reject_stale_or_ambiguous(self):
        for changes in (dict(sha256="stale"), dict(inventory_sha256="stale"), dict(proposals=[self.item]*2)):
            with self.assertRaises(ValueError):
                proposals.review(self.ctx, dict(self.reply, **changes))
        for changes in (dict(line=True), dict(line=3, claim="Example"), dict(line=6, claim="[1] https://a.example"),
                        dict(claim="Cost"), dict(source_id="S9"), dict(url="https://b.example"), dict(score=1)):
            with self.assertRaises(ValueError):
                proposals.review(self.ctx, dict(self.reply, proposals=[dict(self.item, **changes)]))
        self.report.write_text("Cost rose.\n" + self.report.read_text())
        ctx = proposals.packet(self.report)
        with self.assertRaises(ValueError):
            proposals.review(ctx, dict(self.reply, sha256=ctx["sha256"]))

    def test_inventory_and_multiple_sources(self):
        self.report.write_bytes(b"Cost\trose.\r\nReferences\r\n[1] https://a.example\r\n"
                                b"[2] https://b.example\r\n[3] https://user:pass@bad.example\r\n")
        ctx = proposals.packet(self.report)
        self.assertEqual(list(ctx["sources"].values()), ["https://a.example", "https://b.example"])
        items = [dict(line=1, claim="Cost\trose.", source_id=k) for k in ctx["sources"]]
        reply = dict(sha256=ctx["sha256"], inventory_sha256=ctx["inventory_sha256"], proposals=items)
        self.assertEqual(len(proposals.review(ctx, reply)["suggestions"]), 2)
        self.file.write_text('{"line":1,"line":2}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            run_cmd("review-proposals", self.report, self.file)
