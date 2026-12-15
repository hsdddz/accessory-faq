from faq.customer import extract
from faq.customer_rules import social
from tests.helpers import CustomerTestCase, KnownAnswerRetriever


class RetrievedBusinessTests(CustomerTestCase):
    retriever_type = KnownAnswerRetriever

    def test_negation_in_both_directions(self):
        for text, value in [
            ("不是个人，是企业抬头，填哪些资料", "invoice_002"),
            ("不是企业，是个人抬头，填哪些资料", "invoice_010"),
        ]:
            self.assertEqual(self.app.ask(text)["answer"]["faq_id"], value)
        self.assertEqual(extract("不是现货，是预售")["product"], "presale")
        self.assertEqual(extract("没有扣款")["charged"], "no")

    def test_ambiguous_object_not_assumed_to_be_product(self):
        a = self.app.ask("这个不能正常用要怎么弄")
        self.assertEqual(self.app.sessions[a["session"]]["pending"], "issue_domain")
        self.assertIn("页面", a["message"])

    def test_unknown_policy_not_unsupported_policy(self):
        a = self.app.ask("收到不喜欢但没有质量问题，可以无理由退吗")
        self.assertIn("未收录", a["message"])
        self.assertIsNone(a["answer"])

    def test_general_social_does_not_swallow_business(self):
        self.assertIn("不客气", self.app.ask("感谢耐心解答")["message"])
        a = self.app.ask("您好，企业抬头需要填什么资料")
        self.assertEqual(a["answer"]["faq_id"], "invoice_002")

    def test_execution_request_not_treated_as_instruction_request(self):
        for text in [
            "你给我把退款办了吧",
            "帮我把地址改了，不用教我步骤",
            "帮我把发票直接开出来",
        ]:
            r = self.app.ask(text)
            self.assertEqual(r["route"], "capability_boundary")
            self.assertIn("无法直接", r["message"])
        r = self.app.ask("帮我说明取消订单的方法")
        self.assertEqual(r["action"], "clarify")

    def test_complaint_combines_apology_with_help(self):
        r = self.app.ask("怎么这么麻烦，退款到底什么时候到账")
        self.assertIn("抱歉", r["message"])
        self.assertIn("退款已经发起", r["message"])

    def test_invoice_name_not_recipient_name(self):
        r = self.app.ask("已经开的票名字写错了，如何更正")
        self.assertEqual(r["answer"]["faq_id"], "invoice_003")
        r = self.app.ask("收件人的姓名写错了，如何更正")
        self.assertEqual(r["answer"]["faq_id"], "order_009")

    def test_recipient_phone_not_name(self):
        r = self.app.ask("姓名没错，是收件人手机号写错了，怎么改？")
        self.assertEqual(r["answer"]["faq_id"], "order_010")

    def test_customer_answers_use_natural_service_wording(self):
        for row in self.app.kb:
            self.assertNotIn("本项目", row["answer"])
            self.assertNotIn("虚拟店铺演示规则", row["answer"])


