# scripts/

Utility scripts for the Academic Pages template.

## `make-og-image.py`

Generates the default Open Graph / social preview image at
`images/og-image.png` (1200x630 PNG) used by `_includes/seo.html` when a page
does not define its own header image.

```
python3 scripts/make-og-image.py
```

Requirements:

- Python 3 with [Pillow](https://python-pillow.org) (`pip install Pillow`)
- A TrueType font; defaults to DejaVu Sans (`/usr/share/fonts/truetype/dejavu`),
  override with the `FONT_DIR` environment variable
- The site favicon at `images/favicon-512x512.png` (already in the template);
  it is composited as the card logo

The output is byte-reproducible for a given Pillow/font version and is committed
to the repo, so the build itself does not need Pillow.

## `push_uavicinglab.py`

Copies the publication list from folk.ntnu.no to https://uavicinglab.com/publications/
(WordPress.com, site 259951234, page 229; the website before 23 December 2026 was site 189910960).
Runs at the end of the nightly "Sync from folk.ntnu.no" Action.

- Source: `markdown_generator/folk_snapshot.json` plus
  `markdown_generator/uavicinglab_extra_pubs.json` (lab papers without Hann).
- Left out: entries with Hermanson, theses. The theses on the lab page stay hand-edited.
- An entry that has not changed on folk keeps its row on the page, including corrections made in
  WordPress. New and changed entries get a new row, deleted entries are removed.
- Also updates the number of publications above the list and on the homepage (page 180).
- Stops if the list is not found or would shrink by more than 30 %.
- Needs the repo secrets `WPCOM_CLIENT_ID`, `WPCOM_CLIENT_SECRET` (an app from
  https://developer.wordpress.com/apps/), `WPCOM_USERNAME`, `WPCOM_PASSWORD`
  (with two-step login: an application password). Without them the step is skipped.

```
python3 scripts/push_uavicinglab.py --dry-run                      # login, show changes, save nothing
python3 scripts/push_uavicinglab.py --offline page.html out.html   # test on a saved page, no login
```
