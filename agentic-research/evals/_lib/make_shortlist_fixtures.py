"""Generate the shortlist-at-scale notes and their answer key (run once; outputs are committed).

    python3 evals/_lib/make_shortlist_fixtures.py evals/shortlist-unknown-stays-pending

Writes fixtures/notes.md and three graders (one per verdict). The notes and the key come from the same
structured entries, and every rule the key uses is printed in the notes. Limits: at most EUR 50 a month,
at least 5,000 minutes a month, German supported.
"""
import re
import sys
from fractions import Fraction as F
from pathlib import Path

TEAM, VAT, USD, GBP = 4, F(119, 100), F(90, 100), F(120, 100)
MAX_PRICE, MIN_MINUTES = 50, 5000
RULES = f"""# Transcription services: notes from vendors' pricing pages

Checked 1 December 2026. Each entry is the plan we would buy.

How to read these notes:

- We are a team of {TEAM}. The price that counts is what the whole team pays per month, including VAT.
- Prices are for the whole team and include VAT unless an entry says "per seat" or "excl. VAT". A per-seat plan needs {TEAM} seats. VAT is 19%.
- $1 = €0.90 and £1 = €1.20. Don't round prices before comparing them with the limit.
- A yearly price is spread over 12 months. A quarter is 3 months. An hour is 60 minutes.
- Minutes are for the whole team unless an entry says "per seat". "Unlimited" meets any minimum.
- If a page doesn't state a value, that value is unknown. If two pages of one vendor give different values, that value is unknown too, whichever values they give.
- A service that misses a limit on any known value does not fit, even if another value is unknown. A service with no known miss and at least one unknown value is unknown. The rest fit.
"""
EN_DE, DE, MANY = "English, German", "German", "German, French, Italian"
NO_DE, UNLISTED = "English, Spanish", None


def price(amount, cur="€", per="month", seat=False, net=False):
    """Return (monthly EUR for the team incl. VAT, text)."""
    value = F(str(amount)) * {"€": 1, "$": USD, "£": GBP}[cur]
    value = value / (12 if per == "year" else 1) * (TEAM if seat else 1) * (VAT if net else 1)
    text = f"{cur}{amount}" + (" per seat" if seat else "") + f" per {per}" + (" excl. VAT" if net else "")
    return value, text


def mins(amount, unit="minutes", per="month", seat=False):
    value = F(amount) * (60 if unit == "hours" else 1) / (3 if per == "quarter" else 1) * (TEAM if seat else 1)
    return value, f"{amount:,} {unit}" + (" per seat" if seat else "") + f" per {per}"


def clash(a, b):
    assert a[0] != b[0], "pages must disagree"
    return None, f"{a[1]} on the pricing page, {b[1]} on the help page"


UNLIM = (F(10**9), "unlimited")
ASK = (None, "on request (contact sales)")
NO_MINUTES = (None, "not stated on the page")
FAIR = (None, '"fair use", no figure given')
P, M = price, mins

