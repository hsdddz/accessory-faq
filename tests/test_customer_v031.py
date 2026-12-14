import unittest
from faq.customer import Customer, extract
from tests.test_customer import Base


class RetrievalStub(Base):
    def ask(self,text):
        fid='payment_001' if '支付方式' in text else 'invoice_004' if '下载' in text else None
        if not fid:return super().ask(text)
        return {'action':'answer','answer':{'faq_id':fid},'candidates':[],'top_ids':[fid],'scores':[.8]}


class CustomerRevisionTests(unittest.TestCase):
    def setUp(self):self.app=Customer(RetrievalStub())
    def test_negation_in_both_directions(self):
        for text,value in [('不是个人，是企业抬头，填哪些资料','invoice_002'),('不是企业，是个人抬头，填哪些资料','invoice_010')]:
            self.assertEqual(self.app.ask(text)['answer']['faq_id'],value)
        self.assertEqual(extract('不是现货，是预售')['product'],'presale')
        self.assertEqual(extract('没有扣款')['charged'],'no')
    def test_pause_keeps_slot_and_reusable_buttons(self):
        a=self.app.ask('什么时候发货');token=a['candidates'][0]['faq_id']
        b=self.app.ask('等等我还在看',session=a['session'])
        self.assertIn('看完',b['message'])
        selected=self.app.ask('选现货',choice=token,session=a['session'])
        self.assertEqual(selected['action'],'clarify')
        self.assertEqual(self.app.sessions[a['session']]['pending'],'paid')
        c=self.app.ask('现货，已经付款',session=a['session'])
        self.assertEqual(c['answer']['faq_id'],'shipping_001')
    def test_address_correction_is_not_shipping_topic(self):
        a=self.app.ask('我想改收货地址');self.app.ask('已经发货了',session=a['session'])
        b=self.app.ask('刚看错了，是还没发货',session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'order_001')
    def test_return_correction_keeps_quality_context(self):
        a=self.app.ask('商品坏了想处理');b=self.app.ask('换个同款就好',session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'returns_002')
        c=self.app.ask('想了下还是退吧，不换了',session=a['session'])
        self.assertEqual(c['answer']['faq_id'],'returns_001')
    def test_new_topic_drops_old_conditions(self):
        a=self.app.ask('我想改地址')
        b=self.app.ask('先不问地址了，企业抬头发票要哪些资料',session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'invoice_002')
    def test_ambiguous_object_not_assumed_to_be_product(self):
        a=self.app.ask('这个不能正常用要怎么弄')
        self.assertEqual(self.app.sessions[a['session']]['pending'],'issue_domain')
        self.assertIn('页面',a['message'])
    def test_timing_dispatch_or_delivery(self):
        a=self.app.ask('你们安排寄送要多久')
        self.assertIn('多久送到',a['message'])
        b=self.app.ask('发出后多久送到',session=a['session'],choice=a['candidates'][1]['faq_id'])
        self.assertEqual(b['answer']['faq_id'],'delivery_001')
    def test_unknown_policy_not_unsupported_policy(self):
        a=self.app.ask('收到不喜欢但没有质量问题，可以无理由退吗')
        self.assertIn('未收录',a['message']);self.assertIsNone(a['answer'])
    def test_multiple_answers(self):
        a=self.app.ask('普通现货已付款，多久发货？还有，支持哪些支付方式？')
        self.assertEqual(a['action'],'answer_multiple')
        self.assertEqual([x['faq_id'] for x in a['answers']],['shipping_001','payment_001'])
        self.assertNotIn('本项目',a['answers'][1]['answer'])
    def test_multi_clarification_keeps_second_request(self):
        a=self.app.ask('什么时候发货？还有，支持哪些支付方式？')
        self.assertEqual(a['action'],'clarify')
        self.assertEqual([x['faq_id'] for x in a['answers']],['payment_001'])
        b=self.app.ask('预售',session=a['session'])
        self.assertEqual(b['answer']['faq_id'],'shipping_002')
        self.assertEqual(b['answers'],[])
    def test_general_social_does_not_swallow_business(self):
        self.assertIn('不客气',self.app.ask('感谢耐心解答')['message'])
        a=self.app.ask('您好，企业抬头需要填什么资料')
        self.assertEqual(a['answer']['faq_id'],'invoice_002')
    def test_execution_request_not_treated_as_instruction_request(self):
        for text in ['你给我把退款办了吧','帮我把地址改了，不用教我步骤','帮我把发票直接开出来']:
            r=self.app.ask(text)
            self.assertEqual(r['route'],'capability_boundary')
            self.assertIn('无法直接',r['message'])
        r=self.app.ask('帮我说明取消订单的方法')
        self.assertEqual(r['action'],'clarify')
    def test_complaint_combines_apology_with_help(self):
        r=self.app.ask('怎么这么麻烦，退款到底什么时候到账')
        self.assertIn('抱歉',r['message'])
        self.assertIn('退款已经发起',r['message'])
    def test_one_question_not_split_by_supplement(self):
        from faq.customer_rules import split_requests
        self.assertEqual(len(split_requests('怎么查型号保修多久，不同型号一样吗？')),1)
        self.assertEqual(len(split_requests('退款现在处理到哪步，页面怎么找？')),1)
    def test_invoice_name_not_recipient_name(self):
        r=self.app.ask('已经开的票名字写错了，如何更正')
        self.assertEqual(r['answer']['faq_id'],'invoice_003')
        r=self.app.ask('收件人的姓名写错了，如何更正')
        self.assertEqual(r['answer']['faq_id'],'order_009')
    def test_recipient_phone_not_name(self):
        r=self.app.ask('姓名没错，是收件人手机号写错了，怎么改？')
        self.assertEqual(r['answer']['faq_id'],'order_010')
    def test_source_knowledge_unchanged(self):
        import json
        from faq.core import ROOT
        old=json.loads((ROOT/'data/v03_draft/knowledge_base.json').read_text())
        self.assertIn('本项目',next(r for r in old if r['faq_id']=='payment_001')['answer'])
        self.assertNotIn('本项目',self.app.by_id['payment_001']['answer'])


if __name__=='__main__':unittest.main()
