"""Independent request states; answer ready tasks before asking for missing fields."""

import copy
import secrets
import re
from .customer_rules import detect, extract, has, social

STATE_KEYS = ("family", "slots", "pending", "options", "last_answer")
NAMES = {
    "shipping": "发货",
    "address": "改址",
    "payment": "支付",
    "invoice": "发票",
    "after_sales": "售后",
    "refund": "退款",
    "tracking": "物流",
    "cancel_target": "撤销申请",
    "cancel": "取消订单",
    "invoice_fix": "发票更正",
    "timing": "寄送时间",
    "date_inquiry": "发货安排",
    "issue_domain": "故障",
    "delivery": "配送",
    "order": "订单",
    "returns": "退换货",
    "warranty": "保修",
}


def fresh():
    return {
        "family": None,
        "slots": {},
        "pending": None,
        "options": {},
        "last_answer": None,
        "queue": [],
    }


def order_id(text):
    match = re.search(r"([A-Za-z0-9一二三四]+)订单|订单([A-Za-z0-9]+)", text)
    return next((v for v in match.groups() if v), None) if match else None


class MultiDialogue:
    def __init__(self, engine):
        self.engine = engine

    def label(self, task):
        state = task["state"]
        family = state["family"]
        if not family and state["last_answer"]:
            family = state["last_answer"].split("_")[0]
        return (task["order"] + "订单 · " if task["order"] else "") + NAMES.get(
            family, "问题" + str(task["index"])
        )

    def start(self, s, text, parts):
        self.engine.clear(s)
        shared = re.match(r"^(?:这单|这笔订单|这个订单|同一订单)[^，,？?]*[，,]", text)
        prefix = shared.group() if shared else ""
        tasks = []
        previous = None
        for index, part in enumerate(parts, 1):
            oid = order_id(part)
            state = fresh()
            # Only bounded elliptical references use the previous FAQ, never its slots.
            if previous and oid == previous["order"]:
                state["last_answer"] = previous["state"]["last_answer"]
            query = (
                (prefix + part)
                if prefix and not oid and not part.startswith(prefix)
                else part
            )
            task = {
                "index": index,
                "text": query,
                "order": oid,
                "state": state,
                "result": self.engine.single(query, state),
            }
            task["pending"] = task["result"]["action"] == "clarify"
            tasks.append(task)
            previous = task
        s["multi"] = {
            "id": secrets.token_urlsafe(12),
            "tasks": tasks,
            "shared_order": bool(prefix),
        }
        return self.combine(s, tasks)

    def mirror(self, s, task):
        for key in STATE_KEYS:
            s[key] = task["state"][key]

    def refresh(self, task):
        state = task["state"]
        if state["family"]:
            result = self.engine.business(state)
        else:
            result = self.engine.single(task["text"], state)
        task["result"] = result
        task["pending"] = result["action"] == "clarify"
        return result

    def combine(self, s, emitted):
        multi = s["multi"]
        tasks = multi["tasks"]
        pending = [t for t in tasks if t["pending"]]
        answers = []
        messages = []
        for t in emitted:
            r = t["result"]
            if r.get("answer"):
                answer = copy.deepcopy(r["answer"])
                answer["request_label"] = self.label(t)
                answers.append(answer)
            if r.get("message") and r["action"] != "clarify":
                messages.append("关于" + self.label(t) + "：" + r["message"])
        r = self.engine.fresh_result()
        r["route"] = "multi_request"
        if pending:
            active = pending[0]
            self.mirror(s, active)
            r.update(
                action="clarify",
                candidates=active["result"]["candidates"],
                top_ids=active["result"].get("top_ids", []),
                scores=active["result"].get("scores", []),
            )
            if len(pending) > 1:
                messages.append(
                    "待确认的问题：" + "、".join(self.label(t) for t in pending) + "。"
                )
            messages.append(
                "关于" + self.label(active) + "：" + active["result"]["message"]
            )
        else:
            if emitted:
                self.mirror(s, emitted[-1])
            else:
                self.engine.clear(s)
            s["multi"] = None
            r["action"] = (
                "answer_multiple"
                if len(answers) > 1
                else "answer" if answers else "message"
            )
        if len(answers) == 1 and not pending:
            r["answer"] = answers[0]
        else:
            r["answers"] = answers
        r["message"] = "\n".join(messages)
        r["pending_requests"] = [
            {"label": self.label(t), "question": t["text"]} for t in pending
        ]
        s["queue"] = []
        return r

    def follow(self, s, text, choice=None):
        tasks = s["multi"]["tasks"]
        pending = [t for t in tasks if t["pending"]]
        active = pending[0]
        if choice:
            state = active["state"]
            if choice not in state["options"]:
                raise ValueError("该选项已失效，请重新提问。")
            value = state["options"][choice]
            state["options"] = {}
            result = (
                self.engine.answer(state, value, "user_selected_faq")
                if state["pending"] == "faq"
                else None
            )
            if result is None:
                state["slots"][state["pending"]] = value
                result = self.engine.business(state)
        else:
            for t in pending:
                t["state"]["options"] = {}
            kind = social(text)
            if kind:
                result = self.engine.single(text, active["state"])
                if kind == "goodbye":
                    self.engine.clear(s)
                else:
                    self.mirror(s, active)
                return result
            withdrawal = re.search(r"(?:先)?不问(.+?)(?:了)?(?:[，,。]|只问|$)", text)
            if withdrawal:
                target = withdrawal.group(1).removesuffix("了")
                for task in pending:
                    if (
                        target in self.label(task)
                        or target in task["text"]
                        or target in ["这个", "这些"]
                    ):
                        task["pending"] = False
                        task["cancelled"] = True
                        cancelled = s.setdefault("cancelled_requests", {})
                        cancelled.setdefault(s["multi"]["id"], set()).add(task["index"])
                        while len(cancelled) > 128:
                            cancelled.pop(next(iter(cancelled)))
                left = [t for t in tasks if t["pending"]]
                if left:
                    self.refresh(left[0])
                reply = self.combine(s, [])
                reply["message"] = "好的，已不再追问" + target + "。" + reply["message"]
                return reply
            if has(r"换个问题|重新问|新问题", text):
                self.engine.clear(s)
                return self.engine.single(text, s)
            # Explicitly named order/topic replies can address another pending task.
            oid = order_id(text)
            named = [
                t
                for t in pending
                if t["order"]
                and (
                    oid == t["order"]
                    or re.match(re.escape(t["order"]) + r"(?:还|已|没|是)", text)
                )
            ]
            family = detect(text)
            matches = named or [
                t for t in pending if family and t["state"]["family"] == family
            ]
            if matches:
                active = matches[0]
            if (
                family
                and not matches
                and family != active["state"]["family"]
                and has(r"怎么|如何|多久|什么|哪里|哪儿|哪些|多少", text)
            ):
                state = fresh()
                task = {
                    "index": len(tasks) + 1,
                    "text": text,
                    "order": order_id(text),
                    "state": state,
                }
                task["result"] = self.engine.single(text, state)
                task["pending"] = task["result"]["action"] == "clarify"
                tasks.append(task)
                self.refresh(active)
                return self.combine(s, [task])
            state = active["state"]
            result = self.engine.single(text, state)
        active["result"] = result
        active["pending"] = result["action"] == "clarify"
        # Same explicitly named order can share observed order facts, not an intent
        # or a conditional "after payment" assumption. Unnamed orders stay isolated.
        for task in tasks:
            if task is active or not task["pending"]:
                continue
            same = active["order"] and task["order"] == active["order"]
            if same or (
                s["multi"]["shared_order"] and not active["order"] and not task["order"]
            ):
                for key in ["product", "paid", "shipped"]:
                    if key in active["state"]["slots"]:
                        task["state"]["slots"][key] = active["state"]["slots"][key]
        next_pending = [t for t in tasks if t["pending"]]
        emitted = [active]
        # Refresh each next task; new shared facts may have made its answer ready.
        for task in next_pending:
            if task is active:
                break
            self.refresh(task)
            if task["pending"]:
                break
            emitted.append(task)
        return self.combine(s, emitted)