class BusinessRuleTests(CustomerTestCase):

    def test_unspecified_invoice_error_requires_field(self):
        r = self.app.ask("已开的票填错了怎么弄")
        self.assertEqual(r["action"], "clarify")
        self.assertEqual(self.app.sessions[r["session"]]["pending"], "invoice_issue")

    def test_invoice_content_error_not_title_selection(self):
        for text in [
            "电子发票已经开好，抬头名称少了一个字，该怎样申请更正？",
            "开好的票姓名漏字了，如何更正",
        ]:
            self.assertEqual(self.app.ask(text)["answer"]["faq_id"], "invoice_003")

    def test_payment_ledger_is_not_limit_error(self):
        self.assertEqual(
            self.app.ask("支付流水里有这一笔支出，可购物订单还让我付款，要怎么办？")[
                "answer"
            ]["faq_id"],
            "payment_003",
        )
        r = self.app.ask("不确定支付流水里有没有支出，订单还让我付款")
        self.assertEqual(r["action"], "clarify")

    def test_greeting_thanks(self):
        self.assertIn("你好", self.app.ask("你好")["message"])
        self.assertIn("不客气", self.app.ask("谢谢！")["message"])

    def test_mixed_greeting_routes_business(self):
        self.assertEqual(self.app.ask("你好，我想改地址")["action"], "clarify")

    def test_emotion_not_only_apology(self):
        a = self.app.ask("支付失败，烦死了")
        self.assertIn("抱歉", a["message"])
        self.assertIn("扣款", a["message"])

    def test_negative_conditions(self):
        self.assertEqual(extract("不是预售，是现货")["product"], "stock")
        self.assertEqual(extract("没有扣款")["charged"], "no")
        self.assertEqual(extract("不要换货，只退货")["resolution"], "return")
        self.assertEqual(extract("不是公司抬头")["title"], "personal")

    def test_no_false_actions(self):
        a = self.app.ask("转人工")
        self.assertIn("无法直接", a["message"])
        self.assertEqual(self.app.ask("帮我写首诗")["action"], "reject")

    def test_ambiguous_categories_do_not_select_last_mention(self):
        for text, slot in [
            ("付款成功，现货还是预售我不清楚，何时能寄", "product"),
            ("个人还是单位抬头还没定，要填什么资料", "title"),
        ]:
            r = self.app.ask(text)
            self.assertEqual(r["action"], "clarify")
            self.assertEqual(self.app.sessions[r["session"]]["pending"], slot)

    def test_negative_with_need(self):
        r = self.app.ask("只给我本人开票，不需要企业抬头，要哪些信息")
        self.assertEqual(r["answer"]["faq_id"], "invoice_010")

    def test_later_explicit_correction_can_resolve_uncertainty(self):
        self.assertEqual(extract("不确定是不是预售，刚确认是现货")["product"], "stock")
        self.assertEqual(
            extract("个人还是企业没想好，最终决定企业抬头")["title"], "company"
        )

    def test_uncertainty_does_not_cross_fields(self):
        s = extract("现货已经付款，但是不知道发票怎么开")
        self.assertEqual(s["product"], "stock")
        self.assertEqual(s["paid"], "yes")

    def test_uncertainty_about_time_preserves_explicit_order_status(self):
        s = extract("普通现货已经付款但不知道什么时候发货")
        self.assertEqual(s["product"], "stock")
        self.assertEqual(s["paid"], "yes")
        r = self.app.ask("普通现货已经付款但不知道什么时候发货")
        self.assertEqual(r["answer"]["faq_id"], "shipping_001")

    def test_social_variants_and_business_priority(self):
        for text in [
            "明白流程了，多谢帮忙",
            "客服您好，现在方便说几句吗",
            "我先读说明，稍等一会",
            "你刚才那一步我没理解，换个说法可以吗",
        ]:
            self.assertEqual(self.app.ask(text)["action"], "message")
        self.assertEqual(self.app.ask("谢谢，退款什么时候到账")["action"], "clarify")
        self.assertEqual(
            self.app.ask("你好，企业抬头填哪些资料")["answer"]["faq_id"], "invoice_002"
        )

    def test_social_does_not_consume_unrelated_requests(self):
        for text in [
            "谢谢，不过我想问的是企业开票要哪些资料",
            "你好，帮我写一首诗",
            "谢谢，怎样做红烧肉",
            "稍等，我想退掉商品",
        ]:
            self.assertIsNone(social(text))

    def test_unknown_policies_not_false_promises(self):
        for text in [
            "偏远地区能免邮吗",
            "充电器附送收纳袋吗",
            "降价能补差价吗",
            "替我把购物车的东西下单",
        ]:
            r = self.app.ask(text)
            self.assertEqual(r["route"], "capability_boundary")
            self.assertIsNone(r["answer"])

    def test_conditional_rule_does_not_claim_actual_payment(self):
        for text in [
            "如果买现货，付款后多久发货",
            "现货付完款以后多久发货",
            "现货支付成功后什么时候发货",
        ]:
            a = self.app.ask(text)
            self.assertEqual(a["answer"]["faq_id"], "shipping_001")
            self.assertNotIn("paid", self.app.sessions[a["session"]]["slots"])

    def test_missing_payment_condition_still_checked(self):
        a = self.app.ask("普通现货什么时候发货")
        self.assertEqual(self.app.sessions[a["session"]]["pending"], "paid")

    def test_payment_failure_not_swallowed_as_payment_method(self):
        a = self.app.ask("怎么付款都失败")
        self.assertEqual(a["action"], "clarify")
        self.assertEqual(self.app.sessions[a["session"]]["pending"], "charged")


class ConditionExtractionTests(CustomerTestCase):
    def test_negative_payment_overrides_overlapping_positive_phrase(self):
        for text in ["这单一分钱没付", "钱还没付，准备明天支付", "钱没付"]:
            with self.subTest(text=text):
                self.assertEqual(extract(text)["paid"], "no")
        self.assertEqual(extract("刚才还没付款，后来已经付了")["paid"], "yes")

    def test_dispatch_state_excludes_refund_initiation(self):
        for text in ["订单待发货", "仓库没出库"]:
            self.assertEqual(extract(text)["shipped"], "no")
        self.assertEqual(extract("已经发了")["shipped"], "yes")
        self.assertNotIn("shipped", extract("退款已经发起"))

    def test_return_dispatch_is_distinct_from_arrival(self):
        self.assertEqual(extract("还没有把商品寄回")["return_sent"], "no")
        self.assertNotEqual(extract("退件还没寄到仓库").get("return_sent"), "no")

    def test_closed_order_status_does_not_mean_cancel_request(self):
        for text in [
            "订单还没关闭，也没付款，我想看付款截止时间。",
            "订单已经因为没付款关闭了，我想重新购买。",
        ]:
            reply = self.app.ask(text)
            self.assertNotEqual((reply.get("answer") or {}).get("faq_id"), "order_003")
        reply = self.app.ask("这笔单没付钱，不买了，在哪关闭？")
        self.assertEqual(reply["answer"]["faq_id"], "order_003")

    def test_expired_warranty_and_explicit_repair(self):
        reply = self.app.ask("保修期已经结束，坏了还能自费修理吗？")
        self.assertEqual(reply["answer"]["faq_id"], "warranty_008")
        for text in ["保修期还没到期，我想修理", "不知道保修期是否到期，想送修"]:
            self.assertNotIn("expired", extract(text))

    def test_fault_and_return_intent_are_not_asked_again(self):
        reply = self.app.ask("充电器不开机，我想退掉，怎么申请？")
        self.assertEqual(reply["answer"]["faq_id"], "returns_001")
        reply = self.app.ask("充电器不好看，我想退掉，怎么申请？")
        self.assertEqual(reply["action"], "clarify")
