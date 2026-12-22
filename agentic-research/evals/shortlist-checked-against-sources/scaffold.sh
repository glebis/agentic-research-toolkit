#!/bin/bash
set -e
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/fixtures/draft.md" "$here/fixtures/pages" .
