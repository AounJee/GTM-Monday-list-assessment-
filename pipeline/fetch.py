"""Step 1: pull open roles for every seed company and store them.

Safe to run again and again:
- a posting is matched on (company, job board id), so no duplicate rows;
- a posting that is no longer on its board is marked closed, not deleted;
- a board that fails to load is skipped, so its postings are left as they were.

Run from the project root:

    python pipeline/fetch.py
"""
from __future__ import annotations

import csv
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from boards import fetch_postings
from config import AGENCY_NAME, SEED_COMPANIES
from db import Database


def content_hash(posting: dict) -> str:
    """Hash of the fields the classifier sees. It changes only when they change."""
    text = "\n".join([posting["title"], posting["location"], posting["team"]])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    db = Database()
    run_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    agencies = db.select("agencies", {"select": "id", "name": f"eq.{AGENCY_NAME}"})
    if not agencies:
        raise SystemExit(f"No agency named {AGENCY_NAME}. Run supabase/schema.sql first.")
    agency_id = agencies[0]["id"]

    # Seed companies: insert new ones, leave existing ones in place.
    with SEED_COMPANIES.open(newline="", encoding="utf-8") as f:
        seed = {(row["ats"], row["slug"]): row for row in csv.DictReader(f)}  # one row per board
    companies = db.upsert(
        "companies",
        [{"agency_id": agency_id, "name": row["name"], "sector": row["sector"],
          "hq": row["hq"], "ats": row["ats"], "slug": row["slug"]} for row in seed.values()],
        on_conflict="agency_id,ats,slug",
        returning=True,
    )

    # What is already stored, so new postings can be counted.
    stored = db.select("postings", {"select": "company_id,source_id",
                                    "agency_id": f"eq.{agency_id}", "order": "id"})
    known = {(row["company_id"], row["source_id"]) for row in stored}

    with ThreadPoolExecutor(max_workers=8) as pool:
        boards = list(pool.map(lambda c: fetch_postings(c["ats"], c["slug"]), companies))

    seen = new = closed = 0
    failed: list[str] = []
    for company, postings in zip(companies, boards):
        if postings is None:
            failed.append(company["name"])
            continue
        rows = [{
            "agency_id": agency_id,
            "company_id": company["id"],
            "source_id": posting["source_id"],
            "title": posting["title"],
            "location": posting["location"],
            "team": posting["team"],
            "url": posting["url"],
            "posted_at": posting["posted_at"],
            "content_hash": content_hash(posting),
            "status": "open",
            "closed_at": None,
            "last_seen_at": run_at,
        } for posting in postings]
        if rows:
            db.upsert("postings", rows, on_conflict="company_id,source_id")
        seen += len(rows)
        new += sum(1 for row in rows if (row["company_id"], row["source_id"]) not in known)

        # Anything still open that this run did not see has left the board.
        closed += db.update(
            "postings",
            {"company_id": f"eq.{company['id']}", "status": "eq.open", "last_seen_at": f"lt.{run_at}"},
            {"status": "closed", "closed_at": run_at},
        )

    print(f"Run at: {run_at}")
    print(f"Companies: {len(companies)}")
    print(f"Open postings seen: {seen}")
    print(f"New postings stored: {new}")
    print(f"Postings marked closed: {closed}")
    print(f"Boards that failed to load: {len(failed)}" + (f" ({', '.join(failed)})" if failed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
