import argparse
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from agentic_research import cli, diff, ledger, runs  # noqa: E402
from agentic_research.urls import check_url  # noqa: E402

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

    def test_run_id_gaps_and_busy_staging(self):
        prefix = self.run.name[:-2]
        self.run.rename(self.run.parent / (prefix + "02"))
        busy = self.run.parent / ("." + prefix + "03.partial")
        busy.mkdir()
        (busy / "marker").write_text("another import")
        new = Path(run_cmd("import", FIX / "report.md", "--vault", self.vault).strip())
        self.assertEqual(new.name, prefix + "04")
        self.assertEqual((busy / "marker").read_text(), "another import")

    def test_concurrent_imports(self):
        import subprocess
        cli = Path(__file__).resolve().parents[1] / "lib" / "ar.py"
        cmd = [sys.executable, "-B", str(cli), "run", "import", str(FIX / "report.md"),
               "--vault", str(self.vault)]
        workers = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                   for _ in range(4)]
        results = [worker.communicate(timeout=30) for worker in workers]
        paths = {Path(out.strip()) for out, _ in results}
        self.assertEqual([w.returncode for w in workers], [0] * 4, results)
        self.assertEqual(len(paths), 4)
        for path in paths:
            self.assertIn("run_id: " + path.name, (path / "run.md").read_text())

    def test_import_retries_late_collision(self):
        update = runs.update_status
        collision = self.run.parent / (self.run.name[:-2] + "02")

        def compete(path):
            update(path)
            if not collision.exists():
                collision.mkdir()
                (collision / "owner").write_text("another writer")

        with mock.patch.object(runs, "update_status", side_effect=compete):
            new = Path(run_cmd("import", FIX / "report.md", "--vault", self.vault).strip())
        self.assertTrue(new.name.endswith("-03"))
        self.assertEqual((collision / "owner").read_text(), "another writer")

    def test_atomic_writes_preserve_mode_and_table_boundaries(self):
        path = self.run / "claims.md"
        path.chmod(0o600)
        run_cmd("judge", self.run, "O-001", "partial", "--by", "agent:a",
                "--note", "first\rsecond\u2028third\u2029fourth")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.occs()[0]["Note"], "first second third fourth")
        self.assertEqual(len(self.occs()), 6)

    def test_interrupted_json_writes_preserve_previous_artifacts(self):
        run_cmd("locate", self.run)
        ledger_path = self.tmp / "ledger.json"
        run_cmd("to-ledger", self.run, ledger_path)
        replace = Path.replace
        for path in (self.run / "source-adequacy.json", self.run / "quote-checks.json", ledger_path):
            previous = path.read_bytes()

            def interrupted(staged, dest):
                if dest.resolve() == path.resolve():
                    raise OSError("interrupted")
                return replace(staged, dest)

            with mock.patch.object(Path, "replace", interrupted), self.assertRaisesRegex(OSError, "interrupted"):
                if path == ledger_path:
                    run_cmd("to-ledger", self.run, path, "--question", "changed")
                else:
                    run_cmd("locate", self.run)
            self.assertEqual(path.read_bytes(), previous)

    def test_failed_import_cleans_only_own_stage(self):
        other = self.run.parent / ("." + self.run.name[:-2] + "02.partial")
        other.mkdir()
        with self.assertRaises(FileNotFoundError):
            run_cmd("import", self.tmp / "absent", "--vault", self.vault)
        self.assertEqual(set(self.run.parent.iterdir()), {self.run, other})

    def test_interrupted_table_and_status_writes(self):
        for filename, operation in (
            ("claims.md", lambda: runs.write_table(self.run / "claims.md", "claims", runs.CLM_COLS, [])),
            ("run.md", lambda: runs.update_status(self.run)),
        ):
            path = self.run / filename
            original = path.read_bytes()
            with mock.patch.object(Path, "replace", side_effect=OSError("interrupted")):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    operation()
            self.assertEqual(path.read_bytes(), original)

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

    def test_disputed_quote_requires_documented_support(self):
        self.fetch()
        run_cmd("locate", self.run)
        for oid, status in (("O-004", "quote-missing"), ("O-002", "quote-weak")):
            for note, expected in (("ok", "unverified"), ("Locator:", "unverified"),
                                   ("Locator: Chapter III, paragraph 4", "supported"),
                                   ("Rationale: Data table confirms the underlying claim", "supported")):
                run_cmd("judge", self.run, oid, "supports", "--by", "human:test", "--note", note)
                before = self.occs()
                data = runs.build_ledger(self.run)
                claim = next(c for c in data["claims"] if c["id"].endswith(oid))
                self.assertEqual(claim["status"], expected)
                self.assertIn(status, claim["note"])
                self.assertEqual(claim["reviewed_by"], "human:test")
                self.assertEqual(before, self.occs())
                self.assertFalse(any("excerpt" in e for e in claim["evidence"]))
                data["decision_claim_ids"] = [claim["id"]]
                if expected == "unverified":
                    with self.assertRaises(ValueError):
                        ledger.validate(data)
                else:
                    ledger.validate(data)

    def test_agent_cannot_silently_support_wrong_or_unchecked_quote(self):
        self.fetch()
        run_cmd("judge", self.run, "O-001", "supports", "--by", "agent:test",
                "--note", "Rationale: A different passage supports it")
        rows = self.occs()
        for status in ("not-checked", "quote-elsewhere", "quote-missing"):
            rows[0]["Quote check"] = status
            runs.write_table(self.run / "claims.md", "claims", runs.CLM_COLS, rows)
            claim = runs.build_ledger(self.run)["claims"][0]
            self.assertEqual(claim["status"], "unverified")
            self.assertIn(status, claim["note"])
            self.assertEqual(self.occs()[0]["Verdict"], "supports")

    def test_documented_single_verdict_exports(self):
        guide = Path(__file__).resolve().parents[1] / "skills/verify-report/SKILL.md"
        text = guide.read_text(encoding="utf-8").split("### How judgments appear in the ledger", 1)[1]
        text = text.split("\n##", 1)[0]
        rows = re.findall(r"^\| `([-a-z]+)` \| `([a-z]+)` \| (Yes|No) \|", text, re.M)
        self.assertCountEqual([v for v, _, _ in rows], [*runs.VERDICTS, "unjudged"])
        self.fetch()
        run_cmd("locate", self.run)
        for verdict, status, evidence in sorted(rows, key=lambda row: row[0] != "unjudged"):
            with self.subTest(verdict=verdict):
                if verdict != "unjudged":
                    run_cmd("judge", self.run, "O-001", verdict, "--by", "agent:test")
                data = runs.build_ledger(self.run)
                self.assertEqual(data["decision_claim_ids"], [])
                claim = next(c for c in data["claims"] if c["id"].endswith("-O-001"))
                self.assertEqual(claim["status"], status)
                self.assertEqual(len(claim["evidence"]), 1 if evidence == "Yes" else 0)
                if verdict == "contradicts":
                    self.assertEqual(claim["evidence"][0]["position"], "contradicts")
                if verdict in ("not-found", "off-topic"):
                    reason = "does not contain" if verdict == "not-found" else "off topic"
                    self.assertIn(reason, claim["note"])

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

    def test_conflict_retains_each_review_in_either_order(self):
        self.fetch()
        runs.fetch_run(str(self.run), 20, fetcher=lambda u, o: Path(o).write_text("opposing evidence"), pace=0)
        run_cmd("locate", self.run)
        run_cmd("judge", self.run, "O-001", "supports", "--by", "human:a", "--note", "first")
        run_cmd("judge", self.run, "O-005", "contradicts", "--by", "agent:b", "--note", "second")

        def merged():
            return next(c for c in runs.build_ledger(self.run)["claims"] if c["status"] == "conflicting")

        claim = merged()
        self.assertNotIn("reviewed_by", claim)
        self.assertEqual([(e["position"], e["reviewed_by"], e["note"]) for e in claim["evidence"]],
                         [("supports", "human:a", "first"), ("contradicts", "agent:b", "second")])
        runs.write_table(self.run / "claims.md", "claims", runs.CLM_COLS, self.occs()[::-1])
        self.assertEqual(merged(), claim)
        run_cmd("judge", self.run, "O-005", "contradicts", "--by", "agent:c", "--note", "updated")
        book = runs.build_ledger(self.run)
        delta = diff.compare(dict(book, claims=[claim]), dict(book, claims=[merged()]))
        self.assertEqual([item["kind"] for item in delta["changes"]], ["evidence"])
        for field, value in (("reviewed_by", "unknown"), ("note", " ")):
            invalid = merged()
            invalid["evidence"][0][field] = value
            with self.assertRaises(ValueError):
                ledger.validate(dict(book, claims=[invalid]))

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
        self.assertNotIn("reviewed_by", lone["evidence"][0])

    def test_cli_registers_run(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["run", "status", str(self.run)]), 0)
        self.assertIn("Occurrences: 6", out.getvalue())


