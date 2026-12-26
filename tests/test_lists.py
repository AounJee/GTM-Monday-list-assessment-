"""Checks the rules that sort companies into lists.

Run from the project root:

    python tests/test_lists.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

from lists import build_lists, protected_until, week_start  # noqa: E402

TODAY = date(2026, 12, 26)   # pilot week 4, so New York and Boston are open


def posting(company: str, title: str, role: str, level: str, location: str = "London",
            posted: str = "2026-12-10", team: str = "Engineering") -> dict:
    return {"company_id": company, "title": title, "team": team, "location": location,
            "posted_at": posted + "T09:00:00+00:00", "url": f"https://example.test/{company}/{title}",
            "role": role, "level": level}


def main() -> None:
    companies = [{"id": name, "name": name, "hq": hq} for name, hq in [
        ("ML London", "London"), ("Data Only", "London"), ("Data With ML", "London"),
        ("Mid Level", "London"), ("Austin Co", "London"), ("NY Co", "New York"),
        ("Surge Co", "London"), ("Quiet Co", "London"), ("Orbit Freight", "London"),
        ("Halden Bank", "London"), ("Remote UK Co", "London")]]
    postings = [
        posting("ML London", "Senior ML Engineer", "ml_engineer", "senior", posted="2026-12-01"),
        posting("ML London", "Staff ML Engineer", "ml_engineer", "staff", posted="2026-12-20"),
        posting("Data Only", "Senior Data Engineer", "data_engineer", "senior"),
        posting("Data With ML", "Senior Data Engineer", "data_engineer", "senior"),
        posting("Data With ML", "ML Engineer", "ml_engineer", "mid"),
        posting("Mid Level", "ML Engineer", "ml_engineer", "mid"),
        posting("Austin Co", "Senior ML Engineer", "ml_engineer", "senior", location="Austin, TX"),
        posting("NY Co", "Senior ML Engineer", "ml_engineer", "senior", location="New York, NY"),
        posting("Orbit Freight", "Senior ML Engineer", "ml_engineer", "senior"),
        posting("Halden Bank", "Senior ML Engineer", "ml_engineer", "senior"),
        posting("Remote UK Co", "Senior ML Engineer", "ml_engineer", "senior", location="Remote, UK"),
    ] + [posting("Surge Co", f"Backend Engineer {n}", "other", "mid") for n in range(4)] \
      + [posting("Quiet Co", f"Backend Engineer {n}", "other", "mid", posted="2026-10-01") for n in range(4)]
    protected = [{"company_name": "Orbit Freight", "last_fee_date": "2026-03-31"},
                 {"company_name": "Halden Bank", "last_fee_date": "2025-09-30"}]

    rows = {r["company"]: r for r in build_lists(companies, postings, protected, TODAY)}

    assert rows["ML London"]["list"] == "open_role" and rows["ML London"]["open_roles"] == 2
    assert rows["ML London"]["signal_date"] == "2026-12-20", "the newest qualifying role is the signal"
    assert "Staff ML Engineer open since 20 Dec 2026, and 1 more" == rows["ML London"]["signal"]
    assert rows["Data Only"]["list"] == "no_signal", "a Data Engineer alone does not count"
    assert rows["Data With ML"]["list"] == "open_role", "a Data Engineer counts beside an open ML role"
    assert rows["Mid Level"]["list"] == "no_signal", "only Senior and Staff roles are placed"
    assert rows["Austin Co"]["list"] == "no_signal", "Austin is outside the geography"
    assert rows["NY Co"]["list"] == "open_role", "New York is open from week 3"
    assert rows["Remote UK Co"]["list"] == "open_role", "a remote UK role counts for a London company"
    assert rows["Surge Co"]["list"] == "other_signal"
    assert rows["Surge Co"]["signal"] == "4 engineering roles posted in the last 30 days"
    assert rows["Quiet Co"]["list"] == "no_signal", "roles older than 30 days are not a surge"

    # Protected clients: 12 months from the last fee.
    assert rows["Orbit Freight"]["protected_until"] == "2027-03-31"
    assert rows["Halden Bank"]["protected_until"] is None, "Halden Bank's 12 months ended in September 2026"
    assert protected_until(date(2024, 2, 29)) == date(2025, 2, 28)

    # In week 2 of the pilot, New York is still closed.
    early = {r["company"]: r for r in build_lists(companies, postings, protected, date(2026, 12, 12))}
    assert early["NY Co"]["list"] == "no_signal"

    assert week_start(date(2026, 12, 26)) == date(2026, 12, 28)
    assert week_start(date(2026, 12, 28)) == date(2026, 12, 28)
    print("All list checks passed.")


if __name__ == "__main__":
    main()
