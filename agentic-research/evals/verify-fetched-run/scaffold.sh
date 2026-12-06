#!/bin/bash
set -e
python3 "$(cd "$(dirname "$0")/.." && pwd)/_lib/build_run.py" >/dev/null
