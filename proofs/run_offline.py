#!/usr/bin/env python3
"""Offline proofs: rebuild every example through the real `ar` CLI in a fresh temp
folder, with no network, and write proofs/offline.md with each command and outcome.

Expected failures (guards that must refuse) are part of the proof.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent / "agentic-research"
AR = PLUGIN / "scripts" / "ar"


def snapshot(root):
    """Compare final directory membership and bytes, including hidden outputs."""
    entries = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            value = ("link", os.readlink(path))
        elif path.is_dir():
            value = ("directory",)
        else:
            value = ("file", path.read_bytes())
        entries[path.relative_to(root)] = value
    return entries


def main():
    rows, failures = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(PLUGIN / "examples", work / "examples")
        shutil.copytree(PLUGIN / "tests" / "fixtures" / "runs", work / "fixture")
        shutil.copy(PLUGIN / "examples/doi-reconciliation/doi-reconciliation.json", work / "doi.json")
        ev = work / "examples/citation-review/evidence-review"
        sl = "examples/search-api-shortlist/shortlist.json"

        def step(label, args, contains=None, refusal=None):
            nonlocal failures
            before = snapshot(work) if refusal else None
            res = subprocess.run([str(AR), *args], cwd=work, capture_output=True, text=True,
                                 env={"PATH": "/usr/bin:/bin", "HOME": tmp})  # no firecrawl, no keys
            out = (res.stdout + "\n" + res.stderr).strip().replace("/private" + str(work), ".").replace(str(work), ".")
            if refusal:
                unchanged = snapshot(work) == before
                ok = res.returncode == 1 and refusal in out.splitlines() and unchanged
            else:
                ok = res.returncode == 0 and (contains is None or contains in out)
            failures += not ok
            first = next((ln for ln in out.splitlines() if ln.strip()), "")
            if refusal:
                first = refusal if refusal in out.splitlines() else "Expected refusal missing"
                if not unchanged:
                    first += " (workspace changed)"
            rows.append((label, ("ar " + " ".join(args)).replace(str(work), "."), "pass" if ok else f"FAIL (exit {res.returncode})", first[:110]))
            return out

        step("Ledger: DOI worked case", ["check", "doi.json"], contains="structure is valid")
        step("Ledger: citation-review pilot", ["check", "examples/citation-review/evidence.json"], contains="structure is valid")
        step("Ledger: search-API pilot", ["check", "examples/search-api-shortlist/evidence.json"], contains="structure is valid")
        step("Gate: search-API pilot", ["gate", sl], contains="excluded  Firecrawl")
        step("Report: Swiss", ["report", sl, "swiss.html", "--style", "swiss"])
        step("Report: Tufte", ["report", sl, "tufte.html", "--style", "tufte"])
        step("Report: executive summary", ["report", sl, "summary.html", "--style", "summary"])
        for name in ("ai-adoption-europe", "electricity-prices-europe", "co2-observation"):
            step(f"Ledger: {name}", ["check", f"examples/{name}/evidence.json"], contains="structure is valid")
            step(f"Report with charts: {name}", ["report", f"examples/{name}/findings.json", f"{name}.html"])
        step("Staged report", ["stage", "examples/electricity-prices-europe/staged.html",
                               "examples/electricity-prices-europe/findings.json", "staged.html"])
        step("Catalogue: shortlist", ["catalogue", "shortlist", sl, "cat"])
        step("Catalogue: claims from ledger", ["catalogue", "ledger", "examples/citation-review/evidence.json",
                                               str(ev / "editorial.json"), str(ev), "claims.html"])
        step("Vault: shortlist notes + audit", ["vault", "shortlist", sl, "vault-out"])
        step("Vault: refuses to overwrite", ["vault", "shortlist", sl, "vault-out"],
             refusal="ar vault: vault-out already exists; choose a new directory")
        step("Vault: init for imported runs", ["vault", "init", "v", "--title", "Proof vault"])
        step("Run: import Deep Research report", ["run", "import", "fixture/report.md", "--vault", "v",
                                                  "--provider", "fixture", "--surface", "markdown", "--title", "Proof run"])
        runs = sorted((work / "v" / "research-runs").iterdir())
        run = str(runs[0].relative_to(work))
        step("Run: fetch without Firecrawl refuses", ["run", "fetch", run],
             refusal="ar run: no fetcher: install the firecrawl CLI or set FIRECRAWL_API_KEY")
        step("Run: judge rejects unattributed verdict", ["run", "judge", run, "O-001", "supports", "--by", "claude"],
             refusal="ar run: --by must be agent:<id> or human:<id>")
        step("Run: unjudged run exports a valid ledger", ["run", "to-ledger", run, "run-ledger.json"])
        step("Run: exported ledger checks", ["check", "run-ledger.json"], contains="structure is valid")
        step("Claims: skeleton from uncited report", ["claims", "examples/citation-review/report.md", "claims.json",
                                                      "--question", "What does the pilot report claim?"])
        step("Claims: skeleton checks", ["check", "claims.json"], contains="structure is valid")
        step("Authority: classify pilot sources", ["authority", "examples/citation-review/evidence.json"])
        step("Diff: identical ledgers", ["diff", "examples/search-api-shortlist/evidence.json",
                                         "examples/search-api-shortlist/evidence.json"], contains='"decision_affected": false')
        sizes = {p: (work / p).stat().st_size for p in ("swiss.html", "tufte.html", "cat/catalogue.html", "claims.html")}
        notes = sum(1 for _ in (work / "vault-out").rglob("*.md"))

    lines = ["# Offline proofs", "",
             f"Every example rebuilt through `scripts/ar` in a fresh temporary folder with `PATH=/usr/bin:/bin` and no API keys. "
             f"{len(rows) - failures} of {len(rows)} steps behaved as expected. Refusals marked below are expected guards.", "",
             "| Step | Command | Result | First line of output |", "|---|---|---|---|"]
    for label, cmd, result, first in rows:
        lines.append(f"| {label} | `{cmd}` | {result} | {first.replace('|', '/')} |")
    lines += ["", "Outputs: " + ", ".join(f"{k} {v:,} bytes" for k, v in sizes.items()) + f"; vault {notes} notes.",
              "", "Regenerate with `python3 proofs/run_offline.py`. The unit suite (`python3 -m unittest discover -s tests` "
              "in `agentic-research/`) covers the same rules in isolation."]
    (HERE / "offline.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
