import json
import unittest
from faq.core import ROOT
from faq.dataset import audit,load_split

class DatasetTests(unittest.TestCase):
    def test_frozen_data_integrity(self):
        self.assertEqual(audit()["errors"],[])

    def test_sealed_test_not_accessible_by_default(self):
        with self.assertRaises(ValueError):load_split("test")

    def test_train_has_only_answerable_queries(self):
        _,rows=load_split("train")
        self.assertEqual({r["query_type"] for r in rows},{"answerable"})
        self.assertTrue(all(r["human_reviewed"] is False for r in rows))

    def test_training_variants_align(self):
        if not (ROOT/"data/baseline/training_manifest.json").exists():self.skipTest("Mining not yet run")
        from faq.dataset import read_jsonl
        a=read_jsonl(ROOT/"data/baseline/training_random.jsonl");b=read_jsonl(ROOT/"data/baseline/training_hard.jsonl")
        self.assertEqual(len(a),len(b))
        for x,y in zip(a,b):
            self.assertEqual((x["query_id"],x["query"],x["positive_id"]),(y["query_id"],y["query"],y["positive_id"]))
            for r in (x,y):
                self.assertEqual(len(set(r["negative_ids"])),3)
                self.assertNotIn(r["positive_id"],r["negative_ids"])


class TrainingMathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import torch
            from training.train import candidate_loss
            cls.torch=torch;cls.loss=staticmethod(candidate_loss)
        except ImportError as exc:raise unittest.SkipTest(str(exc))

    def test_loss_prefers_correct_candidate_and_backpropagates(self):
        t=self.torch
        q=t.tensor([[1.,0.]],requires_grad=True)
        good=t.tensor([[[1.,0.],[0.,1.],[-1.,0.],[0.,-1.]]])
        bad=good[:,[1,0,2,3]]
        loss=self.loss(q,good,0.05)
        self.assertLess(loss.item(),self.loss(q,bad,0.05).item())
        loss.backward()
        self.assertTrue(t.isfinite(q.grad).all())

    def test_queries_are_not_cross_batch_negatives(self):
        t=self.torch
        q=t.tensor([[1.,0.],[1.,0.]])
        d=t.tensor([[[1.,0.],[0.,1.]],[[1.,0.],[0.,1.]]])
        self.assertAlmostEqual(self.loss(q,d,0.1).item(),self.loss(q[:1],d[:1],0.1).item(),places=6)

if __name__=="__main__":unittest.main()
