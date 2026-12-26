"""The whole weekly run, in order. Stops at the first step that fails.

Run from the project root:

    python pipeline/weekly.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

STEPS = [
    ("Fetch open roles from every job board", "fetch.py"),
    ("Classify new and changed roles", "classify.py"),
    ("Export postings", "export.py"),
    ("Sort companies into the three lists", "lists.py"),
    ("Rank accounts and write first messages", "accounts.py"),
]


def main() -> int:
    here = Path(__file__).parent
    for number, (label, script) in enumerate(STEPS, start=1):
        print(f"\n[{number}/{len(STEPS)}] {label}", flush=True)
        result = subprocess.run([sys.executable, str(here / script)], cwd=here.parent)
        if result.returncode != 0:
            print(f"\nStopped: {script} failed. Nothing after it ran.")
            return result.returncode
    print("\nWeekly run finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
