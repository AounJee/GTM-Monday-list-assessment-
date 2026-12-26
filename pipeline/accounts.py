"""Step 4: rank the top 20 accounts and write a contact and first message for each.

How the score works, in one sentence:
    An open role we place scores highest and a hiring surge next; both lose
    points as the signal ages, and extra qualifying roles add a few.

Contacts and fit notes come from pipeline/seed/account_research.csv, which a
person fills in from public sources. Messages are built from templates using
only stored facts, so nothing in them can be invented.

Run from the project root, after lists.py:

    python pipeline/accounts.py
"""
from __future__ import annotations

import csv
import hashlib
import re
import sys
from datetime import date, datetime, timezone

from config import AGENCY_NAME, ROOT
from db import Database
from lists import week_start

RESEARCH = ROOT / "pipeline" / "seed" / "account_research.csv"
OUT = ROOT / "data" / "top20.csv"
TOP_N = 20
MAX_NOTE_CHARS = 300     # LinkedIn's limit for a connection note
STALE_DAYS = 60

SCORE_SENTENCE = ("An open role we place scores highest and a hiring surge next; both lose points "
                  "as the signal ages, and extra qualifying roles add a few.")


def score(account: dict, today: date) -> tuple[int, str]:
    """Return (points, the working behind them)."""
    is_role = account["list"] == "open_role"
    base = 50 if is_role else 30
    days = (today - date.fromisoformat(account["signal_date"])).days
    freshness = max(0, 30 - days // 3)                       # 30 points today, 0 after 90 days
    extra = min(10, 5 * max(0, account["open_roles"] - 1))   # 5 per extra role, up to 10
    working = (f"{'Open role' if is_role else 'Hiring surge'} {base} + freshness {freshness} "
               f"({days} days old) + extra roles {extra}")
    return base + freshness + extra, working


def short_role(title: str) -> str:
    """'Senior AI Engineer - Remote (UK)' becomes 'Senior AI Engineer'."""
    return re.split(r" - | \(", title)[0].strip()


def day_month(day: str) -> str:
    return datetime.strptime(day, "%Y-%m-%d").strftime("%d %B").lstrip("0")


def first_message(account: dict, company: str, contact_name: str, today: date) -> str:
    """A LinkedIn connection note in Alex's voice, built only from stored facts."""
    signal_day = account["signal_date"]
    days = (today - date.fromisoformat(signal_day)).days

    if account["list"] == "open_role":
        role = short_role(account["signal"].split(" open since ")[0])
        if days <= 30:
            fact = f"{company} posted a {role} role on {day_month(signal_day)}."
            offer = "If the search runs slow, I can help."
        else:
            owner = f"{company}'" if company.endswith("s") else f"{company}'s"
            fact = f"{owner} {role} role has been open since {day_month(signal_day)}."
            offer = "If it is proving hard to fill, I can help."
        about = "I run Northbeam Talent in London. We place senior data and ML engineers."
        close = "Glad to connect either way."
    else:
        count, function = re.match(r"(\d+) (.+) roles posted", account["signal"]).groups()
        fact = f"{company} has posted {count} {function} roles in the last 30 days."
        about = "I run Northbeam Talent in London. We place senior data and ML engineers."
        offer = "If ML hiring is part of the plan, I'd like to hear what you need."
        close = ""

    first_name = contact_name.split()[0] if contact_name else ""
    opening = f"{first_name}, {fact}" if first_name else fact
    message = " ".join(part for part in [opening, about, offer, close] if part) + "\n\nAlex"
    if len(message) > MAX_NOTE_CHARS:      # a long job title: drop the closing line to fit
        message = " ".join([opening, about, offer]) + "\n\nAlex"
    return message


def main() -> int:
    db = Database()
    today = datetime.now(timezone.utc).date()
    week = week_start(today).isoformat()
    agency_id = db.select("agencies", {"select": "id", "name": f"eq.{AGENCY_NAME}"})[0]["id"]
    scope = {"agency_id": f"eq.{agency_id}"}

    companies = {c["id"]: c["name"] for c in db.select("companies", {**scope, "select": "id,name", "order": "id"})}
    accounts = db.select("accounts", {**scope, "week_start": f"eq.{week}", "order": "id",
                                      "select": "id,company_id,list,signal,signal_date,source_url,open_roles,protected_until"})
    if not accounts:
        raise SystemExit(f"No accounts for the week starting {week}. Run pipeline/lists.py first.")
    with RESEARCH.open(newline="", encoding="utf-8") as f:
        research = {row["company"]: row for row in csv.DictReader(f)}

    # Who can be ranked: a signal, not a protected client, and not known to be outside the brief.
    ranked, left_out = [], []
    for account in accounts:
        name = companies[account["company_id"]]
        notes = research.get(name, {})
        if account["list"] == "no_signal":
            continue
        if account["protected_until"]:
            left_out.append((name, f"protected client until {account['protected_until']}"))
        elif notes.get("fit") == "outside":
            left_out.append((name, notes["fit_note"]))
        else:
            points, working = score(account, today)
            ranked.append((points, account, name, notes, working))
    ranked.sort(key=lambda item: (-item[0], item[2].lower()))
    top = {item[1]["id"]: (rank, item) for rank, item in enumerate(ranked[:TOP_N], start=1)}

    rows, report = [], []
    for account in accounts:
        row = {"agency_id": agency_id, "company_id": account["company_id"], "week_start": week,
               "list": account["list"], "rank": None, "score": None, "score_reason": "",
               "contact_name": "", "contact_title": "", "contact_reason": "", "check_first": "",
               "message": "", "message_hash": ""}
        if account["id"] in top:
            rank, (points, _, name, notes, working) = top[account["id"]]
            contact_name = notes.get("contact_name", "")
            days = (today - date.fromisoformat(account["signal_date"])).days
            checks = [notes.get("check_first", "")]
            if not notes:
                checks.append("No contact has been researched yet. Find the hiring manager before sending.")
            if account["list"] == "open_role" and days > STALE_DAYS:
                checks.append(f"The role has been open {days} days. Check it is still live.")
            message = first_message(account, name, contact_name, today)
            row.update(rank=rank, score=points, score_reason=working,
                       contact_name=contact_name,
                       contact_title=notes.get("contact_title") or "Head of Data or VP Engineering",
                       contact_reason=notes.get("contact_why") or "The hiring manager for data and ML roles, per the brief",
                       check_first=" ".join(c for c in checks if c),
                       message=message,
                       message_hash=hashlib.sha256(message.encode("utf-8")).hexdigest())
            report.append({**row, "company": name, "signal": account["signal"],
                           "signal_date": account["signal_date"], "source_url": account["source_url"]})
        rows.append(row)
    db.upsert("accounts", rows, on_conflict="agency_id,company_id,week_start")

    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        fields = ["rank", "company", "list", "score", "score_reason", "signal", "signal_date", "source_url",
                  "contact_name", "contact_title", "contact_reason", "check_first", "message"]
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(report, key=lambda r: r["rank"]))

    too_long = [r["company"] for r in report if len(r["message"]) > MAX_NOTE_CHARS]
    print(f"Week starting: {week}")
    print(f"Accounts with a signal: {len(ranked) + len(left_out)}")
    print(f"Left out of the ranking: {len(left_out)}" + "".join(f"\n  {n}: {why}" for n, why in left_out))
    print(f"Ranked: {len(report)} of {len(ranked)} eligible")
    print(f"Messages over {MAX_NOTE_CHARS} characters: {len(too_long)} {too_long if too_long else ''}")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
