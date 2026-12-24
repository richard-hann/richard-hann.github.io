# -*- coding: utf-8 -*-
"""Write the publication list from folk.ntnu.no into the UAV Icing Lab Publications page.

  python3 scripts/push_uavicinglab.py                 # update https://uavicinglab.com/publications/
  python3 scripts/push_uavicinglab.py --dry-run       # log in, show what would change, save nothing
  python3 scripts/push_uavicinglab.py --offline page.html out.html   # test on a saved page, no login

Source: markdown_generator/folk_snapshot.json (written by build_from_folk.py)
      + markdown_generator/uavicinglab_extra_pubs.json (lab papers without Hann, not on folk)
Left out: every entry with Hermanson as author, and theses.

New website (since 23 December 2026, site 259951234): the list is <ul id="publist"> with one row
(<li class="prow kd-paper ...">) per paper. Only these paper rows, the number of publications
above the list and the same number on the homepage are changed. Theses (kd-phd, kd-msc) stay
as edited by hand.

Each row carries data-src, a short fingerprint of its text on folk. As long as the text on folk
does not change, the row stays exactly as it is, including corrections made in WordPress.
A new or changed entry gets a new row; an entry deleted on folk is removed.
WordPress keeps a revision of every update (Page -> Revisions).

Login (WordPress.com REST API), from environment:
  WPCOM_CLIENT_ID, WPCOM_CLIENT_SECRET   app from https://developer.wordpress.com/apps/
  WPCOM_USERNAME, WPCOM_PASSWORD         WordPress.com user; with two-step login an application password
or WPCOM_TOKEN (an OAuth2 token with access to the site).
"""
import os, re, sys, json, html, hashlib, urllib.request, urllib.parse, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SNAP = os.path.join(ROOT, "markdown_generator", "folk_snapshot.json")
EXTRA = os.path.join(ROOT, "markdown_generator", "uavicinglab_extra_pubs.json")

SITE_ID = "259951234"           # uavicinglab.com (the old site was 189910960)
PAGE_ID = 229                   # /publications/
HOME_ID = 180                   # homepage, shows the number of publications
BASE = f"https://public-api.wordpress.com/wp/v2/sites/{SITE_ID}/pages/"
EXCLUDE = re.compile(r"Herm[ae]ns[oe]n", re.I)
MAX_SHRINK = 0.30               # refuse if the list would lose more than 30 % of its entries

# ---------------------------------------------------------------- list
def load_items():
    with open(SNAP, encoding="utf-8") as f:
        folk = json.load(f)["sections"]["Publications"]["items"]
    with open(EXTRA, encoding="utf-8") as f:
        extra = json.load(f)["items"]
    items = [i for i in folk if i.get("entry", True)] + extra
    keep, seen = [], set()
    for i in items:
        t = i["t"]
        if EXCLUDE.search(t) or re.search(r"\bthesis\b", t, re.I):
            continue
        key = re.sub(r"\W+", "", t.lower())
        if key in seen:
            continue
        seen.add(key)
        keep.append(i)
    return keep

def fix_url(u):
    if re.match(r"^[\w.-]+\.(no|com|org|edu|net|de|eu)/", u):
        return "https://" + u
    m = re.match(r"^https?://richahan\.folk\.ntnu\.no/((?:[\w-]+\.)+(?:no|com|org|edu|net|de|eu)/.*)$", u)
    return "https://" + m.group(1) if m else u

def year_key(y):
    m = re.match(r"\d{4}", y or "")
    return int(m.group()) if m else 0

# ---------------------------------------------------------------- rows
def norm(s):
    return re.sub(r"[\W_]+", "", html.unescape(s).lower())

def fingerprint(item):
    return hashlib.sha1(json.dumps([item["y"], item["t"], item.get("links", [])],
                                   ensure_ascii=False).encode()).hexdigest()[:10]

