from faq.customer import Customer
from faq.customer_rules import split_requests
from tests.helpers import (
    CustomerTestCase,
    KnownAnswerRetriever,
    RejectingRetriever,
    answer_ids,
)


class RetrievedDialogueTests(CustomerTestCase):
    retriever_type = KnownAnswerRetriever

    def test_pause_keeps_slot_and_reusable_buttons(self):
        a = self.app.ask("什么时候发货")
        token = a["candidates"][0]["faq_id"]
        b = self.app.ask("等等我还在看", session=a["session"])
        self.assertIn("看完", b["message"])
        selected = self.app.ask("选现货", choice=token, session=a["session"])
        self.assertEqual(selected["action"], "clarify")
        self.assertEqual(self.app.sessions[a["session"]]["pending"], "paid")
        c = self.app.ask("现货，已经付款", session=a["session"])
        self.assertEqual(c["answer"]["faq_id"], "shipping_001")

    def test_address_correction_is_not_shipping_topic(self):
        a = self.app.ask("我想改收货地址")
        self.app.ask("已经发货了", session=a["session"])
        b = self.app.ask("刚看错了，是还没发货", session=a["session"])
        self.assertEqual(b["answer"]["faq_id"], "order_001")

    def test_return_correction_keeps_quality_context(self):
        a = self.app.ask("商品坏了想处理")
        b = self.app.ask("换个同款就好", session=a["session"])
        self.assertEqual(b["answer"]["faq_id"], "returns_002")
        c = self.app.ask("想了下还是退吧，不换了", session=a["session"])
        self.assertEqual(c["answer"]["faq_id"], "returns_001")

    def test_new_topic_drops_old_conditions(self):
        a = self.app.ask("我想改地址")
        b = self.app.ask("先不问地址了，企业抬头发票要哪些资料", session=a["session"])
        self.assertEqual(b["answer"]["faq_id"], "invoice_002")

    def test_timing_dispatch_or_delivery(self):
        a = self.app.ask("你们安排寄送要多久")
        self.assertIn("多久送到", a["message"])
        b = self.app.ask(
            "发出后多久送到", session=a["session"], choice=a["candidates"][1]["faq_id"]
        )
        self.assertEqual(b["answer"]["faq_id"], "delivery_001")

    def test_multiple_answers(self):
        a = self.app.ask("普通现货已付款，多久发货？还有，支持哪些支付方式？")
        self.assertEqual(a["action"], "answer_multiple")
        self.assertEqual(
            [x["faq_id"] for x in a["answers"]], ["shipping_001", "payment_001"]
        )
        self.assertNotIn("本项目", a["answers"][1]["answer"])

    def test_multi_clarification_keeps_second_request(self):
        a = self.app.ask("什么时候发货？还有，支持哪些支付方式？")
        self.assertEqual(a["action"], "clarify")
        self.assertEqual([x["faq_id"] for x in a["answers"]], ["payment_001"])
        b = self.app.ask("预售", session=a["session"])
        self.assertEqual(b["answer"]["faq_id"], "shipping_002")
        self.assertEqual(b["answers"], [])

    def test_one_question_not_split_by_supplement(self):
        from faq.customer_rules import split_requests

        self.assertEqual(len(split_requests("怎么查型号保修多久，不同型号一样吗？")), 1)
        self.assertEqual(len(split_requests("退款现在处理到哪步，页面怎么找？")), 1)


