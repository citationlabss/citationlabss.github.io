#!/usr/bin/env python3
"""Check data/publications.json for mistakes. Exit 1 (and explain) if anything's wrong."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pubs as P  # noqa: E402

try:
    pubs = P.load()
except json.JSONDecodeError as e:
    print(f"data/publications.json is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}")
    print("Most common cause: a missing or extra comma, or a missing quote, near that line.")
    sys.exit(1)

problems = P.validate(pubs)
for p in problems:
    print("-", p)
shown = sum(1 for p in pubs if p.get("labs"))
print(f"{len(pubs)} publications, {shown} shown on the site, {len(pubs) - shown} hidden (no labs).")
sys.exit(1 if problems else 0)
