import unittest
from faq.customer import Customer,extract
class Base:
    def status(self):return {'mode':'live'}
    def ask(self,t):return {'action':'reject','answer':None,'candidates':[],'top_ids':[],'scores':[]}
class CustomerTests(unittest.TestCase):
    def setUp(self):self.app=Customer(Base())
    def test_greeting_thanks(self):
        self.assertIn('你好',self.app.ask('你好')['message'])
        self.assertIn('不客气',self.app.ask('谢谢！')['message'])
    def test_shipping_context(self):
        a=self.app.ask('什么时候发货');self.assertEqual(a['action'],'clarify')
        b=self.app.ask('现货',session=a['session']);self.assertIn('付款',b['message'])
        c=self.app.ask('昨晚付了',session=a['session']);self.assertEqual(c['answer']['faq_id'],'shipping_001')
    def test_presale_option(self):
        a=self.app.ask('什么时候发货');b=self.app.ask('什么时候发货',choice=a['candidates'][1]['faq_id'],session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'shipping_002')
        repeated=self.app.ask('什么时候发货',choice=a['candidates'][1]['faq_id'],session=a['session'])
        self.assertEqual(repeated['answer']['faq_id'],'shipping_002')
    def test_mixed_greeting_routes_business(self):
        self.assertEqual(self.app.ask('你好，我想改地址')['action'],'clarify')
    def test_emotion_not_only_apology(self):
        a=self.app.ask('支付失败，烦死了');self.assertIn('抱歉',a['message']);self.assertIn('扣款',a['message'])
    def test_negative_conditions(self):
        self.assertEqual(extract('不是预售，是现货')['product'],'stock')
        self.assertEqual(extract('没有扣款')['charged'],'no')
        self.assertEqual(extract('不要换货，只退货')['resolution'],'return')
        self.assertEqual(extract('不是公司抬头')['title'],'personal')
    def test_session_isolation(self):
        a=self.app.ask('什么时候发货');b=self.app.ask('什么时候发货')
        with self.assertRaises(ValueError):self.app.ask('什么时候发货',choice=a['candidates'][0]['faq_id'],session=b['session'])
    def test_topic_switch(self):
        a=self.app.ask('什么时候发货');b=self.app.ask('先不问这个，支付失败没扣款',session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'payment_002')
    def test_unknown_slot(self):
        a=self.app.ask('支付失败');b=self.app.ask('不知道扣没扣',session=a['session'])
        self.assertEqual(b['action'],'clarify')
    def test_no_false_actions(self):
        a=self.app.ask('转人工');self.assertIn('无法直接',a['message'])
        self.assertEqual(self.app.ask('帮我写首诗')['action'],'reject')
