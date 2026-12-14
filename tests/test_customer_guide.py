import unittest
from faq.customer import Customer
from tests.test_customer import Base

class GuideTests(unittest.TestCase):
    def setUp(self):self.app=Customer(Base())
    def test_guide_covers_all_questions_once(self):
        guide=self.app.guide();self.assertEqual(len(guide),8)
        ids=[q['faq_id'] for g in guide for q in g['questions']]
        self.assertEqual(len(ids),80);self.assertEqual(set(ids),set(self.app.by_id))
    def test_all_guide_selections_return_exact_knowledge_without_inference(self):
        for fid,row in self.app.by_id.items():
            r=self.app.ask(row['question'],guide_id=fid)
            self.assertEqual(r['answer'],row);self.assertEqual(r['route'],'guide_selection')
    def test_guide_repeat_and_different_selection(self):
        r=self.app.ask('支付方式',guide_id='payment_001');sid=r['session']
        for fid in ['payment_001','invoice_010','payment_001']:
            self.assertEqual(self.app.ask('选问题',session=sid,guide_id=fid)['answer']['faq_id'],fid)
    def test_help_preserves_pending_multi_and_current_options(self):
        r=self.app.ask('什么时候发货？退款多久到账？');sid=r['session'];token=r['candidates'][1]['faq_id']
        for text in ['帮助','帮助！','help']:
            h=self.app.ask(text,session=sid);self.assertEqual(len(h['guide']),8);self.assertEqual(self.app.sessions[sid]['pending'],'product')
        r=self.app.ask('预售',session=sid,choice=token)
        self.assertEqual(r['answers'][0]['faq_id'],'shipping_002');self.assertIn('关于退款',r['message'])
    def test_old_choice_restores_original_conditions_not_current_order(self):
        r=self.app.ask('现货什么时候发货');sid=r['session'];unpaid=r['candidates'][1]['faq_id']
        self.app.ask('另一笔订单是预售什么时候发货',session=sid)
        r=self.app.ask('还没付款',choice=unpaid,session=sid)
        self.assertIsNone(r['answer']);self.assertIn('尚未付款',r['message']);self.assertEqual(self.app.sessions[sid]['slots']['product'],'stock')
    def test_both_options_reusable_after_answer(self):
        r=self.app.ask('发票要填什么信息');sid=r['session'];personal,company=[x['faq_id'] for x in r['candidates']]
        for token,expected in [(personal,'invoice_010'),(company,'invoice_002'),(personal,'invoice_010')]:
            self.assertEqual(self.app.ask('选择抬头',choice=token,session=sid)['answer']['faq_id'],expected)
    def test_foreign_and_malformed_choices_rejected(self):
        r=self.app.ask('什么时候发货');other=self.app.ask('什么时候发货')
        with self.assertRaises(ValueError):self.app.ask('选择',choice=r['candidates'][0]['faq_id'],session=other['session'])
        for gid in ['not_real',{},123]:
            with self.assertRaises(ValueError):self.app.ask('选问题',guide_id=gid)
    def test_retrieval_candidates_also_reusable(self):
        class Ambiguous(Base):
            def ask(self,text):return {'action':'clarify','answer':None,'candidates':[{'faq_id':'delivery_001','question':'送达时间'},{'faq_id':'delivery_004','question':'快递公司'}],'top_ids':['delivery_001','delivery_004'],'scores':[.7,.69]}
        app=Customer(Ambiguous());r=app.ask('包裹问题');sid=r['session'];tokens=[c['faq_id'] for c in r['candidates']]
        for token,expected in [(tokens[0],'delivery_001'),(tokens[1],'delivery_004'),(tokens[0],'delivery_001')]:
            self.assertEqual(app.ask('选择问题',choice=token,session=sid)['answer']['faq_id'],expected)
    def test_history_bounded_and_not_recursive(self):
        r=self.app.ask('什么时候发货');sid=r['session']
        for _ in range(140):self.app.ask('什么时候发货',session=sid)
        history=self.app.sessions[sid]['choice_history'];self.assertLessEqual(len(history),256)
        self.assertTrue(all('choice_history' not in v for v in history.values()))
