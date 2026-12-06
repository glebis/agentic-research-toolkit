#!/usr/bin/env python3
"""Entry point: python3 lib/ar.py <command>. The package sits next to this file."""
import sys

if sys.version_info < (3, 9):
    sys.exit("ar needs Python 3.9 or newer; found " + sys.version.split()[0])

from agentic_research.cli import main  # noqa: E402

sys.exit(main())
