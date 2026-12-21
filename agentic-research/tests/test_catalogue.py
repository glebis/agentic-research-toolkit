import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import json

from agentic_research import shortlist

from agentic_research import catalogue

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


class ShortlistCatalogue(unittest.TestCase):
    def test_items_match_standings_and_stay_generic(self):
        sl = shortlist.build(grinders())
        cat, items, snap = catalogue.shortlist_project(sl)
        self.assertEqual([i["id"] for i in items], ["alpha", "beta", "gamma"])
        self.assertEqual([i["status"] for i in items], [s.status for s in sl.standings])
        self.assertEqual([i["status"] for i in items], ["eligible", "excluded", "pending"])
        self.assertEqual(cat["noun"], {"one": "grinder", "many": "grinders"})
        by = {m["field"]: m for m in cat["measures"]}
        self.assertEqual(by["m_price"]["better"], "low")
        self.assertEqual(by["m_burr"]["better"], "high")
        self.assertIsNone(items[2]["m_price"])
        self.assertIn("Price", items[1]["reason"])
        self.assertIn("at most 500 EUR", items[1]["reason"])
        self.assertIn("Not verified", items[2]["reason"])
        self.assertIn("https://example.com/grinders", items[0]["sourceLinks"])
        self.assertEqual(snap["date"], "2026-01-10")
        blob = json.dumps([cat, items]).lower()
        for word in ("provider", "search", "calls", "api", "payment"):
            self.assertNotIn(word, blob)

    def test_default_noun(self):
        data = grinders()
        del data["noun"]
        cat, _, _ = catalogue.shortlist_project(shortlist.build(data))
        self.assertEqual(cat["noun"], {"one": "item", "many": "items"})

    def test_cli_function_writes_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            info = catalogue.build_shortlist(write(tmp, grinders()), out)
            for name in ("catalogue/catalogue.json", "catalogue/items.json", "catalogue/snapshot.json", "catalogue.html"):
                self.assertTrue((out / name).is_file(), name)
            self.assertEqual(info["items"], 3)
            self.assertGreater(info["html_bytes"], 10000)


