import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import diff, gates, ledger, report, shortlist  # noqa: E402
from agentic_research.cli import main  # noqa: E402

DOI = ROOT / "skills" / "evidence-first-research" / "examples" / "doi-reconciliation.json"
PILOT = ROOT / "examples" / "search-api-shortlist"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class LedgerTests(unittest.TestCase):
    """The original checker's cases, plus the optional fields."""

    def setUp(self):
        self.data = read(DOI)

    def test_worked_example(self):
        ledger.validate(self.data)

    def test_missing_locator(self):
        del self.data["claims"][0]["evidence"][0]["locator"]
        with self.assertRaisesRegex(ValueError, "locator"):
            ledger.validate(self.data)

    def test_unread_source_does_not_support_claim(self):
        self.data["sources"][2]["status"] = "blocked"
        with self.assertRaisesRegex(ValueError, "unread source"):
            ledger.validate(self.data)

    def test_unresolved_claim_cannot_drive_decision(self):
        self.data["claims"][0].update(status="unverified", note="Metadata unavailable", evidence=[])
        with self.assertRaisesRegex(ValueError, "decisions must point"):
            ledger.validate(self.data)

    def test_unresolved_claim_can_be_reported_without_evidence(self):
        self.data["claims"].append(dict(id="C4", statement="Original print title", status="unverified",
                                        note="Print edition not inspected", evidence=[]))
        ledger.validate(self.data)

    def test_single_position_is_not_conflict(self):
        claim = self.data["claims"][0]
        claim.update(status="conflicting", note="Disagreement needs investigation")
        for row in claim["evidence"]:
            row["position"] = "supports"
        with self.assertRaisesRegex(ValueError, "both positions"):
            ledger.validate(self.data)

    def test_duplicate_source_id(self):
        self.data["sources"].append(self.data["sources"][0])
        with self.assertRaisesRegex(ValueError, "duplicate ID"):
            ledger.validate(self.data)

    def test_invalid_calendar_date(self):
        self.data["sources"][0]["checked_on"] = "2026-02-30"
        with self.assertRaisesRegex(ValueError, "ISO date"):
            ledger.validate(self.data)

    def test_url_with_user_info_or_paren(self):
        for bad in ("https://u:p@example.com/", "https://example.com/a)b", "ftp://example.com/"):
            self.data["sources"][0]["url"] = bad
            with self.assertRaises(ValueError):
                ledger.validate(self.data)

    def test_reviewer_format(self):
        self.data["claims"][0]["reviewed_by"] = "claude"
        with self.assertRaisesRegex(ValueError, "reviewed_by"):
            ledger.validate(self.data)

    def test_unreviewed_decision_premise_warns(self):
        warnings = ledger.validate(self.data)
        self.assertTrue(any("human review" in w for w in warnings))
        for cid in self.data["decision_claim_ids"]:
            next(c for c in self.data["claims"] if c["id"] == cid)["reviewed_by"] = "human:gleb"
        self.assertFalse(any("human review" in w for w in ledger.validate(self.data)))

    def test_one_origin_warns(self):
        self.data["sources"].append(dict(self.data["sources"][0], id="mirror", origin="x"))
        self.data["sources"][0]["origin"] = "x"
        claim = next(c for c in self.data["claims"] if c["status"] == "supported")
        row = dict(claim["evidence"][0], source_id=self.data["sources"][0]["id"])
        claim["evidence"] = [row, dict(row, source_id="mirror")]
        self.assertTrue(any("one origin" in w for w in ledger.validate(self.data)))


def claim(cid, status="supported", value="1,000"):
    out = {"id": cid, "statement": f"Claim {cid}", "status": status,
           "evidence": [{"source_id": "s1", "locator": "Table 1", "value": value}]}
    if status != "supported":
        out["note"] = "pending check"
    return out


