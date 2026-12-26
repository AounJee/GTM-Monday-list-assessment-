"""Read open job postings from public Ashby, Greenhouse and Lever boards.

Each board is public JSON. Every posting is reduced to the same six fields:
source_id, title, location, team, url, posted_at.
"""
from __future__ import annotations

from datetime import datetime, timezone

import requests

TIMEOUT = 60
HEADERS = {"User-Agent": "monday-list-takehome"}


def _get(url: str):
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def _ashby(slug: str) -> list[dict]:
    jobs = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").get("jobs", [])
    postings = []
    for job in jobs:
        places = [job.get("location") or ""]
        places += [extra.get("location") or "" for extra in job.get("secondaryLocations") or []]
        postings.append({
            "source_id": str(job.get("id") or ""),
            "title": job.get("title") or "",
            "location": " | ".join(place for place in places if place),
            "team": job.get("team") or job.get("department") or "",
            "url": job.get("jobUrl") or "",
            "posted_at": job.get("publishedAt"),
        })
    return postings


def _greenhouse(slug: str) -> list[dict]:
    # content=true adds each job's departments, which give the team.
    jobs = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true").get("jobs", [])
    postings = []
    for job in jobs:
        departments = job.get("departments") or []
        postings.append({
            "source_id": str(job.get("id") or ""),
            "title": job.get("title") or "",
            "location": (job.get("location") or {}).get("name") or "",
            "team": (departments[0].get("name") or "") if departments else "",
            "url": job.get("absolute_url") or "",
            "posted_at": job.get("first_published") or job.get("updated_at"),
        })
    return postings


def _lever(slug: str) -> list[dict]:
    jobs = _get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    postings = []
    for job in jobs if isinstance(jobs, list) else []:
        categories = job.get("categories") or {}
        places = categories.get("allLocations") or [categories.get("location") or ""]
        created = job.get("createdAt")  # milliseconds since 1970
        postings.append({
            "source_id": str(job.get("id") or ""),
            "title": job.get("text") or "",
            "location": " | ".join(place for place in places if place),
            "team": categories.get("team") or categories.get("department") or "",
            "url": job.get("hostedUrl") or "",
            "posted_at": datetime.fromtimestamp(created / 1000, tz=timezone.utc).isoformat() if created else None,
        })
    return postings


READERS = {"ashby": _ashby, "greenhouse": _greenhouse, "lever": _lever}


def fetch_postings(ats: str, slug: str) -> list[dict] | None:
    """Open postings for one board, or None if the board could not be read.

    None matters: the caller must not treat a failed read as "every role closed".
    """
    try:
        postings = READERS[ats](slug)
    except (requests.RequestException, ValueError):
        return None
    seen: dict[str, dict] = {}
    for posting in postings:
        if posting["source_id"] and posting["title"].strip():
            posting["title"] = posting["title"].strip()
            seen[posting["source_id"]] = posting  # one row per posting id
    return list(seen.values())
