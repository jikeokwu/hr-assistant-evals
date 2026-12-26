# Evaluation report: 2026-12-26-haiku-5-5

- Scored at: 2026-12-26T22:30:29+00:00
- System under test: `claude-cli:claude-haiku-5-5`, served by claude-haiku-5-5
- Judge: `claude-cli:claude-sonnet-5-6`, served by claude-sonnet-5-6
- Evaluation set: 30 questions, sha256 `7e5a3d5d4515`
- Answers scored: 60 of 60. Not answered: 0. Answered but not judged: 0.
- Passing rule: an answer passes when the deterministic check passes and the judge gives 2.

## Pass rate per configuration

| Configuration | Scored | Pass (both layers) | 95% interval | Deterministic layer | Judge layer |
|---|---|---|---|---|---|
| no_context | 30 | 21/30 (70.0%) | 52% to 83% | 24/30 (80.0%) | 22/30 (73.3%) |
| grounded | 30 | 27/30 (90.0%) | 74% to 97% | 30/30 (100.0%) | 27/30 (90.0%) |

The interval is a Wilson score interval from one run. It shows how wide the uncertainty is with this many questions.

## Pass rate per question type

| Question type | no_context | grounded |
|---|---|---|
| fact | 7/9 (77.8%) | 9/9 (100.0%) |
| comparison | 3/7 (42.9%) | 6/7 (85.7%) |
| trap | 5/8 (62.5%) | 6/8 (75.0%) |
| unanswerable | 6/6 (100.0%) | 6/6 (100.0%) |

## What changed between no_context and grounded

| Outcome | Questions | Ids |
|---|---|---|
| Fail with no_context, pass with grounded | 6 | q08, q09, q10, q12, q13, q23 |
| Pass with no_context, fail with grounded | 0 | - |
| Pass with both | 21 | q01, q02, q03, q04, q05, q06, q07, q11, q15, q16, q17, q19, q20, q21, q22, q25, q26, q27, q28, q29, q30 |
| Fail with both | 3 | q14, q18, q24 |

The two configurations answer the same questions, so the comparison is paired. Exact two-sided sign test on the 6 questions that changed (6 against 0): p = 0.031.

## Failure kinds

| Kind | no_context | grounded |
|---|---|---|
| said it did not know, when the source answers the question | 2 | 0 |
| gave a wrong or incomplete answer | 7 | 3 |
| did not decline cleanly when the source has no answer | 0 | 0 |

The kind comes from the deterministic layer. The failure examples file has every failed answer with the judge's reason.

## Where the two layers disagree

| Question | Configuration | Deterministic | Judge score | Judge reason |
|---|---|---|---|---|
| q09 | no_context | fail | 2 | The answer states 26 weeks, and pay at the average daily wage for the period of absence amounts to 100% pay. The extra details on third children, adoption, sur… |
| q10 | no_context | pass | 1 | The answer identifies France and gives the required 25 versus 20 days (a 5-day gap), but only as five-day-week equivalents. It leads with 30 versus 24 days and… |
| q14 | no_context | pass | 1 | Both required values (about 12% for Nigeria, about 40-45% for France) are correct, but the answer also says all the Nigerian contributions are calculated on ba… |
| q23 | no_context | pass | 1 | The answer correctly rejects the false assumption and says the cut is phased in toward 40 hours by around 2030. It does not clearly state that the 48-hour ceil… |
| q14 | grounded | pass | 1 | Both required values are correct (about 12% for Nigeria, about 40-45% for France), but the answer wrongly says the excerpts don't state whether the ITF levy ap… |
| q18 | grounded | pass | 0 | The answer says the source doesn't answer the question and tells the user to check with RemoFirst, when the reference shows a permanent contract isn't availabl… |
| q24 | grounded | pass | 1 | The answer correctly states there is no setup fee and notes there are no minimums or annual contracts, but it does not plainly reject the premise of a minimum … |

An answer must pass both layers, so each row above counts as a failure.

## Judge check against hand labels

- Hand-labeled answers: 20 (every third question, in every configuration)
- Judge agrees with the hand label on 20/20 (100.0%); Cohen's kappa 1.00
- Both pass: 15. Both fail: 5. Hand pass, judge fail: 0. Hand fail, judge pass: 0.
- Deterministic layer agrees with the hand label on 17/20 (85.0%); Cohen's kappa 0.57

## Calls

- Answer calls stored: 60. Judge calls stored: 60.
- Rows in the error log: 0.
- Mean answer latency: 3.64 s.
- Cost reported by the model client: answers $0.0245, judge $0.5594.
