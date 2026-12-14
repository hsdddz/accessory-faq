import unittest
from collections import Counter
from faq.demo import Demo


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = Demo('replay')
        cls.rows = {r['query_id']: r for r in cls.demo.rows}

    def test_recorded_flows_match_final_report(self):
        counts = Counter(self.demo.ask(r['text'])['action'] for r in self.demo.rows)
        self.assertEqual(counts, {'answer': 41, 'reject': 34, 'clarify': 29})

    def test_clarification_choice_returns_knowledge_answer(self):
        text = self.rows['test_0098']['text']
        reply = self.demo.ask(text)
        self.assertEqual(reply['action'], 'clarify')
        for candidate in reply['candidates']:
            chosen = self.demo.ask(text, candidate['faq_id'])
            self.assertEqual(chosen['action'], 'chosen')
            self.assertEqual(chosen['answer'], self.demo.by_id[candidate['faq_id']])
        with self.assertRaises(ValueError):
            self.demo.ask(text, 'invoice_001')

    def test_invalid_queries_and_replay_does_not_invent_predictions(self):
        for text in ['', '   ', None, [], '新问题不在记录中', '字'*501]:
            with self.subTest(text=str(text)[:20]), self.assertRaises(ValueError):
                self.demo.ask(text)

    def test_answer_and_reject_do_not_allow_choice(self):
        for action in ['answer', 'reject']:
            r = next(r for r in self.demo.rows if self.demo.ask(r['text'])['action'] == action)
            with self.assertRaises(ValueError):
                self.demo.ask(r['text'], 'invoice_001')

    def test_live_does_not_silently_fall_back(self):
        with self.assertRaisesRegex(ValueError, 'Frozen model missing'):
            Demo('live', '/tmp/faq-intentionally-missing-model')

    def test_policy_does_not_use_test_labels(self):
        from copy import deepcopy
        original = self.rows['test_0098']
        altered = deepcopy(original)
        altered.update(query_type='unanswerable', relevant_faq_ids=[], candidate_faq_ids=[])
        before = self.demo.ask(original['text'])
        self.demo.recorded[original['text']] = altered
        try:
            after = self.demo.ask(original['text'])
            for key in ['action', 'candidates', 'answer', 'scores']:
                self.assertEqual(before[key], after[key])
        finally:
            self.demo.recorded[original['text']] = original
