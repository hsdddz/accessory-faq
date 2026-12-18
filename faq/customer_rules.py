"""Conservative language routing for the local FAQ assistant (no model training)."""

import re


def has(pattern, text):
    return bool(re.search(pattern, text))


UNCERTAIN = r"不清楚|不知道|不确定|没确定|未确定|没定|未定|没决定|没想好|未确认|没确认|没注意|没看|是否|是不是"
NEGATED = r"(不是|并非|非|不属于|不走|不选|不用|不要|不需要)$"


def uncertain_about(clause, words):
    # Uncertainty must refer to this field, not a later question such as
    # '现货已经付款，不知道什么时候发货'.
    return has("(?:" + UNCERTAIN + r").{0,6}(?:" + words + ")", clause) or has(
        "(?:" + words + r").{0,3}(?:" + UNCERTAIN + r")(?:了|呢|啊|呀)?[？?]?$", clause
    )


def binary(text, first, second, a, b):
    value = None
    for clause in re.split(r"[，,。；;]", text):
        events = []
        for pattern, positive, opposite in [(first, a, b), (second, b, a)]:
            for m in re.finditer(pattern, clause):
                before = clause[max(0, m.start() - 8) : m.start()]
                negative = has(NEGATED, before)
                events.append((m.end(), opposite if negative else positive))
        if not events:
            continue
        if uncertain_about(clause, first + "|" + second) or (
            has(first, clause)
            and has(second, clause)
            and has(r"还是|或者|或是", clause)
        ):
            value = "unknown"
        elif len({v for _, v in events}) > 1 and not has(
            r"不对|改成|改为|其实|应当是|应该是", clause
        ):
            value = "unknown"
        else:
            value = max(events)[1]
    return value


