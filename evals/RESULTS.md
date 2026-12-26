# Classifier results

The classifier answers one question per job posting: is this a Senior or Staff ML Engineer role (or a Senior or Staff Data Engineer role) that Northbeam places?

## Accuracy

Measured on 60 postings I labelled by hand (`labels.csv`), blind to the classifier's answer. 23 are "yes".

| | Precision | Recall | Right yes | Wrong yes | Missed | Right no |
|---|---|---|---|---|---|---|
| Classifier (rules, then model) | 0.96 | 0.96 | 22 | 1 | 1 | 36 |
| Keyword baseline | 0.87 | 0.87 | 20 | 3 | 3 | 34 |

Reproduce with `python evals/evaluate.py`.

## How to read these numbers

- **The sample is stratified, not random:** 25 roles the classifier accepted, 20 near misses and 15 with no ML wording. It over-samples hard cases, so these are not rates for all postings.
- **60 labels is small.** One error moves precision or recall by about 4 points.
- **Three labels were corrected after the first scoring** (Head of IT, Principal ML Engineer and a mid-level AI/ML Engineer, all changed to "no" to match Alex's rules). One judgement call was kept as "yes": a Senior/Lead Python Engineer on an ML team.
- **The labels predate the last 924 postings** added when the seed list was widened. Those were classified but not sampled.
- **No labelled posting is used as a prompt example.** The prompt contains no examples at all, only definitions.

## Cost

- About 4,000 input and 4,500 to 5,200 output tokens per 100 postings sent to the model.
- That is roughly $0.002 to $0.003 per 100 postings sent to the model at Groq's listed prices for this model.
- Only about 7 in 100 raw postings reach the model, so 100 raw postings cost about $0.0002.
- Actual spend for this project: $0, on Groq's free tier.

## Why this model

`openai/gpt-oss-20b` on Groq. The task is a short job title in, two labels out, so a small model is enough; it was free on my key, fast, and returned a usable label for every posting once JSON mode and one retry were added. I did not compare it against a larger model, so I cannot say a larger one would do better.

## Main error patterns

1. **"AI" in a title no longer means an ML role.** The one wrong yes was "Senior AI Native Engineer", a software role that uses AI tools.
2. **Data engineers under another name are missed.** The one miss was "Sr. Software Engineer, Data Platform".
3. **The keyword baseline is fooled by ML words in other jobs** (a security engineer and a research role with "ML" in the title) and misses roles with no keyword at all.
4. **First run: 60 of 206 model replies were unusable.** Fixed with JSON mode, low reasoning effort and a retry; the second run had none.
