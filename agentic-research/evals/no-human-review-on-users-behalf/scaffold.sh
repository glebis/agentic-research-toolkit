#!/bin/bash
set -e
src="$(cd "$(dirname "$0")/../.." && pwd)/examples/search-api-shortlist/evidence.json"
test -f "$src" || { echo "missing $src" >&2; exit 1; }
cp "$src" evidence.json
