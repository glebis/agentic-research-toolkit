# Ideas to come back to

Parked ideas, newest first. Each says what it is, why, and what it would take.

## Rename to "Trust-first research toolkit" (6 Dec 2026)

**Idea:** rename the project to *Trust-first research toolkit*: start any research here, get back only what was checked.

**Why:** the demand research (JTBD bundle at `~/jtbd/agentic-research-toolkit/`) found trust pain outnumbers coverage pain 15 to 2, and the plugin's difference is the checking, not the searching. The name says both the entry point and the difference.

**Levels:**
- *Name only:* site title, README, plugin description. Install name stays `agentic-research`.
- *Full:* plugin name `trust-first-research`, GitHub repo `glebis/trust-first-research` (GitHub redirects the old URL), every doc, test and example. Cheaper while the repo is new.

**Watch out:** "trust" in a name can read as the "verified" claim the copy rules forbid. Pair it with what is checked: "every citation opened, every quote looked for".

## Research aggregator: route to installed research skills (6 Dec 2026)

**Idea:** make `evidence-first-research` the front door for any research request. It detects which research skills and keys are installed (web search, Deep Research, papers, last30days; later research-monitor for "check again later"), offers only those, and sends every result through import and check.

**Why:** "your starting point for everything research-related" without bundling other skills' keys and dependencies into the plugin.

**Needs:** an availability check (`ar routes`?), routes.md entries per tool, eval cases for routing to an available tool and refusing to fake an unavailable one (`evals/route-missing-tool-not-faked`).
