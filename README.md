# The Monday List: Northbeam Talent

Every week this finds which target companies are hiring the roles Northbeam places, ranks the top 20, writes a first message for each in Alex's voice, and gives Alex one page to approve, send back or rewrite them. Nothing is ever sent to anyone.

## How to run it

1. Install Python 3.10+ and Node 20+, then `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and fill in a Groq key, the Supabase URL and the Supabase **secret** key.
3. Run `supabase/schema.sql` once in the Supabase SQL editor.
4. `python pipeline/weekly.py` runs the week: fetch roles, classify, sort into lists, rank and write messages.
5. `cd web`, `npm install`, `npm run dev`, then open http://localhost:3000 for the review page.

On Windows, `run_weekly.bat` and `run_review_page.bat` do steps 4 and 5. Tests: `python tests/test_weekly_run.py` (and the three others in `tests/`). Classifier results: `evals/RESULTS.md`.

## Decisions and reasons

- **Public job boards only** (Ashby, Greenhouse, Lever JSON). Free, no login, and every signal has a date and a link.
- **Rules first, model second.** A keyword rule labels 93% of roles; only ambiguous titles (312 of 4,166) go to the model. Cheaper, and easier to explain to a client.
- **Messages are templates filled from stored facts,** not model-written. A test proves each one follows the copy rules, so none can invent a fact.
- **Safe re-runs.** Roles are keyed on company and job ID, so a second run stored 0 new roles and paid for 0 new labels. A role missing from a board that loaded is marked closed, never deleted.
- **The pipeline cannot touch decisions.** It never writes to the `decisions` table, and decisions are only ever added, so history stays.
- **Changed messages are visible.** Each decision stores the hash of the message it was made on; if the message later changes, the page says so and the account goes back to waiting.
- **Companies outside the brief are left out, with a reason.** Ten of the 36 companies with a signal were dropped (too large, past Series C, acquired, or under 30 staff).

## Keeping 30 agencies apart

Every table carries `agency_id`, and the pipeline and the review page filter on it. Each agency has its own seed list, protected clients and decisions. Row level security is on with no public policies, so a browser can never read the database; only server code holding the secret key can. For 30 agencies, each would get its own review link with a signed token that the server maps to one `agency_id`, with RLS policies on `agency_id` enforcing the same split in the database. Today the page serves one agency, set by configuration.

## What was cut, and why

- **The repost signal.** It needs weeks of history to see a role come back. The "other signal" built is a hiring surge: 4 or more engineering or data roles posted in 30 days.
- **Hosting the review page.** It runs locally; time went on making it work end to end.
- **Automatic contact finding.** Contacts, stage and headcount were researched outside the pipeline, with web searches of public pages, for ranked companies only (`pipeline/seed/account_research.csv`). Three of the 20 contacts are a job title with no name.
- **A verified seed list.** The 209 companies came from candidate names checked against live job boards. Only one is headquartered in Manchester.

## What breaks first at 30 agencies

The hand research. Each agency needs about 20 contacts and fit checks a week, so 30 agencies means roughly 600 a week, which no person keeps up with. Next would be the free model tier's rate limit, then fetching the same job boards once per agency instead of once for all.

## AI tools used

- **Claude (Anthropic)** wrote the code and drafted the documents under my direction, and ran the web searches behind the contact and fit research.
- **Exa** (free tier) was used for the Part A company research. The queries are listed in the Part A document.
- **Groq, `openai/gpt-oss-20b`,** is the model inside the classifier.

I ran every step, labelled the 60 evaluation roles by hand, and checked the outputs.
