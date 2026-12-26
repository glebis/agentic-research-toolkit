# Provenance

Parts of this plugin are adapted from the author's standalone skills (github.com/glebis/claude-skills, MIT):

| Module | Adapted from |
|---|---|
| `runs.py` | research-runs: Deep Research import, fetch, quote location and verdicts |
| `claims.py` | fact-checker: claim extraction patterns |
| `authority.py` | elimination-research: domain classifier (reduced to source authority) |
| `catalogue.py`, `templates/catalogue.html` | research-catalogue: catalogue builder and template |
| `vault.py` | open-knowledge-vault: OKF vault init and audit |
| `skills/delivery` | humane-agentic-design (github.com/glebis/humane-agentic-design, MIT): ideas from art-direction, editorial-design, data-visualisation and layout-rules |

The weighted consumer-goods scorer of elimination-research is intentionally not included: see `proofs/comparison.md`.