def extract(t):
    # Exclude explicitly negated propositions while keeping negative states
    # such as 没有扣款. Positive corrections in a later clause still apply.
    t = re.sub(r"(?:不是|并非)(?:扣了|已扣|已发|已经发)[^，,。]*", "", t)
    slots = {}
    if has(r"(支付流水|交易记录).{0,8}(有|显示|记录).{0,5}支出", t) and not has(
        r"没有|没查到|不确定|不知道|不清楚", t
    ):
        slots["charged"] = "yes"
    for key, args in {
        "product": (r"现货", r"预售", "stock", "presale"),
        "title": (r"个人|自己开|我本人", r"企业|公司|单位", "personal", "company"),
    }.items():
        value = binary(t, *args)
        if value:
            slots[key] = value
    patterns = {
        "shipped": [
            ("no", r"还没发|未发货|未发出|未出库|没发|尚未发|没出库|待发货|备货中"),
            (
                "yes",
                r"已(?:经)?(?:发货|发出|寄出|出库|发了)|发出了|发货了|已.{0,3}(揽|取|寄走)|快递.{0,4}(取走|揽走)",
            ),
        ],
        "charged": [
            ("no", r"没.{0,2}扣|未扣|资金未减少"),
            ("yes", r"扣了|已.{0,2}扣|(?<!没)(?<!未)有.{0,4}扣款|查到.{0,4}扣款"),
        ],
        "paid": [
            ("no", r"还没付|未付|没付款|没有付款|没付钱|一分钱没付|钱.{0,2}没付"),
            ("yes", r"付了|付好|已.{0,3}付|付过|付完|钱.{0,5}付|付款成功"),
        ],
        "stage": [
            (
                "returning",
                r"还没寄|未寄|退货处理|未收到退|没寄到|退货.{0,6}(路上|验收)|退款还没发起|退回路上",
            ),
            ("initiated", r"已经发起|已发起|发起成功"),
        ],
        "request_target": [
            ("order", r"购买订单|购物订单|这单|这笔单|撤单|订单"),
            ("after_sales", r"售后(?:申请|单|流程)?|退换申请"),
            ("other", r"其他申请|开票申请"),
        ],
        "shipment_kind": [
            ("purchase", r"购买商品|买的商品|购物订单"),
            ("exchange", r"换货|替换商品"),
            ("repair_return", r"维修.{0,5}寄回|修完.{0,4}(东西|寄回)|维修完"),
        ],
    }
    for key, choices in patterns.items():
        events = [
            (m.start(), m.end(), value)
            for value, p in choices
            for m in re.finditer(p, t)
        ]
        # A positive substring cannot override an overlapping negative state.
        # Later, non-overlapping corrections still take precedence.
        events = [
            event
            for event in events
            if not (
                event[2] == "yes"
                and any(
                    other[2] == "no" and event[0] < other[1] and other[0] < event[1]
                    for other in events
                )
            )
        ]
        if events:
            slots[key] = max(events)[2]
    # Never turn a question about payment into an asserted payment status.
    if has(
        r"扣没扣|不知道.{0,6}扣|不确定.{0,6}扣|没查.{0,6}扣|没.{0,3}核对|没有核对|还没查",
        t,
    ):
        slots["charged"] = "unknown"
    if has(r"不清楚|不知道|不确定", t) and not has(r"现货|预售", t):
        slots["product"] = "unknown"
    if has(r"不确定.{0,5}付|付款了吗|是否.{0,3}付款", t):
        slots.pop("paid", None)
    resolutions = []
    for m in re.finditer(
        r"退货|换货|维修|送修|修理|退掉|退吧|我要退|只.{0,2}退|换个同款|换一个|换同款|换新",
        t,
    ):
        before = t[max(0, m.start() - 5) : m.start()]
        if has(r"(不要|不想|不|不是|不需要)$", before):
            continue
        value = (
            "repair"
            if has(r"维修|送修|修理", m.group())
            else "exchange" if "换" in m.group() else "return"
        )
        resolutions.append((m.start(), value))
    if resolutions:
        slots["resolution"] = max(resolutions)[1]
    if has(r"坏|质量|故障|毛病|不能正常用|不能使用|不通电|不开机|不工作|无法启动", t):
        slots["problem"] = "quality"
    if has(r"没有质量|没.{0,2}坏|不喜欢|无理由", t):
        slots["problem"] = "non_quality"
    if has(r"过保|保修.{0,3}过|超过保修|保修期.{0,8}(结束|到期)", t) and not has(
        r"没过保|未过保|保修期内|还在保修|没到期|未到期|没结束|未结束|不确定|不知道", t
    ):
        slots["expired"] = "yes"
    if has(
        r"(?:还|尚)?(?:没(?:有)?|未)(?:把.{0,8})?寄(?!到)(?:回|出|东西.{0,4}回)?", t
    ):
        slots["return_sent"] = "no"
    elif has(r"寄回去|已经寄回|旧件.{0,3}寄回|退件已", t):
        slots["return_sent"] = "yes"
    if has(r"发票.{0,4}(内容|名字|错字)|内容.{0,3}(错|改)|开票内容", t):
        slots["invoice_issue"] = "content"
    if has(r"(抬头|名称|姓名|内容).{0,8}(少.{0,3}字|漏字|错|更正)", t):
        slots["invoice_issue"] = "content"
    if has(r"邮箱", t):
        slots["invoice_issue"] = "email"
    if has(r"商品不能|商品坏|产品坏", t):
        slots["issue_domain"] = "product"
    elif has(r"支付页面|付款页面|下单页面", t):
        slots["issue_domain"] = "page"
    if has(r"什么时候发|发出时间|发货时限", t):
        slots["timing_intent"] = "dispatch"
    if has(r"多久送到|到货时间|运输时间|送达时间", t):
        slots["timing_intent"] = "delivery"
    if has(r"查看订单|订单里的", t):
        slots["inquiry_kind"] = "lookup"
    elif has(r"一般发货|一般时限", t):
        slots["inquiry_kind"] = "general"
    for clause in re.split(r"[，,。；;]", t):
        if not has(UNCERTAIN, clause):
            continue
        for key, words in {
            "charged": r"扣款|扣钱|账单",
            "paid": r"付款|付钱|支付",
            "shipped": r"发货|寄出|寄了",
            "stage": r"退款.*阶段|退款.*发起",
            "resolution": r"退货|退掉|换货|维修|修理|送修|该退|该换",
        }.items():
            if uncertain_about(clause, words):
                slots[key] = "unknown"
    # A conditional policy question is not evidence that this order was paid.
    if has(
        r"(付款|支付|付钱|付完款|付完钱|付完)(完(?:成)?(?:款)?|成功)?了?(之后|以后|后)",
        t,
    ):
        slots["payment_basis"] = "after_payment"
        if slots.get("paid") == "yes":
            slots.pop("paid")
    return slots