class MultiRequestTests(CustomerTestCase):

    def test_ready_answers_before_pending_middle_question(self):
        r = self.app.ask("怎么付款？什么时候发货？退货商品寄哪里？")
        self.assertEqual(answer_ids(r), ["payment_001", "returns_004"])
        self.assertEqual(r["action"], "clarify")
        self.assertEqual(len(r["pending_requests"]), 1)

    def test_two_questions_continue_to_refund(self):
        r = self.app.ask("什么时候发货？退款多久到账？")
        sid = r["session"]
        self.assertIn("发货、退款", r["message"])
        r = self.app.ask("现货，已经付款", session=sid)
        self.assertEqual(answer_ids(r), ["shipping_001"])
        self.assertIn("关于退款", r["message"])
        r = self.app.ask("退款已经发起", session=sid)
        self.assertEqual(answer_ids(r), ["refund_002"])
        self.assertIsNone(self.app.sessions[sid]["multi"])

    def test_withdraw_refund_keeps_shipping_and_reusable_buttons(self):
        r = self.app.ask("什么时候发货？退款多久到账？")
        sid = r["session"]
        old = r["candidates"][0]["faq_id"]
        r = self.app.ask("先不问退款了，只问发货", session=sid)
        self.assertEqual([x["label"] for x in r["pending_requests"]], ["发货"])
        repeated = self.app.ask("现货", choice=old, session=sid)
        self.assertEqual([x["label"] for x in repeated["pending_requests"]], ["发货"])
        r = self.app.ask("现货已经付款", session=sid)
        self.assertEqual(answer_ids(r), ["shipping_001"])
        self.assertNotIn("退款", r["message"])

    def test_different_orders_isolate_conditions(self):
        r = self.app.ask("A订单是现货已经付款，什么时候发货？B订单想取消，怎么办？")
        self.assertEqual(answer_ids(r), ["shipping_001"])
        self.assertIn("B订单", r["message"])
        self.assertEqual(self.app.sessions[r["session"]]["pending"], "paid")
        r = self.app.ask("B还没付款", session=r["session"])
        self.assertEqual(answer_ids(r), ["order_003"])

    def test_shared_prefix(self):
        r = self.app.ask("这单是预售，支持什么付款方式，什么时候发货？")
        self.assertEqual(answer_ids(r), ["payment_001", "shipping_002"])

    def test_named_order_does_not_inherit_shared_prefix_later(self):
        r = self.app.ask("这单是现货，什么时候发货？B订单想取消，怎么办？")
        sid = r["session"]
        r = self.app.ask("已经付款", session=sid)
        self.assertEqual(answer_ids(r), ["shipping_001"])
        self.assertEqual(self.app.sessions[sid]["pending"], "paid")
        self.assertNotIn("paid", self.app.sessions[sid]["slots"])

    def test_boundary_does_not_suppress_other_answer(self):
        r = self.app.ask("偏远地区免邮吗？个人发票需要填什么？")
        self.assertEqual(answer_ids(r), ["invoice_010"])
        self.assertIn("没有收录", r["message"])

    def test_four_questions_not_collapsed(self):
        r = self.app.ask("怎么付款？个人发票要填什么？退货寄哪里？预售何时发货？")
        self.assertEqual(
            answer_ids(r), ["payment_001", "invoice_010", "returns_004", "shipping_002"]
        )

    def test_contrast_and_continuation_not_split(self):
        for text in [
            "不是问退款到账，我想问发票在哪下载",
            "快递已经揽走了，想换个收货地方还有办法吗？",
        ]:
            self.assertEqual(len(split_requests(text)), 1)

    def test_pause_and_button_sequence(self):
        r = self.app.ask("什么时候发货？退款多久到账？")
        sid = r["session"]
        token = r["candidates"][0]["faq_id"]
        self.app.ask("稍等", session=sid)
        self.assertEqual(
            self.app.ask("现货", choice=token, session=sid)["action"], "clarify"
        )
        r = self.app.ask("现货已经付款", session=sid)
        token = r["candidates"][0]["faq_id"]
        r = self.app.ask("已发起退款", choice=token, session=sid)
        self.assertEqual(answer_ids(r), ["refund_002"])
        self.assertEqual(
            answer_ids(self.app.ask("已发起退款", choice=token, session=sid)),
            ["refund_002"],
        )

    def test_withdraw_active_or_all_tasks(self):
        r = self.app.ask("什么时候发货？退款多久到账？")
        sid = r["session"]
        r = self.app.ask("不问发货了", session=sid)
        self.assertIn("关于退款", r["message"])
        r = self.app.ask("不问退款了", session=sid)
        self.assertTrue(r["message"])
        self.assertIsNone(self.app.sessions[sid]["multi"])
        self.assertIsNone(self.app.sessions[sid]["pending"])

    def test_unrelated_business_request_does_not_lose_pending_tasks(self):
        r = self.app.ask("什么时候发货？退款多久到账？")
        sid = r["session"]
        r = self.app.ask("个人发票需要填哪些资料", session=sid)
        self.assertEqual(answer_ids(r), ["invoice_010"])
        self.assertEqual(len(r["pending_requests"]), 2)
        r = self.app.ask("现货已经付款", session=sid)
        self.assertEqual(answer_ids(r), ["shipping_001"])


