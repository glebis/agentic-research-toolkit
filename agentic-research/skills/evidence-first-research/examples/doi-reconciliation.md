# Which title belongs in this citation?

**Brief.** A bibliography tool imports a work by DOI. Determine the title to display for DOI 10.1145/1327452.1327492 without erasing useful alternate metadata.

**Decision.** Display **MapReduce** when matching the current publisher landing page. Keep *MapReduce: simplified data processing on large clusters* as an alias. Deduplicate by normalized DOI, not by title.

| Route | Locator | Observation |
|---|---|---|
| [Crossref REST](https://api.crossref.org/works/10.1145/1327452.1327492) | message.title[0] | MapReduce |
| [OpenAlex API](https://api.openalex.org/works/https://doi.org/10.1145/1327452.1327492) | display_name | MapReduce: simplified data processing on large clusters |
| [Publisher landing page](https://doi.org/10.1145/1327452.1327492) | ACM article heading | MapReduce |

The decisive page is the [ACM article for 10.1145/1327452.1327492](https://doi.org/10.1145/1327452.1327492), whose heading displays “MapReduce.” The two APIs and the article describe the same object. This answers a metadata question, not a question about the article's findings or the original print title.

Checked December 5, 2026: public API requests and publisher page inspection. Autonomous browser and API Deep Research sessions were not run. See [ledger](doi-reconciliation.json).
