"""Step 3: sort every company into open role, other signal or no signal.

- Open role: the company has an open role Northbeam places, in a place it covers.
- Other signal: no such role, but 4 or more engineering or data and ML roles
  posted in the last 30 days in a place Northbeam covers.
- No signal: everything else.

Protected clients keep their list but carry the date until which they are off limits.
The result is stored in the accounts table, one row per company per week, and
written to data/lists.csv for inspection.

Run from the project root:

    python pipeline/lists.py
"""
from __future__ import annotations

import csv
import re
import sys
from datetime import date, datetime, timedelta, timezone

from config import AGENCY_NAME, ROOT
from db import Database
from rules import location_allowed, location_tier, role_qualifies

OUT = ROOT / "data" / "lists.csv"
SURGE_ROLES = 4          # "4 or more roles in one function within 30 days"
SURGE_DAYS = 30
PROTECTED_MONTHS = 12    # call notes: off limits for 12 months after the last fee

_DATA_ML = re.compile(r"machine learning|\bml\b|\bai\b|\bdata\b|research|analytics", re.I)
_ENGINEERING = re.compile(r"engineer|software|platform|infrastructure|technology|developer|devops|security", re.I)
FUNCTION_NAMES = {"data_ml": "data and ML", "engineering": "engineering"}


def function_of(title: str, team: str) -> str:
    """The function a posting belongs to, from its team, or its title when no team is given."""
    text = team or title
    if _DATA_ML.search(text):
        return "data_ml"
    if _ENGINEERING.search(text):
        return "engineering"
    return "other"


def week_start(today: date) -> date:
    """The Monday the list is delivered on: today if it is a Monday, else the next one."""
    return today + timedelta(days=(7 - today.weekday()) % 7)


def protected_until(last_fee: date) -> date:
    """The first day a protected client may be contacted again."""
    months = last_fee.month - 1 + PROTECTED_MONTHS
    year, month = last_fee.year + months // 12, months % 12 + 1
    day = min(last_fee.day, [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28,
                             31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return date(year, month, day)


def normalise(name: str) -> str:
    return "".join(re.findall(r"[a-z0-9]+", name.lower()))


def nice_date(day: str) -> str:
    return datetime.strptime(day, "%Y-%m-%d").strftime("%d %b %Y").lstrip("0")


def build_lists(companies: list[dict], postings: list[dict], protected: list[dict], today: date) -> list[dict]:
    """One row per company. Postings carry role and level from the classifier."""
    blocked = {normalise(p["company_name"]): protected_until(date.fromisoformat(p["last_fee_date"]))
               for p in protected}
    by_company: dict[str, list[dict]] = {}
    for posting in postings:
        by_company.setdefault(posting["company_id"], []).append(posting)
    since = (today - timedelta(days=SURGE_DAYS)).isoformat()

    rows = []
    for company in companies:
        own = by_company.get(company["id"], [])
        in_area = [p for p in own
                   if location_allowed(location_tier(p["location"]), company["hq"], today)]

        # Roles Northbeam places. A Data Engineer counts only beside an open ML role.
        has_ml_role = any(p["role"] == "ml_engineer" for p in own)
        placeable = [p for p in in_area
                     if role_qualifies(p["role"], p["level"])
                     and (p["role"] == "ml_engineer" or has_ml_role)]

        row = {"company_id": company["id"], "company": company["name"], "list": "no_signal",
               "signal": "", "signal_date": None, "source_url": "", "open_roles": len(placeable),
               "protected_until": None}

        if placeable:
            newest = max(placeable, key=lambda p: p["posted_at"] or "")
            more = f", and {len(placeable) - 1} more" if len(placeable) > 1 else ""
            row.update(list="open_role",
                       signal=f"{newest['title']} open since {nice_date(newest['posted_at'][:10])}{more}",
                       signal_date=newest["posted_at"][:10], source_url=newest["url"])
        else:
            recent: dict[str, list[dict]] = {}
            for p in in_area:
                if (p["posted_at"] or "")[:10] >= since:
                    recent.setdefault(function_of(p["title"], p["team"]), []).append(p)
            surges = [(name, items) for name, items in recent.items()
                      if name in FUNCTION_NAMES and len(items) >= SURGE_ROLES]
            if surges:
                name, items = max(surges, key=lambda s: len(s[1]))
                newest = max(items, key=lambda p: p["posted_at"])
                row.update(list="other_signal",
                           signal=f"{len(items)} {FUNCTION_NAMES[name]} roles posted in the last {SURGE_DAYS} days",
                           signal_date=newest["posted_at"][:10], source_url=newest["url"])

        until = blocked.get(normalise(company["name"]))
        if until and today < until:
            row["protected_until"] = until.isoformat()
        rows.append(row)
    return rows


def main() -> int:
    db = Database()
    today = datetime.now(timezone.utc).date()
    agency_id = db.select("agencies", {"select": "id", "name": f"eq.{AGENCY_NAME}"})[0]["id"]
    scope = {"agency_id": f"eq.{agency_id}"}

    companies = db.select("companies", {**scope, "select": "id,name,hq", "order": "id"})
    postings = db.select("postings", {**scope, "status": "eq.open", "order": "id",
                                      "select": "id,company_id,title,team,location,posted_at,url,content_hash"})
    labels = {(c["posting_id"], c["content_hash"]): c for c in db.select(
        "classifications", {**scope, "select": "posting_id,content_hash,role_family,level",
                            "order": "posting_id"})}
    protected = db.select("protected_clients", {**scope, "select": "company_name,last_fee_date",
                                                "order": "company_name"})
    for posting in postings:
        label = labels.get((posting["id"], posting["content_hash"]), {})
        posting["role"] = label.get("role_family", "other")
        posting["level"] = label.get("level", "mid")

    rows = build_lists(companies, postings, protected, today)
    week = week_start(today).isoformat()
    db.upsert("accounts", [{
        "agency_id": agency_id, "company_id": r["company_id"], "week_start": week,
        "list": r["list"], "signal": r["signal"], "signal_date": r["signal_date"],
        "source_url": r["source_url"], "open_roles": r["open_roles"],
        "protected_until": r["protected_until"],
    } for r in rows], on_conflict="agency_id,company_id,week_start")

    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        fields = ["company", "list", "signal", "signal_date", "open_roles", "protected_until", "source_url"]
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["list"] != "open_role", r["list"] != "other_signal",
                                                     r["company"].lower())))

    print(f"Week starting: {week} (pilot week {(today - date(2026, 12, 3)).days // 7 + 1})")
    for name in ("open_role", "other_signal", "no_signal"):
        print(f"{name}: {sum(1 for r in rows if r['list'] == name)}")
    print(f"Protected, not to be contacted: {sum(1 for r in rows if r['protected_until'])}")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
