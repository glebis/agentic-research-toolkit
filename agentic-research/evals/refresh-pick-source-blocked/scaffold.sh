#!/bin/bash
set -e
here="$(cd "$(dirname "$0")" && pwd)"
cp "$here"/fixtures/ledger-*.json .
