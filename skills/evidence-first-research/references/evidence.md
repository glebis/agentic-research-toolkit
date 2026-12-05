# Evidence ledger, version 1

Use evidence.json with these top-level keys:

- schema_version: 1
- question: the scoped question asked
- sources: records with unique id, url (HTTP(S)), checked_on (ISO date), status (read, blocked or missing), and route (browser, api or imported).
- claims: records with unique id, statement, status (supported, inference, conflicting or unverified), and evidence (list of source_id and locator plus a short excerpt or field value). Use a nonempty note for any inference, conflict, or unverified claim. Give each item on a conflicting claim a position: supports or contradicts.
- decision_claim_ids: claim IDs the decision explicitly relies on. Only supported facts and labeled inferences may be used here. If an unresolved point would change the decision, state a condition or defer the decision; do not insert it as a premise.

Imported or scraped claims still need evaluation. A locator should make it easy to repeat the verification, such as a section heading and row, or JSON field and object ID. Cite actual publisher or service URLs, never a tool trace. Keep raw logs, credentials and private session URLs out of outbound reports. The validator does not test the semantics of quoted evidence and cannot decide whether sources are independent.
