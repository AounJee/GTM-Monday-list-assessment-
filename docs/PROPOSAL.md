# Proposal: the talent-gap alert

## The problem, in Alex's words

"Can it tell me when a company's talent lead leaves?" And, on who to contact: "Never the talent team. They block agencies."

Alex is asking one question twice: when is the door open? A company with no in-house recruiter has nobody blocking agencies and nobody filling the role for free.

## What Parts A and B showed

The pipeline already reads every open role at 193 companies. This week, 34 of them are advertising a recruiter, talent or people-lead job. Four are in the top 20: Mimica, Tennr, Rillet and Flo Health. Mimica, ranked first, posted for a recruiter on 22 December. Today that information is fetched, labelled "other" and thrown away.

One honest limit: we cannot see a person leave. That needs LinkedIn, which we do not scrape. What we can see, for free, is the vacancy.

## Who uses it, and how often

Alex, every Monday, while reviewing the list. Sam and Jo, when deciding who to call first that week.

## The smallest version worth shipping

One extra line on each account on the review page: "Talent role open since 18 December". A filter to show those accounts first. And the reverse: when that posting closes, the line changes to "Talent role filled", because the window is shutting.

The messages do not change and never mention it. About one day to build, using the fetch, rules and closed-role tracking that already exist.

## How success is measured within 30 days

Alex taps one of three outcomes on each message he sends: accepted, replied, call booked.

- At least one call booked from a flagged account.
- Alex agrees the flag was right on four of every five he checks.
- Alex is still using the filter in week four.

With about four flagged accounts a week, 30 days is too few to prove a higher reply rate. We would report the rate for flagged and unflagged accounts side by side and say plainly that it is early.

## What it costs to run

No new data and no model calls: it is a rule on job titles we already fetch. The real cost is Alex's half-minute per message to record the outcome.

## What could go wrong

- **The flag means the opposite.** A recruiter posting can be a growing team, not an empty seat. The line says "talent role open", never "talent lead left".
- **The window is short.** Once the hire lands, that person may block agencies.
- **Titles vary.** "People Partner" may or may not recruit.
- **No outcomes, no measure.** If Alex does not record replies, we cannot tell whether it worked.

## Why not the other two asks

A Slack alert on replies and a CV formatter both sit in what the pilot left out: conversations and candidates. This one extends what Northbeam already pays for.