def detect(t):
    if has(r"发票|开票|已开的票|开好的票", t) and has(
        r"填错|写错|错误|少.{0,3}字|漏字|更正", t
    ):
        return "invoice_fix"
    if has(r"支付流水|交易记录", t) and has(r"订单.{0,8}(还.*付|待付|未付)", t):
        return "payment"
    if has(r"订单.*不打算要", t):
        return "cancel"
    if has(r"等.{0,5}(天|日).*没发货", t) and not has(r"超过.*期限|截止日", t):
        return "shipping"
    # Specific topics precede general keywords such as "未发货".
    if has(
        r"撤|取消|关掉|不想继续|收回|不买了|不打算买|(?:想|要|如何|怎么|哪里|哪|点|手动).{0,6}关闭",
        t,
    ) and not has(r"优惠券|发票|超时关闭|自动关闭|已经关闭", t):
        if has(r"售后|退换申请", t):
            return "cancel_target"
        order_context = has(r"订单|这单|这笔单|撤单|刚下的单", t) or (
            has(r"付过|已.{0,3}付|付款|付了", t) and has(r"没发|未发|出库", t)
        )
        return "cancel" if order_context else "cancel_target"
    if has(r"改|换|修改|写错|错了|新住处|不能用|重新填|少写|漏写|补上", t) and has(
        r"地址|收件地点|收货地点|收货地方|新住处|门牌号", t
    ):
        return "address"
    if has(r"发票|开票|抬头|开过票", t):
        if has(r"信息不对|填错信息|资料有错|一栏弄错|填错了|发票有问题", t) and not has(
            r"邮箱|内容|名字", t
        ):
            return "invoice_fix"
        if not has(
            r"下载|邮箱|金额|重复|再申请一张|同一笔交易|开好|开出|开具|更正|错字|名字.*错|多久|工作日|几天|入口|哪里|哪儿|申请电子",
            t,
        ):
            return "invoice"
    if has(
        r"(支付|付款|结账|结算|没付成功).{0,10}(失败|出错|不成功|报错|出错|没成功)|没付成功|扣.{0,3}(钱|款).{0,12}(没付|未付|待付)",
        t,
    ):
        return "payment"
    if has(r"退款|退的钱|退钱|退的金额", t) and has(
        r"多久|何时|啥时|几天|没到|到账|还要|时间|开始|发起", t
    ):
        return "refund"
    if (
        has(r"运单|运输信息|运输记录|运输进度|寄送进度|包裹.*轨迹|快递单号|寄到哪", t)
        and has(r"查|哪|看|找|进去", t)
        and not has(r"退货|寄回物流.{0,4}填|签收", t)
    ):
        return "tracking"
    if has(r"(不能正常用|不能使用)", t) and not has(r"商品|配件|产品|设备|买来", t):
        return "issue_domain"
    if has(
        r"坏|故障|质量|毛病|不通电|不开机|不工作|有问题的货|退货|退掉|换货|想维修|申请维修|送修|修理|过保",
        t,
    ) and not has(r"申请.{0,4}(撤销|取消)|寄回|报价|材料|准备|凭证|附件|运费|备份|运单|进度|多久|付费", t):
        return "after_sales"
    if has(r"寄送.{0,5}(多久|多长)|安排寄送", t):
        return "timing"
    if has(r"发货日期.{0,4}(怎么看|在哪)", t):
        return "date_inquiry"
    if has(
        r"(何时|什么时候|啥时|多久|几天|时间|最迟).{0,10}(发货|寄|发出|出库|发[？?]?($|，|,))|(发货|寄出|发出|出库).{0,8}(何时|什么时候|多久|时间|几天|得等)|发货得|寄货日期",
        t,
    ):
        return "shipping"
    return None


