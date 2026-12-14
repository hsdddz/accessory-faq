import unittest
from faq.policy import decide,policy_metrics

class PolicyTests(unittest.TestCase):
    def row(self,scores,kind='answerable'):
        return dict(ranked_ids=['a','b','c'],scores=scores,query_type=kind,
                    relevant_faq_ids=['a'] if kind=='answerable' else [],
                    candidate_faq_ids=['a','b'] if kind=='ambiguous' else [])

    def test_decisions_use_scores(self):
        self.assertEqual(decide(self.row([.8,.5,.4]),.6,.1),{'action':'answer','ids':['a']})
        self.assertEqual(decide(self.row([.5,.4,.3]),.6,.1)['action'],'reject')
        self.assertEqual(decide(self.row([.8,.78,.4]),.6,.1),{'action':'clarify','ids':['a','b']})
        self.assertEqual(decide(self.row([.61,.59,.4]),.6,.1)['action'],'reject')

    def test_metrics_penalize_unknown_and_ambiguous_answers(self):
        rows=[self.row([.8,.5,.4]),self.row([.9,.4,.3],'unanswerable'),self.row([.8,.78,.4],'ambiguous')]
        metrics=policy_metrics(rows,.6,.1)
        self.assertEqual(metrics['answered_accuracy'],.5)
        self.assertEqual(metrics['unknown_false_answer_rate'],1)
        self.assertEqual(metrics['ambiguous_candidate_complete_rate'],1)

    def test_empty_results_rejected(self):
        self.assertEqual(decide({'ranked_ids':[],'scores':[]},.6,.1)['action'],'reject')
