import json
from pathlib import Path
import unittest

from check_evidence import validate


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parents[1] / "examples" / "doi-reconciliation.json"
        self.data = json.loads(fixture.read_text(encoding="utf-8"))

    def test_worked_example(self):
        validate(self.data)

    def test_missing_locator(self):
        del self.data["claims"][0]["evidence"][0]["locator"]
        with self.assertRaisesRegex(ValueError, "locator"):
            validate(self.data)

    def test_unread_source_does_not_support_claim(self):
        self.data["sources"][2]["status"] = "blocked"
        with self.assertRaisesRegex(ValueError, "unread source"):
            validate(self.data)

    def test_unresolved_claim_cannot_drive_decision(self):
        self.data["claims"][0].update(status="unverified", note="Metadata unavailable", evidence=[])
        with self.assertRaisesRegex(ValueError, "decisions must point"):
            validate(self.data)

    def test_unresolved_claim_can_be_reported_without_evidence(self):
        self.data["claims"].append(dict(id="C4", statement="Original print title", status="unverified",
                                       note="Print edition not inspected", evidence=[]))
        validate(self.data)

    def test_single_position_is_not_conflict(self):
        claim = self.data["claims"][0]
        claim.update(status="conflicting", note="Disagreement needs investigation")
        for row in claim["evidence"]:
            row["position"] = "supports"
        with self.assertRaisesRegex(ValueError, "both positions"):
            validate(self.data)

    def test_duplicate_source_id(self):
        self.data["sources"].append(self.data["sources"][0])
        with self.assertRaisesRegex(ValueError, "duplicate ID"):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