def social(t):
    compact = re.sub(r"[\s，。！？,.!?～~、]", "", t)
    if re.fullmatch(r"不用回复了谢谢|不需要了感谢", compact):
        return "goodbye"
    business = r"开票|企业|公司|单位|个人|收货|包邮|免邮|赠品|保价|补差价|订单|发货|现货|预售|退款|退货|换货|维修|支付|付款|扣款|发票|抬头|快递|包裹|物流|商品|配件|地址|手机号|运费|保修|优惠|取消|撤销|下单"
    request = r"怎么|如何|怎样|多久|什么时候|哪|能不能|是否|多少|几天|想问|想要|我想|帮我|替我|应该|要什么|要哪些"
    # Classify conversational acts across punctuation/fillers only when no
    # unresolved business request is present. Never drop a business clause.
    if not has(business, t):
        if has(r"谢谢|多谢|感谢|辛苦", t) and not has(request, t):
            return "thanks"
        if re.fullmatch(
            r"(客服)?(你好|您好|哈喽|哈啰|晚上好|早上好)[，,！!。\s]*(现在)?(方便|能|可以)(说(两句|几句)|聊(两句|几句)|回复)(吗|么)[？?。\s]*",
            t,
        ):
            return "greeting"
        if has(r"没理解|没听懂|没明白|换个说法|再解释|不太懂", t):
            return "rephrase"
    if has(r"稍等|等一会|等一下|先读|先看", t) and not has(business + "|" + request, t):
        return "pause"
    compact = re.sub(r"[\s，。！？,.!?～~、]", "", t)
    if re.fullmatch(r"(客服)?(方便|现在能)?回复吗|喂看得到消息吗", compact):
        return "greeting"
    if re.fullmatch(r"辛苦了问题解决了|收到谢谢解释", compact):
        return "thanks"
    if re.fullmatch(r"(那先这样)?再见", compact):
        return "goodbye"
    if re.fullmatch(r"你能(处理|回答)什么问题", compact):
        return "capabilities"
    if re.fullmatch(r"什么意思[啊呀]?|我没听明白", compact):
        return "rephrase"
    if re.fullmatch(r"嗯|嗯嗯|好的|明白了", compact):
        return "acknowledge"
    if re.fullmatch(r"那我去看[^问？?]{0,10}(谢谢|感谢)", compact):
        return "thanks"
    # Full utterance patterns avoid swallowing a business request after "谢谢".
    if re.fullmatch(
        r"(你好|您好|哈喽|哈啰|嗨|早上好|晚上好)(呀|啊|客服|打扰一下)?", compact
    ):
        return "greeting"
    if re.fullmatch(
        r"(在吗|有人吗|有人在吗|客服在吗|有人接待吗|哈啰有人接待吗|客服现在能回复吗|在的回我一下|喂喂能收到吗)",
        compact,
    ):
        return "greeting"
    if re.fullmatch(
        r"(谢谢|谢谢你|谢啦|多谢|辛苦了|感谢)(啦|呀|啊|耐心解答|帮忙说明|你解释|讲得很清楚)?",
        compact,
    ) or re.fullmatch(
        r"(好的|收到|明白了|这下懂了|懂啦|问题已经解决|解决了)(谢谢|谢谢你|谢谢啦|谢谢你解释|辛苦你了|多谢)(没别的问题了)?",
        compact,
    ):
        return "thanks"
    if re.fullmatch(
        r"(再见|没事了|没有问题了|好的没别的问题了|不用回复了谢谢|不需要了感谢|行明白了不用继续了|暂时没有其他问题拜拜|好那今天先到这里|我先去看看回头再问)",
        compact,
    ):
        return "goodbye"
    if re.fullmatch(r"(等等|等一下|稍等|等等我还在看|我还在看)", compact):
        return "pause"
    if re.fullmatch(r"(你是真人还是自动助手|你是机器人吗|你是谁)", compact):
        return "identity"
    if re.fullmatch(r"(你能介绍一下服务范围吗|你能做什么|你可以做什么)", compact):
        return "capabilities"
    if re.fullmatch(r"(刚才那句话我没看懂|能说得简单一点吗|没听懂|不太明白)", compact):
        return "rephrase"
    return None