class SessionTests(CustomerTestCase):

    def test_shipping_context(self):
        a = self.app.ask("什么时候发货")
        self.assertEqual(a["action"], "clarify")
        b = self.app.ask("现货", session=a["session"])
        self.assertIn("付款", b["message"])
        c = self.app.ask("昨晚付了", session=a["session"])
        self.assertEqual(c["answer"]["faq_id"], "shipping_001")

    def test_presale_option(self):
        a = self.app.ask("什么时候发货")
        b = self.app.ask(
            "什么时候发货", choice=a["candidates"][1]["faq_id"], session=a["session"]
        )
        self.assertEqual(b["answer"]["faq_id"], "shipping_002")
        repeated = self.app.ask(
            "什么时候发货", choice=a["candidates"][1]["faq_id"], session=a["session"]
        )
        self.assertEqual(repeated["answer"]["faq_id"], "shipping_002")

    def test_session_isolation(self):
        a = self.app.ask("什么时候发货")
        b = self.app.ask("什么时候发货")
        with self.assertRaises(ValueError):
            self.app.ask(
                "什么时候发货",
                choice=a["candidates"][0]["faq_id"],
                session=b["session"],
            )

    def test_topic_switch(self):
        a = self.app.ask("什么时候发货")
        b = self.app.ask("先不问这个，支付失败没扣款", session=a["session"])
        self.assertEqual(b["answer"]["faq_id"], "payment_002")

    def test_unknown_slot(self):
        a = self.app.ask("支付失败")
        b = self.app.ask("不知道扣没扣", session=a["session"])
        self.assertEqual(b["action"], "clarify")

    def test_goodbye_with_thanks_clears_pending_question(self):
        for text in ["不用回复了，谢谢", "不需要了，感谢"]:
            r = self.app.ask("什么时候发货")
            self.app.ask(text, session=r["session"])
            self.assertIsNone(self.app.sessions[r["session"]]["pending"])
            self.assertIsNone(self.app.sessions[r["session"]]["family"])

    def test_payment_and_shipping_share_conditional_payment(self):
        a = self.app.ask("可以怎么付款？付款完之后什么时候发货")
        self.assertEqual([r["faq_id"] for r in a["answers"]], ["payment_001"])
        self.assertEqual(self.app.sessions[a["session"]]["pending"], "product")
        self.assertEqual(
            [r["question"] for r in a["candidates"]], ["普通现货", "预售商品"]
        )
        self.assertNotIn("paid", self.app.sessions[a["session"]]["slots"])
        b = self.app.ask("普通现货", session=a["session"])
        self.assertEqual(b["answer"]["faq_id"], "shipping_001")
        self.assertFalse(b["candidates"])

    def test_comma_and_method_paraphrase(self):
        a = self.app.ask("如何支付，支付后多久发货")
        self.assertEqual(a["answers"][0]["faq_id"], "payment_001")
        b = self.app.ask(
            "预售商品", session=a["session"], choice=a["candidates"][1]["faq_id"]
        )
        self.assertEqual(b["answer"]["faq_id"], "shipping_002")

    def test_actual_unpaid_new_order_does_not_inherit_policy_basis(self):
        a = self.app.ask("现货付款后多久发货")
        b = self.app.ask("另一个现货订单还没付款，什么时候发货", session=a["session"])
        self.assertIsNone(b["answer"])
        self.assertIn("尚未付款", b["message"])


