# Evidence ledger, version 1

Use evidence.json with these top-level keys:

- schema_version: 1
- question: the scoped question asked
- sources: records with unique id, url (HTTP(S), no user info, no spaces or `)`), checked_on (ISO date), status (read, blocked or missing), and route (browser, api or imported). Optional: saved (path of the saved page, relative to this file, so `ar check` can look values up); title; authority (owner, independent, aggregator, community or unknown); origin (shared by mirrors or extractions of one original, so they count once).
- claims: records with unique id, statement, status (supported, inference, conflicting or unverified), and evidence (list of source_id and locator plus a short excerpt or field value). Use a nonempty note for any inference, conflict, or unverified claim. Give each item on a conflicting claim a position: supports or contradicts. Optional: reviewed_by, `agent:<id>` or `human:<id>`. Never write `human:` for an agent's judgment. With it, reviewed_at: the ISO date of that review, or a datetime with a UTC offset. Leave it out if you don't know when.
- decision_claim_ids: claim IDs the decision explicitly relies on. Only supported facts and labeled inferences may be used here. If an unresolved point would change the decision, state a condition or defer the decision; do not insert it as a premise.

Only `read` sources can be evidence. An `unverified` claim may carry evidence rows (for example a source that contradicts it); it never drives a decision or a shortlist gate.

Imported or scraped claims still need evaluation. A locator should make it easy to repeat the verification, such as a section heading and row, JSON field and object ID, or a run occurrence like `R-20261018-01/O-011`. Cite actual publisher or service URLs, never a tool trace. Keep raw logs, credentials and private session URLs out of outbound reports. `ar check` reports numbers that are not on the saved page, have the opposite sign there or stand beside another period or currency, and it names sources with no saved page. It does not test the semantics of quoted evidence and cannot decide whether sources are independent; it warns when decision premises lack human review and when supporting evidence shares one origin.
