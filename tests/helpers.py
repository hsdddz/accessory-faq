"""Shared retrieval doubles; these tests do not load a neural model."""

import unittest
from faq.customer import Customer


class RejectingRetriever:
    def status(self):
        return {"mode": "live"}

    def ask(self, text):
        return {
            "action": "reject",
            "answer": None,
            "candidates": [],
            "top_ids": [],
            "scores": [],
        }


class KnownAnswerRetriever(RejectingRetriever):
    def ask(self, text):
        faq_id = (
            "payment_001"
            if "支付方式" in text
            else "invoice_004" if "下载" in text else None
        )
        if faq_id is None:
            return super().ask(text)
        return {
            "action": "answer",
            "answer": {"faq_id": faq_id},
            "candidates": [],
            "top_ids": [faq_id],
            "scores": [0.8],
        }


class CustomerTestCase(unittest.TestCase):
    retriever_type = RejectingRetriever

    def setUp(self):
        self.app = Customer(self.retriever_type())


def answer_ids(response):
    answers = response.get("answers") or (
        [response["answer"]] if response.get("answer") else []
    )
    return [answer["faq_id"] for answer in answers]
