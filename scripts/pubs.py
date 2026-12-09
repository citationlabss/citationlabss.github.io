"""
Shared helpers for data/publications.json.

Used by:
  scripts/add_from_issue.py  - the "Add a publication" form on GitHub
  scripts/fetch_orcid.py     - the weekly ORCID sync
  scripts/validate.py        - the check that runs on every change

Pure standard library, so nothing needs installing.
"""

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB_FILE = ROOT / "data" / "publications.json"

# Lab id -> name shown on the site. The names must match the checkbox
# labels in .github/ISSUE_TEMPLATE/add-publication.yml.
LABS = {
    "altmetrics": "Altmetrics",
    "context": "Citation Context Analysis",
    "inequality": "Citation Inequality / Concentration / Skewness",
    "trends": "Citation Trends",
    "content": "Content Analysis",
    "conventional": "Conventional Citation Impact Metrics",
    "interdisciplinarity": "Interdisciplinarity",
    "evaluation": "Research Evaluation",
    "retractions": "Research Ethics and Integrity",
}

FIELDS = ["key", "title", "authors", "year", "venue", "doi", "url", "labs"]

DOI_RE = re.compile(r"(10\.\d{4,9}/[^\s\"<>]+)", re.I)
HONORIFIC_RE = re.compile(r"^(dr|mr|ms|mrs|prof)\.?\s+", re.I)


def normalize_doi(value):
    """Return a bare lowercase DOI from '10.x/y', 'doi:10.x/y' or a doi.org URL, else None."""
    if not value:
        return None
    m = DOI_RE.search(str(value).strip())
    if not m:
        return None
    return m.group(1).rstrip("/.,;").lower() or None


def norm_title(title):
    t = unicodedata.normalize("NFKD", title or "").lower()
    return re.sub(r"[^a-z0-9]+", "", t)


def slug_key(title, year):
    base = re.sub(r"[^a-z0-9]+", "-", (title or "untitled").lower()).strip("-")
    return f"{base}::{year or 'n.d.'}"


def make_key(title, year, doi):
    return normalize_doi(doi) or slug_key(title, year)


def clean_authors(authors):
    out = []
    for a in authors or []:
        a = HONORIFIC_RE.sub("", str(a)).strip()
        if a:
            out.append(a)
    return out


def load():
    data = json.loads(PUB_FILE.read_text(encoding="utf-8"))
    pubs = data.get("publications", [])
    for p in pubs:
        p.setdefault("labs", [])
    return pubs


def save(pubs):
    pubs = sorted(pubs, key=lambda p: (str(p.get("year") or "0"), p.get("title") or ""), reverse=True)
    pubs = [{f: p.get(f) for f in FIELDS} for p in pubs]
    PUB_FILE.write_text(
        json.dumps(
            {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "publications": pubs},
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def find(pubs, doi=None, title=None, year=None, key=None):
    """Find an existing entry: same DOI, same key, or same title (+ year if both known)."""
    d = normalize_doi(doi)
    nt = norm_title(title) if title else None
    for p in pubs:
        if key and p.get("key") == key:
            return p
        if d and normalize_doi(p.get("doi")) == d:
            return p
        if nt and norm_title(p.get("title")) == nt:
            if not year or not p.get("year") or str(p.get("year")) == str(year):
                return p
    return None


def validate(pubs):
    """Return a list of human-readable problems (empty list = all good)."""
    problems = []
    seen_keys, seen_dois = {}, {}
    for i, p in enumerate(pubs):
        label = f"#{i + 1} \"{(p.get('title') or '?')[:60]}\""
        if not p.get("key"):
            problems.append(f"{label}: missing \"key\"")
        elif p["key"] in seen_keys:
            problems.append(f"{label}: key is used twice (also {seen_keys[p['key']]})")
        else:
            seen_keys[p["key"]] = label
        if not p.get("title"):
            problems.append(f"{label}: missing \"title\"")
        if p.get("doi"):
            d = normalize_doi(p["doi"])
            if not d:
                problems.append(f"{label}: \"doi\" doesn't look like a DOI: {p['doi']}")
            elif d in seen_dois:
                problems.append(f"{label}: same DOI as {seen_dois[d]} (duplicate?)")
            else:
                seen_dois[d] = label
        labs = p.get("labs")
        if not isinstance(labs, list):
            problems.append(f"{label}: \"labs\" must be a list like [\"altmetrics\"]")
        else:
            for lab in labs:
                if lab not in LABS:
                    problems.append(f"{label}: unknown lab id \"{lab}\" (valid: {', '.join(LABS)})")
        if not isinstance(p.get("authors") or [], list):
            problems.append(f"{label}: \"authors\" must be a list of names")
    return problems
