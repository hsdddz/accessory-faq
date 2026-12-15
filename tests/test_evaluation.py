import unittest
from faq.core import rank_metrics
from faq.evaluate import diagnose


class RetrievalMetricTests(unittest.TestCase):

    def test_multi_positive_recall_is_not_hit_rate(self):
        result = rank_metrics(["wrong", "a", "other"], ["a", "b"])
        self.assertEqual(result["recall@3"], 0.5)
        self.assertEqual(result["hit@3"], 1)
        self.assertEqual(result["mrr"], 0.5)


class DialogueMetricTests(unittest.TestCase):

    def setUp(self):
        self.label = {
            "action": "answer",
            "business_targets": ["a"],
            "missing_slots": [],
            "clarification_targets": [],
            "emotion": "neutral",
        }
        self.pred = {
            "action": "answer",
            "faq_ids": ["a"],
            "pending_slot": None,
            "candidate_faq_ids": [],
            "response": "回复",
        }

    def test_wrong_faq_is_not_correct_even_with_answer_action(self):
        self.pred["faq_ids"] = ["b"]
        self.assertFalse(diagnose(self.label, self.pred)["answer_target_match"])

    def test_partial_multi_answer_is_incomplete(self):
        self.label.update(action="answer_multiple", business_targets=["a", "b"])
        self.assertFalse(diagnose(self.label, self.pred)["answer_target_match"])

    def test_unrelated_clarification_not_counted(self):
        self.label.update(
            action="clarify",
            business_targets=[],
            missing_slots=["charged"],
            clarification_targets=["a", "b"],
        )
        self.pred.update(
            action="clarify",
            faq_ids=[],
            pending_slot="invoice_title",
            candidate_faq_ids=["a"],
        )
        self.assertFalse(diagnose(self.label, self.pred)["clarification_route_match"])
        self.pred["pending_slot"] = "charged"
        self.assertTrue(diagnose(self.label, self.pred)["clarification_route_match"])

    def test_direct_answer_cannot_satisfy_clarification(self):
        self.label.update(
            action="clarify", business_targets=[], missing_slots=["charged"]
        )
        self.assertIn(
            "answered_without_required_clarification",
            diagnose(self.label, self.pred)["flags"],
        )

    def test_message_is_not_automatic_semantic_success(self):
        self.label["action"] = "social_reply"
        self.pred.update(action="message", faq_ids=[])
        result = diagnose(self.label, self.pred)
        self.assertIsNone(result["answer_target_match"])
        self.assertIn("response_semantics_need_review", result["flags"])
