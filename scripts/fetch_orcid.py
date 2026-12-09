#!/usr/bin/env python3
"""
Fetch works from the ORCID profile(s) in scripts/orcid.json and add any
NEW ones to data/publications.json.

- Existing entries are never changed (your hand edits are safe).
- A work counts as "already there" if its DOI, or its title + year,
  matches an existing entry - so the same paper with a slightly
  different title on ORCID doesn't come in twice.
- New works arrive with "labs": [] which means they are NOT shown on
  the site until someone tags them (use the "Add or tag a publication"
  form with the paper's DOI). The workflow opens an issue listing them.

Pure standard library.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pubs as P  # noqa: E402

ORCID_FILE = P.ROOT / "scripts" / "orcid.json"
NEW_LIST = Path(os.environ.get("NEW_LIST_FILE", "new_untagged.md"))
API_BASE = "https://pub.orcid.org/v3.0"
HEADERS = {"Accept": "application/json"}
ORCID_ID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[0-9X]$")


def fetch_json(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            print(f"  ! HTTP {e.code} on {url} (attempt {attempt + 1}/{retries})", file=sys.stderr)
        except Exception as e:  # network hiccup
            print(f"  ! Error on {url}: {e} (attempt {attempt + 1}/{retries})", file=sys.stderr)
        time.sleep(2)
    return None


def works(orcid_id):
    data = fetch_json(f"{API_BASE}/{orcid_id}/works") or {}
    summaries = [g["work-summary"][0] for g in data.get("group", []) if g.get("work-summary")]
    codes = [s["put-code"] for s in summaries if s.get("put-code") is not None]
    full = {}
    for i in range(0, len(codes), 40):
        bulk = fetch_json(f"{API_BASE}/{orcid_id}/works/{','.join(map(str, codes[i:i + 40]))}") or {}
        for item in bulk.get("bulk", []):
            w = item.get("work")
            if w and w.get("put-code") is not None:
                full[w["put-code"]] = w
    for s in summaries:
        yield s, full.get(s.get("put-code"))


def ext_ids(summary):
    return (summary.get("external-ids") or {}).get("external-id", []) or []


def to_entry(summary, full):
    title = ((summary.get("title") or {}).get("title") or {}).get("value")
    year = ((summary.get("publication-date") or {}).get("year") or {}).get("value")
    venue = (summary.get("journal-title") or {}).get("value")
    doi, url = None, None
    for eid in ext_ids(summary):
        if (eid.get("external-id-type") or "").lower() == "doi" and not doi:
            doi = P.normalize_doi(eid.get("external-id-value"))
            url = (eid.get("external-id-url") or {}).get("value")
    if doi:
        url = f"https://doi.org/{doi}"
    if not url:
        url = (summary.get("url") or {}).get("value")
    if not url:
        for eid in ext_ids(summary):
            url = url or (eid.get("external-id-url") or {}).get("value")
    authors = []
    for c in ((full or {}).get("contributors") or {}).get("contributor") or []:
        name = (c.get("credit-name") or {}).get("value")
        if name:
            authors.append(name)
    return {
        "key": P.make_key(title, year, doi),
        "title": title or "Untitled",
        "authors": P.clean_authors(authors),
        "year": year,
        "venue": venue,
        "doi": doi,
        "url": url,
        "labs": [],
    }


def main():
    config = json.loads(ORCID_FILE.read_text())
    ids = config.get("orcids") or [config.get("orcid")]
    ids = [i for i in ids if i]
    bad = [i for i in ids if not ORCID_ID_RE.match(i)]
    if bad or not ids:
        print(f"Not valid ORCID iD(s) in {ORCID_FILE}: {bad or '(none)'}", file=sys.stderr)
        sys.exit(1)

    pubs = P.load()
    print(f"- {len(pubs)} publication(s) already in the file (left untouched)")
    added = []
    for orcid_id in ids:
        print(f"- Fetching works for ORCID {orcid_id}")
        for summary, full in works(orcid_id):
            e = to_entry(summary, full)
            if P.find(pubs, doi=e["doi"], title=e["title"], year=e["year"], key=e["key"]):
                continue
            pubs.append(e)
            added.append(e)

    P.save(pubs)
    print(f"- Added {len(added)} new publication(s)")

    if added:
        lines = [
            f"The ORCID sync found **{len(added)} new publication(s)**. They are saved but **hidden** until they're tagged with a lab.",
            "",
            "To show one: open a new **Add or tag a publication** issue, paste its DOI (or exact title), tick the labs, submit.",
            "If one shouldn't be on the site, just ignore it.",
            "",
        ]
        for e in added:
            ident = f"DOI `{e['doi']}`" if e["doi"] else f"title: *{e['title']}*"
            lines.append(f"- **{e['title']}** ({e['year'] or 'n.d.'}) — {ident}")
        NEW_LIST.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