class GateTests(unittest.TestCase):
    def setUp(self):
        self.claims = {c["id"]: c for c in (claim("ok"), claim("guess", "inference"), claim("open", "unverified"))}

    def run_gate(self, rule, value, cid="ok"):
        cand = {"id": "a", "observations": {"x": {"value": value, "claim": cid}}}
        return gates.evaluate(cand, {"x": dict(rule, id="x")}, self.claims)[0]

    def test_inclusive_limits(self):
        self.assertEqual(self.run_gate({"max": 200}, 200), "eligible")
        self.assertEqual(self.run_gate({"min": 1000}, 1000), "eligible")
        self.assertEqual(self.run_gate({"max": 200}, 200.01), "excluded")
        self.assertEqual(self.run_gate({"min": 10, "max": 20}, 21), "excluded")

    def test_only_supported_claims_decide(self):
        self.assertEqual(self.run_gate({"max": 200}, 999, "guess"), "pending")
        self.assertEqual(self.run_gate({"max": 200}, 999, "open"), "pending")

    def test_missing_observation_is_pending_not_failed(self):
        status, failed, unknown, _ = gates.evaluate({"id": "a"}, {"x": {"id": "x", "min": 1}}, self.claims)
        self.assertEqual((status, failed, unknown), ("pending", [], ["x"]))

    def test_verified_failure_beats_unknown(self):
        crit = {"x": {"id": "x", "max": 1}, "y": {"id": "y", "min": 1}}
        cand = {"id": "a", "observations": {"x": {"value": 5, "claim": "ok"}}}
        self.assertEqual(gates.evaluate(cand, crit, self.claims)[0], "excluded")

    def test_bad_inputs(self):
        for rule, value, cid in (({"max": 1}, float("nan"), "ok"), ({"max": 1}, "3", "ok"), ({"max": 1}, 1, "nope")):
            with self.assertRaises(gates.GateError):
                self.run_gate(rule, value, cid)
        for rule in ({"id": "x"}, {"id": "x", "min": 5, "max": 1}):
            with self.assertRaises(gates.GateError):
                gates.check_criterion(rule)
        with self.assertRaisesRegex(gates.GateError, "unknown criteria"):
            gates.evaluate({"id": "a", "observations": {"z": {}}}, {"x": {"id": "x", "min": 1}}, self.claims)

    def test_boolean_domain_and_display(self):
        for bound, expected in [({"min": 1}, 1), ({"max": 0}, 0)]:
            rule = dict(bound, unit="boolean")
            gates.check_criterion(rule)
            for value in (True, False, 0, 1, 0.0, 1.0):
                self.assertEqual(self.run_gate(rule, value), "eligible" if value == expected else "excluded")
                self.assertEqual(shortlist.show(value, rule), "Yes" if value else "No")
            for value in (2, 1.5, -1, "1", float("inf")):
                for claim in ("guess", "ok"):
                    with self.subTest(value=value, claim=claim), self.assertRaises(gates.GateError):
                        self.run_gate(rule, value, claim)

    def test_boolean_bounds(self):
        for bit in (0, 1):
            rule = dict(unit="boolean", min=bit, max=bit)
            self.assertEqual(self.run_gate(rule, bit), "eligible")
            self.assertEqual(self.run_gate(rule, 1 - bit), "excluded")
        for bound in ({"min": 0}, {"max": 1}, {"min": True}, {"min": 2}, {"max": -1}, {"min": 1, "max": 0}):
            with self.subTest(bound=bound), self.assertRaises(gates.GateError):
                gates.check_criterion(dict(bound, unit="boolean"))

    def test_boolean_values(self):
        self.assertEqual(self.run_gate({"unit": "boolean", "min": 1}, True), "eligible")
        self.assertEqual(self.run_gate({"unit": "boolean", "min": 1}, False), "excluded")


