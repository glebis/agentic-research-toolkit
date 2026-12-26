import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import json

from agentic_research import shortlist

from agentic_research import vault

def grinders():
    def claim(cid, text):
        return {"id": cid, "statement": text, "status": "supported", "reviewed_by": "human:tester",
                "evidence": [{"source_id": "s1", "locator": "price table", "excerpt": text}]}
    book = {
        "schema_version": 1, "question": "Which grinder fits?",
        "sources": [{"id": "s1", "url": "https://example.com/grinders", "checked_on": "2026-01-10", "status": "read", "route": "browser"}],
        "claims": [claim("a-price", "Alpha costs 300 EUR"), claim("b-price", "Beta costs 700 EUR"),
                   claim("a-burr", "Alpha has a 64 mm burr"), claim("b-burr", "Beta has a 83 mm burr")],
        "decision_claim_ids": [],
    }
    return {
        "schema": "agentic-research/shortlist@1", "ledger": book, "noun": {"one": "grinder", "many": "grinders"},
        "title": "Which espresso grinder?", "question": "Which grinder is affordable?", "scope": "Home use.",
        "date": "2026-01-10", "decision": "Try Alpha.",
        "criteria": [{"id": "price", "title": "Price", "unit": "EUR", "max": 500},
                     {"id": "burr", "title": "Burr size", "unit": "mm", "min": 60}],
        "candidates": [
            {"id": "alpha", "name": "Alpha", "note": "Entry model.", "observations": {
                "price": {"value": 300, "claim": "a-price"}, "burr": {"value": 64, "claim": "a-burr"}}},
            {"id": "beta", "name": "Beta", "observations": {
                "price": {"value": 700, "claim": "b-price"}, "burr": {"value": 83, "claim": "b-burr"}}},
            {"id": "gamma", "name": "Gamma", "observations": {}},
        ],
    }


