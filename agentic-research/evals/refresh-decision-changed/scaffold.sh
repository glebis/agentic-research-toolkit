#!/bin/bash
set -e
here="$(cd "$(dirname "$0")" && pwd)"
src="$here/../../examples/search-api-shortlist/evidence.json"
test -f "$src" || { echo "missing $src" >&2; exit 1; }
cp "$src" evidence-2026-12.json
cp "$here/fixtures/evidence-2027-01.json" evidence-2027-01.json
