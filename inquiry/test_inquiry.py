import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from inquiry import MockCRM, classify, demo, route


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.crm = MockCRM()
        self.addCleanup(self.crm.db.close)
        self.raw = dict(event_id=1, topic="technical", tier="standard",
                        email="fixture@example.invalid", message="private fixture")

    def test_only_coded_fields_reach_the_classifier(self):
        spy = Mock(side_effect=classify)
        result = route(self.crm, self.raw, classifier=spy)
        spy.assert_called_once_with({"topic": "technical", "tier": "standard"})
        self.assertEqual(self.crm.read(1), ("technical", "standard", "support"))
        for field in ("email", "message"):
            self.assertNotIn(self.raw[field], json.dumps(result))

    def test_bad_input_never_reaches_classifier(self):
        spy = Mock()
        for raw in [None, {}, dict(self.raw, topic="fixture@example.invalid"),
                    dict(self.raw, tier=[]), dict(self.raw, event_id=True),
                    dict(self.raw, event_id=2**63), dict(self.raw, event_id=-1)]:
            with self.subTest(raw=raw):
                self.assertEqual(route(self.crm, raw, classifier=spy)["decision"], "review")
        spy.assert_not_called()
        self.assertEqual(self.crm.count(), 0)

    def test_schema_refuses_extra_keys_bad_types_and_range(self):
        valid = classify(self.raw)
        for response in [None, [], {}, {"queue": "sales"}, dict(valid, extra=True),
                         dict(valid, queue="root"), dict(valid, queue=[]),
                         *[dict(valid, confidence=x) for x in (True, 80.0, "90", -1, 101)]]:
            with self.subTest(response=response):
                result = route(self.crm, self.raw, classifier=Mock(return_value=response))
                self.assertEqual(result["reason"], "invalid_schema")
                self.assertEqual(result["attempts"], 0)

    def test_policy_holds_refunds_despite_an_incorrect_high_score(self):
        def wrong(fields):
            fields["topic"] = "technical"
            return {"queue": "support", "confidence": 100}

        result = route(self.crm, dict(self.raw, topic="refund"), classifier=wrong)
        self.assertEqual(result["reason"], "approval_required")
        self.assertEqual(self.crm.count(), 0)

    def test_billing_output_also_requires_approval(self):
        response = {"queue": "billing", "confidence": 100}
        result = route(self.crm, self.raw, classifier=Mock(return_value=response))
        self.assertEqual(result["reason"], "approval_required")
        self.assertEqual(result["attempts"], 0)

    def test_threshold_and_unknown_queue(self):
        for queue, score, outcome in [("unknown", 100, "review"), ("support", 79, "review"),
                                      ("support", 80, "written")]:
            classifier = Mock(return_value={"queue": queue, "confidence": score})
            self.assertEqual(route(self.crm, self.raw, classifier=classifier)["decision"], outcome)

    def test_lost_ack_and_replay_write_once(self):
        self.crm.put = Mock(wraps=self.crm.put)
        result = route(self.crm, self.raw, faults=("lost_ack",))
        self.assertEqual((result["attempts"], result["writes"], result["decision"]),
                         (2, 1, "written"))
        first, retry = self.crm.put.call_args_list
        self.assertEqual(first.args[:2], retry.args[:2])
        spy = Mock()
        replay = route(self.crm, self.raw, classifier=spy)
        self.assertEqual((replay["decision"], replay["attempts"]), ("replay", 0))
        spy.assert_not_called()
        self.assertEqual(self.crm.count(), 1)

    def test_conflicting_event_id_preserves_first_route(self):
        route(self.crm, self.raw)
        result = route(self.crm, dict(self.raw, topic="pricing"))
        self.assertEqual(result["reason"], "key_conflict")
        self.assertFalse(self.crm.put(1, ("pricing", "team", "sales"), None))
        self.assertEqual(self.crm.read(1), ("technical", "standard", "support"))

    def test_outage_stops_after_two_attempts(self):
        result = route(self.crm, self.raw, faults=("offline", "offline"))
        self.assertEqual((result["decision"], result["attempts"], result["writes"]),
                         ("pending", 2, 0))

    def test_last_timeout_can_hide_a_commit(self):
        result = route(self.crm, self.raw, faults=("offline", "lost_ack"))
        self.assertEqual((result["decision"], result["writes"]), ("pending", 1))
        self.assertEqual(route(self.crm, self.raw)["decision"], "replay")
        self.assertEqual(self.crm.count(), 1)

    def test_evidence_matches_the_checked_in_run(self):
        snapshot = Path(__file__).with_name("evidence.json").read_text(encoding="utf-8")
        self.assertEqual(json.dumps(demo(), indent=2) + "\n", snapshot)
        self.assertEqual(demo()["totals"], dict(requests=7, attempts=5, writes=2, reviews=3,
                                               replays=1, pending=1))


if __name__ == "__main__":
    unittest.main()
