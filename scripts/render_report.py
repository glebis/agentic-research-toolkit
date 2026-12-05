#!/usr/bin/env python3
"""Render a sourced shortlist in the Swiss or Tufte report style."""
import argparse
import json
from pathlib import Path

from render_swiss_report import TEMPLATE, render

STYLES = {"swiss": TEMPLATE, "tufte": TEMPLATE.parents[1] / "research-tufte" / "report.html"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--style", choices=STYLES, default="swiss")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    html = render(data, STYLES[args.style], sidenotes=args.style == "tufte")
    args.output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
