"""Write every stored posting, with its classification, to data/postings.csv.

The file is for inspection and for hand-labelling the eval set.
Run from the project root:

    python pipeline/export.py
"""
from __future__ import annotations

import csv
import sys

from config import AGENCY_NAME, ROOT
from db import Database
from rules import location_tier

OUT = ROOT / "data" / "postings.csv"
FIELDS = ["posting_id", "company", "sector", "hq", "title", "location", "team", "posted_at",
          "status", "location_tier", "role", "level", "method", "url"]


def main() -> int:
    db = Database()
    agency_id = db.select("agencies", {"select": "id", "name": f"eq.{AGENCY_NAME}"})[0]["id"]
    companies = {c["id"]: c for c in db.select(
        "companies", {"select": "id,name,sector,hq", "agency_id": f"eq.{agency_id}", "order": "id"})}
    postings = db.select("postings", {
        "select": "id,company_id,title,location,team,posted_at,status,url,content_hash",
        "agency_id": f"eq.{agency_id}", "order": "id"})
    labels = {(c["posting_id"], c["content_hash"]): c for c in db.select(
        "classifications", {"select": "posting_id,content_hash,role_family,level,method",
                            "agency_id": f"eq.{agency_id}", "order": "posting_id"})}

    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for p in sorted(postings, key=lambda p: (companies[p["company_id"]]["name"].lower(), p["title"].lower())):
            company = companies[p["company_id"]]
            label = labels.get((p["id"], p["content_hash"]), {})
            writer.writerow({
                "posting_id": p["id"], "company": company["name"], "sector": company["sector"],
                "hq": company["hq"], "title": p["title"], "location": p["location"],
                "team": p["team"], "posted_at": (p["posted_at"] or "")[:10], "status": p["status"],
                "location_tier": location_tier(p["location"]),
                "role": label.get("role_family", ""), "level": label.get("level", ""),
                "method": label.get("method", ""), "url": p["url"],
            })
    print(f"Wrote {len(postings)} postings to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
