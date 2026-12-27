"""Small behavioral checks, independent of the scored query strings."""
import unittest

from lookup import ARTICLES, evaluate, read, search, words


class LookupTests(unittest.TestCase):
    def test_scoped_before_ranking(self):
        self.assertEqual({doc["id"] for doc in ARTICLES}, {f"HELP-10{i}" for i in range(1, 6)})
        for question in ("print tasks", "create inbox"):
            self.assertEqual(search(question)["decision"], "abstain")
            self.assertIn(search(question, gated=False)["source_id"], {d["id"] for d in ARTICLES})

    def test_verbatim_source_and_normalization(self):
        self.assertEqual(words("كارها؟ يک"), words("کارها یک"))
        for question, lang in [("TASKS: export", "en"), ("از كارها خروجی CSV", "fa")]:
            result = search(question)
            self.assertEqual(result["source_id"], "HELP-103")
            doc = next(d for d in ARTICLES if d["id"] == result["source_id"])
            self.assertEqual(result["answer"], doc[lang])

    def test_abstain_has_no_answer_or_citation(self):
        for question in ("", "send a rocket", "invoice", "download",
                         "download tasks as XML", "get invoice and tasks", "download invoice in CSV",
                         "do not download receipt", "download invoice in Juniper Mail",
                         "فاکتور رو دانلود نمی‌خوام"):
            with self.subTest(question=question):
                result = search(question)
                self.assertEqual(result["decision"], "abstain")
                self.assertIsNone(result["answer"])
                self.assertIsNone(result["source_id"])

    def test_handoff_takes_precedence(self):
        for question in ("download invoice for chargeback", "delete all the tasks",
                         "human please", "حسابم هک شده، فایل کارها رو دانلود نکن"):
            result = search(question)
            self.assertEqual(result["decision"], "handoff")
            self.assertIsNone(result["source_id"])
            self.assertIsNone(result["answer"])

    def test_labels_and_examples(self):
        cases = read("queries.json")
        self.assertEqual(len({case[0] for case in cases}), len(cases))
        self.assertEqual(len({case[2] for case in cases}), len(cases))
        allowed = {d["id"] for d in ARTICLES} | {"abstain", "handoff"}
        self.assertTrue(all(c[3] in allowed and c[1] in {"en", "fa"} for c in cases))

    def test_evidence_matches_evaluation(self):
        report = evaluate()
        self.assertEqual(report, read("evidence.json"))
        for mode in ("baseline", "gated"):
            counts = report["summary"][mode]
            self.assertEqual(counts["answered"] - counts["wrong_answers"]
                             + counts["missed_answerable"], report["summary"]["answerable"])
        self.assertEqual(report["summary"]["gated"]["correct"], 30)


if __name__ == "__main__":
    unittest.main()
