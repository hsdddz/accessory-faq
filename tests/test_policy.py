import unittest
from faq.policy import decide, policy_metrics


class PolicyTests(unittest.TestCase):

    def row(self, scores, kind="answerable"):
        return dict(
            ranked_ids=["a", "b", "c"],
            scores=scores,
            query_type=kind,
            relevant_faq_ids=["a"] if kind == "answerable" else [],
            candidate_faq_ids=["a", "b"] if kind == "ambiguous" else [],
        )

    def test_decisions_use_scores(self):
        self.assertEqual(
            decide(self.row([0.8, 0.5, 0.4]), 0.6, 0.1),
            {"action": "answer", "ids": ["a"]},
        )
        self.assertEqual(
            decide(self.row([0.5, 0.4, 0.3]), 0.6, 0.1)["action"], "reject"
        )
        self.assertEqual(
            decide(self.row([0.8, 0.78, 0.4]), 0.6, 0.1),
            {"action": "clarify", "ids": ["a", "b"]},
        )
        self.assertEqual(
            decide(self.row([0.61, 0.59, 0.4]), 0.6, 0.1)["action"], "reject"
        )

    def test_metrics_penalize_unknown_and_ambiguous_answers(self):
        rows = [
            self.row([0.8, 0.5, 0.4]),
            self.row([0.9, 0.4, 0.3], "unanswerable"),
            self.row([0.8, 0.78, 0.4], "ambiguous"),
        ]
        metrics = policy_metrics(rows, 0.6, 0.1)
        self.assertEqual(metrics["answered_accuracy"], 0.5)
        self.assertEqual(metrics["unknown_false_answer_rate"], 1)
        self.assertEqual(metrics["ambiguous_candidate_complete_rate"], 1)

    def test_empty_results_rejected(self):
        self.assertEqual(
            decide({"ranked_ids": [], "scores": []}, 0.6, 0.1)["action"], "reject"
        )
