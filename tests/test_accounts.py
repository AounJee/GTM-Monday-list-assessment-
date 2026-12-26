"""Checks the ranking score and that every first message follows the Part A copy rules.

Run from the project root:

    python tests/test_accounts.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

from accounts import MAX_NOTE_CHARS, first_message, score, short_role  # noqa: E402

TODAY = date(2026, 12, 26)
BANNED_OPENERS = ("i hope", "i came across", "i wanted to reach out")
BANNED_WORDS = ("list", "campaign", "sequence", "guarantee", "promise", "!")


def check_copy_rules(message: str, company: str) -> None:
    assert len(message) <= MAX_NOTE_CHARS, f"{len(message)} characters: {message}"
    assert message.endswith("\n\nAlex"), "signs off as Alex"
    lowered = message.lower()
    assert not lowered.startswith(BANNED_OPENERS)
    assert company in message.split(".")[0], "opens on a fact about the company"
    assert any(char.isdigit() for char in message.split(".")[0]), "the opening fact carries a date or a count"
    for word in BANNED_WORDS:
        assert word not in lowered, f"'{word}' is not allowed: {message}"
    sentences = [s for s in message.replace("\n\nAlex", "").split(". ") if s]
    assert all(len(s.split()) <= 20 for s in sentences), "short sentences"


def main() -> None:
    fresh = {"list": "open_role", "open_roles": 3, "signal_date": "2026-12-23",
             "signal": "Senior/Lead AI Engineer - Remote (UK) open since 23 Dec 2026, and 2 more"}
    old = {"list": "open_role", "open_roles": 1, "signal_date": "2026-04-14",
           "signal": "Senior Machine Learning Engineer - National Security (Gloucestershire) open since 14 Apr 2026"}
    surge = {"list": "other_signal", "open_roles": 0, "signal_date": "2026-12-23",
             "signal": "7 engineering roles posted in the last 30 days"}
    long_title = {"list": "open_role", "open_roles": 1, "signal_date": "2026-11-03",
                  "signal": "Senior/Principal Machine Learning Engineer (Aerospace Manufacturing) open since 3 Nov 2026"}

    # Score: open role beats surge at the same age; age costs points; extra roles add up to 10.
    assert score(fresh, TODAY)[0] == 50 + 29 + 10
    assert score(surge, TODAY)[0] == 30 + 29 + 0
    assert score(old, TODAY)[0] == 50 + 0 + 0
    assert score(surge, TODAY)[0] > score(old, TODAY)[0], "a fresh surge outranks a role open for months"

    assert short_role("Senior AI & ML Engineer - AML Search Quality") == "Senior AI & ML Engineer"
    assert short_role("Senior/Staff Software Engineer, ML Ops") == "Senior/Staff Software Engineer, ML Ops"
    assert short_role("Senior/Principal Machine Learning Engineer (Aerospace Manufacturing)") == \
        "Senior/Principal Machine Learning Engineer"

    cases = [(fresh, "Mimica", "Raphael Holca-Lamarre"), (old, "Mind Foundry", "Poppy Martin"),
             (surge, "Conduct", "Henry Thompson"), (long_title, "PhysicsX", "Dael Williamson"),
             (fresh, "Garner Health", ""), (surge, "iwoca", "")]
    wordy = {"list": "open_role", "open_roles": 1, "signal_date": "2026-04-10",
             "signal": "Staff/Senior Machine Learning Engineer, Entity Resolution and Match Quality Team "
                       "open since 10 Apr 2026"}
    cases.append((wordy, "Thought Machine", "Giovanni Marescalchi"))
    for account, company, contact in cases:
        message = first_message(account, company, contact, TODAY)
        check_copy_rules(message, company)

    named = first_message(fresh, "Mimica", "Raphael Holca-Lamarre", TODAY)
    assert named.startswith("Raphael, Mimica posted a Senior/Lead AI Engineer role on 23 December.")
    unnamed = first_message(old, "Mind Foundry", "", TODAY)
    assert unnamed.startswith("Mind Foundry's Senior Machine Learning Engineer role has been open since 14 April.")
    assert first_message(surge, "Conduct", "Henry Thompson", TODAY).startswith(
        "Henry, Conduct has posted 7 engineering roles in the last 30 days.")
    assert first_message(old, "Speechmatics", "", TODAY).startswith("Speechmatics' Senior")
    print(named, "\n")
    print(first_message(surge, "Conduct", "Henry Thompson", TODAY), "\n")
    print("All account checks passed.")


if __name__ == "__main__":
    main()