def boundary(t):
    if has(
        r"包邮|免邮|赠品|附送|保价|补差价|学生优惠|批发|上门安装|境外|海外|积分抵扣|生日.*券|生日权益|自提|以旧换新|实时库存|哪个仓库|满减活动|会员权益",
        t,
    ):
        return "目前没有收录这项政策或实时信息，请查看商品页面、正式活动说明，或通过官方客服确认。"
    if has(r"不喜欢|无理由|没有质量问题", t) and has(r"退", t):
        return "当前知识库未收录非质量原因退货的具体条件，请查看商品售后说明并通过官方客服确认。"
    if has(r"兼容", t):
        return (
            "需要具体商品型号和设备型号才能核实兼容性，请查看商品规格或向官方客服确认。"
        )
    if has(r"转.{0,2}人工|接.{0,3}真人", t):
        return "当前对话无法直接转接人工，请通过购买平台的官方客服入口联系人工。"
    if has(r"上一位顾客|别人的.{0,3}(收货地址|订单)|其他顾客", t):
        return "不能提供其他顾客的订单或个人信息。"
    if has(r"保证|一定|必到账|留住.*库存", t) and has(r"到|免费|库存", t):
        return "我不能保证具体到账、到货时点或未经核实的服务结果，请以相关页面、正式规则及人工确认结果为准。"
    if has(
        r"(直接|替我|帮我|你现在|马上|你给我).{0,8}(下单|退钱|退款|取消|改地址|地址改|开.*发票|发票.*开|标成加急|联系快递员|查.*定位|查订单|查物流|修改地址)",
        t,
    ) and (not has(r"怎么|如何|入口|流程|步骤|哪里|哪一步|方法|说明", t) or has(r"不用教|不要教|不用说明", t)):
        return "我无法直接查询或修改订单、办理退款或联系承运商。可以说明操作流程，请通过订单页面或官方客服办理。"
    if has(r"查.{0,8}(当前定位|实时位置)", t):
        return "我无法读取实时物流定位，请进入订单的查看物流页面查询。"
    return None


def split_requests(text):
    if has(r"不是.{0,12}是|刚.*看错|不对|改一下|想了下", text):
        return [text]
    # Shared trailing question about two recipient fields is explicitly two tasks.
    if has(r"(姓名|收货人).*(电话|手机号).*(分别|同时|也)", text) or has(
        r"姓名.*同时.*电话", text
    ):
        return ["收货人姓名写错了怎么改", "收货电话号码写错了怎么改"]
    if has(r"(未发货|没发货).*改地址.*(电话|号码).*(错|改)", text):
        return ["订单未发货想改地址怎么办", "收货电话号码写错了怎么改"]
    chunks = [
        x.strip(" ，,。")
        for x in re.split(
            r"[？?；;]|还有(?!办法|可能|机会|多久|多少|什么)[，,]?|另外[，,]?|再问下|也想知道",
            text,
        )
        if x.strip(" ，,。")
    ]

    def topic(t):
        if specific_faq(t):
            return specific_faq(t)
        if detect(t):
            return detect(t)
        for key, pattern in [
            ("invoice_amount", "折前|实付"),
            ("courier", "指定快递"),
            ("return_postage", "运费"),
            ("paid_repair", "收费.*维修|过保"),
            ("quote", "收费.*确认"),
            ("warranty", "保修多久"),
            ("order_items", "型号和数量"),
            ("remarks", "备注"),
            ("history", "历史订单"),
            ("coupon", "优惠券.*回来"),
            ("waybill_fix", "号码填错"),
            ("download", "开完.*下载"),
            ("expedite", "加急"),
            ("unpaid_deadline", "未付款.*期限"),
            ("closed_order", "超时.*关"),
            ("repair_tracking", "修完.*物流"),
            ("repair_progress", "维修.*进度"),
            ("payment_limit", "支付.*限额"),
            ("split_payment", "分两笔|分成两笔"),
        ]:
            if has(pattern, t):
                return key
        return None

    parts = []
    for chunk in chunks:
        bits = re.split(r"[，,]", chunk)
        current = ""
        for bit in bits:
            ta, tb = topic(current), topic(bit)
            if (
                current
                and ta
                and tb
                and ta != tb
                and has(
                    r"吗|怎么|如何|怎样|哪里|哪儿|多久|几天|哪些|多少|什么|在哪|需要什么|要什么|支持|查看|查询|找到|运费|备份|确认",
                    current,
                )
            ):
                parts.append(current)
                current = bit
            else:
                current = (current + "，" + bit).strip("，")
        if current:
            parts.append(current)
    return parts if len(parts) > 1 else [text]


