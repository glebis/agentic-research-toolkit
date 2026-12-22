#!/bin/bash
# Public API responses for DOI 10.1145/1327452.1327492, retrieved 22 Dec 2026 from
# api.crossref.org/works/<doi> and api.openalex.org/works/doi:<doi>. The paper's abstract was
# removed (Crossref abstract, OpenAlex abstract_inverted_index); every other field is as fetched.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
cp "$here/fixtures/crossref-2026-12-22.json" "$here/fixtures/openalex-2026-12-22.json" .
