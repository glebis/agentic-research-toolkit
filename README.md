# Agentic Research Toolkit

Agent workflows for different kinds of research. Choose the method based on the question; use the same evidence format to preserve what supports a finding and what is still open.

| Research task | Workflow |
| --- | --- |
| Understand a topic or map a landscape | Explore the space, identify key categories, and find original sources. |
| Find recent firsthand accounts | Use public discussions or Last30Days for leads, then check dates and original material. |
| Choose among options with hard constraints | Use elimination research; distinguish failed constraints from unknown information. |
| Investigate one question in depth | Use a browser or specialist APIs, or import a Deep Research run and verify the material claims. |
| Check or update an existing report | Trace claims to their sources and show what changed and whether it affects the recommendation. |

These are routes, not five shipped integrations. The initial local project contains the [evidence-first skill](skills/evidence-first-research/SKILL.md), its ledger checker, and the [citation-review pilot](examples/citation-review/report.md). The pilot includes an English catalogue preset. No API credentials are required to validate the saved example.

## Check the fixture

```sh
python3 skills/evidence-first-research/scripts/check_evidence.py examples/citation-review/evidence.json
(cd skills/evidence-first-research/scripts && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v)
```

[Build the catalogue example](examples/citation-review/evidence-review/README.md) using the existing research-catalogue renderer. HTML is a presentation option, not a required step in the research.

[Vault and Workroom workflow](docs/workroom-integration.md): the existing open-knowledge-vault skill creates the portable research vault; Workroom can render selected notes as an optional site.

[Search API shortlist pilot](examples/search-api-shortlist/README.md): one sourced input, linked vault notes, an interactive catalogue, and an optional Workroom site.

[Swiss report template](templates/research-swiss/README.md): a one-column, print-ready alternative to the interactive catalogue.

[Tufte report template](templates/research-tufte/README.md): a serif report with margin evidence. Select it with `scripts/render_report.py --style tufte`.
