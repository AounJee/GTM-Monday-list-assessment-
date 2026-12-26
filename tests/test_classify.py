"""Checks that classification is paid for once. Uses a fake model and a fake database.

Run from the project root:

    python tests/test_classify.py
"""
from __future__ import annotations

import json as jsonlib
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import classify  # noqa: E402
from test_weekly_run import FakeDatabase  # noqa: E402

CALLS: list[list[str]] = []    # the posting lines of every model call that was answered
SKIP_TITLES: set[str] = set()  # titles the fake model "forgets" to label
REJECT_EXTRAS = {"on": True}   # the fake model refuses the optional settings, as some real ones do


class FakeResponse:
    headers: dict = {}

    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self) -> dict:
        return self._payload


def fake_post(url, json=None, **kwargs):
    if REJECT_EXTRAS["on"] and "response_format" in json:
        return FakeResponse(400, {"error": "unsupported setting"})
    lines = json["messages"][1]["content"].split("\n")
    CALLS.append(lines)
    labels = []
    for n, line in enumerate(lines, start=1):
        title = line.split("title: ")[1].split(" | team:")[0]
        if title in SKIP_TITLES:
            continue
        role = "ml_engineer" if "ML Engineer" in title else "other"
        labels.append({"n": n, "role": role, "level": "senior" if "Senior" in title else "mid"})
    content = "```json\n" + jsonlib.dumps({"labels": labels}) + "\n```"
    return FakeResponse(200, {"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                              "usage": {"prompt_tokens": 400, "completion_tokens": 60}})


def run(db: FakeDatabase) -> None:
    classify.Database = lambda: db
    classify.main()


def main() -> None:
    os.environ["GROQ_API_KEY"] = "test-key"
    classify.requests.post = fake_post
    classify.PAUSE_SECONDS = 0
    classify.DEBUG_LOG = Path(tempfile.gettempdir()) / "classify_debug_test.txt"

    db = FakeDatabase()

    def posting(pid: str, title: str, team: str = "Engineering", content_hash: str = "h1") -> dict:
        return {"id": pid, "agency_id": "agency-1", "title": title, "team": team,
                "content_hash": content_hash, "status": "open"}

    db.tables["postings"] = [
        posting("p1", "Senior ML Engineer", "Machine Learning"),
        posting("p2", "Account Executive", "Sales"),
        posting("p3", "AI Engineer"),
        posting("p4", "Senior Data Engineer", "Data"),
    ]
    SKIP_TITLES.add("Senior Data Engineer")

    # First run: one batch, then one retry for the posting the model skipped.
    run(db)
    by_id = {c["posting_id"]: c for c in db.tables["classifications"]}
    assert classify.use_extras is False, "settings the model rejects are dropped"
    assert len(CALLS) == 2 and len(CALLS[0]) == 3 and len(CALLS[1]) == 1
    assert all("Account Executive" not in line for line in CALLS[0]), "rule-labelled postings skip the model"
    assert by_id["p1"]["role_family"] == "ml_engineer" and by_id["p1"]["is_placeable"] is True
    assert by_id["p1"]["method"] == "model" and by_id["p1"]["input_tokens"] > 0
    assert by_id["p2"]["method"] == "keyword" and by_id["p2"]["is_placeable"] is False
    assert by_id["p3"]["is_placeable"] is False, "a mid-level role is not placed"
    assert by_id["p4"]["method"] == "keyword" and by_id["p4"]["role_family"] == "data_engineer", \
        "a posting with no model label falls back to keywords"

    # Second run: only the fallback posting is tried again, and this time it gets a model label.
    SKIP_TITLES.clear()
    run(db)
    by_id = {c["posting_id"]: c for c in db.tables["classifications"]}
    assert len(CALLS) == 3 and len(CALLS[2]) == 1
    assert by_id["p4"]["method"] == "model" and len(db.tables["classifications"]) == 4

    # Third run: nothing left to do, so no model call.
    run(db)
    assert len(CALLS) == 3, "a run with nothing new must not pay again"

    # One posting's content changes: only that one is sent again.
    db.tables["postings"][2] = posting("p3", "Senior ML Engineer, Agents", content_hash="h2")
    run(db)
    assert len(CALLS) == 4 and len(CALLS[3]) == 1
    assert len(db.tables["classifications"]) == 5

    print("All classification checks passed.")


if __name__ == "__main__":
    main()
