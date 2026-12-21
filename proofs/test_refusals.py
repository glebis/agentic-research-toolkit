"""Fault injection against the offline proof runner, with isolated report output."""
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import run_offline
else:
    import run_offline


class Refusals(unittest.TestCase):
    def check_fault(self, mutate):
        run = subprocess.run
        injected = []

        def intercept(cmd, **kwargs):
            result = run(cmd, **kwargs)
            if result.returncode == 1:
                injected.append(cmd[1])
                if mutate:
                    # Even a hidden file with the expected refusal message must fail.
                    (Path(kwargs["cwd"]) / (".unexpected-" + str(len(injected)))).write_bytes(b"changed")
                else:
                    result.stdout = ""
                    result.stderr = "unrelated failure"
            return result

        with tempfile.TemporaryDirectory() as tmp, patch.object(run_offline, "HERE", Path(tmp)), \
                patch.object(subprocess, "run", intercept), contextlib.redirect_stdout(io.StringIO()):
            code = run_offline.main()
            report = (Path(tmp) / "offline.md").read_text(encoding="utf-8")
        self.assertEqual(injected, ["vault", "run", "run"])
        self.assertEqual(report.count("| FAIL"), 3)
        reason = "workspace changed" if mutate else "Expected refusal missing"
        self.assertEqual(report.count(reason), 3)
        self.assertEqual(code, 1)

    def test_unrelated_exit_one(self):
        self.check_fault(False)

    def test_mutation_despite_refusal(self):
        self.check_fault(True)


if __name__ == "__main__":
    unittest.main()
