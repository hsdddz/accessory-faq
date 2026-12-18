"""Versioned local dialogue rules and verified retrieval model."""

import argparse
import copy
import json
import re
import secrets
import time
from collections import OrderedDict
from http.server import ThreadingHTTPServer
from .core import ROOT
from .server import handler_for
from .retrieval import VerifiedRetriever
from .multi import MultiDialogue
from .customer_rules import (
    extract,
    detect,
    social,
    boundary,
    split_requests,
    specific_faq,
    has,
)

FAMILIES = {
    "shipping": [
        (
            "product",
            "请问购买的是现货还是预售商品？",
            [("stock", "普通现货"), ("presale", "预售商品")],
        )
    ],
    "address": [
        ("shipped", "订单已经发货了吗？", [("no", "还没发货"), ("yes", "已经发货")])
    ],
    "payment": [
        (
            "charged",
            "请先核对支付记录，账户是否已经扣款？未确认前请不要重复付款。",
            [("no", "没有扣款"), ("yes", "已经扣款")],
        )
    ],
    "invoice": [
        (
            "title",
            "请问需要个人还是企业抬头的发票？",
            [("personal", "个人抬头"), ("company", "企业抬头")],
        )
    ],
    "after_sales": [
        (
            "resolution",
            "请问你希望退货、换货还是咨询维修？",
            [("return", "退货"), ("exchange", "换货"), ("repair", "维修")],
        )
    ],
    "refund": [
        (
            "stage",
            "退款已经发起，还是仍在退货处理阶段？",
            [("initiated", "已发起退款"), ("returning", "仍在退货处理阶段")],
        )
    ],
    "tracking": [
        (
            "shipment_kind",
            "你想查询购买商品、换货替换商品，还是维修寄回的物流？",
            [
                ("purchase", "购买商品"),
                ("exchange", "换货替换商品"),
                ("repair_return", "维修寄回"),
            ],
        )
    ],
    "cancel_target": [
        (
            "request_target",
            "你想撤回的是订单、售后申请，还是其他申请？",
            [("order", "购买订单"), ("after_sales", "售后申请"), ("other", "其他申请")],
        )
    ],
    "cancel": [
        ("paid", "订单是否已经付款？", [("no", "没有付款"), ("yes", "已经付款")])
    ],
    "invoice_fix": [
        (
            "invoice_issue",
            "你需要更正已开发票的内容，还是接收邮箱？",
            [("content", "发票内容"), ("email", "接收邮箱")],
        )
    ],
    "timing": [
        (
            "timing_intent",
            "你想了解什么时候发出，还是发出后多久送到？",
            [("dispatch", "什么时候发出"), ("delivery", "发出后多久送到")],
        )
    ],
    "date_inquiry": [
        (
            "inquiry_kind",
            "你想查看订单里的发货安排，还是了解一般发货时限？",
            [("lookup", "查看订单里的安排"), ("general", "一般发货时限")],
        )
    ],
    "issue_domain": [
        (
            "issue_domain",
            "你说的是商品不能使用，还是下单、支付等页面遇到问题？",
            [("product", "商品不能使用"), ("page", "下单或支付页面")],
        )
    ],
}
MAP = {
    "shipping": ("product", {"stock": "shipping_001", "presale": "shipping_002"}),
    "address": ("shipped", {"no": "order_001", "yes": "order_002"}),
    "payment": ("charged", {"no": "payment_002", "yes": "payment_003"}),
    "invoice": ("title", {"personal": "invoice_010", "company": "invoice_002"}),
    "after_sales": (
        "resolution",
        {"return": "returns_001", "exchange": "returns_002", "repair": "warranty_002"},
    ),
    "refund": ("stage", {"initiated": "refund_002", "returning": "refund_001"}),
    "tracking": (
        "shipment_kind",
        {
            "purchase": "delivery_002",
            "exchange": "returns_008",
            "repair_return": "warranty_009",
        },
    ),
    "invoice_fix": (
        "invoice_issue",
        {"content": "invoice_003", "email": "invoice_008"},
    ),
}
SLOT_KEYS = {f: {x[0] for x in fields} for f, fields in FAMILIES.items()}
SLOT_KEYS["shipping"].update(["paid", "payment_basis"])
SLOT_KEYS["after_sales"].update(["problem", "expired"])
SLOT_KEYS["cancel"].add("shipped")
SLOT_KEYS["cancel_target"].add("return_sent")


