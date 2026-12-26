"""Find each seed candidate's public job board and write the seed list.

Reads  pipeline/seed/candidates*.csv  (name, sector, hq, hint)
Writes pipeline/seed/companies.csv    (one row per company with a live board)

A candidate is kept only if a public Ashby, Greenhouse or Lever job board
answers for it. Run from the project root:

    python pipeline/discover.py                 rebuild the seed list from every candidates file
    python pipeline/discover.py <one file>      add that file's candidates and keep the rest as it is
"""
from __future__ import annotations

import csv
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

SEED_DIR = Path(__file__).parent / "seed"
COMPANIES = SEED_DIR / "companies.csv"
EXCLUDED = SEED_DIR / "excluded.csv"

TIMEOUT = 20
HEADERS = {"User-Agent": "monday-list-takehome"}
ATS_ORDER = ["ashby", "greenhouse", "lever"]
DROP_LAST_WORD = {"ai", "labs", "technologies"}
# Common endings on board addresses, tried after the plain name.
EXTRA_SUFFIXES = ["hq", "ai", "io", "uk"]

# At least one job location should mention the company's home market.
# Boards that fail this are kept but flagged, because a guessed slug can
# belong to a different company with the same name.
PLACE_WORDS = {
    "London": ["london", "united kingdom", "uk", "england"],
    "Manchester": ["manchester", "united kingdom", "uk", "england"],
    "New York": ["new york", "nyc", "ny", "united states", "usa", "us"],
    "Boston": ["boston", "massachusetts", "ma", "united states", "usa", "us"],
}


def slug_variants(name: str) -> list[str]:
    """Likely board slugs for a company name, most likely first."""
    words = re.findall(r"[a-z0-9]+", name.lower())
    base = "".join(words)
    variants = [base, "-".join(words)]
    if len(words) > 1 and words[-1] in DROP_LAST_WORD:
        variants.append("".join(words[:-1]))
    variants += [base + suffix for suffix in EXTRA_SUFFIXES if not base.endswith(suffix)]
    return list(dict.fromkeys(variants))


def load_excluded() -> set[tuple[str, str]]:
    """Boards a person has checked and ruled out, as (ats, slug) pairs."""
    if not EXCLUDED.exists():
        return set()
    with EXCLUDED.open(newline="", encoding="utf-8") as f:
        return {(row["ats"], row["slug"]) for row in csv.DictReader(f)}


def get(url: str) -> requests.Response:
    return requests.get(url, headers=HEADERS, timeout=TIMEOUT)


def fetch_board(ats: str, slug: str) -> tuple[str, list[str], str]:
    """Return (status, job locations, board name).

    status is "ok" (board exists), "missing" (no such board) or "error"
    (no usable answer, for example a blocked network or a rate limit).
    """
    try:
        if ats == "ashby":
            r = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
            if r.status_code != 200:
                return ("missing" if r.status_code == 404 else "error"), [], ""
            jobs = r.json().get("jobs", [])
            return "ok", [j.get("location") or "" for j in jobs], ""

        if ats == "greenhouse":
            base = f"https://boards-api.greenhouse.io/v1/boards/{slug}"
            r = get(f"{base}/jobs")
            if r.status_code != 200:
                return ("missing" if r.status_code == 404 else "error"), [], ""
            jobs = r.json().get("jobs", [])
            locations = [(j.get("location") or {}).get("name") or "" for j in jobs]
            board = get(base)
            name = board.json().get("name") or "" if board.status_code == 200 else ""
            return "ok", locations, name

        if ats == "lever":
            r = get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
            if r.status_code != 200:
                return ("missing" if r.status_code == 404 else "error"), [], ""
            postings = r.json()
            if not isinstance(postings, list):
                return "missing", [], ""
            locations = [(p.get("categories") or {}).get("location") or "" for p in postings]
            return "ok", locations, ""
    except requests.RequestException:
        return "error", [], ""
    except ValueError:  # the body was not JSON
        return "missing", [], ""
    raise ValueError(f"unknown ats: {ats}")


