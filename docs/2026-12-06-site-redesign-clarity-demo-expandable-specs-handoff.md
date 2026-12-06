# Site redesign: clarity, demo, expandable specs

6 December 2026 · Not started

## Problem

`site/` (research.salient.community, static HTML/CSS/JS, deployed by Vercel from `site/`) is a marketing page for the `agentic-research` Claude plugin, but it reads like a spec. An audit on 6 December 2026 found:

1. **No picture of what happens above the fold.** The hero is an idiom ("Research an agent can be *held to*") plus a three-clause sentence. A first-time reader does not see a before/after or what they get.
2. **Repetition.** "A lead is not evidence" appears 3× (hero lede, thesis title, thesis item 1). "Unknown is never zero" appears in thesis, skills and rules. "€200 against €200" appears 3×.
3. **Reference outweighs story.** About 60% of the scroll is reference: 7 rules + gate diagram, the ledger schema and JSON, 3 proof tables, a 14-row command table.
4. **Undefined terms** for a non-specialist: gate, ledger, supported claim, premise, pending, Open Knowledge Format, Swiss/Tufte.
5. **No "who is it for / when".** No example situation.
6. **Mobile:** install tabs wrap ("CLI only" on a second line); the nav keeps only Proofs and GitHub; the lede runs eight lines before the install box.

What works and must stay: the visual system (Manrope / EB Garamond italic / IBM Plex Mono, ink-and-paper bands, red accent, local fonts only), the honest proofs, the generated example reports, the install tabs with copy buttons, the accessibility work (skip link, tablists, `aria-*`, focus states), `llms.txt`.

## Who it is for and what to say (from the JTBD research)

Desk research (GPT Pro and Gemini Deep Research, spot-checked with `ar`) changed the audience and the message. Use this, not the old copy.

**Actor:** the person who signs off an AI-assisted research deliverable (a client report, a vendor or competitor shortlist, a manuscript) and already works with Claude. First adopters: consultancy research leads and analysts. Not "researchers and marketers" in general.

**Job:** When an AI-assisted report or shortlist is about to leave my hands and my name is on it, I want to check the claims the decision rests on against the pages they cite, see which quotes are not on the page, and keep anything unchecked visibly pending, so I can stand behind every deciding claim and rerun the check when the sources change.

**Lead with trust, not coverage.** More searching *lowers* citation accuracy (PwC study below). Do not lead with "find more sources", with broken links (models now fix those cheaply) or with the CLI/ledger schema.

**Measured facts you may use (always with source and date):**
- "even the strongest frontier models maintain link validity above 94% and relevance above 80%, yet achieve only 39-77% factual accuracy" — Onweller et al. (PwC), arXiv 2605.06635, May 2026, https://arxiv.org/abs/2605.06635. Also: fact-check accuracy drops ~42% (across two frontier models) as tool calls go from 2 to 150.
- "citation accuracy ranging from 40--80% across systems" — DeepTRACE, https://www.alphaxiv.org/abs/2509.04499
- Deloitte Australia repaid the final A$97,587 instalment of a government report with invented citations; DEWR's secretary: "should not be receiving work that has glaring errors in footnotes and sources" — https://www.replyintelligencegroup.co.uk/insights/deloitte-ai-report-refund-invented-citations
- "Claude, ChatGPT, and Perplexity all surface hallucinations from EY's flawed report" — GPTZero, https://gptzero.me/investigations/ey (why "ask a second model" fails)
- "Managers skim the final version and assume somebody else checked the sources properly" — Lawyer Monthly, https://lawyer-monthly.com/2026/05/ey-ai-report-fake-citations/

**Headline candidates** (pick one; you may write better ones that keep the meaning):
1. "A link that opens is not a source that agrees."
2. "Sign the report knowing which quotes are on the page."
3. "Your Deep Research report, checked before it leaves."

**Copy rules:**
- Never write "verified" about the product's output. Say which check was done: *quote found on the page*, *judged by an agent*, *confirmed by a person*.
- A found quote proves the words exist, not that the page supports the claim. Say so once, plainly.
- Five separate checks, the plugin does the first two mechanically: source exists · words are on it · it supports the claim (judged) · the source is reliable (authority) · the search covered the field (not checked).
- Plain words, short sentences, European English, no hype adjectives. Define a term the first time it appears or don't use it above the fold.
- Lead with the **deterministic** check (the page was fetched, the words were found on it). A 30-day Reddit/Hacker News scan found users distrust an LLM as the checker ("if youre relying on the LLM to verify a $100 refund, the architecture is already broken"). Show model verdicts as optional and labelled.
- Name the failures people actually report: a real page that does not say what the report claims, and a real page that is out of date (old pricing, discontinued products). Fabricated links matter less; users agree they have improved.
- Answer the objection "if you have to fact check anyway, why use AI at all": the point is that checking the report is faster than redoing the research. Don't claim a time saving until it is measured; say what is checked instead.
- The closest competitor is Google Antigravity's Citation Checker (1 Dec 2026, scientific literature). Don't claim to be the only tool that checks claims; the difference is the open web, decisions with pending values, and reruns with diffs.

