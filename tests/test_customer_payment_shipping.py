import unittest
from faq.customer import Customer
from tests.test_customer import Base


class PaymentShippingFeedbackTests(unittest.TestCase):
    def setUp(self):self.app=Customer(Base())
    def test_user_report_no_payment_choice_or_duplicate_paid_question(self):
        a=self.app.ask('可以怎么付款？付款完之后什么时候发货')
        self.assertEqual([r['faq_id'] for r in a['answers']],['payment_001'])
        self.assertEqual(self.app.sessions[a['session']]['pending'],'product')
        self.assertEqual([r['question'] for r in a['candidates']],['普通现货','预售商品'])
        self.assertNotIn('paid',self.app.sessions[a['session']]['slots'])
        b=self.app.ask('普通现货',session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'shipping_001')
        self.assertFalse(b['candidates'])
    def test_conditional_rule_does_not_claim_actual_payment(self):
        for text in ['如果买现货，付款后多久发货','现货付完款以后多久发货','现货支付成功后什么时候发货']:
            a=self.app.ask(text)
            self.assertEqual(a['answer']['faq_id'],'shipping_001')
            self.assertNotIn('paid',self.app.sessions[a['session']]['slots'])
    def test_comma_and_method_paraphrase(self):
        a=self.app.ask('如何支付，支付后多久发货')
        self.assertEqual(a['answers'][0]['faq_id'],'payment_001')
        b=self.app.ask('预售商品',session=a['session'],choice=a['candidates'][1]['faq_id'])
        self.assertEqual(b['answer']['faq_id'],'shipping_002')
    def test_actual_unpaid_new_order_does_not_inherit_policy_basis(self):
        a=self.app.ask('现货付款后多久发货')
        b=self.app.ask('另一个现货订单还没付款，什么时候发货',session=a['session'])
        self.assertIsNone(b['answer'])
        self.assertIn('尚未付款',b['message'])
    def test_missing_payment_condition_still_checked(self):
        a=self.app.ask('普通现货什么时候发货')
        self.assertEqual(self.app.sessions[a['session']]['pending'],'paid')
    def test_payment_failure_not_swallowed_as_payment_method(self):
        a=self.app.ask('怎么付款都失败')
        self.assertEqual(a['action'],'clarify')
        self.assertEqual(self.app.sessions[a['session']]['pending'],'charged')


if __name__=='__main__':unittest.main()