class ShortlistTests(unittest.TestCase):
    def setUp(self):
        self.data = read(PILOT / "shortlist.json")
        self.data["ledger"] = read(PILOT / "evidence.json")

    def test_pilot_standings(self):
        sl = shortlist.build(self.data)
        self.assertEqual({s.candidate["id"]: s.status for s in sl.standings},
                         {"tavily": "eligible", "exa": "eligible", "firecrawl": "excluded"})

    def test_downgraded_claim_makes_candidate_pending(self):
        c = next(c for c in self.data["ledger"]["claims"] if c["id"] == "exa-monthly-calls")
        c.update(status="unverified", note="Plan page changed")
        self.data["ledger"]["decision_claim_ids"].remove("exa-monthly-calls")
        sl = shortlist.build(self.data)
        self.assertEqual(next(s for s in sl.standings if s.candidate["id"] == "exa").status, "pending")

    def test_transcription_warning(self):
        self.data["candidates"][1]["observations"]["monthly_calls"]["value"] = 2600
        sl = shortlist.build(self.data)
        self.assertTrue(any("never states 2,600" in w for w in sl.warnings))

    def test_rejects_unknown_schema(self):
        self.data["schema"] = "v0"
        with self.assertRaises(gates.GateError):
            shortlist.build(self.data)

    def test_number_format_is_exact(self):
        self.assertEqual(shortlist.fmt(1_000_000), "1,000,000")
        self.assertEqual(shortlist.fmt(1_234_567), "1,234,567")
        self.assertEqual(shortlist.fmt(2.5), "2.5")
        self.assertEqual(shortlist.fmt(0.000125), "0.000125")
        self.assertEqual(shortlist.fmt(0.0000001), "0.0000001")  # review: was rendered as 0
        self.assertEqual(shortlist.fmt(2.001), "2.001")
        self.assertEqual(shortlist.fmt(1234567.25), "1,234,567.25")
        self.assertEqual(shortlist.fmt(-0.5), "-0.5")


class ReportTests(unittest.TestCase):
    def test_both_styles_render_every_candidate_and_cited_source(self):
        sl = shortlist.load(PILOT / "shortlist.json")
        for style in report.STYLES:
            html = report.render(sl, style)
            self.assertNotIn("${", html)
            for s in sl.standings:
                self.assertIn(f'id="{s.candidate["id"]}"', html)
            for src in sl.sources.values():
                self.assertIn(src["url"], html)
        self.assertIn('class="sidenote"', report.render(sl, "tufte"))
        self.assertNotIn('class="sidenote"', report.render(sl, "swiss"))

    def test_html_is_escaped(self):
        data = read(PILOT / "shortlist.json")
        data["ledger"] = read(PILOT / "evidence.json")
        data["candidates"][0]["name"] = "<script>x</script>"
        self.assertNotIn("<script>x", report.render(shortlist.build(data), "swiss"))