class GuideTests(CustomerTestCase):

    def test_guide_covers_all_questions_once(self):
        guide = self.app.guide()
        self.assertEqual(len(guide), 8)
        answer_ids = [q["faq_id"] for g in guide for q in g["questions"]]
        self.assertEqual(len(answer_ids), 80)
        self.assertEqual(set(answer_ids), set(self.app.by_id))

    def test_all_guide_selections_return_exact_knowledge_without_inference(self):
        for fid, row in self.app.by_id.items():
            r = self.app.ask(row["question"], guide_id=fid)
            self.assertEqual(r["answer"], row)
            self.assertEqual(r["route"], "guide_selection")

    def test_guide_repeat_and_different_selection(self):
        r = self.app.ask("支付方式", guide_id="payment_001")
        sid = r["session"]
        for fid in ["payment_001", "invoice_010", "payment_001"]:
            self.assertEqual(
                self.app.ask("选问题", session=sid, guide_id=fid)["answer"]["faq_id"],
                fid,
            )

    def test_help_preserves_pending_multi_and_current_options(self):
        r = self.app.ask("什么时候发货？退款多久到账？")
        sid = r["session"]
        token = r["candidates"][1]["faq_id"]
        for text in ["帮助", "帮助！", "help"]:
            h = self.app.ask(text, session=sid)
            self.assertEqual(len(h["guide"]), 8)
            self.assertEqual(self.app.sessions[sid]["pending"], "product")
        r = self.app.ask("预售", session=sid, choice=token)
        self.assertEqual(r["answers"][0]["faq_id"], "shipping_002")
        self.assertIn("关于退款", r["message"])

    def test_old_choice_restores_original_conditions_not_current_order(self):
        r = self.app.ask("现货什么时候发货")
        sid = r["session"]
        unpaid = r["candidates"][1]["faq_id"]
        self.app.ask("另一笔订单是预售什么时候发货", session=sid)
        r = self.app.ask("还没付款", choice=unpaid, session=sid)
        self.assertIsNone(r["answer"])
        self.assertIn("尚未付款", r["message"])
        self.assertEqual(self.app.sessions[sid]["slots"]["product"], "stock")

    def test_both_options_reusable_after_answer(self):
        r = self.app.ask("发票要填什么信息")
        sid = r["session"]
        personal, company = [x["faq_id"] for x in r["candidates"]]
        for token, expected in [
            (personal, "invoice_010"),
            (company, "invoice_002"),
            (personal, "invoice_010"),
        ]:
            self.assertEqual(
                self.app.ask("选择抬头", choice=token, session=sid)["answer"]["faq_id"],
                expected,
            )

    def test_foreign_and_malformed_choices_rejected(self):
        r = self.app.ask("什么时候发货")
        other = self.app.ask("什么时候发货")
        with self.assertRaises(ValueError):
            self.app.ask(
                "选择", choice=r["candidates"][0]["faq_id"], session=other["session"]
            )
        for gid in ["not_real", {}, 123]:
            with self.assertRaises(ValueError):
                self.app.ask("选问题", guide_id=gid)

    def test_retrieval_candidates_also_reusable(self):

        class Ambiguous(RejectingRetriever):

            def ask(self, text):
                return {
                    "action": "clarify",
                    "answer": None,
                    "candidates": [
                        {"faq_id": "delivery_001", "question": "送达时间"},
                        {"faq_id": "delivery_004", "question": "快递公司"},
                    ],
                    "top_ids": ["delivery_001", "delivery_004"],
                    "scores": [0.7, 0.69],
                }

        app = Customer(Ambiguous())
        r = app.ask("包裹问题")
        sid = r["session"]
        tokens = [c["faq_id"] for c in r["candidates"]]
        for token, expected in [
            (tokens[0], "delivery_001"),
            (tokens[1], "delivery_004"),
            (tokens[0], "delivery_001"),
        ]:
            self.assertEqual(
                app.ask("选择问题", choice=token, session=sid)["answer"]["faq_id"],
                expected,
            )

    def test_history_bounded_and_not_recursive(self):
        r = self.app.ask("什么时候发货")
        sid = r["session"]
        for _ in range(140):
            self.app.ask("什么时候发货", session=sid)
        history = self.app.sessions[sid]["choice_history"]
        self.assertLessEqual(len(history), 256)
        self.assertTrue(all(("choice_history" not in v for v in history.values())))


class AddressContextTests(CustomerTestCase):
    def test_alternative_address_wording_keeps_dispatch_followup(self):
        reply = self.app.ask("我想换收货地点")
        self.assertEqual(reply["action"], "clarify")
        reply = self.app.ask("快递已经取走了", session=reply["session"])
        self.assertEqual(reply["answer"]["faq_id"], "order_002")

    def test_dispatch_correction_after_short_confirmation(self):
        reply = self.app.ask("我想改收货地址")
        reply = self.app.ask("已经发了", session=reply["session"])
        self.assertEqual(reply["answer"]["faq_id"], "order_002")
        reply = self.app.ask("刚看错了，是还没发货", session=reply["session"])
        self.assertEqual(reply["answer"]["faq_id"], "order_001")
