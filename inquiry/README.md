# When the CRM goes quiet

A support form arrives twice. The first request created a sales record, but its acknowledgement went missing. How do you retry without opening two tickets?

[Inspect the seven recorded deliveries](evidence.json) · [Read the router](inquiry.py) · [See the tests](test_inquiry.py)

## Run locally

Use Python 3.10+ with SQLite support. From this directory, run the following commands. All inputs are synthetic and the standard library is sufficient.

```sh
python3 -B -m unittest -v
python3 -B inquiry.py
```

The test suite checks the recorded output byte for byte. To refresh it after a deliberate change, run `python3 -B inquiry.py > evidence.json` and review the diff.

## Decisions

1. **Minimize input.** The classifier sees only two enumerated fields, topic and tier. The numeric event ID stays local. Contact details and free text are excluded by construction.
2. **Check the response.** Accept exactly a known queue and an integer score from 0 to 100. Hold malformed output, unknown routes and scores below 80 for review. A refund or billing route requires approval even with a high score.
3. **Write once per event ID.** The SQLite mock uses the ID as a primary key and verifies the stored payload on conflict. A second delivery of the same ID, topic and tier returns the existing decision without classification. Changed routing fields trigger review.
4. **Stop after two attempts.** A lost acknowledgement can hide a committed write. Retry once using the same ID, then mark the outcome pending for reconciliation.

Seven deliveries produce two CRM rows, three holds, one replay and one pending outcome. Five write attempts include retries. The test harness can count committed rows even when the caller has no acknowledgement.

## Before connecting a real system

- Who owns refund approvals, and how long can an inquiry wait for review?
- Which fields may leave the intake system? What happens when the form omits a required field?
- Who issues stable event IDs? Can the destination enforce uniqueness and look up a write after a timeout?
- Which routing errors are most costly, and what reviewed examples would justify an automation threshold?

This offline example uses a fixed classifier and an in-memory database for one sequential run. Scores are illustrative. No live model, free-text privacy detector, durable review queue or approval execution is included. Routing creates a queue record only. It cannot issue a refund or send a reply.