def openai_report(model="m", url="https://example.com/a"):
    text = "Hello world. The claim is here."
    return json.dumps({"model": model, "output": [{"type": "message", "content": [{"text": text, "annotations": [
        {"type": "url_citation", "url": url, "start_index": 13, "end_index": 30, "title": "t"}]}]}]})


class Hardening(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.vault = self.tmp / "vault"
        self.vault.mkdir()

    def import_text(self, text, *extra, adapter="markdown"):
        src = self.tmp / ("r.json" if adapter == "openai-json" else "r.md")
        src.write_text(text, encoding="utf-8")
        return Path(run_cmd("import", src, "--vault", self.vault, "--adapter", adapter, *extra).strip())

    def test_frontmatter_values_cannot_inject_keys(self):
        evil = 'x"\nstatus: stable\n#'
        for adapter, text, extra in (("markdown", "A claim ([s](https://example.com/a)).\n", ("--model", evil, "--provider", evil, "--title", evil)),
                                     ("openai-json", openai_report(model=evil), ())):
            run = self.import_text(text, *extra, adapter=adapter)
            head = (run / "run.md").read_text(encoding="utf-8").split("\n---\n")[0]
            keys = [line.split(":")[0] for line in head.splitlines() if line and not line.startswith(" ") and ":" in line]
            self.assertEqual(keys.count("status"), 1, adapter)
            self.assertIn("status: draft", head)
            self.assertEqual(json.loads(re.search(r"^model: (.*)$", head, re.M).group(1)), evil.replace("\n", " "))
            shutil.rmtree(run)

    def gemini_run(self):
        """Prose quotations as Gemini and ChatGPT write them: no #:~:text= fragments, bare URLs in parentheses."""
        run = self.import_text((FIX / "gemini" / "report.md").read_text())
        return run, runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)

    def test_prose_quotation_becomes_the_checked_quote(self):
        _, occs = self.gemini_run()
        quotes = [o["Quote"] for o in occs]
        self.assertIn("A citation can point at a real, relevant, respectable source and still misrepresent what that source says", quotes)
        self.assertIn("whoever signs a document owns every line of it, and checking sources against the originals is the work, not a finishing touch", quotes)
        self.assertIn("some errors, not all", quotes)
        for o in occs:
            self.assertEqual(o["Quote check"], "not-checked" if o["Quote"] else "no-quote", o["ID"])

    def test_quote_goes_only_to_the_citation_that_follows_it(self):
        _, occs = self.gemini_run()
        by_quote = {o["Quote"]: o["Cites"] for o in occs if o["Quote"]}
        cits = {c["ID"]: c["URL"] for c in self.cits_of(self.gemini_run()[0])}
        self.assertTrue(cits[by_quote["A citation can point at a real, relevant, respectable source and still misrepresent what that source says"]].startswith("https://cohorte."))
        self.assertTrue(cits[by_quote["some errors, not all"]].startswith("https://reply."))
        unquoted = [o for o in occs if "A$97,587" in o["Claim"]]
        self.assertEqual([o["Quote"] for o in unquoted], [""])  # no quote borrowed from a neighbouring sentence

    def test_bare_url_and_marker_for_one_source_count_once(self):
        _, occs = self.gemini_run()
        push = [o for o in occs if o["Claim"].startswith("Push:")]
        self.assertEqual(len(push), 2)  # cohorte and reply: bare URL + [n] marker are one occurrence each
        self.assertNotIn("https://", push[0]["Claim"])

    def test_claim_is_the_sentence_not_the_paragraph(self):
        _, occs = self.gemini_run()
        claims = {o["Claim"] for o in occs if o["Line"] == "7"}
        self.assertEqual(claims, {"The department repaid the final instalment of A$97,587.",
                                  'The firm\'s review corrected "some errors, not all" in the report.',
                                  "Usage studies exclude coding sessions."})

    def test_table_row_claim_is_its_cell(self):
        _, occs = self.gemini_run()
        tow = [o for o in occs if "Tow" in o["Claim"]]
        self.assertEqual([o["Claim"] for o in tow], ["ChatGPT Deep Research: 67% ChatGPT Search error rate (Tow); polished prose breeds over-trust."])
        perp = [o for o in occs if "fully support" in o["Claim"]]
        self.assertEqual(len(perp), 1)
        self.assertEqual(perp[0]["Claim"], 'Perplexity: "cites a page that does not fully support its sentence"')
        self.assertEqual(perp[0]["Quote"], "cites a page that does not fully support its sentence")
        self.assertFalse(any(o["Claim"].startswith("|") or "---" in o["Claim"] for o in occs))

    def test_long_claim_is_cut_visibly_and_keeps_its_quote(self):
        q = "x" * 30
        run = self.import_text(("word " * 120) + f'"{q}" ([s](https://example.com/a)).\n')
        o = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)[0]
        self.assertTrue(o["Claim"].endswith("…"))
        self.assertLessEqual(len(o["Claim"]), 401)
        self.assertEqual(o["Quote"], q)

    def test_short_quoted_term_is_not_a_quote(self):
        run = self.import_text('The status is "pending" here ([s](https://example.com/a)).\n')
        o = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)[0]
        self.assertEqual(o["Quote"], "")

    def test_misquoted_prose_is_reported_missing_after_fetch(self):
        run, _ = self.gemini_run()
        pages = {"cohorte.": "cohorte-page.md", "reply.": "deloitte-page.md"}

        def fetcher(url, out):
            for key, name in pages.items():
                if key in url:
                    Path(out).write_text((FIX / "gemini" / name).read_text(), encoding="utf-8")
                    return True
            return False
        runs.fetch_run(str(run), 20, fetcher=fetcher, pace=0)
        run_cmd("locate", run)
        checks = {o["Quote"]: o["Quote check"] for o in runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS) if o["Quote"]}
        self.assertEqual(checks["whoever signs a document owns every line of it, and checking sources against the originals is the work, not a finishing touch"], "quote-missing")
        self.assertEqual(checks["A citation can point at a real, relevant, respectable source and still misrepresent what that source says"], "quote-located")
        self.assertEqual(checks["some errors, not all"], "quote-located")

    def review_page(self, run):
        out = self.tmp / "review.html"
        run_cmd("report", run, out)
        page = out.read_text(encoding="utf-8")
        items = json.loads(re.search(r'<script[^>]*id="item-data"[^>]*>(.*?)</script>', page, re.S).group(1).replace("<\\/", "</"))
        return page, items

    def test_run_report_lists_every_occurrence_failures_first(self):
        run, _ = self.gemini_run()
        pages = {"reply.": "deloitte-page.md"}

        def fetcher(url, out):
            if "reply." in url:
                Path(out).write_text("The firm's review corrected some errors, not all.", encoding="utf-8")
                return True
            return False
        runs.fetch_run(str(run), 20, fetcher=fetcher, pace=0)
        run_cmd("locate", run)
        page, items = self.review_page(run)
        self.assertEqual(len(items), len(self.occs_of(run)))
        first = min(items, key=lambda i: (i["severity"], i["position"]))
        self.assertEqual(first["status"], ["quote-missing"])  # the "whoever signs" quote is not on the fetched page
        self.assertIn("whoever signs", first["quote"])
        statuses = {s for i in items for s in i["status"]}
        self.assertTrue({"quote-missing", "quote-located", "unreachable", "no-quote"} <= statuses, statuses)
        self.assertIn('"defaultSort":"severity"', page)
        self.assertIn("1 quote not found", page)
        self.assertIn("not that the page supports the claim", page)
        self.assertIn('"url":"titleUrl"', page)  # card titles are text, not links to the source
        self.assertTrue(all(i["evidence"] and "—" not in i["evidence"] for i in items))

    def test_run_report_survives_unsafe_urls(self):
        run = self.import_text('Plain http "a quotation long enough to check" ([s](http://example.com/a)).\n')
        _, items = self.review_page(run)
        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0]["url"])
        self.assertEqual(items[0]["status"], ["not-checked"])

    def occs_of(self, run):
        return runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)

    def cits_of(self, run):
        return runs.parse_table((run / "citations.md").read_text(), "citations", runs.CIT_COLS)

    def test_markdown_link_label_survives_as_claim(self):
        run = self.import_text("[There are 30 items](https://example.com/x)\n\nAlso ([cite](https://example.com/y)).\n")
        claims = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
        self.assertEqual(claims[0]["Claim"], "There are 30 items")
        self.assertEqual(claims[1]["Claim"], "Also.")

    def test_parenthesised_url_is_encoded_and_exports(self):
        url = "https://en.wikipedia.org/wiki/Python_(programming_language)"
        run = self.import_text(f"Python is a language ([wiki]({url})). Spaces too ([b](https://example.com/a b)).\n"
                               f"Another line ([wiki]({url})).\n")
        cits = runs.parse_table((run / "citations.md").read_text(), "citations", runs.CIT_COLS)
        self.assertEqual(cits[0]["URL"], "https://en.wikipedia.org/wiki/Python_%28programming_language%29")
        self.assertIsNone(check_url(cits[0]["URL"]))
        runs.fetch_run(str(run), 20, fetcher=fake_fetcher, pace=0)
        run_cmd("judge", run, "O-001", "supports", "--by", "human:t")
        out = self.tmp / "l.json"
        run_cmd("to-ledger", run, out)
        data = json.loads(out.read_text())
        self.assertIn(cits[0]["URL"], [s["url"] for s in data["sources"]])

    def test_rejected_non_web_uri_is_removed_from_free_text(self):
        run = self.import_text("One ([a](https://example.com/a)).\nTwo ([b](https://example.com/b)).\n")
        path = run / "citations.md"
        original = path.read_text()
        for uri in ("mailto:a@example.com?body=PRIVATE", "//user:PRIVATE@example.com/a"):
            path.write_text(original.replace("https://example.com/a", uri))
            run_cmd("judge", run, "O-001", "off-topic", "--by", "agent:test", "--note", uri)
            data = runs.build_ledger(run, "Check " + uri)
            self.assertNotIn("PRIVATE", json.dumps(data))
            self.assertIn("PRIVATE", path.read_text())

    def test_rejected_link_stays_local(self):
        run = self.import_text("One ([a](https://example.com/a)).\nTwo ([b](https://example.com/b)).\n")
        path = run / "citations.md"
        url = "https://user:PRIVATE@example.com/a?token=LOCAL"
        path.write_text(path.read_text().replace("https://example.com/a", url))
        run_cmd("judge", run, "O-001", "off-topic", "--by", "agent:test", "--note", "Skip " + url)
        out = self.tmp / "redacted.json"
        run_cmd("to-ledger", run, out, "--question", "Is " + url + " relevant?")
        data = json.loads(out.read_text())
        self.assertEqual([s["id"] for s in data["sources"]], ["C-002"])
        self.assertIn(url, path.read_text())
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertNotIn("token=LOCAL", json.dumps(data))
        self.assertIn("C-001", data["claims"][0]["note"])
        self.assertIn("no user info", data["claims"][0]["note"])

    def test_duplicate_citation_ids_cannot_override_rejection(self):
        run = self.import_text("One ([a](https://example.com/a)).\nTwo ([b](https://example.com/b)).\n")
        path = run / "citations.md"
        path.write_text(path.read_text().replace("C-002", "C-001"))
        with self.assertRaisesRegex(ValueError, "duplicate citation ID"):
            runs.build_ledger(run)

    def test_one_rejected_url_does_not_abort_export(self):
        run = self.import_text("One ([a](https://example.com/a)).\nTwo ([b](https://example.com/b)).\n")
        path = run / "citations.md"
        path.write_text(path.read_text().replace("https://example.com/a", "ftp://example.com/a"), encoding="utf-8")
        runs.fetch_run(str(run), 20, fetcher=fake_fetcher, pace=0)
        run_cmd("judge", run, "O-002", "supports", "--by", "human:t")
        out = self.tmp / "l.json"
        run_cmd("to-ledger", run, out)
        data = json.loads(out.read_text())
        ledger.validate(data)
        self.assertEqual([s["id"] for s in data["sources"]], ["C-002"])
        claims = {c["id"].rsplit("-", 2)[-2] + "-" + c["id"].rsplit("-", 1)[-1]: c for c in data["claims"]}
        self.assertEqual(claims["O-001"]["status"], "unverified")
        self.assertNotIn("ftp://example.com/a", json.dumps(data))
        self.assertIn("C-001", claims["O-001"]["note"])
        self.assertEqual(claims["O-002"]["status"], "supported")

    def test_invalid_url_never_reaches_fetcher_or_subprocess(self):
        run = self.import_text(openai_report(url="--help"), adapter="openai-json")
        seen = []
        runs.fetch_run(str(run), 20, fetcher=lambda u, o: seen.append(u) or True, pace=0)
        self.assertEqual(seen, [])
        row = runs.parse_table((run / "citations.md").read_text(), "citations", runs.CIT_COLS)[0]
        self.assertEqual(row["Status"], "retrieval-failed")
        self.assertIn("not fetched", row["Retrieved"])
        with mock.patch.object(runs.subprocess, "run") as sub:
            sub.return_value.returncode = 0
            runs.firecrawl_cli_fetch("https://example.com/a", "out.md")
        argv = sub.call_args[0][0]
        self.assertEqual(argv[-2:], ["--", "https://example.com/a"])


if __name__ == "__main__":
    unittest.main()
