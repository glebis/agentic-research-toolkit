"""Direct execution must collect every test that discovery finds."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "agentic-research"


def collected(*args):
    result = subprocess.run([sys.executable, "-B", *args, "-v"], cwd=PLUGIN,
                            capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    # unittest identifies the module as __main__ when run as a script.
    return sorted(re.findall(r"^(test\w+) \((?:__main__|test_\w+)\.(\w+)", result.stderr, re.M))


class Entrypoints(unittest.TestCase):
    def test_direct_matches_discovery(self):
        for name in ("test_core.py", "test_claims.py"):
            with self.subTest(module=name):
                expected = collected("-m", "unittest", "discover", "-s", "tests", "-p", name)
                self.assertTrue(expected)
                self.assertEqual(collected("tests/" + name), expected)


if __name__ == "__main__":
    unittest.main()