def parse(item):
    """One folk entry -> (authors, title, journal or conference, link)."""
    t = re.sub(r"\s+", " ", item["t"]).strip()
    links = [(re.sub(r"\s+", " ", a).strip(), fix_url(u)) for a, u in item.get("links", []) if a and u]
    for k in range(len(links) - 1, 0, -1):          # Word sometimes splits one link into two
        joined = links[k - 1][0] + " " + links[k][0]
        if links[k - 1][1] == links[k][1] and joined in t:
            links[k - 1:k + 1] = [(joined, links[k][1])]
    doi = re.search(r"doi\.org/[^\s,;]+", t)
    doi = "https://" + doi.group().rstrip(".") if doi else None
    title, url = next(((a, u) for a, u in links if "doi.org/" not in a and len(a) > 12), (None, None))
    m = re.search(r"\((?:19|20)\d\d[a-z]?\)[.,:]?\s*", t)
    if m and (not title or title in t[m.end():]):
        authors, rest = t[:m.start()], t[m.end():]
    elif title and title in t:                      # "Authors: Title, Journal, 2021."
        authors, rest = t[:t.index(title)], t[t.index(title):]
    else:
        authors, _, rest = t.partition(": ")
        if not rest:
            authors, rest = "", t
    rest = re.sub(r"\s*(?:https?://)?doi\.org/\S+", "", rest)
    rest = re.sub(r"\s*\[(?:Data|Dataset|PDF)\]", "", rest, flags=re.I)
    if title and title in rest:
        pre, venue = rest.split(title, 1)
        title = (pre + title).strip()
    else:
        title, _, venue = rest.partition(". ")
    clean = lambda x: x.strip(" .,:;")
    return clean(authors) + ("." if re.search(r"\b[A-Z]$", clean(authors)) else ""), clean(title), clean(venue), url or doi

ROW = re.compile(r'<li\b[^>]*\bprow\b[^>]*>.*?</li>', re.S)
TITLE = re.compile(r'<(?:a|span)\b[^>]*class="[^"]*\bu17cabd\b[^"]*"[^>]*>(.*?)</(?:a|span)>', re.S)

def row_title(row):
    m = TITLE.search(row)
    return norm(re.sub(r"<[^>]+>", "", m.group(1))) if m else ""

def row_key(row):
    y = re.search(r'<span class="uf82c8c">(\d{4})', row)
    return row_title(row), y.group(1) if y else ""

def stamp(row, fp):
    row = re.sub(r'(<li\b[^>]*?)\s+data-src="[^"]*"', r"\1", row, count=1)
    return row.replace("<li ", f'<li data-src="{fp}" ', 1)

def make_row(item, before=""):
    """before: the present row of a changed entry; its hidden search words are kept."""
    extra = "".join(re.findall(r"<span hidden[^>]*>[^<]*</span>", before))
    authors, title, venue, url = parse(item)
    e = lambda x: html.escape(x, quote=False)
    au = re.sub(r"Hann, R\.", '<strong class="u33a219">Hann, R.</strong>', e(authors), count=1)
    head = (f'<a href="{html.escape(url)}" target="_blank" rel="noopener" class="u17cabd">{e(title)}</a>' if url
            else f'<span class="u17cabd">{e(title)}</span>')
    return ('<li class="prow kd-paper u158146 uav-icing-lab-prow">'
            f'<span class="uf82c8c">{e(item["y"])}</span><div class="u13db75 uav-icing-lab-u13db75">{head}'
            f'<p class="u9b2b5b uav-icing-lab-ue43101">{au}</p>'
            f'<p class="u23b5dc uav-icing-lab-ue43101">{e(venue)}{extra}</p></div></li>')

# ---------------------------------------------------------------- page
LIST = re.compile(r'(<ul id="publist"[^>]*>)(.*?)(</ul>)', re.S)
COUNT = re.compile(r'(<p id="pubcount"[^>]*>)\d+( publications</p>)')

def update_page(raw, items):
    """-> new page content, total number of rows, list of messages."""
    if len(LIST.findall(raw)) != 1 or len(COUNT.findall(raw)) != 1:
        sys.exit("The list (ul#publist) or the number (p#pubcount) was not found exactly once - nothing changed.")
    old = ROW.findall(LIST.search(raw).group(2))
    papers = [r for r in old if "kd-paper" in r.split(">", 1)[0]]
    rest = [r for r in old if "kd-paper" not in r.split(">", 1)[0]]
    if len(papers) < 50:
        sys.exit(f"Only {len(papers)} papers found on the page - nothing changed.")
    by_key, by_fp = {}, {}
    for r in papers:
        by_key.setdefault(row_key(r), r)
        by_key.setdefault((row_key(r)[0], ""), r)       # same title, other year (in press -> published)
        m = re.search(r'data-src="([^"]*)"', r.split(">", 1)[0])
        if m:
            by_fp[m.group(1)] = r
    fps = {fingerprint(i) for i in items}
    items = sorted(items, key=lambda i: -year_key(i["y"]))      # keeps the order within a year
    out, log, used = [], [], set()
    for i in items:
        fp = fingerprint(i)
        r = by_fp.get(fp)
        if r is None:
            key = (norm(parse(i)[1]), i["y"][:4])
            r = by_key.get(key) or by_key.get((key[0], ""))
            old_fp = re.search(r'data-src="([^"]*)"', r.split(">", 1)[0]) if r else None
            if old_fp and old_fp.group(1) in fps:       # that row belongs to another entry
                r = None
            if r is not None and old_fp:
                log.append("changed: " + parse(i)[1]); used.add(id(r)); r = make_row(i, r)
            elif r is None:
                log.append("new:     " + parse(i)[1]); r = make_row(i)
        used.add(id(r))
        out.append(stamp(r, fp))
    for r in papers:
        if id(r) not in used:
            log.append("removed: " + re.sub(r"<[^>]+>", "", TITLE.search(r).group(1) if TITLE.search(r) else r)[:120])
    if len(out) < len(papers) * (1 - MAX_SHRINK):
        sys.exit(f"The list would shrink by more than {int(MAX_SHRINK * 100)} % - nothing changed.")
    total = len(out) + len(rest)
    m = LIST.search(raw)
    new = raw[:m.start(2)] + "".join(out + rest) + raw[m.end(2):]
    new = COUNT.sub(lambda k: f"{k.group(1)}{total}{k.group(2)}", new)
    return new, total, log

