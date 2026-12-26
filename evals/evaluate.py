"""Score the classifier and the keyword baseline against the hand labels.

Reads evals/labels.csv (label column: y or n) and data/postings.csv (the
classifier's stored role and level for every posting). Both methods answer the
same question: is this title a Senior or Staff ML Engineer or Data Engineer?

Run from the project root:

    python evals/evaluate.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

from rules import keyword_classify, role_qualifies  # noqa: E402

POSTINGS = ROOT / "data" / "postings.csv"
LABELS = ROOT / "evals" / "labels.csv"
YES, NO = {"y", "yes", "1", "true"}, {"n", "no", "0", "false"}


def read_labels() -> list[dict]:
    text = LABELS.read_text(encoding="utf-8-sig")
    delimiter = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    return list(csv.DictReader(text.splitlines(), delimiter=delimiter))


def score(name: str, pairs: list[tuple[bool, bool]]) -> None:
    """pairs holds (predicted, actual) for every labelled posting."""
    tp = sum(1 for predicted, actual in pairs if predicted and actual)
    fp = sum(1 for predicted, actual in pairs if predicted and not actual)
    fn = sum(1 for predicted, actual in pairs if not predicted and actual)
    tn = len(pairs) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    print(f"{name:<18} precision {precision:.2f}   recall {recall:.2f}   "
          f"(right yes {tp}, wrong yes {fp}, missed {fn}, right no {tn})")


def main() -> int:
    with POSTINGS.open(newline="", encoding="utf-8") as f:
        stored = {p["posting_id"]: p for p in csv.DictReader(f)}

    model_pairs, keyword_pairs, errors, unlabelled = [], [], [], 0
    for row in read_labels():
        label = (row.get("label") or "").strip().lower()
        if label not in YES | NO:
            unlabelled += 1
            continue
        actual = label in YES
        posting = stored[row["posting_id"]]
        by_model = role_qualifies(posting["role"], posting["level"])
        by_keyword = role_qualifies(*keyword_classify(posting["title"]))
        model_pairs.append((by_model, actual))
        keyword_pairs.append((by_keyword, actual))
        if by_model != actual or by_keyword != actual:
            errors.append((posting, actual, by_model, by_keyword))

    if unlabelled:
        print(f"{unlabelled} rows have no y or n label yet and were skipped.")
    if not model_pairs:
        print("No labels to score.")
        return 1
    print(f"Labelled postings: {len(model_pairs)}  (hand label yes: {sum(a for _, a in model_pairs)})")
    score("Classifier (model)", model_pairs)
    score("Keyword baseline", keyword_pairs)

    def word(flag: bool) -> str:
        return "yes" if flag else "no"

    print("\nDisagreements with the hand label:")
    for posting, actual, by_model, by_keyword in errors:
        print(f"  hand {word(actual):<3} | model {word(by_model):<3} ({posting['role']}, {posting['level']}) "
              f"| keyword {word(by_keyword):<3} | {posting['title']} | team: {posting['team']} | {posting['company']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
