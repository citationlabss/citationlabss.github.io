#!/usr/bin/env python3
"""
Write the publication list straight into index.html, so search engines
(and anyone with JavaScript off) can read every paper title, author and
journal. The page's JavaScript still redraws the list on load as usual.

Also refreshes:
  - the "N publications across N research areas" line
  - the structured data (JSON-LD) that tells Google who the team is
  - sitemap.xml

Run automatically by the GitHub workflows whenever publications change.
You can also run it by hand: python scripts/build_static.py
"""

import html
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pubs as P  # noqa: E402

SITE = "https://citationlabss.github.io/"
INDEX = P.ROOT / "index.html"
SITEMAP = P.ROOT / "sitemap.xml"
HUB = "interdisciplinarity"

# Display names, matching LABS in index.html
NAMES = {
    "altmetrics": "Altmetrics",
    "context": "Citation context analysis",
    "inequality": "Citation inequality, concentration and skewness",
    "trends": "Citation trends",
    "content": "Content analysis",
    "conventional": "Conventional citation impact metrics",
    "evaluation": "Research evaluation",
    "retractions": "Research ethics and integrity",
    HUB: "Interdisciplinarity",
}


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[.,]", "", str(s or "").lower())).strip()


def areas_of(p):
    ids = [i for i in (p.get("labs") or []) if i in NAMES]
    ring = [i for i in ids if i != HUB]
    if len(ring) >= 2 and HUB not in ids:
        ids.append(HUB)
    return ids


def team_from_html(page):
    """Read name, role and profile links of each team member from the Team section."""
    people = []
    for li in re.findall(r'<li class="person[^"]*">(.*?)</li>', page, flags=re.S):
        name = re.search(r'<p class="name">([^<]+)</p>', li)
        if not name:
            continue
        role = re.search(r'<p class="role">([^<]+)</p>', li)
        links = [html.unescape(u) for u in re.findall(r'<a href="([^"]+)"', li) if u.startswith("http")]
        people.append({"name": html.unescape(name.group(1).strip()),
                       "role": html.unescape(role.group(1).strip()) if role else None,
                       "links": links})
    return people


def is_member(author, members):
    a = norm(author)
    if len(a) <= 3:
        return False
    return any(m == a or m.startswith(a + " ") or a.startswith(m + " ") for m in members)


def render_pub(p, members):
    authors = ", ".join(f"<b>{esc(a)}</b>" if is_member(a, members) else esc(a) for a in (p.get("authors") or []))
    title = f'<a href="{esc(p["url"])}">{esc(p["title"])}</a>' if p.get("url") else esc(p["title"])
    source = ", ".join(x for x in [f"<i>{esc(p['venue'])}</i>" if p.get("venue") else "", esc(p.get("year") or "")] if x)
    doi = f'<a href="https://doi.org/{esc(p["doi"])}">doi:{esc(p["doi"])}</a>' if p.get("doi") else ""
    tags = "".join(f'<button type="button" class="tag" data-lab="{i}">{esc(NAMES[i])}</button>'
                   for i in p["areas"] if i != HUB)
    out = [f'<li class="pub">', f'  <p class="pub-title">{title}</p>']
    if authors:
        out.append(f'  <p class="pub-authors">{authors}</p>')
    out.append(f'  <p class="pub-source">{source}{doi}</p>')
    if tags:
        out.append(f'  <div class="pub-tags">{tags}</div>')
    out.append("</li>")
    return "\n".join(out)


def replace_between(page, name, content):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), flags=re.S)
    if not pattern.search(page):
        print(f"! Markers {start} ... {end} not found in index.html", file=sys.stderr)
        sys.exit(1)
    return pattern.sub(lambda _m: f"{start}\n{content}\n{end}", page)


def main():
    page = INDEX.read_text(encoding="utf-8")
    original = page
    people = team_from_html(page)
    members = [norm(p["name"]) for p in people]

    pubs = []
    for p in P.load():
        p = dict(p, areas=areas_of(p))
        if p["areas"]:
            pubs.append(p)
    pubs.sort(key=lambda p: p.get("title") or "")
    pubs.sort(key=lambda p: str(p.get("year") or ""), reverse=True)

    # Publication list, grouped by year
    by_year = {}
    for p in pubs:
        by_year.setdefault(p.get("year") or "Undated", []).append(p)
    blocks = []
    for y in sorted(by_year, reverse=True):
        items = "\n".join(render_pub(p, members) for p in by_year[y])
        blocks.append(f'<section class="year" aria-label="{esc(y)}">\n<h3><span>{esc(y)}</span></h3>\n'
                      f'<ol class="pubs">\n{items}\n</ol>\n</section>')
    page = replace_between(page, "PUBLICATIONS", "\n".join(blocks))

    # Facts line under the introduction
    years = [int(p["year"]) for p in pubs if str(p.get("year") or "").isdigit()]
    areas = {a for p in pubs for a in p["areas"]}
    n = len(pubs)
    facts = (f"<strong>{n} publication{'s' if n != 1 else ''}</strong> across "
             f"<strong>{len(areas)} research areas</strong>" + (f" since {min(years)}." if years else "."))
    page = replace_between(page, "FACTS", facts)

    # Structured data: who the lab is, for Google
    org = {
        "@context": "https://schema.org",
        "@type": "ResearchOrganization",
        "name": "Citation Labs",
        "url": SITE,
        "description": "A research group at Tumkur University studying citations, altmetrics, citation context, "
                       "citation inequality, research evaluation and research integrity.",
        "parentOrganization": {"@type": "CollegeOrUniversity", "name": "Tumkur University"},
        "knowsAbout": [v for k, v in NAMES.items()] + ["Scientometrics", "Bibliometrics"],
        "member": [
            {k: v for k, v in {"@type": "Person", "name": p["name"], "jobTitle": p["role"],
                               "sameAs": p["links"] or None}.items() if v}
            for p in people
        ],
    }
    page = replace_between(page, "JSONLD",
                           '<script type="application/ld+json">\n'
                           + json.dumps(org, indent=2, ensure_ascii=False) + "\n</script>")

    if page == original and SITEMAP.exists():
        print("- index.html already up to date")
        return
    INDEX.write_text(page, encoding="utf-8")

    SITEMAP.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url>\n    <loc>{SITE}</loc>\n    <lastmod>{date.today().isoformat()}</lastmod>\n  </url>\n"
        "</urlset>\n",
        encoding="utf-8",
    )
    print(f"- Wrote {n} publications and {len(people)} team members into index.html; updated sitemap.xml")


if __name__ == "__main__":
    main()
