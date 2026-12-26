#!/usr/bin/env python3
"""Rebuild _data/drone_mapping.json from the drone-mapping master list.

Source: https://richahan.folk.ntnu.no/Drone_mapping.html (saved from Word as
HTML, UTF-16 with a byte order mark). It holds one table with the columns
Year | Location name | Exact dates | Title of repository | Link repository,
one row per mapped site, newest first.

The "media" part of the JSON is kept as it is. The script stops with an error
and writes nothing if the page cannot be read, the table is missing, a row has
no doi.org link, or the list would shrink by more than 30 %.

Usage: drone_extract.py [URL-or-file] [json-path]
"""
import html, json, re, sys, urllib.request
from html.parser import HTMLParser

SRC = sys.argv[1] if len(sys.argv) > 1 else "https://richahan.folk.ntnu.no/Drone_mapping.html"
OUT = sys.argv[2] if len(sys.argv) > 2 else "_data/drone_mapping.json"
HEADER = ["year", "location name", "exact dates", "title of repository", "link repository"]
MAX_SHRINK = 0.30


def fail(msg):
    print(f"::error::Drone-mapping sync: {msg} - nothing saved.", file=sys.stderr)
    sys.exit(1)


def load(src):
    if re.match(r"https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "folk-sync"})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    else:
        raw = open(src, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("windows-1252")


class Table(HTMLParser):
    """Collects the rows of every table: each cell as (text, [hrefs])."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = [[], []]
        elif tag == "a" and self.cell is not None:
            href = dict(attrs).get("href")
            if href:
                self.cell[1].append(href)
        elif tag in ("br", "p") and self.cell is not None:
            self.cell[0].append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            text = re.sub(r"\s+", " ", "".join(self.cell[0]).replace("\xa0", " ")).strip()
            self.row.append((text, self.cell[1]))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.tables:
                self.tables[-1].append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell[0].append(data)


def main():
    try:
        page = load(SRC)
    except Exception as e:
        fail(f"cannot read {SRC} ({e})")

    p = Table()
    p.feed(page)
    table = next((t for t in p.tables
                  if t and [c[0].lower() for c in t[0]][:5] == HEADER), None)
    if table is None:
        fail("table with the header Year | Location name | Exact dates | "
             "Title of repository | Link repository not found")

    rows, prev_year = [], None
    for n, cells in enumerate(table[1:], start=2):
        texts = [c[0] for c in cells]
        if not any(texts):
            continue                                  # empty row
        if len(cells) < 5:
            fail(f"table row {n} has {len(cells)} cells, expected 5")
        year, site, dates, dataset = texts[:4]
        hrefs = cells[4][1] + [texts[4]]
        doi = next((m.group(1) for h in hrefs
                    for m in [re.search(r"doi\.org/(10\.\S+?)[\s.,;]*$", html.unescape(h).strip())] if m), None)
        if not doi:
            fail(f"row {n} ({site or '?'}) has no https://doi.org/ link")
        m = re.search(r"\b(19|20)\d{2}\b", year)
        if not m:
            fail(f"row {n} ({site}) has no year")
        year = m.group(0)
        rows.append({"year": year, "first": year != prev_year, "site": site,
                     "dates": dates, "dataset": dataset, "doi": doi})
        prev_year = year

    if not rows:
        fail("the table has no rows")

    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except FileNotFoundError:
        old = {}
    n_old = len(old.get("rows", []))
    if n_old and len(rows) < n_old * (1 - MAX_SHRINK):
        fail(f"the list would shrink from {n_old} to {len(rows)} rows (more than 30 %)")

    years = sorted({int(r["year"]) for r in rows})
    span = f"{years[0]}–{years[-1]}" if len(years) > 1 else str(years[0])
    data = {
        "summary": f"{len(rows)} mapped sites · {len({r['doi'] for r in rows})} open datasets"
                   f" · {span} · newest first",
        "media": old.get("media", []),
        "rows": rows,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(data["summary"])


if __name__ == "__main__":
    main()
