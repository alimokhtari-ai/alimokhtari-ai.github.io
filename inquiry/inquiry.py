"""Offline inquiry routing with a simulated classifier and a SQLite CRM."""

import json
import sqlite3

TOPICS = ("technical", "pricing", "refund", "other")
TIERS = ("standard", "team")
QUEUES = ("support", "priority", "sales", "billing", "unknown")
MAX_ATTEMPTS = 2


def project(raw):
    """Only these two coded fields may cross the classification boundary."""
    if type(raw) is not dict:
        return None
    topic, tier = raw.get("topic"), raw.get("tier")
    if type(topic) is not str or type(tier) is not str:
        return None
    if topic in TOPICS and tier in TIERS:
        return {"topic": topic, "tier": tier}
    return None


def classify(fields):
    """Fixed test double. Scores are fixtures, not measured probabilities."""
    technical = "priority" if fields["tier"] == "team" else "support"
    queue = {"technical": technical, "pricing": "sales", "refund": "billing",
             "other": "unknown"}[fields["topic"]]
    return {"queue": queue, "confidence": 40 if queue == "unknown" else 95}


def valid(output):
    return (
        type(output) is dict and output.keys() == {"queue", "confidence"}
        and type(output["queue"]) is str and output["queue"] in QUEUES
        and type(output["confidence"]) is int and 0 <= output["confidence"] <= 100
    )


class MockCRM:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            "CREATE TABLE routes (event_id INTEGER PRIMARY KEY, topic TEXT, tier TEXT, queue TEXT)"
        )

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM routes").fetchone()[0]

    def read(self, event_id):
        return self.db.execute(
            "SELECT topic, tier, queue FROM routes WHERE event_id = ?", (event_id,)
        ).fetchone()

    def put(self, event_id, payload, fault):
        if fault == "offline":
            raise TimeoutError
        with self.db:
            self.db.execute(
                "INSERT INTO routes VALUES (?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING",
                (event_id, *payload),
            )
            if self.read(event_id) != payload:
                return False
        if fault == "lost_ack":
            raise TimeoutError  # The row committed, but the caller never received the reply.
        return True


def route(crm, raw, *, classifier=classify, faults=()):
    trace = []
    attempts = 0
    before = crm.count()

    def finish(decision, reason, message):
        trace.append(message)
        # Row counts are test instrumentation. The router never uses them to decide.
        return dict(decision=decision, reason=reason, attempts=attempts,
                    writes=crm.count() - before, trace=trace)

    fields = project(raw)
    if fields is None:
        return finish("review", "invalid_input", "Check the form fields")
    key = raw.get("event_id")
    if type(key) is not int or not 1 <= key < 2**63:
        return finish("review", "invalid_id", "Check the event ID")
    trace.append("Keep topic and tier")
    identity = fields["topic"], fields["tier"]
    prior = crm.read(key)
    if prior:
        if prior[:2] != identity:
            return finish("review", "key_conflict", "Event ID reused with different fields")
        return finish("replay", "already_written", "Return the existing route")

    output = classifier(fields.copy())
    if not valid(output):
        return finish("review", "invalid_schema", "Reject malformed output")
    trace.append("Validate classifier output")
    queue = output["queue"]
    if fields["topic"] == "refund" or queue == "billing":
        return finish("review", "approval_required", "Hold for human approval")
    if output["confidence"] < 80 or queue == "unknown":
        return finish("review", "uncertain", "Ask a person to route it")

    payload = (*identity, queue)
    for attempts in range(1, MAX_ATTEMPTS + 1):
        fault = faults[attempts - 1] if attempts <= len(faults) else None
        trace.append("Send to CRM" if attempts == 1 else "Retry with the same event ID")
        try:
            if not crm.put(key, payload, fault):
                return finish("review", "key_conflict", "Conflicting CRM record")
        except TimeoutError:
            trace.append("No acknowledgement")
            continue
        reason = "ack_recovered" if attempts > 1 else "acknowledged"
        return finish("written", reason, f"Confirmed {queue} queue")
    return finish("pending", "retry_limit", "Stop and reconcile before resending")


def demo():
    def event(key, topic):
        return dict(event_id=key, topic=topic, tier="team", email="demo@example.invalid",
                    message="Synthetic text stays outside the classifier.")

    cases = [
        ("standard", "Technical inquiry", event(1, "technical"), {}),
        ("lost_ack", "Lost acknowledgement", event(2, "pricing"), {"faults": ("lost_ack",)}),
        ("replay", "Duplicate delivery", event(2, "pricing"), {}),
        ("approval", "Refund request", event(3, "refund"), {}),
        ("low_confidence", "Unclear request", event(4, "other"), {}),
        ("invalid_schema", "Unexpected field", event(5, "technical"),
         {"classifier": lambda fields: {**classify(fields), "extra": True}}),
        ("outage", "CRM unavailable", event(6, "pricing"), {"faults": ("offline", "offline")}),
    ]
    crm = MockCRM()
    try:
        steps = [dict(id=case, label=label, **route(crm, raw, **options))
                 for case, label, raw, options in cases]
        decisions = [step["decision"] for step in steps]
        totals = dict(requests=len(steps), writes=crm.count(), reviews=decisions.count("review"),
                      replays=decisions.count("replay"), pending=decisions.count("pending"),
                      attempts=sum(step["attempts"] for step in steps))
        return {"mode": "offline-synthetic", "steps": steps, "totals": totals}
    finally:
        crm.db.close()


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
