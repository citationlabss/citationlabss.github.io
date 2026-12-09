# Citation Labs website

Live at https://citationlabss.github.io/ — a single page (`index.html`)
that reads its publication lists from `data/publications.json`.

---

## ➕ Adding a publication (the easy way)

1. Go to the repo on GitHub → **Issues** → **New issue** →
   **Add or tag a publication**.
2. Paste the **DOI** and tick the **labs** it belongs to.
3. Press **Submit**.

That's it. Within about a minute a bot fills in the title, authors,
year and journal from Crossref, saves it, replies on the issue with what
it added, and closes the issue. The paper appears on the site shortly
after.

- **No DOI?** (talk, chapter, older work) Leave DOI empty and fill in
  Title, Authors (one per line), Year, Journal/venue and Link.
- **Something came out wrong?** Edit the issue (… → *Edit*) — the bot
  runs again and updates the entry. Anything you type in the optional
  boxes overrides what Crossref returned.
- **Change which labs an existing paper is in?** Same form: put in its
  DOI (or its exact title) and tick the labs you want. The ticked labs
  **replace** its current ones.
- Only people with write access to the repo can add publications this
  way; issues from anyone else are ignored.

## 🔄 Automatic ORCID sync

Every Monday (or on demand: **Actions → Sync Publications → Run
workflow**) the site checks the ORCID profile(s) in `scripts/orcid.json`
and saves any **new** works.

New works are saved **hidden** (no labs yet). The bot opens an issue
titled *"New publications from ORCID need lab tags"* listing them. To
show one, use the **Add or tag a publication** form with its DOI.
Anything you don't want on the site, just ignore.

The sync never changes or re-adds an entry that's already in the file
(matched by DOI, or by title + year), so your edits are always safe.

To sync from several people, change `scripts/orcid.json` to:

```json
{ "orcids": ["0000-0001-8787-6416", "0000-0002-0185-7108"] }
```

Duplicates across profiles are skipped automatically.

---

## Editing by hand (if you prefer)

Everything lives in **one file**, `data/publications.json`. Each entry:

```json
{
  "key": "10.1007/s11192-025-05527-4",
  "title": "Citation dynamics and altmetric trends of retracted publications ...",
  "authors": ["Devanath P R", "Rupesh Kumar A"],
  "year": "2026",
  "venue": "Scientometrics",
  "doi": "10.1007/s11192-025-05527-4",
  "url": "https://doi.org/10.1007/s11192-025-05527-4",
  "labs": ["retractions", "altmetrics"]
}
```

- `labs` decides where it shows. Empty `[]` = hidden.
- `key` just has to be unique — the DOI in lowercase is easiest.
  It's never shown on the site.
- Any field except `key` and `title` can be `null`.

Valid lab ids:

| id | Lab |
|---|---|
| `altmetrics` | Altmetrics |
| `context` | Citation Context Analysis |
| `inequality` | Citation Inequality / Concentration / Skewness |
| `trends` | Citation Trends |
| `content` | Content Analysis |
| `conventional` | Conventional Citation Impact Metrics |
| `interdisciplinarity` | Interdisciplinarity |
| `evaluation` | Research Evaluation |
| `retractions` | Research Ethics and Integrity |

After every change a check (**Actions → Check publications data**)
runs. If it goes red, open it: it tells you the exact line with the
problem (usually a missing or extra comma) or which entry is a
duplicate. You can run the same check locally with
`python scripts/validate.py`.

## Search engines (Google)

The publication list, the "N publications" line and the team details
(as structured data) are written straight into `index.html` by
`scripts/build_static.py`, so Google can read every paper title without
running JavaScript. The workflows run it automatically whenever
publications change — including hand edits to `publications.json` — and
also refresh `sitemap.xml`. Don't edit the parts of `index.html` between
the `<!-- PUBLICATIONS:START -->`, `FACTS` and `JSONLD` markers by hand;
they get overwritten.

## Files

```
index.html                                  the website
data/publications.json                      every publication + its labs
scripts/pubs.py                             shared helpers (lab list, checks)
scripts/add_from_issue.py                   used by the issue form
scripts/fetch_orcid.py                      the ORCID sync
scripts/validate.py                         the data check
scripts/build_static.py                     writes the list into index.html for Google
robots.txt, sitemap.xml                     tell search engines what to index
scripts/orcid.json                          which ORCID profile(s) to sync
.github/ISSUE_TEMPLATE/add-publication.yml  the "Add or tag a publication" form
.github/workflows/add-publication.yml       runs when that form is submitted
.github/workflows/sync-publications.yml     weekly ORCID sync
.github/workflows/validate.yml              data check on every change
```

**Research areas and the map:** the map at the top of the page and the
area descriptions both come from the `LABS` list in the script near the
bottom of `index.html`. To change an area's description, edit its
`desc` there. **Interdisciplinarity** sits in the centre of the map,
linked to every area. It automatically lists every paper tagged with
two or more areas, so you don't need to tag papers with it (you still
can, to include a single-area paper).

**Adding a new research area:** add a line to `LABS` in `index.html`,
add the id + name to `LABS` in `scripts/pubs.py`, and add the name as a
checkbox in `.github/ISSUE_TEMPLATE/add-publication.yml`.
