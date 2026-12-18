"""HTTP integration tests against a running local application.

Run with: python -m tests.test_http --url http://127.0.0.1:8766
Unit-test discovery skips this suite unless a URL is explicitly provided.
"""

import argparse
import json
import socket
import unittest
import urllib.parse
import urllib.request

from faq.core import ROOT
from tests.helpers import answer_ids

# Expected answers for dialogues that include clarification or cancellation turns.
EXPECTED_TURNS = {
    "multi1213_21": [(["payment_001"], "clarify"), (["shipping_001"], "answer")],
    "multi1213_22": [(["payment_001", "returns_004"], "clarify")],
    "multi1213_23": [(["shipping_001"], "clarify"), (["order_003"], "answer")],
    "multi1213_24": [(["payment_001", "shipping_002"], "answer_multiple")],
    "multi1213_25": [(["invoice_010"], "answer")],
    "multi1213_26": [
        ([], "clarify"),
        (["shipping_001"], "clarify"),
        (["refund_002"], "answer"),
    ],
    "multi1213_27": [([], "clarify"), ([], "clarify"), (["shipping_001"], "answer")],
    "multi1213_28": [(["invoice_004"], "answer")],
    "multi1213_29": [(["order_002"], "answer")],
    "multi1213_30": [
        (
            ["payment_001", "invoice_010", "returns_004", "warranty_001"],
            "answer_multiple",
        )
    ],
}


class HttpTests(unittest.TestCase):
    url = None

    @classmethod
    def setUpClass(cls):
        if cls.url is None:
            raise unittest.SkipTest(
                "Run python -m tests.test_http --url URL with the app started"
            )
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        cls.url = cls.url.rstrip("/")

    def request(self, path, payload=None, raw=False, timeout=30):
        data = (
            json.dumps(payload, ensure_ascii=False).encode()
            if payload is not None
            else None
        )
        request = urllib.request.Request(
            self.url + path, data=data, headers={"Content-Type": "application/json"}
        )
        with self.opener.open(request, timeout=timeout) as response:
            self.assertEqual(response.status, 200)
            content = response.read()
        return content.decode() if raw else json.loads(content)

    def test_page_assets(self):
        html = self.request("/", raw=True)
        for path, media_type in (
            ("/app.js", "text/javascript"),
            ("/style.css", "text/css"),
        ):
            with self.subTest(path=path):
                self.assertIn(f'"{path}"', html)
                with self.opener.open(self.url + path, timeout=10) as response:
                    self.assertEqual(response.headers.get_content_type(), media_type)
                    self.assertEqual(
                        response.read(), (ROOT / "web" / path[1:]).read_bytes()
                    )

    def test_guide_selects_all_questions(self):
        status = self.request("/api/status")
        self.assertEqual(status["version"], "v0.4.0")
        guide = self.request("/api/guide")
        questions = [q for group in guide for q in group["questions"]]
        self.assertEqual(len(guide), 8)
        self.assertEqual(len(questions), 80)
        self.assertEqual(len({q["faq_id"] for q in questions}), 80)
        for question in questions:
            with self.subTest(faq_id=question["faq_id"]):
                reply = self.request(
                    "/api/ask",
                    {"text": question["question"], "guide_id": question["faq_id"]},
                )
                self.assertEqual(reply["answer"]["faq_id"], question["faq_id"])
                self.assertEqual(reply["route"], "guide_selection")

    def test_help_and_repeated_choices(self):
        reply = self.request("/api/ask", {"text": "发票要填什么信息"})
        session = reply["session"]
        tokens = [c["faq_id"] for c in reply["candidates"]]
        help_reply = self.request("/api/ask", {"text": "帮助", "session": session})
        self.assertEqual(len(help_reply["guide"]), 8)
        for token, faq_id in [
            (tokens[0], "invoice_010"),
            (tokens[1], "invoice_002"),
            (tokens[0], "invoice_010"),
        ]:
            reply = self.request(
                "/api/ask", {"text": "选择抬头", "choice": token, "session": session}
            )
            self.assertEqual(reply["answer"]["faq_id"], faq_id)
        for faq_id in ["payment_001", "payment_001", "invoice_010"]:
            reply = self.request(
                "/api/ask",
                {"text": "从导引选择问题", "guide_id": faq_id, "session": session},
            )
            self.assertEqual(reply["answer"]["faq_id"], faq_id)

    def test_multiple_question_dialogues(self):
        path = ROOT / "data/evaluation/dialogues/cases.jsonl"
        rows = [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(len(rows), 30)
        for row in rows:
            with self.subTest(sample_id=row["sample_id"]):
                self.assertTrue(row["human_reviewed"])
                session = None
                replies = []
                for text in [row["text"]] + [turn["user"] for turn in row["followups"]]:
                    reply = self.request("/api/ask", {"text": text, "session": session})
                    session = reply["session"]
                    replies.append(reply)
                expected = EXPECTED_TURNS.get(
                    row["sample_id"], [(row["expected_faq_ids"], "answer_multiple")]
                )
                self.assertEqual(len(replies), len(expected))
                for reply, (ids, action) in zip(replies, expected):
                    self.assertEqual(answer_ids(reply), ids)
                    self.assertEqual(reply["action"], action)
                case = row["sample_id"]
                if case == "multi1213_21":
                    self.assertFalse(replies[-1]["candidates"])
                elif case == "multi1213_23":
                    self.assertIn("B订单", replies[0]["message"])
                elif case == "multi1213_25":
                    self.assertIn("没有收录", replies[0]["message"])
                elif case == "multi1213_26":
                    self.assertIn("关于退款", replies[1]["message"])
                elif case == "multi1213_27":
                    self.assertFalse(replies[-1]["candidates"])
                    self.assertNotIn("退款", replies[-1]["message"])

    def test_idle_connections_do_not_block_requests(self):
        target = urllib.parse.urlsplit(self.url)
        self.assertEqual(
            target.scheme, "http", "The local transport test requires HTTP"
        )
        address = (target.hostname, target.port or 80)
        with (
            socket.create_connection(address, timeout=5) as idle,
            socket.create_connection(address, timeout=5) as partial,
        ):
            partial.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n")
            self.assertIn("配件小站", self.request("/", raw=True, timeout=5))
            self.request("/api/status")
            reply = self.request("/api/ask", {"text": "怎么付款？付款后什么时候发货"})
            self.assertEqual(reply["action"], "clarify")
            self.assertEqual(reply["answers"][0]["faq_id"], "payment_001")
            followup = self.request(
                "/api/ask", {"text": "预售", "session": reply["session"]}
            )
            self.assertEqual(followup["answer"]["faq_id"], "shipping_002")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    args = parser.parse_args()
    HttpTests.url = args.url
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(HttpTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
