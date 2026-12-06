import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from agentic_research import authority, ledger  # noqa: E402


def run(*argv):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers()
    authority.register(sub)
    a = p.parse_args(["authority", *map(str, argv)])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        a.fn(a)
    return out.getvalue()


GOOD = {"schema_version": 1, "question": "q",
        "sources": [{"id": "S1", "url": "https://docs.vendor.io/a", "checked_on": "2026-01-01", "status": "read",
                     "route": "browser"}],
        "claims": [{"id": "C1", "statement": "s", "status": "unverified", "evidence": [], "note": "n"}],
        "decision_claim_ids": []}


class AuthorityTests(unittest.TestCase):
    def test_defaults_and_suffix(self):
        c = authority.classify
        self.assertEqual(c("https://old.reddit.com/r/x"), "community")
        self.assertEqual(c("https://www.g2.com/products/a"), "aggregator")
        self.assertEqual(c("https://github.com/o/r/issues/1"), "unknown")
        self.assertEqual(c("https://notreddit.com/"), "unknown")
        self.assertEqual(c("https://blog.vendor.io/p", registry={"vendor.io": "independent"}), "independent")

    def test_owner_beats_registry(self):
        self.assertEqual(authority.classify("https://docs.vendor.io/a", {"vendor.io": "aggregator"}, ["vendor.io"]), "owner")

    def test_cli_print_and_write(self):
        data = {"schema_version": 1, "question": "q",
                "sources": [
                    {"id": "S1", "url": "https://docs.vendor.io/a", "checked_on": "2026-01-01", "status": "read",
                     "route": "browser"},
                    {"id": "S2", "url": "https://reddit.com/r/a", "checked_on": "2026-01-01", "status": "read",
                     "route": "browser", "authority": "independent"}],
                "claims": [{"id": "C1", "statement": "s", "status": "unverified", "evidence": [], "note": "n"}],
                "decision_claim_ids": []}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "l.json"
            path.write_text(json.dumps(data, indent=2) + "\n")
            out = run(path, "--owner", "vendor.io")
            self.assertIn("S1\towner", out)
            self.assertNotIn("S2", out)
            self.assertEqual(json.loads(path.read_text()), data)  # unchanged without --write
            run(path, "--owner", "vendor.io", "--write")
            text = path.read_text()
            self.assertTrue(text.endswith("}\n"))
            new = json.loads(text)
            self.assertEqual(new["sources"][0]["authority"], "owner")
            self.assertEqual(new["sources"][1]["authority"], "independent")
            self.assertEqual(list(new), list(data))
            ledger.validate(new)

    def test_bad_registry_value(self):
        with tempfile.TemporaryDirectory() as d:
            reg, led = Path(d) / "r.json", Path(d) / "l.json"
            reg.write_text('{"a.com": "bogus"}')
            led.write_text(json.dumps(GOOD))
            with self.assertRaisesRegex(ValueError, "invalid authority"):
                run(led, "--registry", reg)

    def test_invalid_ledger_rejected_in_read_and_write_modes(self):
        bad = json.loads(json.dumps(GOOD))
        bad["sources"][0]["url"] = "javascript:alert(1)"
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "l.json"
            path.write_text(json.dumps(bad))
            before = path.read_text()
            for extra in ((), ("--write",)):
                with self.assertRaises(ledger.LedgerError):
                    run(path, *extra)
            self.assertEqual(path.read_text(), before)


if __name__ == "__main__":
    unittest.main()