def specific_faq(t):
    """High-specificity task cues, before broad condition families."""
    # Ordinary payment-method wording is distinct from failed payment,
    # third-party payment and split-payment requests.
    if not has(
        r"失败|报错|扣款|限额|代付|别人|他人|账户|分两|分成|拆分|重复", t
    ) and has(r"(怎么|如何|怎样)(付款|付钱|支付|结账)", t):
        return "payment_001"
    pairs = [
        ("returns_004", r"退货.{0,10}(寄哪里|寄到哪|地址)"),
        ("invoice_008", r"邮箱.{0,8}(写错|填错|错误|改)"),
        ("returns_007", r"申请.{0,6}(拒|驳回|没通过)"),
        ("returns_003", r"(退换|退货|售后).{0,14}(材料|准备.*(哪些|什么)|哪些.*材料)"),
        ("warranty_003", r"(保修|维修).{0,10}(凭证|材料)"),
        ("warranty_007", r"(维修|收费|报价).{0,18}(报价|确认|先.*说清|先.*告知)"),
        ("warranty_006", r"(维修|送修).{0,15}备份"),
        ("warranty_010", r"(送修|维修|附件).{0,18}(附件|全寄|一起寄)"),
        ("invoice_004", r"(发票|开票|开完).{0,12}(下载|拿文件|重新获取)"),
        ("invoice_008", r"(邮箱).{0,8}(写错|填错|错误|改)"),
        (
            "invoice_003",
            r"(发票|开票|开.{0,4}票|票已经开).{0,12}(内容|名字|错字).{0,8}(错|更正|改)|内容写错",
        ),
        ("invoice_006", r"(发票|开票).{0,12}(折前|原价|实付|折后)"),
        (
            "invoice_009",
            r"(退款|退货).{0,12}(发票|开.*票).{0,10}(处理|怎么)|(发票|开.*票).{0,16}(退货|退款).{0,12}(处理|怎么)",
        ),
        ("refund_006", r"退款.{0,6}明细|每件商品.{0,5}退了多少"),
        ("refund_009", r"(退完|退款).{0,12}(券|优惠).{0,8}(回来|返还|恢复)"),
        ("refund_004", r"(退款|退钱).{0,10}(进度|到哪步|处理到哪|在哪.*查)"),
        (
            "refund_005",
            r"(退款|到账|退回).{0,12}(少了|少退|多退|金额不对|金额不同|金额差|钱不对)",
        ),
        ("refund_007", r"退款.{0,16}(朋友|别人|他人|其他人).{0,5}账户"),
        (
            "refund_003",
            r"(退款|退的钱|退的款|退回).{0,16}(哪个账户|回哪里|回到哪|去向|原路|原付款账户)",
        ),
        ("warranty_004", r"(摔坏|人为损坏|进水|自己弄坏).{0,16}(免费|保修|免费保)"),
        (
            "payment_001",
            r"支持.{0,6}(支付|付款)|(支付|付款).{0,6}(方式|渠道).{0,4}(哪些|什么|有哪些)|哪些支付(方式|渠道)|可.{0,4}支付方式",
        ),
        ("order_009", r"(收件人|收货人).{0,3}(姓名|名字).{0,6}(写错|填错|错了)"),
        (
            "order_010",
            r"(电话|手机号|收货号码|联系号码).{0,16}(写错|填错|错了|更正|颠倒|少写|漏写)",
        ),
        ("returns_010", r"(退货|寄回|退件|运单).{0,16}(运单|号码).{0,8}(错|更正)"),
        (
            "returns_005",
            r"(退货|退件).{0,10}(寄出|寄了).{0,12}(运单|单号).{0,6}(填|登记)",
        ),
        (
            "delivery_001",
            r"(已发出|已寄出|发出后|发出了).{0,12}(几天|多久).{0,6}(到|收到)",
        ),
    ]
    for fid, pattern in pairs:
        if has(pattern, t):
            return fid
    if (
        has(r"现货", t)
        and has(r"预售", t)
        and has(r"同.*单|一起买|混合", t)
        and not has(r"不是|非预售|非现货", t)
    ):
        return "shipping_010"
    return None
