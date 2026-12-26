"""Pick the postings to label by hand and write evals/labels.csv with an empty label column.

The sample is drawn from data/postings.csv with a fixed seed, in three groups,
because roles Northbeam places are rare (about 2 in 100 postings):
- 25 postings that the classifier or the keyword baseline says qualify;
- 20 near misses: titles that hint at ML, AI or data but that neither accepts;
- 15 postings with no such hint.

The file shows only the company, title and team, not what the classifier or
the baseline decided, so the labels are made blind.

Run from the project root (it will not overwrite existing labels):

    python evals/make_sample.py
"""
from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

from rules import keyword_classify, needs_model, role_qualifies  # noqa: E402

POSTINGS = ROOT / "data" / "postings.csv"
LABELS = ROOT / "evals" / "labels.csv"
SEED = 7
GROUP_SIZES = {"accepted": 25, "near_miss": 20, "no_hint": 15}


def main() -> int:
    if LABELS.exists():
        print(f"{LABELS} already exists. Delete it first if you really want a new sample.")
        return 1
    with POSTINGS.open(newline="", encoding="utf-8") as f:
        postings = list(csv.DictReader(f))

    groups: dict[str, list[dict]] = {name: [] for name in GROUP_SIZES}
    for p in postings:
        by_model = role_qualifies(p["role"], p["level"])
        by_keyword = role_qualifies(*keyword_classify(p["title"]))
        if by_model or by_keyword:
            groups["accepted"].append(p)
        elif needs_model(p["title"], p["team"]):
            groups["near_miss"].append(p)
        else:
            groups["no_hint"].append(p)

    rng = random.Random(SEED)
    sample = []
    for name, size in GROUP_SIZES.items():
        sample += rng.sample(groups[name], min(size, len(groups[name])))
    rng.shuffle(sample)  # so the order gives nothing away

    with LABELS.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["posting_id", "company", "title", "team", "label"])
        for p in sample:
            writer.writerow([p["posting_id"], p["company"], p["title"], p["team"], ""])
    print(f"Wrote {len(sample)} postings to {LABELS}. "
          f"Group sizes available: { {k: len(v) for k, v in groups.items()} }")
    return 0


if __name__ == "__main__":
    sys.exit(main())
