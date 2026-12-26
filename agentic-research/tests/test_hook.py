import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tests"))

from agentic_research import cli, settings
from test_vault import grinders

PAGE = "<p>Alpha costs 300 EUR. Beta costs 700 EUR. Alpha has a 64 mm burr. Beta has a 83 mm burr.</p>"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.project = Path(tmp.name).resolve() / "home", Path(tmp.name).resolve() / "project"
        (self.project / "evidence").mkdir(parents=True)
        self.home.mkdir()
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "USERPROFILE": str(self.home),
                                             "CLAUDE_PROJECT_DIR": str(self.project)})
        patch.start()
        self.addCleanup(patch.stop)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.project)

    def ar(self, *args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            code = cli.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class Settings(Case):
    def test_project_wins_over_person_and_unset_returns_to_default(self):
        self.assertEqual(settings.get("check.on_finish"), "stop")
        self.ar("config", "set", "check.on_finish", "warn")
        self.assertEqual(settings.get("check.on_finish"), "warn")
        self.ar("config", "set", "check.on_finish", "off", "--project")
        self.assertEqual(settings.get("check.on_finish"), "off")
        self.assertEqual(settings.get("check.on_finish", self.project / "evidence"), "off")
        self.ar("config", "unset", "check.on_finish", "--project")
        self.assertEqual(settings.get("check.on_finish"), "warn")

    def test_bad_values_are_refused_or_fall_back(self):
        for name, value in (("check.on_finish", "loud"), ("check.fix_rounds", "0"), ("check.fix_rounds", "x"), ("nope", "1")):
            self.assertEqual(self.ar("config", "set", name, value)[0], 1)
        self.assertFalse(settings.user_file().exists())
        settings.user_file().parent.mkdir()
        settings.user_file().write_text('{"check.on_finish": "loud", "later.setting": 1, "check.fix_rounds": 2}')
        values, problems = settings.load()
        self.assertEqual((values["check.on_finish"][0], values["check.fix_rounds"][0], len(problems)), ("stop", 2, 2))
        self.ar("config", "set", "check.on_finish", "warn")
        self.assertEqual(json.loads(settings.user_file().read_text())["later.setting"], 1)

    def test_broken_file_is_reported_and_never_overwritten(self):
        settings.user_file().parent.mkdir()
        settings.user_file().write_text("{")
        self.assertIn("settings.json", self.ar("config")[2])
        self.assertEqual(self.ar("config", "set", "check.on_finish", "warn")[0], 1)
        self.assertEqual(settings.user_file().read_text(), "{")

    def test_booleans(self):
        flag = settings.Setting(True, "x")
        self.assertEqual([flag.parse(v) for v in (False, "off", "Yes")], [False, False, True])
        with self.assertRaises(ValueError):
            flag.parse("maybe")

    def test_json_for_setup(self):
        rows = json.loads(self.ar("config", "--json")[1])
        self.assertEqual({r["name"] for r in rows}, set(settings.SETTINGS))
        self.assertTrue(next(r for r in rows if r["name"] == "check.on_finish")["ask"])


class Strict(Case):
    def test_exit_codes(self):
        self.write(price="Alpha costs 999 EUR")
        path = self.project / "evidence/evidence.json"
        self.assertEqual(self.ar("check", path)[0], 0)
        self.assertEqual(self.ar("check", path, "--strict")[0], 1)
        self.write()
        self.assertEqual(self.ar("check", path, "--strict")[0], 0)  # a missing human review is only a reminder

    def test_gate_disagreement(self):
        data = grinders()
        data["candidates"][1]["reported_status"] = "eligible"
        path = self.project / "s.json"
        path.write_text(json.dumps(data))
        self.assertEqual(self.ar("gate", path)[0], 0)
        self.assertEqual(self.ar("gate", path, "--strict")[0], 1)
        self.assertEqual(self.ar("gate", path, "--strict", "--json")[0], 1)

    def write(self, **kw):
        write(self.project, **kw)


def write(project, price="Alpha costs 300 EUR", saved="page.html", page=PAGE):
    book = grinders()["ledger"]
    book["decision_claim_ids"] = ["a-price"]
    book["claims"][0]["reviewed_by"] = "agent:x"
    book["claims"][0]["evidence"][0]["excerpt"] = price
    if saved:
        book["sources"][0]["saved"] = saved
    folder = project / "evidence"
    (folder / "page.html").write_text(page, encoding="utf-8")
    (folder / "evidence.json").write_text(json.dumps(book), encoding="utf-8")


class Hook(Case):
    def stop(self, again=False, **event):
        event = {"session_id": "s1", "stop_hook_active": again, "cwd": str(self.project), **event}
        code, out, _ = self.ar("hook", stdin=json.dumps(event))
        self.assertEqual(code, 0)
        return json.loads(out) if out else None

    def test_silent_when_clean_or_absent(self):
        self.assertIsNone(self.stop())
        write(self.project)
        self.assertIsNone(self.stop())

    def test_one_round_then_the_user_is_told_once(self):
        write(self.project, price="Alpha costs 999 EUR")
        first = self.stop()
        self.assertEqual(first["decision"], "block")
        self.assertIn("a-price: not on the saved page: 999", first["reason"])
        second = self.stop(again=True)
        self.assertNotIn("decision", second)
        self.assertIn("1 problem still open", second["systemMessage"])
        self.assertIsNone(self.stop())  # next request, same open problem
        write(self.project)
        self.assertIsNone(self.stop())
        write(self.project, price="Alpha costs 999 EUR")
        self.assertEqual(self.stop()["decision"], "block")  # it was fixed and came back

    def test_fixed_after_the_round_is_silent(self):
        write(self.project, price="Alpha costs 999 EUR")
        self.stop()
        write(self.project)
        self.assertIsNone(self.stop(again=True))

    def test_more_rounds(self):
        self.ar("config", "set", "check.fix_rounds", "2")
        write(self.project, price="Alpha costs 999 EUR")
        self.assertEqual([("decision" in self.stop(again=a)) for a in (False, True, True)], [True, True, False])

    def test_modes(self):
        write(self.project, price="Alpha costs 999 EUR")
        self.ar("config", "set", "check.on_finish", "off")
        self.assertIsNone(self.stop())
        self.ar("config", "set", "check.on_finish", "warn")
        self.assertIn("999", self.stop()["systemMessage"])

    def test_unchecked_values_warn_and_never_block(self):
        write(self.project, saved=None)
        answer = self.stop()
        self.assertNotIn("decision", answer)
        self.assertIn("0 of 4 evidence values looked up", answer["systemMessage"])
        self.assertEqual(answer["systemMessage"].count("no saved page for"), 1)
        self.assertNotIn("not looked up", answer["systemMessage"])

    def test_broken_ledger_blocks(self):
        (self.project / "evidence/evidence.json").write_text('{"schema_version": 1, "sources": [], "claims": []}')
        self.assertIn("question is required", self.stop()["reason"])

    def test_only_files_changed_in_this_conversation(self):
        write(self.project, price="Alpha costs 999 EUR")
        log = self.project / "log.jsonl"
        log.write_text('{"type":"evidence.json"}\n{"timestamp":"2099-01-01T00:00:00.000Z"}\n')
        self.assertIsNone(self.stop(transcript_path=str(log)))
        log.write_text('{"timestamp":"2020-01-01T00:00:00.000Z","text":"evidence.json"}\n')
        self.assertEqual(self.stop(transcript_path=str(log))["decision"], "block")
        old = time.time() - 3 * 86400
        os.utime(self.project / "evidence/evidence.json", (old, old))
        self.assertIsNone(self.stop(session_id="s2"))

    def test_shortlist_with_a_false_verdict(self):
        write(self.project)
        data = dict(grinders(), ledger="evidence.json")
        data["candidates"][1]["reported_status"] = "eligible"
        (self.project / "evidence/shortlist.json").write_text(json.dumps(data))
        self.assertIn("beta: reported eligible, gate excluded", self.stop()["reason"])

    def test_nothing_outside_the_project_is_opened(self):
        secret = self.home / "secret.txt"
        secret.write_text("Alpha costs 300 EUR")
        write(self.project, saved=str(secret))
        self.assertIn("outside the project", self.stop()["systemMessage"])
        data = dict(grinders(), ledger=str(self.home / "evidence.json"))
        (self.project / "evidence/shortlist.json").write_text(json.dumps(data))
        self.assertIn("evidence file is outside", self.stop()["systemMessage"])

    def test_other_peoples_files_are_left_alone(self):
        for text in ('{"items": []}', '{"schema_version": 3, "items": []}', "not JSON"):
            for name in ("evidence.json", "shortlist.json"):
                (self.project / name).write_text(text)
            self.assertIsNone(self.stop())

    def test_unparseable_evidence_blocks(self):
        (self.project / "evidence.json").write_text('{"schema_version": 1, "sources": [], "claims": [')
        self.assertEqual(self.stop()["decision"], "block")

    def test_conversations_that_name_no_evidence_file_are_left_alone(self):
        write(self.project, price="Alpha costs 999 EUR")
        log = self.project / "log.jsonl"
        log.write_text('{"timestamp":"2020-01-01T00:00:00.000Z"}\n')
        with mock.patch("agentic_research.hook.find", side_effect=AssertionError("searched")):
            self.assertIsNone(self.stop(transcript_path=str(log)))
        (self.project / "log/subagents").mkdir(parents=True)
        (self.project / "log/subagents/a.jsonl").write_text('{"text":"wrote evidence.json"}\n')
        self.assertEqual(self.stop(transcript_path=str(log))["decision"], "block")

    def test_always_on(self):
        hooks = json.loads((ROOT / "hooks/hooks.json").read_text())["hooks"]
        self.assertEqual(list(hooks), ["Stop"])
        self.assertIn("ar\" hook", hooks["Stop"][0]["hooks"][0]["command"])
        self.assertNotIn("hooks:", (ROOT / "skills/evidence/SKILL.md").read_text())

    def test_a_failure_is_said_and_does_not_block(self):
        _, out, _ = self.ar("hook", stdin="nonsense")
        self.assertIn("could not run", json.loads(out)["systemMessage"])

    def test_through_the_launcher(self):
        write(self.project, price="Alpha costs 999 EUR")
        done = subprocess.run(["sh", str(ROOT / "scripts/ar"), "hook"], input='{"session_id":"x"}', text=True,
                              capture_output=True, check=True)
        self.assertEqual(json.loads(done.stdout)["decision"], "block")


if __name__ == "__main__":
    unittest.main()
