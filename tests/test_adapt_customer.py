import unittest
from faq.customer import Customer
from tests.test_customer import Base

class AdaptCustomerTests(unittest.TestCase):
    def setUp(self):self.app=Customer(Base())
    def test_unspecified_invoice_error_requires_field(self):
        r=self.app.ask('已开的票填错了怎么弄')
        self.assertEqual(r['action'],'clarify')
        self.assertEqual(self.app.sessions[r['session']]['pending'],'invoice_issue')
    def test_invoice_content_error_not_title_selection(self):
        for text in ['电子发票已经开好，抬头名称少了一个字，该怎样申请更正？','开好的票姓名漏字了，如何更正']:
            self.assertEqual(self.app.ask(text)['answer']['faq_id'],'invoice_003')
    def test_payment_ledger_is_not_limit_error(self):
        self.assertEqual(self.app.ask('支付流水里有这一笔支出，可购物订单还让我付款，要怎么办？')['answer']['faq_id'],'payment_003')
        r=self.app.ask('不确定支付流水里有没有支出，订单还让我付款')
        self.assertEqual(r['action'],'clarify')
