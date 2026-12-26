"""Step 2: decide, for each open posting, what kind of role it is.

Each posting gets a role (ml_engineer, data_engineer or other) and a level.
- Postings with no hint of ML, AI or data engineering are labelled "other"
  by rule, with no model call.
- The rest go to the model, which sees only the title and the team.
- A model result is stored against the posting and a hash of its content, so
  a posting is paid for once and looked at again only if its content changes.
- If the model gives no usable answer for a posting, the keyword baseline
  fills in and the posting is tried again on the next run.

Run from the project root:

    python pipeline/classify.py
"""
from __future__ import annotations

import json
import os
import sys
import time

import requests

from config import AGENCY_NAME, ROOT, load_env, require
from db import Database
from rules import LEVELS, ROLES, keyword_classify, needs_model, role_qualifies

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-20b"
BATCH_SIZE = 20          # postings per model call
PAUSE_SECONDS = 6        # keeps a free Groq key under its requests-per-minute limit
DEBUG_LOG = ROOT / "classify_debug.txt"   # raw replies the code could not use

# Settings that make replies shorter and easier to read back. If Groq rejects
# them for a model, the call is repeated without them.
EXTRAS = {"response_format": {"type": "json_object"}, "reasoning_effort": "low"}
use_extras = True

SYSTEM_PROMPT = """You label job postings for a recruitment agency that places machine learning engineers.
For each posting, decide a role and a level from its title and team.

role:
- "ml_engineer": a hands-on engineer who builds, trains, deploys or runs machine learning or AI models, or the platform they run on. This covers Machine Learning Engineer, AI Engineer, AI/ML Engineer, MLOps Engineer, ML Platform Engineer and ML Research Engineer. Use the team only to settle a vague title such as "Research Engineer" or "Member of Technical Staff".
- "data_engineer": an engineer who builds data pipelines or data platforms. This covers Data Engineer and Data Platform Engineer, but not Analytics Engineer.
- "other": everything else. This covers data scientists, applied scientists, research scientists, analysts, architects, managers, product, design, sales, marketing, solutions, customer-facing and forward deployed roles, a software, backend, platform or security engineer whose title does not say machine learning or AI, and any role that mentions AI only as the product area.

level:
- "junior": intern, graduate, associate or junior
- "mid": no seniority word, or level I or II
- "senior": Senior, Sr, or level III
- "staff": Staff, or Lead as an individual contributor
- "principal": Principal or Distinguished
- "manager": Manager, Head of, Director or VP
If a title names two levels, such as "Senior/Lead" or "Staff/Senior", use the lower one.

Reply with JSON only, in this shape, with one entry per posting:
{"labels": [{"n": 1, "role": "other", "level": "mid"}]}"""


def post_to_groq(api_key: str, body: dict) -> requests.Response:
    """Send one request, waiting and retrying when Groq is busy or rate limiting."""
    for _ in range(6):
        response = requests.post(GROQ_URL, json=body, timeout=120,
                                 headers={"Authorization": f"Bearer {api_key}"})
        if response.status_code == 429:
            time.sleep(float(response.headers.get("retry-after", 20)) + 1)
        elif response.status_code >= 500:
            time.sleep(10)
        else:
            break
    return response


