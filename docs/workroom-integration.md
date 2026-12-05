# Workroom integration: elimination first

## Vault producer

Use the existing **open-knowledge-vault** skill as the primary producer, not Workroom's setup wizard. Run its `vault.py init --profile research` for the portable OKF scaffold and `vault.py audit` after writing the research notes. Use **research-vault-builder** for project structure and evidence maintenance. The standalone **elimination-research** skill owns the comparison and its audit data; **research-catalogue** owns presentation. Workroom is an optional reader/site exporter, not a required dependency for running the research.

Verified locally: initialized a research vault with the standalone vault skill, added the elimination example and a private control note, ran the OKF audit, and built the site with Workroom from selected notes. The public example rendered; the private control did not. This does not yet test typed candidate/source projection, integration with the interactive catalogue, or a Workroom plugin install.

## Optional Workroom-native route

Workroom already has an elimination framework, native Criteria, Candidates, source notes and a Decision page. Its local site builder turns selected Markdown pages into a navigable site. The standalone elimination-research skill has its own dataset, calculations, sensitivity analysis, and HTML and Markdown reports. Their scores must not be presented as interchangeable.

Use one data authority per run. In a Workroom-native run, write its typed notes and render from its checked result. When importing a standalone run, retain the original dataset and calculation output; map criteria, candidates and sources to native notes without silently replacing the original ranking. If the results disagree, name the calculation and explain the difference. Unknown values are not failed constraints. Keep excluded options and their reasons. A proposed winner is not a recorded human choice.

For the first showcase, use the same shortlist in two outputs:

1. Generate a Workroom-compatible vault with a brief, criteria, candidate notes, sources and a decision page.
2. Build a local Workroom site from review-approved notes. Use the existing research-catalogue card/table design for the shortlist view, with evidence links and clear statuses for remaining, excluded and unresolved candidates. Keep the audit data accessible in the vault, not in every card.

**Smoke test:** the existing standalone generator produced its example Markdown report without provider calls. Workroom rendered it as the home page of a local site; a separate `publish: false` note was excluded and did not appear in the HTML. This tests the Markdown-to-site path only. The typed-note adapter, integrated shortlist view, plugin install flow, and release build remain untested. Nothing was deployed.

For a real export, default new working notes to private and explicitly select the material cleared for a site. Test attachments and rendered summaries as well as frontmatter; merely hiding a link does not remove its data from standalone HTML.

## Linked-note pilot

The [search API shortlist](../examples/search-api-shortlist/README.md) now exercises the typed-note path with one live-documentation dataset. It generates linked criteria, candidates, sources and a proposal, plus a separate filterable catalogue. The Workroom static export built 14 pages with no unresolved or ambiguous links. The pilot uses hard gates, not the product-oriented scorer. Shipping a plugin or merging the catalogue UI into Workroom is still separate work.