class Dek(unittest.TestCase):
    def test_multi_paragraph_dek(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "p"
            project.mkdir()
            (project / "catalogue.json").write_text(json.dumps(
                {"title": {"lead": "T"}, "dek": "First **bold** <b>.\n\nSecond.\n\n\nThird."}), encoding="utf-8")
            (project / "items.json").write_text(json.dumps([{"id": "x", "name": "X"}]), encoding="utf-8")
            (project / "snapshot.json").write_text(json.dumps({"date": "2026-01-10"}), encoding="utf-8")
            catalogue.build(project, Path(tmp) / "o.html")
            page = (Path(tmp) / "o.html").read_text(encoding="utf-8")
            self.assertIn('<div class="dek"><p>First <b>bold</b> &lt;b&gt;.</p><p>Second.</p><p>Third.</p></div>', page)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def project(tmp, schema=None, items=None, manifest=None):
    root = Path(tmp) / "p"
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "catalogue.json").write_text(json.dumps({"title": {"lead": "T"}, **(schema or {})}), encoding="utf-8")
    (root / "items.json").write_text(json.dumps(items or [{"id": "x", "name": "X"}]), encoding="utf-8")
    (root / "snapshot.json").write_text(json.dumps({"date": "2026-01-10"}), encoding="utf-8")
    if manifest is not None:
        (root / "assets" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


def built(tmp, root):
    catalogue.build(root, Path(tmp) / "o.html")
    return (Path(tmp) / "o.html").read_text(encoding="utf-8")


class Hardening(unittest.TestCase):
    def test_calendar_dates(self):
        schema = {"date": {"field": "due"}, "verification": {"checked": "reviewed"}}
        with tempfile.TemporaryDirectory() as tmp:
            for field in ("due", "reviewed"):
                for value in ("2026-02-31", "2025-02-29", "2026-13-01", "20260201",
                              "2024-02-29T00:00:00", "2024-02-29\n", [], {}, 0, False, 20260101):
                    with self.subTest(field=field, value=value):
                        root = project(tmp, schema, [{"id": "x", "name": "X", field: value}])
                        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                            built(tmp, root)
                for value in ("2024-02-29", "", None):
                    with self.subTest(field=field, value=value):
                        root = project(tmp, schema, [{"id": "x", "name": "X", field: value}])
                        self.assertTrue(built(tmp, root))

    def test_snapshot_date_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            for record in (None, [], {}, {"date": "2026-02-31"}, {"date": 20260201},
                           {"date": ""}, {"date": False}, {"date": None}):
                with self.subTest(record=record):
                    (root / "snapshot.json").write_text(json.dumps(record), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "snapshot.*YYYY-MM-DD"):
                        built(tmp, root)

    def test_local_path_cannot_embed_files_outside_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "secret.png"
            secret.write_bytes(PNG + b"SECRET")
            root = project(tmp, manifest=[{"id": "x", "local_path": "../secret.png"}])
            (root / "assets" / "link.png").symlink_to(secret)
            (root / "assets" / "notes.png").write_bytes(b"not an image SECRET")
            (root / "assets" / "ok.png").write_bytes(PNG)
            for path in ("../secret.png", str(secret), "/etc/hosts", "assets/link.png", "assets/notes.png", "assets/../../secret.png"):
                (root / "assets" / "manifest.json").write_text(json.dumps([{"id": "x", "local_path": path}]), encoding="utf-8")
                page = built(tmp, root)
                self.assertNotIn("data:", page, path)
                self.assertNotIn(__import__("base64").b64encode(PNG + b"SECRET").decode()[:20], page, path)
            (root / "assets" / "manifest.json").write_text(json.dumps([{"id": "x", "local_path": "assets/ok.png"}]), encoding="utf-8")
            self.assertIn("data:image/png;base64,", built(tmp, root))

    def test_preview_name_from_item_id_cannot_traverse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, items=[{"id": "../../x", "name": "X"}], manifest=[])
            (root / "x.webp").write_bytes(b"RIFF\0\0\0\0WEBP" + b"S" * 8)
            self.assertNotIn("data:", built(tmp, root))

    def test_title_lead_cannot_inject_item_markup(self):
        with tempfile.TemporaryDirectory() as tmp:
            for lead in ("__ITEM_DATA__", "__SCHEMA__ {{s:close}}"):
                root = project(tmp, schema={"title": {"lead": lead}}, items=[{"id": "x", "name": "</script><img src=x onerror=alert(1)>"}])
                page = built(tmp, root)
                self.assertNotIn("</script><img", page)
                self.assertIn(f'<h1 id="page-title">{lead}</h1>', page)
                self.assertEqual(page.count('id="page-title"'), 1)
                self.assertNotIn("<img", page.split("<script")[0])

    def test_shortlist_display_strings_are_exact(self):
        data = grinders()
        data["ledger"]["claims"][0]["statement"] = "Alpha costs 2.001 EUR"
        data["candidates"][0]["observations"]["price"]["value"] = 2.001
        data["criteria"][0]["max"] = 2
        sl = shortlist.build(data)
        cat, items, _ = catalogue.shortlist_project(sl)
        alpha = next(i for i in items if i["id"] == "alpha")
        self.assertEqual(alpha["m_price"], 2.001)
        self.assertEqual(alpha["d_price"], "2.001")
        self.assertEqual(alpha["m_burr"], 64)
        self.assertEqual(alpha["d_burr"], "64")
        self.assertEqual(next(m for m in cat["measures"] if m["key"] == "m_price")["display"], "d_price")
        gamma = next(i for i in items if i["id"] == "gamma")
        self.assertIsNone(gamma["d_price"])
        with tempfile.TemporaryDirectory() as tmp:
            page = built_page = None
            catalogue.build_shortlist(write(tmp, data), Path(tmp) / "out")
            page = (Path(tmp) / "out" / "catalogue.html").read_text(encoding="utf-8")
            self.assertIn("typeof c[m.display]==='string'", page)
            self.assertIn('"d_price":"2.001"', page)


class LedgerProjection(unittest.TestCase):
    def setUp(self):
        self.book = grinders()["ledger"]

    def test_order_and_copy(self):
        rows = catalogue.project_ledger(self.book, {"order": ["b-burr", "a-price", "b-price", "a-burr"],
                                                    "copy": {"a-price": {"short": "Cheap"}}})
        self.assertEqual([r["claimId"] for r in rows][:2], ["b-burr", "a-price"])
        self.assertEqual(rows[1]["short"], "Cheap")
        self.assertEqual(rows[0]["id"], "b_burr")

    def test_rejects_bad_editorial_order(self):
        for editorial in ({"order": ["a-price"]},
                          {"order": ["a-price", "a-price", "b-price", "a-burr"]},
                          {"order": ["a-price", "b-price", "a-burr", "nope"]},
                          {"copy": {"nope": {}}}):
            with self.assertRaises(ValueError, msg=editorial):
                catalogue.project_ledger(self.book, editorial)

    def test_rejects_invalid_ledger(self):
        self.book["claims"][0]["evidence"] = []
        with self.assertRaises(ValueError):
            catalogue.project_ledger(self.book, {})

    def test_build_ledger_writes_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "ledger.json").write_text(json.dumps(self.book), encoding="utf-8")
            (tmp / "editorial.json").write_text("{}", encoding="utf-8")
            project = tmp / "proj"
            project.mkdir()
            (project / "catalogue.json").write_text(json.dumps({"title": {"lead": "Review"}}), encoding="utf-8")
            (project / "snapshot.json").write_text(json.dumps({"date": "2026-01-10"}), encoding="utf-8")
            catalogue.build_ledger(tmp / "ledger.json", tmp / "editorial.json", project, tmp / "o.html")
            self.assertEqual(len(json.loads((project / "items.json").read_text())), 4)
            self.assertTrue((tmp / "o.html").is_file())


if __name__ == "__main__":
    unittest.main()
