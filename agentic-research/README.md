# agentic-research

Evidence-first research for Claude Code: three skills and one stdlib-only CLI.

- **evidence-first-research**: a report plus an evidence ledger; route selection across search APIs, domain APIs, the browser, Deep Research and firsthand accounts.
- **shortlist**: hard-gate elimination with inclusive limits; only supported claims pass or fail a gate, everything else stays pending.
- **verify-report**: Deep Research import, cited-page retrieval through Firecrawl, mechanical quote checks, attributed verdicts, ledger export, claim extraction and refresh diffs.

Run the CLI as `scripts/ar --help` (Python 3.9+, no install). `ar papers`, `ar search`, `ar stats compare`, `ar firsthand search`, `ar history url`, Deep Research API calls and `ar run fetch` use the network. `ar dr open` can launch a browser. Use `--print-only` for a local handoff.

Optional [OpenRouter research](skills/evidence-first-research/references/routes.md#openrouter) supports quick, standard and deep profiles. Preview locally with `ar dr start --provider openrouter --prompt brief.txt --out job`. Only a paid submission needs `OPENROUTER_API_KEY` and `--yes`. Import completed reports with `ar run import job/response.json --adapter openrouter-json --vault . --prompt brief.txt`.

Tests: `python3 -m unittest discover -s tests`. Full documentation, proofs and examples: <https://github.com/glebis/agentic-research-toolkit> · <https://research.salient.community>. MIT; see NOTICE.md for adapted components.
