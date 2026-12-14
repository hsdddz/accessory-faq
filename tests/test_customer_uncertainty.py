import unittest
from faq.customer import Customer, extract
from faq.customer_rules import social
from tests.test_customer import Base

class UncertaintyTests(unittest.TestCase):
    def setUp(self):self.app=Customer(Base())
    def test_ambiguous_categories_do_not_select_last_mention(self):
        for text,slot in [('付款成功，现货还是预售我不清楚，何时能寄','product'),('个人还是单位抬头还没定，要填什么资料','title')]:
            r=self.app.ask(text)
            self.assertEqual(r['action'],'clarify')
            self.assertEqual(self.app.sessions[r['session']]['pending'],slot)
    def test_negative_with_need(self):
        r=self.app.ask('只给我本人开票，不需要企业抬头，要哪些信息')
        self.assertEqual(r['answer']['faq_id'],'invoice_010')
    def test_later_explicit_correction_can_resolve_uncertainty(self):
        self.assertEqual(extract('不确定是不是预售，刚确认是现货')['product'],'stock')
        self.assertEqual(extract('个人还是企业没想好，最终决定企业抬头')['title'],'company')
    def test_uncertainty_does_not_cross_fields(self):
        s=extract('现货已经付款，但是不知道发票怎么开')
        self.assertEqual(s['product'],'stock');self.assertEqual(s['paid'],'yes')
    def test_uncertainty_about_time_preserves_explicit_order_status(self):
        s=extract('普通现货已经付款但不知道什么时候发货')
        self.assertEqual(s['product'],'stock');self.assertEqual(s['paid'],'yes')
        r=self.app.ask('普通现货已经付款但不知道什么时候发货')
        self.assertEqual(r['answer']['faq_id'],'shipping_001')
    def test_social_variants_and_business_priority(self):
        for text in ['明白流程了，多谢帮忙','客服您好，现在方便说几句吗','我先读说明，稍等一会','你刚才那一步我没理解，换个说法可以吗']:
            self.assertEqual(self.app.ask(text)['action'],'message')
        self.assertEqual(self.app.ask('谢谢，退款什么时候到账')['action'],'clarify')
        self.assertEqual(self.app.ask('你好，企业抬头填哪些资料')['answer']['faq_id'],'invoice_002')
    def test_social_does_not_consume_unrelated_requests(self):
        for text in ['谢谢，不过我想问的是企业开票要哪些资料','你好，帮我写一首诗','谢谢，怎样做红烧肉','稍等，我想退掉商品']:
            self.assertIsNone(social(text))
    def test_goodbye_with_thanks_clears_pending_question(self):
        for text in ['不用回复了，谢谢','不需要了，感谢']:
            r=self.app.ask('什么时候发货')
            self.app.ask(text,session=r['session'])
            self.assertIsNone(self.app.sessions[r['session']]['pending'])
            self.assertIsNone(self.app.sessions[r['session']]['family'])
    def test_unknown_policies_not_false_promises(self):
        for text in ['偏远地区能免邮吗','充电器附送收纳袋吗','降价能补差价吗','替我把购物车的东西下单']:
            r=self.app.ask(text);self.assertEqual(r['route'],'capability_boundary');self.assertIsNone(r['answer'])

if __name__=='__main__':unittest.main()
