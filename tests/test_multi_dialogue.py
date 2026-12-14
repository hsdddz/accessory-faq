import unittest
from faq.customer import Customer
from tests.test_customer import Base
from faq.customer_rules import split_requests

def ids(r):return [a['faq_id'] for a in (r['answers'] or ([r['answer']] if r['answer'] else []))]

class MultiDialogueTests(unittest.TestCase):
    def setUp(self):self.app=Customer(Base())
    def test_ready_answers_before_pending_middle_question(self):
        r=self.app.ask('怎么付款？什么时候发货？退货商品寄哪里？')
        self.assertEqual(ids(r),['payment_001','returns_004']);self.assertEqual(r['action'],'clarify')
        self.assertEqual(len(r['pending_requests']),1)
    def test_two_questions_continue_to_refund(self):
        r=self.app.ask('什么时候发货？退款多久到账？');sid=r['session']
        self.assertIn('发货、退款',r['message'])
        r=self.app.ask('现货，已经付款',session=sid)
        self.assertEqual(ids(r),['shipping_001']);self.assertIn('关于退款',r['message'])
        r=self.app.ask('退款已经发起',session=sid)
        self.assertEqual(ids(r),['refund_002']);self.assertIsNone(self.app.sessions[sid]['multi'])
    def test_withdraw_refund_keeps_shipping_and_reusable_buttons(self):
        r=self.app.ask('什么时候发货？退款多久到账？');sid=r['session'];old=r['candidates'][0]['faq_id']
        r=self.app.ask('先不问退款了，只问发货',session=sid)
        self.assertEqual([x['label'] for x in r['pending_requests']],['发货'])
        repeated=self.app.ask('现货',choice=old,session=sid)
        self.assertEqual([x['label'] for x in repeated['pending_requests']],['发货'])
        r=self.app.ask('现货已经付款',session=sid)
        self.assertEqual(ids(r),['shipping_001']);self.assertNotIn('退款',r['message'])
    def test_different_orders_isolate_conditions(self):
        r=self.app.ask('A订单是现货已经付款，什么时候发货？B订单想取消，怎么办？')
        self.assertEqual(ids(r),['shipping_001']);self.assertIn('B订单',r['message'])
        self.assertEqual(self.app.sessions[r['session']]['pending'],'paid')
        r=self.app.ask('B还没付款',session=r['session']);self.assertEqual(ids(r),['order_003'])
    def test_shared_prefix(self):
        r=self.app.ask('这单是预售，支持什么付款方式，什么时候发货？')
        self.assertEqual(ids(r),['payment_001','shipping_002'])
    def test_named_order_does_not_inherit_shared_prefix_later(self):
        r=self.app.ask('这单是现货，什么时候发货？B订单想取消，怎么办？');sid=r['session']
        r=self.app.ask('已经付款',session=sid)
        self.assertEqual(ids(r),['shipping_001']);self.assertEqual(self.app.sessions[sid]['pending'],'paid')
        self.assertNotIn('paid',self.app.sessions[sid]['slots'])
    def test_boundary_does_not_suppress_other_answer(self):
        r=self.app.ask('偏远地区免邮吗？个人发票需要填什么？')
        self.assertEqual(ids(r),['invoice_010']);self.assertIn('没有收录',r['message'])
    def test_four_questions_not_collapsed(self):
        r=self.app.ask('怎么付款？个人发票要填什么？退货寄哪里？预售何时发货？')
        self.assertEqual(ids(r),['payment_001','invoice_010','returns_004','shipping_002'])
    def test_contrast_and_continuation_not_split(self):
        for text in ['不是问退款到账，我想问发票在哪下载','快递已经揽走了，想换个收货地方还有办法吗？']:
            self.assertEqual(len(split_requests(text)),1)
    def test_pause_and_button_sequence(self):
        r=self.app.ask('什么时候发货？退款多久到账？');sid=r['session'];token=r['candidates'][0]['faq_id']
        self.app.ask('稍等',session=sid)
        self.assertEqual(self.app.ask('现货',choice=token,session=sid)['action'],'clarify')
        r=self.app.ask('现货已经付款',session=sid);token=r['candidates'][0]['faq_id']
        r=self.app.ask('已发起退款',choice=token,session=sid);self.assertEqual(ids(r),['refund_002'])
        self.assertEqual(ids(self.app.ask('已发起退款',choice=token,session=sid)),['refund_002'])
    def test_withdraw_active_or_all_tasks(self):
        r=self.app.ask('什么时候发货？退款多久到账？');sid=r['session']
        r=self.app.ask('不问发货了',session=sid);self.assertIn('关于退款',r['message'])
        r=self.app.ask('不问退款了',session=sid);self.assertTrue(r['message']);self.assertIsNone(self.app.sessions[sid]['multi']);self.assertIsNone(self.app.sessions[sid]['pending'])
    def test_unrelated_business_request_does_not_lose_pending_tasks(self):
        r=self.app.ask('什么时候发货？退款多久到账？');sid=r['session']
        r=self.app.ask('个人发票需要填哪些资料',session=sid)
        self.assertEqual(ids(r),['invoice_010']);self.assertEqual(len(r['pending_requests']),2)
        r=self.app.ask('现货已经付款',session=sid);self.assertEqual(ids(r),['shipping_001'])