def review_note(hq: str, locations: list[str]) -> str:
    """Say why a board needs a human look, or return an empty string."""
    if not locations:
        return "no open jobs"
    text = " ; ".join(locations).lower()
    words = PLACE_WORDS.get(hq, [])
    if words and not any(re.search(rf"\b{re.escape(w)}\b", text) for w in words):
        return f"no job location mentions {hq}"
    return ""


def find_board(candidate: dict) -> tuple[dict | None, int, int]:
    """Try the hint, then guessed slugs, until one board answers.

    Returns (company row or None, answers received, errors).
    """
    attempts: list[tuple[str, str]] = []
    hint = (candidate.get("hint") or "").strip()
    if ":" in hint:
        ats, slug = hint.split(":", 1)
        attempts.append((ats.strip(), slug.strip()))
    for ats in ATS_ORDER:
        for slug in slug_variants(candidate["name"]):
            if (ats, slug) not in attempts:
                attempts.append((ats, slug))

    answers = errors = 0
    for ats, slug in attempts:
        if (ats, slug) in EXCLUDED_BOARDS:
            continue
        status, locations, board_name = fetch_board(ats, slug)
        if status == "error":
            errors += 1
            continue
        answers += 1
        if status == "ok":
            unique = list(dict.fromkeys(loc for loc in locations if loc))
            row = {
                "name": candidate["name"],
                "sector": candidate["sector"],
                "hq": candidate["hq"],
                "ats": ats,
                "slug": slug,
                "board_name": board_name,
                "jobs_count": len(locations),
                "review_note": review_note(candidate["hq"], locations),
                "sample_locations": " | ".join(unique[:5]),
            }
            return row, answers, errors
    return None, answers, errors


EXCLUDED_BOARDS: set[tuple[str, str]] = set()


def load_candidates(files: list[Path]) -> list[dict]:
    """Read candidate files in order. A name in a later file replaces the earlier row."""
    by_name: dict[str, dict] = {}
    for path in files:
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                by_name[row["name"].strip().lower()] = row
    return list(by_name.values())


def main() -> int:
    adding = len(sys.argv) > 1
    files = [Path(sys.argv[1])] if adding else sorted(SEED_DIR.glob("candidates*.csv"))
    candidates = load_candidates(files)
    EXCLUDED_BOARDS.update(load_excluded())

    kept: list[dict] = []
    if adding:  # keep the current seed list and look up only the names it lacks
        with COMPANIES.open(newline="", encoding="utf-8") as f:
            kept = list(csv.DictReader(f))
        have = {row["name"].strip().lower() for row in kept}
        candidates = [c for c in candidates if c["name"].strip().lower() not in have]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(find_board, candidates))

    answers = sum(r[1] for r in results)
    errors = sum(r[2] for r in results)
    if answers == 0:
        print("No job board answered. The network is probably blocking "
              "api.ashbyhq.com, boards-api.greenhouse.io and api.lever.co. "
              "Nothing was written.")
        return 2

    new_rows = [r[0] for r in results if r[0]]
    found = sorted(kept + new_rows, key=lambda row: row["name"].lower())
    missing = [c["name"] for c, r in zip(candidates, results) if r[0] is None]

    with COMPANIES.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(found[0].keys()) if found else ["name"])
        writer.writeheader()
        writer.writerows(found)

    by_ats = {ats: sum(1 for row in found if row["ats"] == ats) for ats in ATS_ORDER}
    flagged = sum(1 for row in found if row["review_note"])
    print(f"Candidates looked up: {len(candidates)}")
    print(f"Boards found: {len(found)}  {by_ats}")
    if adding:
        print(f"New boards: {len(new_rows)}")
        for row in sorted(new_rows, key=lambda r: r["name"].lower()):
            print(f"  {row['name']} | {row['hq']} | {row['ats']}:{row['slug']} | {row['board_name']} | "
                  f"{row['jobs_count']} jobs | {row['review_note']} | {row['sample_locations']}")
    print(f"Flagged for review: {flagged}")
    print(f"Requests that failed: {errors}")
    print(f"Wrote {COMPANIES}")
    if len(found) < 150:
        print(f"Need {150 - len(found)} more companies to reach 150.")
    print("No board found for: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
