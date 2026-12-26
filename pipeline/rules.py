"""Northbeam's rules from the launch brief and the launch call notes.

Where the two differ, the call notes win. Everything here is plain code with
no model, so the same rules apply to the classifier and the keyword baseline.
"""
from __future__ import annotations

import re
from datetime import date

# --- Roles (call notes: "Senior and Staff ML Engineer first") ---------------
ROLES = ("ml_engineer", "data_engineer", "other")
LEVELS = ("junior", "mid", "senior", "staff", "principal", "manager")
PLACEABLE_LEVELS = {"senior", "staff"}   # Principal and "Head of" roles are out for now


def role_qualifies(role: str, level: str) -> bool:
    """True for a Senior or Staff ML Engineer or Data Engineer.

    A Data Engineer still needs an open ML role at the same company before it
    counts. That check needs the whole company, so it lives in the lists step.
    """
    return role in ("ml_engineer", "data_engineer") and level in PLACEABLE_LEVELS


# --- Geography (call notes: London and Manchester first; New York and
# Boston only from week 3 of the pilot) ---------------------------------------
PILOT_START = date(2026, 12, 3)
US_OPENS_IN_WEEK = 3

_UK_CORE = re.compile(r"\blondon\b|\bmanchester\b", re.I)
_US_WEEK3 = re.compile(r"\bnew york\b|\bnyc\b|\bboston\b", re.I)
_UK_OTHER = re.compile(r"\buk\b|\bunited kingdom\b|\bengland\b", re.I)


def location_tier(location: str) -> str:
    """Bucket a posting's location text. A posting open in several places takes its best bucket."""
    if _UK_CORE.search(location):
        return "london_manchester"
    if _US_WEEK3.search(location):
        return "new_york_boston"
    if _UK_OTHER.search(location):
        return "uk_other"
    return "elsewhere"


def pilot_week(today: date) -> int:
    """Week 1 starts on the pilot's first day."""
    return (today - PILOT_START).days // 7 + 1


def location_allowed(tier: str, company_hq: str, today: date) -> bool:
    """Apply the geography rule as it stands on the day of the run."""
    if tier == "london_manchester":
        return True
    if tier == "new_york_boston":
        return pilot_week(today) >= US_OPENS_IN_WEEK
    if tier == "uk_other":
        # A UK-wide or remote-UK role counts when the company itself is in London or Manchester.
        return company_hq in ("London", "Manchester")
    return False


# --- Which postings are worth a model call ----------------------------------
_TITLE_HINT = re.compile(
    r"machine learning|\bml\b|mlops|\bai\b|genai|\bllm|deep learning|\bnlp\b|computer vision"
    r"|data engineer|data platform|research engineer|member of technical staff",
    re.I,
)
_TEAM_HINT = re.compile(r"machine learning|\bml\b|\bai\b|research", re.I)
_ENGINEER = re.compile(r"engineer|developer|technical staff", re.I)


def needs_model(title: str, team: str) -> bool:
    """True when the title or team hints at ML, AI or data engineering.

    Everything else is labelled "other" without a model call, which keeps cost down.
    """
    if _TITLE_HINT.search(title):
        return True
    return bool(_TEAM_HINT.search(team) and _ENGINEER.search(title))


# --- Keyword baseline --------------------------------------------------------
_KW_ML = re.compile(r"machine learning|\bml\b|mlops|\bai\b", re.I)
_KW_DATA = re.compile(r"\bdata engineer", re.I)
_KW_SENIOR = re.compile(r"\bsenior\b|\bsr\b", re.I)
_KW_STAFF = re.compile(r"\bstaff\b|\blead\b", re.I)
_KW_NOT = re.compile(r"principal|head of|director|manager|intern\b|junior|graduate|associate", re.I)


def keyword_classify(title: str) -> tuple[str, str]:
    """The baseline: role and level from words in the title alone."""
    if _KW_DATA.search(title):
        role = "data_engineer"
    elif _KW_ML.search(title) and "engineer" in title.lower():
        role = "ml_engineer"
    else:
        role = "other"

    if _KW_NOT.search(title):
        level = "mid"          # not a level Northbeam places; the exact one does not matter here
    elif _KW_SENIOR.search(title):
        level = "senior"
    elif _KW_STAFF.search(title):
        level = "staff"
    else:
        level = "mid"
    return role, level
