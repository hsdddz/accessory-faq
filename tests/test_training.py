import unittest
from training.adapt_single import should_select


class TrainingMathTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        try:
            import torch
            from training.train import candidate_loss

            cls.torch = torch
            cls.loss = staticmethod(candidate_loss)
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))

    def test_loss_prefers_correct_candidate_and_backpropagates(self):
        t = self.torch
        q = t.tensor([[1.0, 0.0]], requires_grad=True)
        good = t.tensor([[[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [0.0, -1.0]]])
        bad = good[:, [1, 0, 2, 3]]
        loss = self.loss(q, good, 0.05)
        self.assertLess(loss.item(), self.loss(q, bad, 0.05).item())
        loss.backward()
        self.assertTrue(t.isfinite(q.grad).all())

    def test_queries_are_not_cross_batch_negatives(self):
        t = self.torch
        q = t.tensor([[1.0, 0.0], [1.0, 0.0]])
        d = t.tensor([[[1.0, 0.0], [0.0, 1.0]], [[1.0, 0.0], [0.0, 1.0]]])
        self.assertAlmostEqual(
            self.loss(q, d, 0.1).item(), self.loss(q[:1], d[:1], 0.1).item(), places=6
        )


class CheckpointSelectionTests(unittest.TestCase):

    def test_selection_rejects_retention_regression_and_ties(self):

        def metrics(mrr, old):
            return {
                "new_validation": {"metrics": {"mrr": mrr}},
                "old_validation": {"metrics": {"top1": old}},
            }

        self.assertFalse(should_select(metrics(0.9, 0.79), 0.8, 0.8))
        self.assertFalse(should_select(metrics(0.8, 0.9), 0.8, 0.8))
        self.assertFalse(should_select(metrics(0.7, 0.9), 0.8, 0.8))
        self.assertTrue(should_select(metrics(0.9, 0.8), 0.8, 0.8))
