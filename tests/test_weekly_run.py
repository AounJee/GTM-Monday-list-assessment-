"""Checks that a repeated run is safe. Uses fake job boards and a fake database.

Run from the project root:

    python tests/test_weekly_run.py
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

import boards  # noqa: E402
import fetch  # noqa: E402

UNIQUE_KEYS = {"companies": ("agency_id", "ats", "slug"),
               "postings": ("company_id", "source_id"),
               "classifications": ("posting_id", "content_hash")}


class FakeDatabase:
    """Keeps tables in memory and understands the few filters the pipeline uses."""

    def __init__(self) -> None:
        self.tables = {"agencies": [{"id": "agency-1", "name": "Northbeam Talent"}],
                       "companies": [], "postings": [], "classifications": []}

    def _matches(self, row: dict, filters: dict) -> bool:
        for column, rule in filters.items():
            if column in ("select", "order"):
                continue
            op, value = rule.split(".", 1)
            if op == "eq" and str(row.get(column)) != value:
                return False
            if op == "lt" and not (row.get(column) or "") < value:
                return False
        return True

    def select(self, table, params):
        return [row for row in self.tables[table] if self._matches(row, params)]

    def upsert(self, table, rows, on_conflict, returning=False):
        keys = UNIQUE_KEYS[table]
        written = []
        for row in rows:
            match = next((r for r in self.tables[table] if all(r[k] == row[k] for k in keys)), None)
            if match is None:
                match = {"id": str(uuid.uuid4()), "first_seen_at": row.get("last_seen_at")}
                self.tables[table].append(match)
            match.update(row)
            written.append(match)
        return written if returning else []

    def update(self, table, filters, values):
        changed = [row for row in self.tables[table] if self._matches(row, filters)]
        for row in changed:
            row.update(values)
        return len(changed)


# What each fake board currently lists. Tests change this between runs.
BOARDS: dict[str, object] = {}


def fake_get(url: str):
    for key, payload in BOARDS.items():
        if key in url:
            if payload is None:
                raise boards.requests.ConnectionError("board is down")
            return payload
    raise AssertionError(f"unexpected url {url}")


def run(db: FakeDatabase) -> None:
    fetch.Database = lambda: db
    fetch.main()


def main() -> None:
    boards._get = fake_get
    seed = Path(__file__).parent / "seed_for_test.csv"
    seed.write_text("name,sector,hq,ats,slug\n"
                    "Ashby Co,fintech,London,ashby,ashbyco\n"
                    "Green Co,healthtech,London,greenhouse,greenco\n"
                    "Lever Co,b2b_saas,London,lever,leverco\n", encoding="utf-8")
    fetch.SEED_COMPANIES = seed

    BOARDS.update({
        "job-board/ashbyco": {"jobs": [
            {"id": "a1", "title": "Senior ML Engineer", "location": "London",
             "secondaryLocations": [{"location": "Manchester"}], "team": "ML",
             "jobUrl": "https://example.test/a1", "publishedAt": "2026-12-01T10:00:00+00:00"},
            {"id": "a2", "title": "Account Executive", "location": "London", "department": "Sales"}]},
        "boards/greenco": {"jobs": [
            {"id": 7, "title": " Staff ML Engineer ", "location": {"name": "London, UK"},
             "departments": [{"name": "Engineering"}], "absolute_url": "https://example.test/7",
             "first_published": "2026-12-10T09:00:00-05:00"}]},
        "postings/leverco": [
            {"id": "l1", "text": "Data Engineer", "categories": {"location": "London", "team": "Data"},
             "hostedUrl": "https://example.test/l1", "createdAt": 1796000000000}],
    })

    db = FakeDatabase()
    run(db)
    postings = db.tables["postings"]
    assert len(db.tables["companies"]) == 3
    assert len(postings) == 4, len(postings)
    by_id = {p["source_id"]: p for p in postings}
    assert by_id["a1"]["location"] == "London | Manchester"
    assert by_id["7"]["title"] == "Staff ML Engineer" and by_id["7"]["team"] == "Engineering"
    assert by_id["l1"]["posted_at"].startswith("2026-")
    first_seen = {p["source_id"]: p["first_seen_at"] for p in postings}

    # Second run with nothing changed: no new rows, nothing closed.
    run(db)
    assert len(db.tables["postings"]) == 4
    assert all(p["status"] == "open" for p in db.tables["postings"])
    assert {p["source_id"]: p["first_seen_at"] for p in db.tables["postings"]} == first_seen

    # A role leaves one board, and another board is down.
    BOARDS["job-board/ashbyco"] = {"jobs": [BOARDS["job-board/ashbyco"]["jobs"][0]]}
    BOARDS["postings/leverco"] = None
    run(db)
    by_id = {p["source_id"]: p for p in db.tables["postings"]}
    assert len(by_id) == 4, "closed roles are kept"
    assert by_id["a2"]["status"] == "closed" and by_id["a2"]["closed_at"]
    assert by_id["a1"]["status"] == "open"
    assert by_id["l1"]["status"] == "open", "a board that failed to load closes nothing"

    # The role comes back: it is reopened on the same row.
    BOARDS["job-board/ashbyco"]["jobs"].append({"id": "a2", "title": "Account Executive", "location": "London"})
    run(db)
    by_id = {p["source_id"]: p for p in db.tables["postings"]}
    assert len(by_id) == 4 and by_id["a2"]["status"] == "open" and by_id["a2"]["closed_at"] is None

    seed.unlink()
    print("All weekly-run checks passed.")


if __name__ == "__main__":
    main()