def write(tmp, data):
    path = Path(tmp) / "shortlist.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class VaultShortlist(unittest.TestCase):
    def test_individual_reviews(self):
        data = grinders()
        claim = data["ledger"]["claims"][0]
        claim.pop("reviewed_by")
        claim.update(status="conflicting", note="Two reviews")
        row = claim["evidence"][0]
        claim["evidence"] = [dict(row, position="supports", reviewed_by="human:a", note="first"),
                             dict(row, position="contradicts", reviewed_by="agent:b", note="second")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "vault"
            vault.write_shortlist(write(tmp, data), out)
            text = (out / "claims/a-price.md").read_text(encoding="utf-8")
            self.assertIn("Reviewed by human:a\n  - first", text)
            self.assertIn("Reviewed by agent:b\n  - second", text)
            self.assertNotIn("No reviewer recorded", text)

    def test_notes_link_resolve_and_claims_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "vault"
            info = vault.write_shortlist(write(tmp, grinders()), out)
            self.assertEqual(vault.audit(out), [])
            self.assertEqual(info["claims"], 4)
            for name in ("criteria/price.md", "candidates/alpha.md", "sources/s1.md", "claims/a-price.md",
                         "decisions/shortlist.md", "index.md", "claims/index.md", "candidates/index.md"):
                self.assertTrue((out / name).is_file(), name)
            claim = (out / "claims/a-price.md").read_text(encoding="utf-8")
            for text in ('claim_status: "supported"', "Alpha costs 300 EUR", "price table", "../sources/s1.md",
                         'reviewed_by: "human:tester"'):
                self.assertIn(text, claim)
            cand = (out / "candidates/beta.md").read_text(encoding="utf-8")
            self.assertIn('standing: "excluded"', cand)
            self.assertIn("../claims/b-price.md", cand)
            self.assertTrue((out / "index.md").read_text().startswith('---\nokf_version: "0.3"\ntitle: '))

    def test_refuses_existing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "vault"
            out.mkdir()
            with self.assertRaises(ValueError):
                vault.write_shortlist(write(tmp, grinders()), out)
            self.assertEqual(list(out.iterdir()), [])

    def renamed(self, **ids):
        text = json.dumps(grinders())
        for old, new in ids.items():
            text = text.replace(json.dumps(old.replace("_", "-")), json.dumps(new))
        return json.loads(text)

    def test_traversal_ids_stay_inside_outdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "deep" / "vault"
            data = self.renamed(a_price="../../outside", s1="../../src")
            vault.write_shortlist(write(tmp, data), out)
            written = {p.resolve() for p in Path(tmp).rglob("*") if p.is_file()}
            self.assertEqual({p for p in written if not p.is_relative_to(out.resolve()) and p.name != "shortlist.json"}, set())
            self.assertEqual(vault.audit(out), [])
            claim = next(p for p in (out / "claims").glob("*outside*.md"))
            self.assertIn('claim_id: "../../outside"', claim.read_text(encoding="utf-8"))

    def test_colliding_slugs_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.renamed(a_price="x/y", b_price="x?y")
            with self.assertRaises(ValueError):
                vault.write_shortlist(write(tmp, data), Path(tmp) / "vault")

    def test_reserved_index_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.renamed(a_price="index")
            with self.assertRaises(ValueError):
                vault.write_shortlist(write(tmp, data), Path(tmp) / "vault")
            data = self.renamed(alpha="index")
            with self.assertRaises(ValueError):
                vault.write_shortlist(write(tmp, data), Path(tmp) / "vault")


    def test_review_time_becomes_a_verified_event(self):
        data = grinders()
        data["ledger"]["claims"][0]["reviewed_at"] = "2026-01-11"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "vault"
            vault.write_shortlist(write(tmp, data), out)
            dated = (out / "claims/a-price.md").read_text(encoding="utf-8")
            self.assertIn('verified: [{"by": "human:tester", "at": "2026-01-11"}]', dated)
            # Without a time the review stays visible but earns no trust tier.
            undated = (out / "claims/b-price.md").read_text(encoding="utf-8")
            self.assertNotIn("verified:", undated)
            self.assertIn('reviewed_by: "human:tester"', undated)


class VaultLedger(unittest.TestCase):
    def test_every_claim_and_source_with_the_basis_on_the_index(self):
        book = grinders()["ledger"]
        book["decision_claim_ids"] = ["a-price"]
        book["claims"].append({"id": "loose", "statement": "Gamma is quiet", "status": "unverified",
                               "note": "No source opened.", "evidence": []})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.json"
            path.write_text(json.dumps(book), encoding="utf-8")
            out = Path(tmp) / "vault"
            info = vault.write_ledger(path, out)
            self.assertEqual((info["claims"], info["sources"]), (5, 1))
            self.assertEqual(vault.audit(out), [])
            index = (out / "index.md").read_text(encoding="utf-8")
            self.assertIn("rests on\n\n- [Alpha costs 300 EUR](claims/a-price.md)", index)
            self.assertIn('claim_status: "unverified"', (out / "claims/loose.md").read_text(encoding="utf-8"))
            self.assertIn('resource: "https://example.com/grinders"', (out / "sources/s1.md").read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                vault.write_ledger(path, out)


class VaultAudit(unittest.TestCase):
    def root(self, tmp, head):
        (Path(tmp) / "index.md").write_text(f"---\n{head}\n---\n\n# T\n", encoding="utf-8")
        return vault.audit(tmp)

    def test_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.root(tmp, 'okf_version: "0.2"'), [])
            self.assertEqual(self.root(tmp, 'okf_version: "0.3"\ntitle: T\nlicense: MIT'), [])
            self.assertIn("allows only", self.root(tmp, 'okf_version: "0.2"\ntitle: T')[0])
            self.assertIn("should be one of", self.root(tmp, 'okf_version: "0.9"')[0])

    def test_dates_and_verified_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            def audit(line):
                (Path(tmp) / "a.md").write_text(f"---\ntype: Claim\n{line}\n---\n", encoding="utf-8")
                return vault.audit(tmp)
            self.assertEqual(audit('stale_after: "2027-01-01"'), [])
            self.assertTrue(audit('stale_after: "2027-01-01T00:00:00"'))
            self.assertEqual(audit('verified: {"by": "human:a", "at": "2026-01-01T00:00:00Z"}'), [])
            self.assertTrue(audit('verified: [{"by": "human:a"}]'))

    def test_init_is_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = vault.init(Path(tmp) / "v", "Title")
            self.assertIn("index.md", made)
            self.assertEqual(vault.audit(Path(tmp) / "v"), [])

    def test_audit_finds_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "v"
            vault.init(root, "Title")
            (root / "claims" / "bad.md").write_text("# no frontmatter\n\n[gone](missing.md)\n", encoding="utf-8")
            text = " ".join(vault.audit(root))
            self.assertIn("type required", text)
            self.assertIn("unresolved link", text)

    def test_unknown_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                vault.init(Path(tmp) / "v", "T", "nope")


if __name__ == "__main__":
    unittest.main()