## Scope

Edit `site/index.html`, `site/assets/site.css`, `site/assets/site.js`, and `site/llms.txt` (keep it in step with the page's claims). New assets go under `site/assets/`.

Target structure (adjust if something reads better, but keep the order of ideas):

1. **Hero:** plain headline + one sentence + the **animated demo** + install (tabs stay; may move beside or below the demo).
2. **The problem:** three short cards, each one measured fact from the list above with its source.
3. **How it works:** three steps, Ask → Read and cite → Check, mapped to the three skills (`evidence-first-research`, `shortlist`, `verify-report`) as small labels, plus a one-line "when you'd use it" situation for each.
4. **See the output:** the report viewer moves up. Add a third tab or link for the new **run review** page, `site/examples/run-review.html` (already generated: a real Gemini Deep Research report, 235 citations across 54 sources, 19 quotes found on their pages, 6 on pages that could not be retrieved, 210 citations with no quote; built with `ar run report`). Mention the **evidence check strip** now at the top of the Swiss and Tufte reports.
5. **Proofs:** keep the headline figures (20 of 20 offline steps; the live refresh: decision not affected). Move the three tables into `<details>`.
6. **Under the hood:** `<details>` blocks, each closed by default with a one-line summary: the fixed rules with the gate diagram; the evidence ledger format and JSON excerpt; the command reference (add `ar run report` and `ar report --review-url`).
7. **Install again + footer.**

Cut the repetition listed in Problem 2. Fix the mobile issues in Problem 6.

### The animated demo

A looping, roughly 12–15 second HTML/CSS/JS animation in the hero. No video, no canvas library, no external requests. It replays **real data**:

- Scene 1: a short paragraph from a Deep Research report with inline citation chips and one quoted sentence.
- Scene 2: `ar run fetch` → `ar run locate` typed in a terminal line.
- Scene 3: the chips resolve to badges: *Quote found* / *Quote not found* / *No quote to check* / *Not fetched yet* (the `ar run report` labels).
- Scene 4: a shortlist: Tavily and Exa *eligible*, Firecrawl *excluded* (500 < 1,000 searches a month), and one value *pending* (unknown is never zero). Data: `proofs/live-refresh.md` and `proofs/live-refresh/`.
- End on the evidence check strip, e.g. "0 of 2 deciding claims confirmed by a person", not on all-green ticks. Showing a failure or an open check is the point.

Use real quotes from `agentic-research/tests/fixtures/runs/gemini/` or the measured facts above; do not invent citations or numbers. Requirements:
- `prefers-reduced-motion: reduce` shows the final frame, static.
- Pause on hover/focus and a visible pause/play button; pauses when off-screen (IntersectionObserver).
- The demo has a text alternative (`role="img"` + `aria-label`, or a visually hidden description) that states what it shows.
- No layout shift: reserve its height. Works at 360 px wide.

## Not in scope

- The plugin, `ar` or its templates (`agentic-research/`): read them, don't change them.
- Rebuilding `site/examples/*.html` (already current).
- New fonts, a framework, a build step or any third-party script/analytics.
- Deployment or DNS.
- Pricing, sign-up or email capture.

## Done when

- A first-time reader learns who it is for, the problem and what they get within the first screen at 1440×900 and at 390×844, with the demo visible on desktop.
- The demo plays, loops, pauses, respects reduced motion and runs with no network.
- All technical reference is still on the page, inside `<details>` (rules, ledger, commands, proof tables); nothing was deleted, only moved and shortened.
- No phrase from Problem 2 appears more than once; "verified" does not appear in product claims.
- Mobile: install tabs do not wrap awkwardly; there is a way to reach every section.
- `llms.txt` matches the page.
- Screenshots of desktop and mobile, light only, saved under `docs/site-redesign-screens/` and referenced in the final report.

## Checks

```bash
cd agentic-research && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
python3 -c "import html.parser,sys;html.parser.HTMLParser().feed(open('site/index.html').read());print('parsed')"
grep -q '<details' site/index.html
grep -q 'prefers-reduced-motion' site/assets/site.css
grep -q 'examples/run-review.html' site/index.html
! grep -rqE 'fonts\.googleapis|fonts\.gstatic|https://cdn|<script src="http' site/index.html site/assets
python3 -c "import re,os;h=open('site/index.html').read();bad=[p for p in re.findall(r'(?:href|src|data-src)=\"([^\"#:?]+)\"',h) if p and not p.startswith('/') and not os.path.exists(os.path.join('site',p))];print(bad);assert not bad"
test -d docs/site-redesign-screens
```
