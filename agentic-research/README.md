# agentic-research

Checkable research for Claude Code: two skills and one stdlib-only CLI.

The **evidence** skill adds five rules, a file format and a checker to the way Claude already works. The longer guides are in `docs/`:

- [Routes and costs](docs/routes.md): search APIs, domain APIs, the browser, Deep Research and firsthand accounts. [App exports](docs/apps.md) covers the assisted ones.
- [Runs and reports](docs/deep-research-runs.md): Deep Research import, cited-page retrieval through Firecrawl, quote checks, attributed verdicts, ledger export, claim extraction and refresh diffs.
- [Presentation](docs/presentation.md): reports, catalogues and vault notes.
- [Charts](docs/charts.md): findings reports with figures.

The **delivery** skill turns the finished result into a page. It picks a preset for the reader, checks the layout and critiques the rendered page. A cover and illustrations are optional.

Run the CLI as `scripts/ar --help` (Python 3.9+, no install). `ar papers`, `ar search`, `ar stats compare`, `ar firsthand search`, `ar history url`, Deep Research API calls and `ar run fetch` use the network, and `ar picture --with` sends your brief to Codex or Antigravity. `ar dr open` can launch a browser. `ar layout` runs a local headless Chrome, which loads whatever the page links to; set `CHROME_BIN` if it isn't found. Use `--print-only` for a local handoff.

Optional [OpenRouter research](docs/routes.md#openrouter) supports quick, standard and deep profiles. Preview locally with `ar dr start --provider openrouter --prompt brief.txt --out job`. Only a paid submission needs `OPENROUTER_API_KEY` and `--yes`. Import completed reports with `ar run import job/response.json --adapter openrouter-json --vault . --prompt brief.txt`.

Tests: `python3 -m unittest discover -s tests`. Full documentation, proofs and examples: <https://github.com/glebis/agentic-research-toolkit> · <https://research.salient.community>. MIT; see NOTICE.md for adapted components.

## Local citation review

When a completed OpenRouter answer lacks usable provider spans, the importer separates table cells, cited clauses, adjacent quotation sources, reference sections and fenced examples. Inspect the original for ambiguous labels, dates, caption links and section leads. These heuristics cannot establish source support.

Two optional workflows run locally without credentials. Neither submits a request.

1. Run `ar run prepare > contract.json` for instructions and a JSON schema to use alongside a research brief. Supply the returned answer object to `ar run import answer.json --adapter structured-json --vault .`. For example, `{"sources":[{"id":"S1","url":"https://example.org/"}],"claims":[{"text":"The service opened.","source_ids":["S1"]}]}`. Use unique source IDs and URLs. Empty source lists on claims mark uncited text in the report. Only citation occurrences enter the verification pipeline, initially unjudged.
2. Run `ar run prepare --report answer.md > packet.json` on the exact UTF-8 answer. Review the packet before sharing it with a model. It contains report text and URLs. Return the two hashes and a proposals array following its schema. Use `ar run review-proposals answer.md proposals.json > review.json`. This checks the report bytes, source inventory, exact unique body lines and known IDs. It cannot determine whether a URL belongs to that claim. Inspect each suggestion manually. The output stays separate from runs and ledgers.

Keep the original report. Continue with the usual fetch, locate and judge steps for imported claims.

### Checking quoted text offline

Run `ar run locate RUN` against saved UTF-8 snapshots. A match permits whitespace differences only. Case, punctuation and Markdown characters matter. A match can occur anywhere on the page, including in another section. Check the passage and its meaning before judging support.

New imports also capture one unambiguous `«…»` excerpt on a single-source claim when no quote was already recorded. Reimport a saved response into a separate run to use this extraction on old reports. Locate preserves the existing Quote field and manual judgments.

`quote-checks.json` records each checked occurrence, its status and diagnostic reason. Each matching span contains the actual source text and zero-based, end-exclusive character offsets in the decoded snapshot before newline conversion. Text-fragment ranges have separate start and end spans. A short match remains weak. Unavailable, unreadable or changed snapshots stay unchecked. A missing match carries no evidence. Check for incomplete pages, formatting or edition differences before treating a mismatch as a misquote.

### Checking sections

Keep Markdown headings in snapshots. For an exact, non-weak continuous quotation, `ar run locate RUN` also compares a single explicit locator such as “Section 4”, “§ 2.5”, “Chapter II” or a supported URL fragment such as `#section-4` or `#chap02` with numbered Markdown hash headings. A book qualifier can disambiguate repeated chapters.

The review page flags `quote-elsewhere` when the saved text contains the quotation under a different heading and the target has a visible closing boundary. Inspect the section details in `quote-checks.json`. A match inside the target takes precedence over earlier occurrences elsewhere. Ambiguous headings and conflicting numeric locators leave the section unknown. A named function fragment may corroborate a misplaced exact excerpt when the function heading and quoted function agree. The fragment itself remains unverified.

Three consecutive Roman-numbered peer headings can identify chapters. A single chapter page can also show a locator conflict when its sole top-level heading and URL agree and the excerpt occurs once. This checks only the cited page.

For unquoted function claims, `locate` writes review hints to `section-warnings.json` keyed by occurrence ID. A hint requires a unique numbered function definition and a different bounded sibling definition at the cited section or its immediate parent. Inspect the reported headings before judging the claim. These hints leave quote checks and verdicts unchanged.
A document-level match alone never establishes section support. A catalogue link cannot establish wording in a book it lists.

These checks preserve manual verdicts. They do not determine whether an unquoted fact follows from the source or whether a quotation is the requested opening passage.

### Preserving headings during retrieval

The built-in Firecrawl CLI and REST fetchers request Markdown and HTML together in one scrape. The Markdown snapshot stays authoritative for quote matching. A sibling `.structure.json` stores heading-aware text derived from HTML and hashes of the Markdown, returned HTML and derived text. Raw HTML is not retained. The renderer recognizes standard heading elements, ARIA headings and RFC-style heading spans inside preformatted blocks.

When the quote is present but its target heading is missing in Markdown, locate can check the second rendering. The source URL and Markdown hash must agree, the derived text must match its hash and both renderings must have the same number of copies of the excerpt. A duplicate target heading in Markdown stays ambiguous. Without usable HTML, existing Markdown checks still apply.

In `quote-checks.json`, top-level spans always refer to the original Markdown. A supplemental `section.span` refers to the `text` field in the file named by `section.source` alongside the Markdown. The two sets of offsets are independent. Previous runs without a structure file keep their existing behavior. No extra retrieval happens during locate.

For English book citations, `locate` also writes `source-adequacy.json` keyed by occurrence ID. A `catalogue-only` warning asks you to retrieve the work itself when a page has download, format and bibliographic cues and the claim needs a passage or a missing quote. The review catalogue recomputes these warnings from intact snapshots. Warnings leave quote checks and human verdicts unchanged. The heuristic can miss abbreviated listings or listings mentioning chapters, and can mistake an unmarked excerpt for a listing. Silence provides no evidence of support.

For English Wikisource work pages, the same report identifies chapter indexes with `source_type` set to `chapter-index`. The check looks for an explicit contents list with at least three consecutive, short chapter entries starting at one. It warns only for an identified chapter and skips metadata, title claims, located excerpts and ambiguous ranges. The review page prompts you to check the linked chapter. Subpages, fragments, other languages, long introductions, uncommon footers and nonstandard numbering may go undetected. A compact index can still contain a summary or short passage. Confirm the warning against the original before judging the claim.