def ask_model(model: str, api_key: str, postings: list[dict]) -> tuple[dict[int, tuple[str, str]], int, int]:
    """Label one batch. Returns ({position: (role, level)}, input tokens, output tokens)."""
    global use_extras
    lines = [f"{n}. title: {p['title']} | team: {p['team'] or 'not given'}"
             for n, p in enumerate(postings, start=1)]
    body = {
        "model": model,
        "temperature": 0,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": "\n".join(lines)}],
    }
    response = post_to_groq(api_key, {**body, **EXTRAS} if use_extras else body)
    if response.status_code == 400 and use_extras:
        use_extras = False
        response = post_to_groq(api_key, body)
    if response.status_code != 200:
        raise RuntimeError(f"Groq answered {response.status_code}: {response.text[:300]}")

    data = response.json()
    text = data["choices"][0]["message"].get("content") or ""
    start, end = text.find("{"), text.rfind("}")
    labels: dict[int, tuple[str, str]] = {}
    try:
        for item in json.loads(text[start:end + 1]).get("labels", []):
            role, level = item.get("role"), item.get("level")
            if role in ROLES and level in LEVELS:
                labels[int(item["n"])] = (role, level)
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    if len(labels) < len(postings):  # keep the evidence when a reply is short or unreadable
        with DEBUG_LOG.open("a", encoding="utf-8") as log:
            log.write(f"--- {len(labels)} of {len(postings)} labels read; "
                      f"finish_reason={data['choices'][0].get('finish_reason')}\n{text[:3000]}\n")
    usage = data.get("usage") or {}
    return labels, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def main() -> int:
    load_env()
    api_key = require("GROQ_API_KEY")
    model = os.environ.get("CLASSIFIER_MODEL", DEFAULT_MODEL)
    db = Database()
    agency_id = db.select("agencies", {"select": "id", "name": f"eq.{AGENCY_NAME}"})[0]["id"]

    postings = db.select("postings", {"select": "id,title,team,content_hash",
                                      "agency_id": f"eq.{agency_id}", "status": "eq.open", "order": "id"})
    stored = {(c["posting_id"], c["content_hash"]): c["method"] for c in db.select(
        "classifications", {"select": "posting_id,content_hash,method",
                            "agency_id": f"eq.{agency_id}", "order": "posting_id"})}

    def is_done(posting: dict) -> bool:
        method = stored.get((posting["id"], posting["content_hash"]))
        if method is None:
            return False
        # A keyword label on a posting that needs the model was a fallback: try the model again.
        return method == "model" or not needs_model(posting["title"], posting["team"])

    todo = [p for p in postings if not is_done(p)]

    def row(posting: dict, role: str, level: str, method: str, tokens_in: int = 0, tokens_out: int = 0) -> dict:
        return {"posting_id": posting["id"], "agency_id": agency_id,
                "content_hash": posting["content_hash"], "method": method,
                "role_family": role, "level": level,
                "is_placeable": role_qualifies(role, level),
                "model": model if method == "model" else "",
                "input_tokens": tokens_in, "output_tokens": tokens_out}

    by_rule = [p for p in todo if not needs_model(p["title"], p["team"])]
    for_model = [p for p in todo if needs_model(p["title"], p["team"])]
    db.upsert("classifications", [row(p, "other", "mid", "keyword") for p in by_rule],
              on_conflict="posting_id,content_hash")

    total_in = total_out = fallbacks = 0
    for start in range(0, len(for_model), BATCH_SIZE):
        batch = for_model[start:start + BATCH_SIZE]
        labels, tokens_in, tokens_out = ask_model(model, api_key, batch)
        found = {batch[n - 1]["id"]: label for n, label in labels.items() if 1 <= n <= len(batch)}

        missing = [p for p in batch if p["id"] not in found]
        if missing:  # ask once more, for the missing postings only
            time.sleep(PAUSE_SECONDS)
            labels, more_in, more_out = ask_model(model, api_key, missing)
            found.update({missing[n - 1]["id"]: label for n, label in labels.items() if 1 <= n <= len(missing)})
            tokens_in += more_in
            tokens_out += more_out
        total_in += tokens_in
        total_out += tokens_out

        rows = []
        for posting in batch:
            if posting["id"] in found:
                rows.append(row(posting, *found[posting["id"]], "model",
                                tokens_in // len(batch), tokens_out // len(batch)))
            else:
                fallbacks += 1
                rows.append(row(posting, *keyword_classify(posting["title"]), "keyword"))
        db.upsert("classifications", rows, on_conflict="posting_id,content_hash")  # saved batch by batch
        print(f"  model batch {start // BATCH_SIZE + 1}: {len(batch)} postings, "
              f"{len(batch) - len([p for p in batch if p['id'] in found])} without a model label", flush=True)
        if start + BATCH_SIZE < len(for_model):
            time.sleep(PAUSE_SECONDS)

    print(f"Open postings: {len(postings)}")
    print(f"Already classified, skipped: {len(postings) - len(todo)}")
    print(f"Labelled by rule, no model call: {len(by_rule)}")
    print(f"Sent to the model ({model}): {len(for_model)}")
    print(f"No model label after two tries, keyword fallback used: {fallbacks}")
    print(f"Tokens used: {total_in} in, {total_out} out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
