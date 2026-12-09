#!/usr/bin/env python3
"""
Turn an "Add a publication" issue (the form in
.github/ISSUE_TEMPLATE/add-publication.yml) into an entry in
data/publications.json.

- If a DOI is given, title/authors/year/journal/link are looked up on
  Crossref automatically. Anything typed into the form wins over Crossref.
- If the publication is already in the file (same DOI or same title),
  the existing entry is updated instead: the ticked labs replace its
  labs, and any field you filled in replaces that field. This is also
  how you tag papers that came in from the ORCID sync.

Reads the issue text from the ISSUE_BODY environment variable.
Writes a Markdown reply to reply.md (posted as a comment by the workflow).
Exit code 0 = saved, 1 = problem (reply.md explains what to fix).
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pubs as P  # noqa: E402

REPLY = Path(os.environ.get("REPLY_FILE", "reply.md"))
NO_RESPONSE = {"", "_no response_", "none", "n/a", "-"}

HEADINGS = {
    "doi": "doi",
    "title": "title",
    "authors": "authors",
    "year": "year",
    "journal / venue": "venue",
    "link": "url",
    "labs": "labs",
}


def parse_form(body):
    fields = {}
    for block in re.split(r"^###\s+", body or "", flags=re.M)[1:]:
        heading, _, value = block.partition("\n")
        name = HEADINGS.get(heading.strip().lower())
        if name:
            value = value.strip()
            fields[name] = "" if value.lower() in NO_RESPONSE else value
    return fields


def parse_labs(text):
    by_name = {name.lower(): lab_id for lab_id, name in P.LABS.items()}
    labs = []
    for m in re.finditer(r"^\s*-\s*\[[xX]\]\s*(.+?)\s*$", text or "", flags=re.M):
        label = m.group(1).strip().lower()
        lab_id = by_name.get(label) or (label if label in P.LABS else None)
        if lab_id and lab_id not in labs:
            labs.append(lab_id)
    return labs


def parse_authors(text):
    if not text:
        return []
    parts = re.split(r"\n|;", text) if ("\n" in text or ";" in text) else text.split(",")
    return P.clean_authors(a.strip(" -*\t") for a in parts)


def crossref(doi):
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
    req = urllib.request.Request(url, headers={"User-Agent": "citationlabs-site (https://citationlabss.github.io)"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            msg = json.loads(r.read().decode("utf-8"))["message"]
    except (urllib.error.URLError, ValueError, KeyError, TimeoutError) as e:
        print(f"Crossref lookup failed for {doi}: {e}", file=sys.stderr)
        return {}
    authors = []
    for a in msg.get("author", []):
        name = " ".join(x for x in [a.get("given"), a.get("family")] if x) or a.get("name")
        if name:
            authors.append(name)
    year = None
    for k in ("published-print", "published-online", "issued", "created"):
        parts = (msg.get(k) or {}).get("date-parts") or [[None]]
        if parts[0] and parts[0][0]:
            year = str(parts[0][0])
            break
    title = " ".join((msg.get("title") or [""])[0].split())
    return {
        "title": title or None,
        "authors": authors,
        "year": year,
        "venue": (msg.get("container-title") or [None])[0],
        "url": f"https://doi.org/{doi}",
    }


def fail(msg):
    REPLY.write_text(f"⚠️ **Not added yet.** {msg}\n\nEdit this issue (… menu → *Edit*) to fix it and it will be retried automatically.\n")
    sys.exit(1)


def main():
    form = parse_form(os.environ.get("ISSUE_BODY", ""))
    labs = parse_labs(form.get("labs", ""))

    doi_text = form.get("doi", "")
    doi = P.normalize_doi(doi_text)
    if doi_text and not doi:
        fail(f"`{doi_text}` doesn't look like a DOI. A DOI starts with `10.` — e.g. `10.1007/s11192-025-05527-4`. Leave the box empty if there is none.")

    given = {
        "title": " ".join(form.get("title", "").split()) or None,
        "authors": parse_authors(form.get("authors", "")),
        "year": (re.search(r"\b(19|20)\d{2}\b", form.get("year", "")) or [None])[0],
        "venue": form.get("venue") or None,
        "url": form.get("url") or None,
    }
    if form.get("year") and not given["year"]:
        fail(f"Couldn't read a year from `{form['year']}`.")

    pubs = P.load()
    existing = P.find(pubs, doi=doi, title=given["title"], year=given["year"])

    if not labs:
        fail("Tick at least one lab — otherwise the paper won't show up anywhere on the site.")

    if existing:
        before = list(existing.get("labs") or [])
        existing["labs"] = labs
        changed = [f for f, v in given.items() if v]
        for f in changed:
            existing[f] = given[f]
        if doi and not existing.get("doi"):
            existing["doi"] = doi
        P.save(pubs)
        lab_names = ", ".join(P.LABS[l] for l in labs)
        extra = f" Also updated: {', '.join(changed)}." if changed else ""
        REPLY.write_text(
            f"✅ **Updated an existing entry:** {existing['title']}\n\n"
            f"Labs: {lab_names} (was: {', '.join(before) or 'none — it was hidden'}).{extra}\n\n"
            "It will be live on the site in about a minute.\n"
        )
        return

    looked_up = crossref(doi) if doi else {}
    entry = {
        "title": given["title"] or looked_up.get("title"),
        "authors": given["authors"] or P.clean_authors(looked_up.get("authors")),
        "year": given["year"] or looked_up.get("year"),
        "venue": given["venue"] or looked_up.get("venue"),
        "doi": doi,
        "url": given["url"] or looked_up.get("url") or (f"https://doi.org/{doi}" if doi else None),
        "labs": labs,
    }
    if not entry["title"]:
        if doi:
            fail(f"Couldn't look up DOI `{doi}` on Crossref (it may be too new or registered elsewhere). Please fill in at least the **Title**, **Authors** and **Year** boxes.")
        fail("Please give either a **DOI** or a **Title**.")

    # A Crossref title might match something already in the file under a different DOI/none.
    dup = P.find(pubs, title=entry["title"], year=entry["year"])
    if dup:
        fail(f"This looks like a paper that's already on the site: *{dup['title']}* ({dup.get('year')}). To change its labs, put its DOI or exact title in the form.")

    entry["key"] = P.make_key(entry["title"], entry["year"], doi)
    pubs.append(entry)
    problems = P.validate(pubs)
    if problems:
        fail("The data check found a problem:\n\n" + "\n".join(f"- {x}" for x in problems))
    P.save(pubs)

    source = " (details filled in from Crossref)" if looked_up else ""
    REPLY.write_text(
        f"✅ **Added**{source}:\n\n"
        f"> **{entry['title']}**  \n"
        f"> {', '.join(entry['authors']) or '(no authors)'} · {entry['venue'] or '—'} · {entry['year'] or 'n.d.'}  \n"
        f"> {entry['url'] or '(no link)'}\n\n"
        f"Labs: {', '.join(P.LABS[l] for l in labs)}\n\n"
        "It will be live on the site in about a minute. If anything above is wrong, edit this issue and it will be updated.\n"
    )


if __name__ == "__main__":
    main()
