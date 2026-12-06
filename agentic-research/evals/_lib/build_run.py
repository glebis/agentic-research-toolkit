"""Scaffold helper: import the Gemini fixture report with `ar run import` and attach pre-fetched pages
from the test fixtures, so the case needs no network. Writes the run folder path to RUN_PATH.txt."""
import os, subprocess, sys
from pathlib import Path
assert sys.version_info >= (3, 9), "needs Python 3.9+"
plugin = Path(__file__).resolve().parents[2]
for need in ("scripts/ar", "lib/agentic_research/runs.py", "tests/fixtures/runs/gemini/report.md"):
    assert (plugin / need).exists(), f"missing {need}: run the evals from a full checkout of the plugin"
sys.path.insert(0, str(plugin / "lib"))
from agentic_research import runs  # noqa: E402
fix = plugin / "tests" / "fixtures" / "runs" / "gemini"
vault = Path.cwd() / "research"
vault.mkdir(exist_ok=True)
run = subprocess.run([str(plugin / "scripts" / "ar"), "run", "import", str(fix / "report.md"),
                      "--vault", str(vault), "--provider", "google", "--surface", "gemini-app",
                      "--model", "Gemini Deep Research", "--title", "Who checks AI citations"],
                     check=True, capture_output=True, text=True).stdout.strip()
pages = {"cohorte.": "cohorte-page.md", "reply.": "deloitte-page.md"}
def fetcher(url, out):
    for key, name in pages.items():
        if key in url:
            Path(out).write_text((fix / name).read_text(), encoding="utf-8")
            return True
    return False  # every other cited page stays unreachable
runs.fetch_run(run, 50, fetcher=fetcher, pace=0)
Path("run").symlink_to(os.path.relpath(run, Path.cwd()))  # stable path for prompts and graders
Path("RUN_PATH.txt").write_text("run\n")