class ChecksStripTests(unittest.TestCase):
    def pilot(self, mutate=None):
        data = read(PILOT / "shortlist.json")
        data["ledger"] = read(PILOT / "evidence.json")
        if mutate:
            mutate(data["ledger"])
        return shortlist.build(data)

    def test_duplicate_premise_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.pilot(lambda b: b["decision_claim_ids"].append(b["decision_claim_ids"][0]))

    def test_transcription_warning_keeps_review_open(self):
        data = read(PILOT / "shortlist.json")
        data["ledger"] = read(PILOT / "evidence.json")
        for claim in data["ledger"]["claims"]:
            claim["reviewed_by"] = "human:test"
        self.assertIn('class="checks"', report.render(shortlist.build(data)))
        data["candidates"][0]["observations"]["monthly_calls"]["value"] = 987654
        sl = shortlist.build(data)
        self.assertTrue(any("transcription" in w for w in sl.warnings))
        sl.warnings.append("<warning>")
        for style in report.STYLES:
            html = report.render(sl, style)
            self.assertIn({"swiss": 'class="checks checks-open"', "tufte": 'class="alert"'}[style], html)
            self.assertIn("check the transcription", html)
            self.assertIn("&lt;warning&gt;", html)

    def test_counts_come_from_the_ledger(self):
        c = report.checks(self.pilot())
        self.assertEqual(c["claims"], {"supported": 6})
        self.assertEqual((c["premises"], c["by_person"], c["by_agent_only"], c["unreviewed"]), (2, 0, 2, 0))
        self.assertEqual((c["sources"], c["sources_read"]), (3, 3))

    def test_person_review_and_unread_source_change_the_strip(self):
        def mutate(book):
            for claim in book["claims"]:
                if claim["id"] == "exa-monthly-calls":
                    claim["reviewed_by"] = "human:gleb"
            book["claims"].append({"id": "extra", "statement": "Unchecked", "status": "unverified", "note": "Not yet read", "evidence": []})
        sl = self.pilot(mutate)
        c = report.checks(sl)
        self.assertEqual((c["by_person"], c["by_agent_only"]), (1, 1))
        html = report.render(sl, "swiss")
        self.assertIn("1 of 2 deciding claims confirmed by a person", html)

    def test_strip_renders_in_both_styles_with_optional_review_link(self):
        sl = self.pilot()
        for style in report.STYLES:
            html = report.render(sl, style, review_url="review.html")
            self.assertIn('aria-label="Evidence check"', html)
            expected = {
                "swiss": ("0 of 2 deciding claims confirmed by a person", "6 claims cited, 6 supported", "3 sources, all read"),
                "tufte": ("Six claims from three sources, all supported.", "a person has yet to confirm them"),
            }[style]
            for words in expected:
                self.assertIn(words, html)
            self.assertIn('href="review.html"', html)
            self.assertNotIn("${", html)
        self.assertNotIn("Review every citation", report.render(sl, "swiss"))

    def test_review_link_rejects_scripts(self):
        with self.assertRaises(ValueError):
            report.render(self.pilot(), "swiss", review_url="javascript:alert(1)")


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.old = read(PILOT / "evidence.json")
        self.new = copy.deepcopy(self.old)

    def test_identical(self):
        self.assertEqual(diff.compare(self.old, self.new), {"changes": [], "decision_affected": False, "review": [], "rechecks": []})

    def test_failed_refetch_is_recheck_not_reversal(self):
        src = next(s for s in self.new["sources"] if s["id"] == "tavily-credits")
        src["status"] = "blocked"
        for c in self.new["claims"]:
            if c["evidence"][0]["source_id"] == "tavily-credits":
                c.update(status="unverified", note="Page blocked on refresh", evidence=[])
        self.new["decision_claim_ids"] = ["exa-monthly-calls"]
        out = diff.compare(self.old, self.new)
        self.assertEqual({c["kind"] for c in out["changes"]}, {"recheck"})
        self.assertIn("tavily-monthly-calls", out["rechecks"])
        self.assertTrue(out["decision_affected"])  # the premise list itself changed

    def test_changed_value_on_decision_claim(self):
        c = next(c for c in self.new["claims"] if c["id"] == "exa-monthly-calls")
        c["evidence"][0]["value"] = "2,000 Lite searches"
        out = diff.compare(self.old, self.new)
        self.assertEqual(out["changes"][0]["kind"], "evidence")
        self.assertFalse(out["decision_affected"])  # same status: review, not reversal
        self.assertEqual(out["review"], ["exa-monthly-calls"])

    def premise(self):
        return next(c for c in self.new["claims"] if c["id"] == "exa-monthly-calls")

    def test_human_signoff_removed(self):
        cid = self.premise()["id"]
        next(c for c in self.old["claims"] if c["id"] == cid)["reviewed_by"] = "human:a"
        for reviewer in ("agent:b", None):
            if reviewer:
                self.premise()["reviewed_by"] = reviewer
            else:
                self.premise().pop("reviewed_by", None)
            out = diff.compare(self.old, self.new)
            self.assertTrue(out["decision_affected"])
            self.assertEqual(out["review"], [cid])
            self.assertEqual(out["changes"], [{"claim": cid, "kind": "reviewer", "from": "human:a",
                                               "to": reviewer, "decision": True}])

    def test_human_handoff_and_nonpremise(self):
        cid = self.premise()["id"]
        next(c for c in self.old["claims"] if c["id"] == cid)["reviewed_by"] = "human:a"
        self.premise()["reviewed_by"] = "human:b"
        out = diff.compare(self.old, self.new)
        self.assertFalse(out["decision_affected"])
        self.assertEqual(out["review"], [cid])
        for book in (self.old, self.new):
            book["decision_claim_ids"] = []
        self.premise()["reviewed_by"] = "agent:b"
        out = diff.compare(self.old, self.new)
        self.assertFalse(out["decision_affected"])
        self.assertEqual(out["review"], [])
        self.assertEqual(out["changes"][0]["kind"], "reviewer")

    def test_stale_replacement_and_reviewer_change(self):
        cid = self.premise()["id"]
        self.premise()["reviewed_by"] = "human:new"
        next(s for s in self.new["sources"] if s["id"] == "exa-pricing")["status"] = "blocked"
        for c in self.new["claims"]:
            for row in c["evidence"]:
                if row["source_id"] == "exa-pricing":
                    row["source_id"] = "tavily-credits"
        out = diff.compare(self.old, self.new)
        self.assertIn(cid, out["rechecks"])
        self.assertEqual(out["review"].count(cid), 1)
        self.assertEqual({c["kind"] for c in out["changes"] if c["claim"] == cid},
                         {"recheck", "evidence", "reviewer"})

    def test_reworded_premise_is_affected(self):
        self.premise()["statement"] = "Exa provides zero monthly calls"
        out = diff.compare(self.old, self.new)
        self.assertEqual(out["changes"][0]["kind"], "statement")
        self.assertTrue(out["decision_affected"])

    def test_swapped_source_url_is_reviewed(self):
        src = next(s for s in self.new["sources"] if s["id"] == "exa-pricing")
        src["url"] = "https://attacker.example/fabricated"
        out = diff.compare(self.old, self.new)
        self.assertIn("exa-monthly-calls", out["review"])

    def test_value_change_behind_excerpt_is_seen(self):
        for book in (self.old, self.new):
            row = next(c for c in book["claims"] if c["id"] == "exa-monthly-calls")["evidence"][0]
            row["excerpt"] = "Monthly quota"
        self.premise()["evidence"][0]["value"] = "0"
        self.assertIn("exa-monthly-calls", diff.compare(self.old, self.new)["review"])

    def test_status_change_on_premise_is_affected(self):
        c = next(c for c in self.new["claims"] if c["id"] == "exa-monthly-calls")
        c.update(status="inference", note="Only an estimate")
        self.assertTrue(diff.compare(self.old, self.new)["decision_affected"])


class CliTests(unittest.TestCase):
    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{}", encoding="utf-8")
            self.assertEqual(main(["check", str(bad)]), 1)
            self.assertEqual(main(["check", str(DOI)]), 0)
            out = Path(tmp) / "r.html"
            self.assertEqual(main(["report", str(PILOT / "shortlist.json"), str(out), "--style", "tufte"]), 0)
            self.assertTrue(out.read_text(encoding="utf-8").startswith("<!doctype html>") or out.stat().st_size > 1000)


class OfflineTemplateTests(unittest.TestCase):
    """Rendered files are shared standalone: no template may load remote fonts, styles or scripts."""

    def test_templates_make_no_external_requests(self):
        import re
        for path in (ROOT / "templates").glob("*.html"):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r'<(?:link|script|img)[^>]+(?:href|src)="https?://', text), path.name)
            self.assertNotIn("@import", text, path.name)
            self.assertIsNone(re.search(r"url\(\s*['\"]?https?://", text), path.name)


if __name__ == "__main__":
    unittest.main()
