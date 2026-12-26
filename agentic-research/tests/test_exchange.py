import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tests"))

from agentic_research import cli, exchange, ledger
from test_vault import grinders, write

SCHEMA = json.loads((ROOT / "schemas" / "research.schema.json").read_text(encoding="utf-8"))


def fits(value, rule):
    """The JSON Schema keywords this schema uses; the plugin has no dependencies to lean on."""
    if "$ref" in rule:
        rule = SCHEMA["$defs"][rule["$ref"].rsplit("/", 1)[1]]
    if "const" in rule and value != rule["const"] or "enum" in rule and value not in rule["enum"]:
        return False
    kinds = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}
    if "type" in rule:
        wanted = rule["type"] if isinstance(rule["type"], list) else [rule["type"]]
        if not any(isinstance(value, kinds[k]) for k in wanted):
            return False
    if isinstance(value, str) and (len(value) < rule.get("minLength", 0) or not re.search(rule.get("pattern", ""), value)):
        return False
    if isinstance(value, list):
        return len(value) >= rule.get("minItems", 0) and all(fits(v, rule.get("items", {})) for v in value)
    if isinstance(value, dict):
        need = list(rule.get("required", []))
        for key, others in rule.get("dependentRequired", {}).items():
            need += others if key in value else []
        if "if" in rule and fits(value, rule["if"]):
            need += rule["then"]["required"]
        props, rest = rule.get("properties", {}), rule.get("additionalProperties", {})
        return (all(k in value for k in need) and all(fits(v, props.get(k, rest)) for k, v in value.items())
                and ("anyOf" not in rule or any(fits(value, r) for r in rule["anyOf"])))
    return True


class Export(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def ledger(self, **source):
        book = grinders()["ledger"]
        book["sources"][0].update(source)
        path = self.dir / "evidence.json"
        path.write_text(json.dumps(book), encoding="utf-8")
        return path

    def test_shortlist_carries_verdicts_and_claims(self):
        out, notes = exchange.build(write(self.dir, grinders()))
        self.assertTrue(fits(out, SCHEMA))
        self.assertEqual(notes, [])
        self.assertEqual(out["answer"], "Try Alpha.")
        self.assertEqual([c["verdict"] for c in out["shortlist"]["candidates"]], ["fits", "does not fit", "unknown"])
        beta = out["shortlist"]["candidates"][1]
        self.assertEqual((beta["fails"], beta["values"]["price"]), (["price"], {"value": 700, "claim_id": "b-price"}))
        self.assertEqual(len(out["inputs"]), 1)

    def test_a_value_without_a_supported_claim_is_unknown(self):
        data = grinders()
        data["ledger"]["claims"][0].update(status="unverified", note="Page would not open.")
        alpha = exchange.build(write(self.dir, data))[0]["shortlist"]["candidates"][0]
        self.assertEqual((alpha["verdict"], alpha["unknown"]), ("unknown", ["price"]))
        self.assertNotIn("price", alpha["values"])

    def test_ledger_reports_what_was_looked_up(self):
        (self.dir / "page.html").write_text("<p>Alpha costs 300 EUR, Beta costs 750 EUR. 64 mm burr</p>", encoding="utf-8")
        out, _ = exchange.build(self.ledger(saved="page.html"), answer="Alpha.")
        self.assertTrue(fits(out, SCHEMA))
        self.assertEqual((out["check"]["evidence_values"], out["check"]["looked_up"]), (4, 4))
        self.assertTrue(any("b-price" in line and "700" in line for line in out["check"]["review"]))
        self.assertNotIn("saved", out["sources"][0])
        out, _ = exchange.build(self.ledger(saved=None))
        self.assertEqual(out["check"]["looked_up"], 0)
        self.assertNotIn("answer", out)

    def test_ledger_in_another_file(self):
        self.ledger()
        data = dict(grinders(), ledger="evidence.json")
        out, _ = exchange.build(write(self.dir, data))
        self.assertEqual([i["file"] for i in out["inputs"]], ["shortlist.json", "evidence.json"])

    def test_unknown_fields_are_named(self):
        out, notes = exchange.build(self.ledger(captured_by="me"))
        self.assertNotIn("captured_by", out["sources"][0])
        self.assertIn("sources.captured_by", notes[0])

    def test_command_refuses_to_overwrite_its_input(self):
        path = self.ledger()
        before = path.read_bytes()
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["export", str(path), str(path)]), 1)
            self.assertEqual(cli.main(["export", str(path), str(self.dir / "research.json")]), 0)
        self.assertEqual(path.read_bytes(), before)

    def test_bundled_examples(self):
        for name in ("search-api-shortlist/shortlist.json", "search-api-shortlist/evidence.json",
                     "citation-review/evidence.json"):
            self.assertTrue(fits(exchange.build(ROOT / "examples" / name)[0], SCHEMA), name)


class ReviewTime(unittest.TestCase):
    def test_forms(self):
        for value, ok in (("2026-01-10", True), ("2026-01-10T09:00:00Z", True), ("2026-01-10T09:00:00+01:00", True),
                          ("2026-01-10T09:00:00", False), ("yesterday", False), (5, False), ("2026-13-01", False)):
            book = grinders()["ledger"]
            book["claims"][0]["reviewed_at"] = value
            if ok:
                ledger.validate(book)
            else:
                with self.assertRaises(ledger.LedgerError):
                    ledger.validate(book)

    def test_needs_a_reviewer(self):
        book = grinders()["ledger"]
        del book["claims"][0]["reviewed_by"]
        book["claims"][0]["reviewed_at"] = "2026-01-10"
        with self.assertRaises(ledger.LedgerError):
            ledger.validate(book)


if __name__ == "__main__":
    unittest.main()