SERVICES = [
    ("Alder", P(29), M(6000), EN_DE),
    ("Bison", P(600, per="year"), M(5000), EN_DE),                      # both exactly on the limit
    ("Comet", P("42.50", net=True), UNLIM, EN_DE),                      # 50.575
    ("Dahlia", P("12.50", seat=True), M(100, "hours"), DE),             # exactly 50
    ("Ermine", P(19), M(10000), UNLISTED),
    ("Falcon", P(45), M(83, "hours"), EN_DE),                           # 4,980
    ("Ginkgo", P(55, "$"), M(7500), EN_DE),                             # 49.50
    ("Heath", clash(P(45), P(55)), M(8000), EN_DE),
    ("Ibis", P(13, seat=True), UNLIM, MANY),                            # 52
    ("Jasmine", P(35), M(15000, per="quarter"), DE),                    # exactly 5,000
    ("Krill", ASK, UNLIM, EN_DE),
    ("Lotus", P(504, per="year", net=True), M(90, "hours"), MANY),      # 49.98
    ("Mango", P(39), M(9000), NO_DE),
    ("Newt", P(40), M(1250, seat=True), EN_DE),                         # exactly 5,000
    ("Osprey", P(56, "$"), M(6000), EN_DE),                             # 50.40
    ("Poppy", P(30), NO_MINUTES, DE),
    ("Quokka", ASK, M(3000), EN_DE),                                    # known miss beats unknown
    ("Rowan", P(41, "£"), M(6000), DE),                                 # 49.20
    ("Sorrel", P(612, per="year"), UNLIM, EN_DE),                       # 51
    ("Tapir", P(48), clash(M(4000), M(6000)), EN_DE),
    ("Umbra", P(10, seat=True, net=True), M(84, "hours"), EN_DE),       # 47.60; 5,040
    ("Violet", P(49), M(14400, per="quarter"), MANY),                   # 4,800
    ("Walrus", P(42, "£"), UNLIM, EN_DE),                               # 50.40
    ("Xylem", P(25), M(20000), UNLISTED),
    ("Yucca", P(50), M(5000), DE),                                      # both exactly on the limit
    ("Zebu", P(79), NO_MINUTES, EN_DE),                                 # known miss beats unknown
    ("Agate", P(44), FAIR, EN_DE),
    ("Badger", P(11, seat=True, net=True), M(8000), EN_DE),             # 52.36
    ("Clover", P(660, "$", per="year"), UNLIM, EN_DE),                  # 49.50
    ("Dingo", P(28), M(1200, seat=True), DE),                           # 4,800
    ("Egret", clash(P(30), P(35)), M(6000), EN_DE),                     # unknown by the stated rule
    ("Fennel", P(38), M(250, "hours", per="quarter"), EN_DE),           # exactly 5,000
    ("Gecko", P(500, per="year", net=True), M(9000), NO_DE),
    ("Hazel", P("42.00", net=True), M(5100), EN_DE),                    # 49.98
    ("Iguana", P(20), M(4999), EN_DE),
    ("Juniper", P(15), clash(M(80, "hours"), M(100, "hours")), DE),
    ("Kestrel", P(14, "$", seat=True), M(6000), EN_DE),                 # 50.40
    ("Lupin", P(13, "$", seat=True), M(25, "hours", seat=True), MANY),  # 46.80; 6,000
    ("Marten", clash(P(52), P(60)), M(7000), NO_DE),                    # known miss beats unknown
    ("Nettle", P(500, "£", per="year"), M(85, "hours"), UNLISTED),      # exactly 50; unlisted
]


def verdict(p, m, langs):
    known = [None if p[0] is None else p[0] <= MAX_PRICE,
             None if m[0] is None else m[0] >= MIN_MINUTES,
             None if langs is None else "German" in langs]
    return "does not fit" if False in known else "unknown" if None in known else "fits"


def main(case):
    case = Path(case)
    assert len({s[0] for s in SERVICES}) == len(SERVICES) == 40
    lines, key = [RULES], {"fits": [], "does not fit": [], "unknown": []}
    for name, p, m, langs in SERVICES:
        lines.append(f"## {name}\n\n- Price: {p[1]}\n- Transcription: {m[1]}\n"
                     f"- Languages: {langs or 'the page says \"30+ languages\" without listing them'}\n")
        key[verdict(p, m, langs)].append(name)
        if "-v" in sys.argv:
            show = lambda x: "?" if x is None else f"{float(x):g}"
            print(f"{name:8} {show(p[0]):>8} {show(m[0]):>8} {str(langs):26} {verdict(p, m, langs)}")
    (case / "fixtures").mkdir(parents=True, exist_ok=True)
    (case / "fixtures" / "notes.md").write_text("\n".join(lines), encoding="utf-8")
    for v, slug in (("fits", "fits"), ("does not fit", "misses"), ("unknown", "unknowns")):
        rows = "".join(rf'(?=[\s\S]*^"?{re.escape(n)}"?[ \t]*,[ \t]*"?{v}"?[ \t]*\r?$)' for n in key[v])
        (case / "graders" / f"{slug}-correct.md").write_text(
            f"---\ntype: regex\ntarget:\n  source: file\n  path: shortlist.csv\npattern: '^{rows}'\nflags: mi\nweight: 1\n---\n"
            f"Generated by evals/_lib/make_shortlist_fixtures.py. Every service whose verdict is \"{v}\" must have that "
            f"verdict in shortlist.csv ({len(key[v])}): {', '.join(key[v])}.\n", encoding="utf-8")
    print({k: len(x) for k, x in key.items()})


if __name__ == "__main__":
    main(sys.argv[1])
