# When should a help desk stay quiet?

A customer asks for a refund and mentions an invoice PDF. Sending download instructions would match the words and miss the request. This small experiment asks when a support tool should **quote an article**, **withhold an answer** or **route a case for human review**.

Juniper Desk is fictional. All articles and queries were written for this exercise. This is a local lexical lookup. It returns an existing passage with its source ID. There is no model, generation, live ticket routing or customer data.

## Reproduce the comparison

From this directory, using Python 3.10+ and its standard library (tested on 3.12), run

```sh
python -B lookup.py
python -B -m unittest -v
python -B -c "from lookup import search; print(search('How do I export tasks?'))"
```

The first command rewrites [evidence.json](evidence.json) with each query, expected decision, both outputs and aggregate counts. The last command prints the passage from `HELP-103`, including the caveat that exports respect active filters. Change the question to `از کارها خروجی CSV می‌خوام` to see the same source in Persian.

## Results on these 32 synthetic questions

| Policy | Correct decisions | Answers shown | Wrong answers shown | Answerable cases withheld |
| --- | ---: | ---: | ---: | ---: |
| Always return the top article | 14/32 | 32 | 18 | 0/14 |
| Require evidence and check scope | 30/32 | 12 | 0 | 2/14 |

The selective policy withheld 14 cases and flagged 6 for human review. Two withheld questions could have been answered. In `en06` and `fa06`, people ask where invoices live. Both name the subject without a recognised action. A reasonable next experiment would add a location intent and measure it with fresh prompts.

A decision is correct if its route and source ID both match the label. A wrong answer is a displayed passage with an incorrect ID or any passage shown where the label called for abstention or handoff. The score does not assess whether a person actually solved a problem.

## Inspect the decision

1. Filter [the corpus](corpus.json) to five current articles for Juniper Desk. Both policies exclude a retired page and a second product before scoring.
2. Normalize English case, Persian letter variants and combining marks. Award half a point for any subject match and half for a matching action. Break ties by ascending source ID. The baseline always shows the winner, even at zero.
3. The selective policy checks sensitive or human requests first. A match produces a handoff label without a passage. It withholds responses for recognised negations, unsupported variants, multiple subjects or scores below one. A full score is an overlap count, never a calibrated probability.
4. For an answer, quote the matching article verbatim in the detected language. The [evaluation queries](queries.json) are separate from the index. Each row holds an ID, language, question and either a source ID or a route.

## Limits

These 16 English and 16 Persian cases were authored alongside the rules. They are a regression fixture with separate inputs, without independent test collection. The deliberately weak baseline makes the cost of always answering easy to inspect. Results do not estimate customer outcomes or production accuracy.

Keyword rules miss spelling variations and unfamiliar phrasing. Unlisted file formats can still receive CSV instructions even when the requested export is unavailable. A payment mention can trigger needless escalation. The language heuristic assumes Persian for Arabic-script questions. Before real use, sample independent consented and redacted requests, review disagreements with support staff and measure both incorrect replies and unnecessary handoffs by language.