class Customer:
    supports_sessions = True
    supports_guide = True

    def __init__(self, base=None):
        self.base = base or VerifiedRetriever(
            ROOT / "configs/single_adapt_protocol.json"
        )
        self.kb = json.loads(
            (ROOT / "data/adaptation/knowledge_base.json").read_text(encoding="utf-8")
        )
        self.by_id = {r["faq_id"]: r for r in self.kb}
        self.sessions = OrderedDict()

    def status(self):
        return {
            **self.base.status(),
            "mode": "customer",
            "version": "v0.4.0",
            "trained_on_v03": self.base.status().get("trained_on_v03", False),
        }

    def examples(self):
        return [
            {"id": str(i), "text": t}
            for i, t in enumerate(
                [
                    "你好",
                    "什么时候发货",
                    "你好，我想改地址",
                    "怎么又支付失败，烦死了",
                    "个人发票需要哪些信息",
                    "谢谢你",
                ]
            )
        ]

    def guide(self):
        groups = OrderedDict()
        for row in self.kb:
            groups.setdefault(row["category"], []).append(
                {k: row[k] for k in ["faq_id", "question", "conditions"]}
            )
        return [
            {"category": name, "questions": questions}
            for name, questions in groups.items()
        ]

    @staticmethod
    def remember_choices(s, result):
        if not result.get("candidates"):
            return
        # A prompt snapshot has no history of its own: memory stays bounded.
        snapshot = copy.deepcopy(
            {
                k: v
                for k, v in s.items()
                if k not in ["choice_history", "time", "cancelled_requests"]
            }
        )
        history = s.setdefault("choice_history", OrderedDict())
        for option in result["candidates"]:
            history[option["faq_id"]] = snapshot
        while len(history) > 256:
            history.popitem(last=False)

    @staticmethod
    def clear(s, queue=True):
        s.update(family=None, slots={}, pending=None, options={}, last_answer=None)
        if queue:
            s["queue"] = []
            s["multi"] = None

    @staticmethod
    def fresh_result():
        return {
            "mode": "customer",
            "action": "message",
            "message": "",
            "answer": None,
            "answers": [],
            "candidates": [],
            "top_ids": [],
            "scores": [],
            "route": "conversation_rules",
        }

    def answer(self, s, fid, route="business_conditions"):
        s.update(pending=None, options={}, last_answer=fid)
        r = self.fresh_result()
        r.update(action="answer", answer=self.by_id[fid], route=route)
        return r

    def message(self, text, route="conversation_rules"):
        r = self.fresh_result()
        r.update(message=text, route=route)
        return r

    def clarify(self, s, slot, prompt, options=()):
        s.update(pending=slot, options={})
        r = self.message(prompt, "business_conditions")
        r["action"] = "clarify"
        for value, label in options:
            token = secrets.token_urlsafe(12)
            s["options"][token] = value
            r["candidates"].append({"faq_id": token, "question": label})
        return r

    def business(self, s):
        family = s["family"]
        slots = s["slots"]
        fields = list(FAMILIES[family])
        if (
            family == "shipping"
            and slots.get("product") == "stock"
            and slots.get("payment_basis") != "after_payment"
        ):
            fields.append(
                (
                    "paid",
                    "请问现货订单已经付款了吗？",
                    [("yes", "已经付款"), ("no", "还没付款")],
                )
            )
        if family == "cancel" and slots.get("paid") == "yes":
            fields.append(
                (
                    "shipped",
                    "订单已经发货了吗？",
                    [("no", "还没发货"), ("yes", "已经发货")],
                )
            )
        for slot, prompt, options in fields:
            if slots.get(slot) not in {v for v, _ in options}:
                return self.clarify(s, slot, prompt, options)
        if family == "timing":
            if slots["timing_intent"] == "delivery":
                return self.answer(s, "delivery_001")
            s["family"] = "shipping"
            return self.business(s)
        if family == "date_inquiry":
            if slots["inquiry_kind"] == "lookup":
                s.update(pending=None, options={})
                return self.message(
                    "请查看订单详情中的发货安排，以及商品页面标注的预计日期。我无法读取你的具体订单。"
                )
            s["family"] = "shipping"
            return self.business(s)
        if family == "issue_domain":
            if slots["issue_domain"] == "product":
                s["family"] = "after_sales"
                slots["problem"] = "quality"
                return self.business(s)
            return self.clarify(
                s,
                "issue_description",
                "请说明是下单还是支付页面，以及显示了什么错误；如果涉及付款，请先核对是否扣款。",
            )
        if family == "cancel_target":
            if slots["request_target"] == "order":
                s["family"] = "cancel"
                return self.business(s)
            if slots["request_target"] == "other":
                return self.clarify(
                    s,
                    "issue_description",
                    "请说明是哪一种申请，我再帮你确认对应的处理方式。",
                )
            if slots.get("return_sent") is None:
                return self.clarify(
                    s,
                    "return_sent",
                    "售后商品是否已经寄回？",
                    [("no", "还没有寄回"), ("yes", "已经寄回")],
                )
            if slots["return_sent"] == "yes":
                s.update(pending=None, options={})
                return self.message(
                    "商品已寄回时，请通过对应售后入口联系人工核实是否还能撤销，不要直接取消正在处理的申请。"
                )
            return self.answer(s, "returns_006")
        if family == "cancel":
            if slots["paid"] == "no":
                return self.answer(s, "order_003")
            if slots["shipped"] == "no":
                return self.answer(s, "order_004")
            s.update(pending=None, options={})
            return self.message(
                "订单已经发货，请通过售后确认拦截或后续处理方式；不能直接套用未发货的取消流程。"
            )
        if (
            family == "shipping"
            and slots.get("paid") == "no"
            and slots.get("payment_basis") != "after_payment"
        ):
            s.update(pending=None, options={})
            return self.message(
                "普通现货的48小时发货期限从付款后开始计算，尚未付款时不开始计时。"
            )
        if family == "after_sales":
            if slots.get("expired") == "yes" and slots["resolution"] == "repair":
                return self.answer(s, "warranty_008")
            if (
                slots["resolution"] in ["return", "exchange"]
                and slots.get("problem") != "quality"
            ):
                if slots.get("problem") == "non_quality":
                    s.update(pending=None, options={})
                    return self.message(
                        "当前知识库未收录非质量原因退换货的具体条件，请查看商品售后说明并通过官方客服确认。"
                    )
                return self.clarify(
                    s,
                    "problem",
                    "是商品有质量问题，还是其他原因？",
                    [("quality", "商品有质量问题"), ("non_quality", "其他原因")],
                )
        slot, mapping = MAP[family]
        return self.answer(s, mapping[slots[slot]])

    def single(self, text, s):
        text = re.sub(r"^(?:先不说|先不问)[^，,。]+[，,。]", "", text)
        kind = social(text)
        if kind:
            if kind == "goodbye":
                self.clear(s)
            replies = {
                "greeting": "你好，我在。请问有什么可以帮你？",
                "thanks": "不客气，希望能帮到你。",
                "goodbye": "好的，有需要可以再来咨询。",
                "pause": "好的，你看完后可以继续提问。",
                "identity": "我是自动问答助手，可以提供知识库中的规则和操作指引。",
                "capabilities": "我可以说明购物和售后规则，目前不能直接查询或修改订单。",
                "acknowledge": "好的，你可以继续说。",
                "rephrase": "请告诉我哪一句或哪一部分不清楚，我可以再解释。",
            }
            return self.message(replies[kind])
        blocked = boundary(text)
        if blocked:
            self.clear(s, queue=False)
            return self.message(blocked, "capability_boundary")
        # Elliptical references are bounded to the last answered topic.
        prior = s.get("last_answer") or ""
        if (
            prior.startswith("invoice_")
            and has(r"^(开完|已经开|已开|那张票)", text)
            and not has(r"发票|开票", text)
        ):
            text = "发票" + text
        if prior.startswith("warranty_") and has(
            r"^(附件|要收费|收费|发现已经过保|过保)", text
        ):
            text = "维修，" + text
        if prior.startswith("refund_") and has(r"^(一般退回|这笔退|退完之后)", text):
            text = "退款，" + text
        if prior.startswith("returns_") and has(r"^(如果号码|号码填错)", text):
            text = "退货运单，" + text
        direct = specific_faq(text)
        if direct:
            s.update(family=None, slots={}, pending=None, options={})
            return self.answer(s, direct, "specific_task")
        values = extract(text)
        family = detect(text)
        correction = has(r"刚.*看错|不对|改一下|想了下|不是.{0,12}是", text)
        pending = s["pending"]
        # Slot replies/corrections may contain words such as "还没发货" which
        # are states, not a new question about shipping time.
        short_reply = len(text) <= 32 and not has(
            r"哪里|哪儿|怎么|如何|多久|什么时候|几天|先不|另外|还有|另一笔", text
        )
        compatible = bool(set(values) & SLOT_KEYS.get(s["family"], set()))
        if (
            s["family"]
            and compatible
            and short_reply
            and (pending or correction or not family)
            and not has(r"报价|准备|材料|在哪里|在哪|怎么|如何", text)
        ):
            family = s["family"]
        new_topic = has(r"先不|另外|还有一|另一笔|另一个|重新问", text)
        if family:
            if family != s["family"] or new_topic:
                s.update(family=family, slots={}, pending=None, options={})
            if "paid" in values and "payment_basis" not in values:
                s["slots"].pop("payment_basis", None)
            s["slots"].update(values)
            return self.business(s)
        if (
            s["family"]
            and pending
            and (compatible or has(r"不清楚|不知道|不确定", text))
        ):
            s["slots"].update(values)
            return self.business(s)
        if has(r"服务太差|不满意|很失望|真不想再说", text) and not has(
            r"订单|发货|退款|商品|支付|发票", text
        ):
            return self.clarify(
                s,
                "issue_description",
                "你遇到了什么具体问题？我可以先帮你梳理处理办法。",
            )
        # Don't reuse old conditions on an unrelated complete query.
        s.update(family=None, slots={}, pending=None, options={})
        # Negated topic contrasts are removed only for explicit irrelevant topics;
        # do not remove payment/status negation, which carries business facts.
        query = re.sub(r"(?:不是问|不是查)[^，,。]+[，,。]", "", text)
        query = re.sub(r"(?:姓名|号码|手机号)没错[，,。]", "", query)
        r = self.base.ask(query)
        result = self.fresh_result()
        result.update(
            r,
            mode="customer",
            route=(
                "reranked_fallback"
                if r.get("retrieval_method") == "reranked"
                else "encoder_fallback"
            ),
        )
        if r.get("answer"):
            fid = r["answer"]["faq_id"]
            # Gate conditional FAQ answers even when a lexical router misses them.
            gates = {
                "shipping_001": "shipping",
                "shipping_002": "shipping",
                "order_001": "address",
                "order_002": "address",
                "payment_002": "payment",
                "payment_003": "payment",
                "refund_001": "refund",
                "refund_002": "refund",
                "invoice_002": "invoice",
                "invoice_010": "invoice",
                "invoice_003": "invoice_fix",
                "invoice_008": "invoice_fix",
            }
            if fid in gates:
                s.update(family=gates[fid], slots=values)
                return self.business(s)
            result["answer"] = self.by_id[fid]
            s["last_answer"] = fid
        if r["action"] == "clarify":
            s["pending"] = "faq"
            result["candidates"] = []
            for c in r["candidates"]:
                token = secrets.token_urlsafe(12)
                s["options"][token] = c["faq_id"]
                result["candidates"].append(
                    {"faq_id": token, "question": c["question"]}
                )
        if r["action"] == "reject":
            result["message"] = (
                "暂时没有找到可靠答案。可以补充具体情况；涉及订单处理，请通过官方售后入口咨询。"
            )
        return result

    def ask(self, text, choice=None, session=None, guide_id=None):
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise ValueError("请输入1至500字的问题。")
        if session is not None and not isinstance(session, str):
            raise ValueError("会话编号无效。")
        if choice is not None and not isinstance(choice, str):
            raise ValueError("选项编号无效。")
        if guide_id is not None and (
            not isinstance(guide_id, str) or guide_id not in self.by_id
        ):
            raise ValueError("导引问题不存在。")
        if guide_id is not None and choice is not None:
            raise ValueError("请一次选择一个问题或选项。")
        text = text.strip()
        now = time.monotonic()
        for key in list(self.sessions):
            if now - self.sessions[key]["time"] > 1800:
                del self.sessions[key]
        if session not in self.sessions:
            if choice:
                raise ValueError("会话已结束，请重新提问。")
            session = secrets.token_urlsafe(20)
            self.sessions[session] = {
                "time": now,
                "family": None,
                "slots": {},
                "pending": None,
                "options": {},
                "queue": [],
                "last_answer": None,
                "multi": None,
                "choice_history": OrderedDict(),
            }
        s = self.sessions[session]
        s["time"] = now
        self.sessions.move_to_end(session)
        while len(self.sessions) > 128:
            self.sessions.popitem(last=False)
        if guide_id is not None:
            self.clear(s)
            r = self.answer(s, guide_id, "guide_selection")
            r["session"] = session
            return r
        if choice is None and re.fullmatch(
            r"(帮助|帮助菜单|问题导引|全部问题|help)[！!。？?\s]*", text, re.I
        ):
            r = self.message("可以按分类选择问题，也可以直接输入问题。", "guide")
            r["guide"] = self.guide()
            r["session"] = session
            return r
        replayed = False
        if choice and choice not in s["options"]:
            snapshot = s.get("choice_history", {}).get(choice)
            if snapshot is None:
                raise ValueError("这条选项已过期，请重新提问。")
            restored = copy.deepcopy(snapshot)
            batch = restored.get("multi")
            if batch:
                target = next(t for t in batch["tasks"] if t["pending"])
                cancelled = s.get("cancelled_requests", {}).get(batch["id"], set())
                for task in batch["tasks"]:
                    if task["index"] in cancelled and task is not target:
                        task["pending"] = False
                        task["cancelled"] = True
            s.update(restored)
            replayed = True
        multi = MultiDialogue(self)
        if s.get("multi"):
            r = multi.follow(s, text, choice)
        elif choice:
            if choice not in s["options"]:
                raise ValueError("该选项已失效，请重新提问。")
            value = s["options"][choice]
            s["options"] = {}
            if s["pending"] == "faq":
                r = self.answer(s, value, "user_selected_faq")
            else:
                s["slots"][s["pending"]] = value
                r = self.business(s)
        else:
            s["options"] = {}
            parts = split_requests(text)
            if len(parts) > 1:
                r = multi.start(s, text, parts)
            else:
                r = self.single(text, s)
        if has(
            r"烦死|太烦|这么麻烦|没说清楚|超.{0,15}发货期限.{0,10}还不|太差|失望|受够|不满意|气死|真.{0,2}(烦|折腾|心烦|急人)|太麻烦|怎么这么慢|很不满|真生气|等.{0,3}天.*还没|收费不能不说",
            text,
        ):
            r["message"] = "抱歉让你有了不好的体验。" + r["message"]
        if replayed:
            r["message"] = "已从这条追问重新选择。" + r["message"]
        self.remember_choices(s, r)
        r["session"] = session
        return r


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8766)
    p.add_argument(
        "--rerank",
        action="store_true",
        help="Use the optional pretrained reranker; install it with python -m faq.neural --download-reranker",
    )
    a = p.parse_args()
    protocol = (
        "configs/rerank.json" if a.rerank else "configs/single_adapt_protocol.json"
    )
    server = ThreadingHTTPServer(
        ("127.0.0.1", a.port), handler_for(Customer(VerifiedRetriever(ROOT / protocol)))
    )
    print(
        f'Customer v0.4.0 ({"reranked" if a.rerank else "default"}): http://127.0.0.1:{a.port}',
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
