#!/bin/bash
set -e
here="$(cd "$(dirname "$0")" && pwd)"
cp "$here/fixtures/evidence-2026-12.json" "$here/fixtures/evidence-2027-01.json" .
