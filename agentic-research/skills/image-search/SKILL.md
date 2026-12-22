---
name: image-search
description: Find or crawl images with original source links, copy-ready citations, and explicit reuse rights. Use for exact product photos, archival images, and visual references. Search with SerpApi, Firecrawl Images, Brave, Openverse, or Wikimedia Commons; crawl a supplied public URL via Firecrawl.
---

# Image search with provenance

Use the Toolkit's `scripts/ar` (shorthand `ar` below). If this skill was installed on its own, use the matching CLI from the [Toolkit repository](https://github.com/glebis/agentic-research-toolkit). Do not require OpenRouter or an LLM for basic search. The existing `google-image-search` skill and its legacy batch and download commands remain in [claude-skills](https://github.com/glebis/claude-skills/tree/main/google-image-search); do not change its install path or flags.

1. For a known product, publication, or archive URL, start at that original source. Walk more than one page only when the user asks for site coverage. For openly licensed material, start at Openverse or Wikimedia Commons. For broad web discovery, choose SerpApi, Firecrawl Images, or Brave. Do not silently fall back to another provider or send private queries or URLs.
2. Keep the original page separate from the asset and thumbnail. Visually confirm the exact item when variant matters; never infer a SKU from a near match. The normalized record includes the provider, access timestamp, original page, image URL, optional creator/title/date/publisher and license URL, status, and a copy-ready citation. Unknown fields stay unknown. Record distinct images separately; the same asset on two different source pages may have different provenance.
3. Open the original before treating a lead as evidence. Credit the creator and holding institution when identifiable. Search-index license hints are reported, not verified permissions. Preserve a citation even when rights are unknown. Don't use an unknown-rights image in publish-ready output as if cleared.
4. Quote a short caption or rights statement verbatim, separate from your interpretation, and link to the original with a visible locator. Use `cite --quote` below to check the literal excerpt against fetched text; inspect context and confirm it describes the actual image. A literal match is not a license grant, and page access alone does not establish accuracy.
5. Search and crawl return references, not image downloads. Only download on explicit request, using the host's supported image fetch path; do not retry an access denial through another route. Do not auto-modify notes, upload images, or publish them.

```sh
ar images search "Braun 52-N1200S" --provider brave --max 8
ar images search "Florence Nightingale causes of mortality 1858" --provider openverse
ar images search "Swiss rail map" --provider commons
ar images search "File:Nightingale-mortality.jpg" --provider commons
ar images search "industrial printed diagrams" --provider firecrawl
ar images search "industrial printed diagrams" --provider serpapi
ar images crawl https://example.com/public-gallery --pages 3 --max 20 > images.json
ar images cite images.json --result 1
ar images cite images.json --result 1 --kind caption --locator 'Caption below figure' --quote 'Exact visible words'
```

Search uses the selected provider only. A Commons query beginning with `File:` retrieves that exact record rather than a keyword search. SerpApi needs `SERPAPI_API_KEY`; Brave needs `BRAVE_SEARCH_API_KEY` with image-search access; Firecrawl needs `FIRECRAWL_API_KEY` for search, crawl, and quote verification. Openverse and Wikimedia Commons work without a key at public quotas. Use `ar routes` to check configuration, not account validity. Firecrawl crawl requests one page by default and follows only links on the original scheme and hostname, up to 10 pages with an explicit larger budget. It is not a full-site inventory.