HOMECOUNT = re.compile(r'(<p\b[^>]*>)(\d+)(</p>(?:(?!<p\b).)*?<p\b[^>]*>(?:<[^>]+>)*Publications and theses)', re.S)

def update_home(raw, total):
    if len(HOMECOUNT.findall(raw)) != 1:
        return None
    return HOMECOUNT.sub(lambda k: f"{k.group(1)}{total}{k.group(3)}", raw)

def token():
    if os.environ.get("WPCOM_TOKEN"):
        return os.environ["WPCOM_TOKEN"]
    need = ["WPCOM_CLIENT_ID", "WPCOM_CLIENT_SECRET", "WPCOM_USERNAME", "WPCOM_PASSWORD"]
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        print("UAV Icing Lab page not updated: missing secrets " + ", ".join(missing))
        sys.exit(0)
    body = urllib.parse.urlencode({
        "client_id": os.environ["WPCOM_CLIENT_ID"], "client_secret": os.environ["WPCOM_CLIENT_SECRET"],
        "grant_type": "password", "username": os.environ["WPCOM_USERNAME"],
        "password": os.environ["WPCOM_PASSWORD"]}).encode()
    return call("https://public-api.wordpress.com/oauth2/token", data=body)["access_token"]

def call(url, data=None, tok=None, json_body=None):
    headers = {"User-Agent": "folk-sync (richard-hann.github.io)"}
    if tok:
        headers["Authorization"] = "Bearer " + tok
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"WordPress.com answered {e.code} for {url.split('?')[0]}: {e.read().decode(errors='replace')[:500]}")

# ---------------------------------------------------------------- main
def save(page_id, content, tok, must_have):
    """Save and check that WordPress kept the page as it was sent."""
    call(BASE + str(page_id), tok=tok, json_body={"content": content})
    now = call(BASE + f"{page_id}?context=edit", tok=tok)["content"]["raw"]
    if must_have not in now:
        sys.exit(f"WordPress changed page {page_id} while saving. Please restore the last revision of the page.")

def main():
    args = sys.argv[1:]
    items = load_items()
    if "--offline" in args:
        k = args.index("--offline")
        with open(args[k + 1], encoding="utf-8") as f:
            new, total, log = update_page(f.read(), items)
        with open(args[k + 2], "w", encoding="utf-8") as f:
            f.write(new)
        print("\n".join(log + [f"{total} publications written to {args[k + 2]}"]))
        return

    tok = token()
    raw = call(BASE + f"{PAGE_ID}?context=edit", tok=tok)["content"]["raw"]
    new, total, log = update_page(raw, items)
    home = call(BASE + f"{HOME_ID}?context=edit", tok=tok)["content"]["raw"]
    new_home = update_home(home, total)
    print("\n".join(log + [f"Lab page: {total} publications."]))
    if new_home is None:
        print("Note: the number of publications was not found on the homepage and is not updated.")
    if "--dry-run" in args:
        print("Dry run - not saved.")
        return
    if new != raw:
        save(PAGE_ID, new, tok, '<input id="q"')
        print("Updated https://uavicinglab.com/publications/")
    else:
        print("Publications page already up to date.")
    if new_home is not None and new_home != home:
        save(HOME_ID, new_home, tok, "Publications and theses")
        print("Updated the number on https://uavicinglab.com/")

if __name__ == "__main__":
    main()
