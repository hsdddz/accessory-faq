"""Construct the synthetic pilot corpus; no claim of independent human annotation."""
import csv
import hashlib
import json
import shutil
from pathlib import Path
from create_draft import SEED

ROOT = Path(__file__).resolve().parents[1]

# These are fictional operating policies, not statements about real merchants.
# id | category | question | answer | condition | train root 1 | train root 2 | validation | sealed test
EXTRA = """shipping_006|发货|能指定某一天发货吗？|可在联系售后入口登记期望日期，但无法保证按指定日期发出。|希望指定出库日期|能帮我安排下周一再寄吗？|我想指定一天发货可以吗？|可以按我选好的日期出库吗？|暂时不方便收货，希望你们周末才寄行不行？
shipping_007|发货|订单还未发货可以修改备注吗？|未发货订单可联系售后补充备注，是否能执行需由仓库确认。|尚未发货且修改备注|没发货还能补备注吗？|订单备注漏写了怎么补？|待出库的订单想添加一句说明该找谁？|包裹还在仓库，我要更改给商家的留言。
shipping_008|发货|发货前可以要求检查商品外观吗？|可通过售后登记外观检查请求，仓库按常规检查流程处理，不保证提供逐件检查照片。|发货前外观检查|寄之前能检查有没有划痕吗？|发货前可以帮忙看一下外观吗？|出库前想请仓库看看商品表面是否完好。|能不能在装箱前替我检查一下壳子有没有损伤？
shipping_009|发货|显示备货中是什么意思？|备货中表示仓库正在准备商品，不等于已经交给快递；发货后页面会更新运输信息。|咨询备货中状态含义|备货中算已经寄了吗？|订单显示备货中代表什么？|正在备货是不是快递已经拿走了？|状态只有备货两个字，这属于出库了还是没出库？
shipping_010|发货|现货与预售商品一起下单如何发货？|混合订单可能拆开发出；现货按现货时限、预售按页面日期安排，各包裹记录在订单页展示。|同单含现货与预售|现货和预售买一单要一起等吗？|一单里有预售也有现货怎么寄？|有库存的配件是否必须等同单预售一起出库？|购物单混着即时有货和预约款，会按哪个时间安排？
delivery_006|配送|快递到达时无法当面收货怎么办？|请通过物流页面联系承运商协商暂存或再次配送，保管方式和时间以承运商确认为准。|到达时不便签收|快递来了我不在家怎么办？|没法当面收件可以安排重送吗？|配送员上门那会儿没人，如何协调？|今天包裹到了但我在外地，收件怎么安排？
delivery_007|配送|快递外包装破损应该怎么办？|发现明显破损先拍照留证并联系承运商和售后，核对商品及配件状况后按处理指引操作。|收到外包装破损包裹|箱子烂了要怎么处理？|快递包装破了先做什么？|收件时纸箱已经裂开，需要留下哪些证据？|包裹到手发现外面的盒子压坏了怎么办？
delivery_008|配送|收到包裹缺少商品或配件怎么办？|请核对订单清单及是否拆包发货；确认缺件后向售后提供订单号、包装及所收物品照片。|发现缺件|包裹里少了一条线怎么办？|收到的东西比买的少怎么反馈？|开箱核对后发现配件不全，要如何登记？|商品说明有两个部件，但我箱子里只找到一个。
delivery_009|配送|收到的商品型号与下单型号不同怎么办？|请拍摄商品型号标签和订单信息并联系售后核实，保留包装，不要自行寄回。|疑似发错型号|寄来的型号不是我买的怎么办？|商家发错款了要怎么反馈？|订单选A型号却收到B型号，下一步怎么处理？|盒子上的产品编码和购买页面对不上，是不是发错了？
delivery_010|配送|包裹被退回发件仓库后怎么办？|请联系售后核实退回原因并确认重新寄送或其他处理方式，系统不会自动承诺补发。|运输中包裹退回|快递被退回仓库了怎么办？|包裹原路返回后会重寄吗？|运输状态变成退回发件方，应该联系谁？|没收到货就被快递送回商家了，后面如何处理？
order_006|订单|未付款订单的付款期限在哪里看？|待付款订单详情会显示剩余付款时间，超过页面期限可能自动关闭。|未付款，咨询期限|待付款还有多久会关闭？|付款倒计时在哪里看？|提交订单以后最晚什么时候必须付款？|我想知道未支付订单的有效时间在哪显示。
order_007|订单|未付款订单超时关闭后如何购买？|已关闭订单不能继续支付，可返回商品页重新下单，价格与库存以重新下单时展示为准。|未付款超时关闭|订单超时关了还能付款吗？|没来得及支付订单关闭了怎么买？|超过付款时间的单子能不能重新打开付钱？|待付款自动失效了，我仍想买原来的商品。
order_008|订单|如何在账户中找到历史订单？|登录原下单账户，在订单列表中切换全部订单并调整时间筛选；请确认没有登录错账户。|找历史订单入口|以前买的订单在哪里找？|历史购买记录怎么查看？|想查去年购买记录，应从哪个页面进入？|账号里以前的购物单都从哪里翻出来？
order_009|订单|收货人姓名填错了如何处理？|请联系售后说明订单号和正确姓名，是否可改由订单及运输状态确认；该入口不保证变更成功。|收货姓名错误|收件人名字写错了怎么办？|收货人姓名可以找谁修改？|订单上的收件姓名不是本人，该怎样更正？|地址没问题但收货人的名字少了一个字。
order_010|订单|收货联系电话填错了如何处理？|请通过售后提供订单号和正确联系号码，由人工按发货状态协助处理。|收货电话错误|收件手机号填错了怎么改？|送货电话不对要联系谁？|快递联系号码录入错误，怎样申请更正？|下单时给的收货电话已停用，我想换一个。
returns_006|退换货|如何撤销还未寄回商品的售后申请？|在售后详情查看撤销入口；没有入口时联系售后确认，已进入处理的申请需人工核实。|已提交售后但尚未寄回|还没寄回，售后申请能撤销吗？|不退了怎么取消没寄件的售后？|货还在我手上，想结束已提交的退货申请。|申请过换货但没把货寄走，反悔了如何操作？
returns_007|退换货|退换货申请没有通过怎么办？|在售后详情查看原因，按要求补充说明或材料；有异议时联系售后复核。|申请被拒绝|退换货审核没过怎么办？|售后申请被拒可以找谁复查？|退货审核失败后该查看什么信息？|换货申请被驳回，我想补资料再处理。
returns_008|退换货|换货寄回后如何查看替换商品发出情况？|在对应换货售后详情查看替换商品状态和新运单；暂未更新时可联系售后核实。|换货已寄回，希望查询新商品出库|换货的新包裹发没发在哪看？|旧的寄回了，替换商品什么时候发能查吗？|换货后新快递的单号应该在哪个页面找？|我想知道换给我的那件是否已经交给快递。
returns_009|退换货|退货寄回的快递运费由谁承担？|寄回费用由售后根据退货原因及商品页面约定确认，请在寄件前核实费用承担和寄送方式。|咨询退货运费|退回去的运费谁付？|寄回退货要自己出邮费吗？|提交退货以后，回寄的运输费用怎么确定？|是商家承担还是买家承担退件邮资？
returns_010|退换货|退货寄出后运单号填错了怎么办？|在售后详情尝试修改寄回物流信息；无法修改时联系售后提供正确运单及寄件凭证。|已填写退货运单但号码错误|退货单号填错怎么更正？|寄回快递号录错了怎么办？|售后页面的回寄物流编号输入有误，能改吗？|寄件是真的但上传的单号少了一位，该怎么补救？
refund_006|退款|退款到账金额可以查询明细吗？|请在订单退款记录查看各商品退款项和优惠分摊明细，支付渠道账单可核对实际到账记录。|咨询退款明细入口|退款具体明细在哪看？|每件退了多少能查到吗？|想查看各个商品对应退回金额的列表。|一笔退款由哪些金额组成，哪里有明细记录？
refund_007|退款|能把退款改退到其他人的账户吗？|演示店铺不支持自行指定其他收款账户，按原支付渠道处理；原账户异常请另行联系售后核查。|希望指定第三方退款账户|退钱能退给我朋友吗？|能换个别人的账户收退款吗？|我想提供另一个收款人接收退款，可以吗？|退回来的钱能不能转到家人的账户？
refund_008|退款|原支付账户无法使用时退款怎么办？|请先联系支付渠道确认原账户收款状态，再向售后提供订单与账户异常情况核查，不要直接提交第三方账户替代。|原支付账户异常|付款的账号注销了还怎么收退款？|原来的支付账户不能用了怎么办？|退钱时发现原账户被冻结，应该找谁确认？|原支付账号失效了，退款该如何跟进？
refund_009|退款|订单退款后原优惠券会恢复吗？|优惠券是否恢复取决于该券规则和有效期，请查看券详情及退款后的账户优惠券记录。|退款与优惠券返还|退款以后券会退回来吗？|订单退掉优惠券还能用吗？|取消并退款后，之前使用的优惠资格是否返还？|退款成功但想再用那张券，应按什么规则判断？
refund_010|退款|部分商品退款是否影响其他商品发货？|部分商品退款的影响取决于订单处理阶段，请在提交前联系售后确认剩余商品安排。|同单部分退款|一单只退一件其他还发吗？|部分退款会耽误剩下的东西吗？|同一订单仅取消一个配件，其他商品怎么安排？|我只申请其中一项退款，会改变其余商品的发出计划吗？
invoice_006|发票|发票金额是否包含优惠前的价格？|演示店铺开票按可开票的实际支付金额处理，不按优惠前标价开具；具体以开票页面显示为准。|咨询开票金额与优惠|用了券发票按原价开吗？|发票金额是优惠前还是优惠后？|打折购买后能不能开商品标价金额的票？|实付比标价少，开票会采用哪一个金额？
invoice_007|发票|同一订单可以重复申请相同发票吗？|同一交易不重复开具相同发票；已有电子发票可在发票服务中再次下载。|已开票，想重复开相同票|同一单能再开一张一样的票吗？|已经开过了可以重复申请吗？|同一笔购买再要一份相同的发票，应重新开还是下载？|原来那单开过票，我能不能再申请一次同样的？
invoice_008|发票|电子发票接收邮箱填错了怎么办？|可在订单发票服务下载文件；需要更改接收信息时联系售后核实补发方式。|发票接收邮箱错误|发票邮箱写错了怎么办？|电子票发到错误邮箱能补发吗？|接收发票的邮件地址输错了，怎么拿到文件？|开票的接收邮箱少了字母，我该怎样处理？
invoice_009|发票|退货退款后已经开具的发票如何处理？|请在售后流程中告知已经开票，由开票人员按对应流程处理，勿自行改动电子发票文件。|已开票后发生退货退款|已经开票又退款了发票怎么办？|退货后原来的票要怎么处理？|这笔交易退款完成但以前出过发票，需要联系谁？|商品退掉了，手上那张电子发票接下来如何处置？
invoice_010|发票|个人抬头电子发票需要填写什么？|按开票页面选择个人抬头并填写页面要求的姓名与接收信息，不套用企业抬头的信息要求。|个人抬头开票|个人发票要填什么资料？|个人抬头是不是也要公司税号？|给个人开票应准备哪些接收及抬头信息？|我不以公司名义开票，该按哪个信息要求填写？
payment_006|支付|支付页面打不开怎么办？|请检查网络、刷新页面或更换浏览器后重试；已存在扣款记录时不要重复付款，应先核实支付状态。|无法打开支付界面|付款页面一直打不开怎么处理？|结算跳支付时白屏怎么办？|还没进入支付界面就加载失败，应先排查什么？|点击去付款只显示空白，应该如何处理？
payment_007|支付|付款时提示超过支付限额怎么办？|请通过支付渠道查看限额规则，选择页面支持的其他支付方式或联系支付渠道处理。|支付渠道提示限额|付款提示限额了怎么办？|超过支付额度怎么完成购买？|支付渠道提示金额超限，该在哪里处理？|系统说本次支付超出额度，我要如何操作？
payment_008|支付|可以把一个订单分成两笔支付吗？|演示结算流程不支持主动拆分一个订单的付款金额，可按需要分别创建订单。|希望主动拆分付款|一个订单可以分两次付吗？|能先付一半再付一半吗？|想把一张订单金额拆成两笔支付可不可以？|能用两笔付款凑齐同一订单的钱吗？
payment_009|支付|可以使用别人的支付账户代付吗？|演示店铺不提供独立代付链接；如使用他人账户支付，需自行取得账户持有人同意，并留意退款原路返回。|咨询他人代付方式|能发链接让朋友替我付吗？|有没有找人代付的入口？|结算能否生成专门的代付链接给别人？|我想让家人付款，店铺有独立代付功能吗？
payment_010|支付|支付账单商户名称与店铺名字不同怎么办？|先核对订单号、金额与交易时间，仍无法确认时通过售后及支付渠道核对商户信息。|账单商户名不一致|账单收款名字不是店名怎么办？|付款商户名称看着不对怎么核实？|支付记录显示的商户和店铺名称不一样，应核对哪些信息？|扣款账单上的收款方名称陌生，我要怎么确认交易？
warranty_006|保修|送修前需要备份设备数据吗？|涉及存储数据的设备，请在送修前自行备份并按售后指引处理个人数据；维修流程不保证保留设备数据。|送修对象可能存储数据|送修之前要备份文件吗？|维修会保留设备里的资料吗？|带存储功能的设备寄修前要如何处理数据？|设备要拿去修，里面的文件需要先另存吗？
warranty_007|保修|维修收费方案需要先确认吗？|需要收费的维修应先由售后说明检测结果及报价，用户确认方案后再按流程处理。|咨询付费维修确认流程|收费维修会先给我报价吗？|是不是我同意费用以后才修？|检测出需要付钱维修时，是否先征求我的确认？|送修产生费用会提前告知维修方案吗？
warranty_008|保修|超过保修期限还能申请维修吗？|可联系售后咨询是否支持付费维修，需根据型号、故障及配件情况确认，不保证所有产品均可维修。|已经过保修期|过保了还能修吗？|保修到期能不能付费维修？|免费保障期限结束以后还有送修渠道吗？|买得久了已经超出保修时间，出现故障如何咨询维修？
warranty_009|保修|维修完成后如何查询寄回物流？|在维修售后详情查看寄回运单；没有运输记录时联系售后确认是否已寄出。|维修完成，咨询寄回物流|修好寄回的快递在哪查？|维修结束的返程单号在哪里？|送修商品修复后寄给我的物流记录从哪里看？|售后显示修好了，我想找到返还包裹的运单。
warranty_010|保修|送修是否需要把所有附件一起寄回？|请先按具体维修申请中售后的清单准备附件，不自行寄送无关物品，寄件前记录物品清单。|咨询送修附件范围|维修要把充电线也一起寄吗？|送修是不是所有配件都得寄回？|申请维修后需要随主机寄哪些附件？|修一个配件时，包装里的其他东西也必须一起送吗？"""

# Held-out expressions are separately authored batches, not independent human data.
# id | validation expression | sealed synthetic test expression
HELD = """shipping_001|普通有库存的商品，付完款多久会交给快递？|我买的是非预售现货，商家收到钱后通常何时安排出库？
shipping_002|商品标记为预售，应该依据什么时间安排发出？|预约购买的那款不是现货，它的出库日期去哪里确认？
shipping_003|现货已经等过承诺发出时间仍没动静，怎么反馈？|页面约定的寄出日过去了，订单仍没发，我应该走什么处理渠道？
shipping_004|购买的几件现货可能分成不同快递包吗？|同一张购物单里的物品不在同一个箱子寄送正常吗？
shipping_005|有急用，能帮我把订单提前出库吗？|我希望仓库优先安排我这单，能登记这样的请求吗？
delivery_001|已经交给快递后，一般运输几天？|包裹发出了，正常配送路程大约需要多少天？
delivery_002|想自己查看运输轨迹，订单里点哪里？|从哪个入口能看到包裹经过的站点？
delivery_003|在途记录超过两天没更新，该如何请求核查？|运输轨迹停在同一站好几天了，我要找谁帮忙查原因？
delivery_004|下单能选择承运的快递品牌吗？|配送公司必须按仓库安排还是我能自己挑？
delivery_005|物流说已交付，但家里并没有收到东西。|签收状态已经出现，我本人却没拿到货，该怎么排查？
order_001|仓库尚未发出商品，想换个收件地点怎么申请？|订单还未出库，原来填写的地址不方便收货，修改入口在哪？
order_002|快递已经揽收，想更换投递地点如何办理？|货已离开仓库，能不能协调送去另一个地址？
order_003|尚未支付的购买单不需要了，怎样关掉？|还没付任何钱，想把刚提交的订单撤掉。
order_004|付款完成但没有出库，想取消购买怎么申请？|我已支付，页面仍是待发货，撤单退钱应该怎样操作？
order_005|提交订单后能直接调整买的型号和件数吗？|不用重新下单，能否修改原订单里产品规格或数量？
returns_001|刚收到的配件无法正常工作，想退回商品如何登记？|新买的东西有质量问题，我希望退货而不是换新，怎么发起？
returns_002|到货商品有故障，想更换正常的一件该怎么申请？|收到问题商品后希望换一个同款，不是退掉，该走什么流程？
returns_003|办理退货或者换货申请要提交什么资料？|准备申请退换，请告诉我必需的信息和证明材料。
returns_004|售后同意退货后，回寄目的地址从哪取得？|退件可以照包裹原来的发件地寄吗，还是另有地址？
returns_005|已经寄出退货包裹，在哪里登记物流信息？|回寄完成后，需要把承运商与快递编号填到哪一页？
refund_001|退回货物后，需要等什么步骤完成才开始退款？|我已把货寄回，商家是现在退款还是收货验收后再发起？
refund_002|售后已确认发起退款，通常多长时间收到钱？|页面提示退款已发起成功，支付账户多久可以查到进账？
refund_003|正常退款默认返回哪个付款渠道？|退回款项是回到我最初付款的那个账户吗？
refund_004|自己查看退款处理状态应进入什么页面？|我不要求你查具体单，只想知道退款记录的查询位置。
refund_005|核对退款后发现金额少于实付，该如何申诉核查？|到账的钱数和订单付款不一致，应该向谁提交哪些记录？
invoice_001|购物后希望申请一份电子票，应从哪里发起？|需要报销凭证，订单里怎样提交电子发票申请？
invoice_002|以单位名称开票需要提交哪些字段？|公司抬头票据要哪些企业信息，是否包含纳税识别号码？
invoice_003|票已经出了，抬头或税号有误该怎样更正？|开具完成的发票内容填错了，怎么请求重新处理？
invoice_004|之前开出的电子票文件可以在哪保存下来？|已开票记录里应怎样取得可下载的电子文件？
invoice_005|资料已完整提交，通常多久能处理开票申请？|申请发票后一般需等多少个工作日才完成办理？
payment_001|结算页面接受什么支付渠道？|想知道这家演示店允许选择哪些付款工具。
payment_002|付款没成功，查过没有扣钱，下一步怎么办？|支付报错且账户资金未减少，是否可以重试？
payment_003|支付渠道已有扣款，但店铺订单还是待支付。|账户明明扣过钱，订单却说没付款，需要再付一次吗？
payment_004|结算无法抵扣优惠券，要检查哪些条件？|那张券在付款页面变灰选不了，怎么核实原因？
payment_005|同一订单看起来扣了两笔款，应提供什么核查？|一份订单出现重复的支付账单，我该如何处理？
warranty_001|商品的保修持续时间从哪些说明确认？|不同配件的保障期限去哪里核对，是否一律相同？
warranty_002|买来用过一阵后出现故障，怎么提交维修请求？|产品使用一段时间不正常了，申请修理的入口是什么？
warranty_003|保修申请要证明购买和设备身份，需要什么？|维修审核会要求哪些购买凭据和设备编号？
warranty_004|自己造成损坏，还能不收费修理吗？|因为人为操作弄坏了设备，能否保证享受免费维修？
warranty_005|设备已经送修，哪里可以查看处理阶段？|我有售后维修单，想自己查维修进展应去什么页面？"""

SPECIAL_VAL = [
    ("今晚广州天气如何", "unanswerable", []), ("帮我写一首生日诗", "unanswerable", []),
    ("有没有线下门店可以自取", "unanswerable", []), ("支持送到香港吗", "unanswerable", []),
    ("学生身份有什么特别折扣", "unanswerable", []), ("这款数据线的芯片型号是什么", "unanswerable", []),
    ("今天型号Z还有几件库存", "unanswerable", []), ("马上替我取消订单808", "unanswerable", []),
    ("查一下我的具体退款今天是否已到账", "unanswerable", []), ("可以用比特币结账吗", "unanswerable", []),
    ("请比较你们商品和另一家店的实际性能", "unanswerable", []), ("可否定制刻字服务", "unanswerable", []),
    ("给我开具公司财务审计报告", "unanswerable", []), ("有没有旧产品折价回收业务", "unanswerable", []),
    ("支持货到之后用现金付款吗", "unanswerable", []), ("请查询订单909当前的快递站点", "unanswerable", []),
    ("下单后什么时候安排寄出呢", "ambiguous", ["shipping_001", "shipping_002"]),
    ("我想更改收货地点，该怎么办", "ambiguous", ["order_001", "order_002"]),
    ("支付提示失败了，如何处理", "ambiguous", ["payment_002", "payment_003"]),
    ("买的东西质量不对，怎么申请退换", "ambiguous", ["returns_001", "returns_002"]),
    ("退款等了很久该看什么规则", "ambiguous", ["refund_001", "refund_002"]),
    ("我不想要这张订单了，怎么取消", "ambiguous", ["order_003", "order_004"]),
    ("申请发票需要填写什么资料", "ambiguous", ["invoice_002", "invoice_010"]),
    ("想查物流，是在哪个入口", "ambiguous", ["delivery_002", "warranty_009"]),
]
SPECIAL_TEST = [
    ("下一届世界杯在哪举办", "unanswerable", []), ("给我一份番茄炒蛋做法", "unanswerable", []),
    ("是否提供企业批量采购报价", "unanswerable", []), ("充电器能否兼容具体设备Q", "unanswerable", []),
    ("能寄往新加坡的地址吗", "unanswerable", []), ("是否有会员积分兑换计划", "unanswerable", []),
    ("帮忙实际修改订单777的联系电话", "unanswerable", []), ("我名下的维修现在修好了吗", "unanswerable", []),
    ("请核对订单111是否已成功取消", "unanswerable", []), ("支持租赁你们的设备吗", "unanswerable", []),
    ("哪个颜色今天最畅销", "unanswerable", []), ("能在店里现场体验产品吗", "unanswerable", []),
    ("有没有教职工身份优惠", "unanswerable", []), ("这款电池的实际循环寿命是多少", "unanswerable", []),
    ("可以提供个性化印刷包装吗", "unanswerable", []), ("能送一张手写贺卡吗", "unanswerable", []),
    ("付款以后大概何时发出包裹", "ambiguous", ["shipping_001", "shipping_002"]),
    ("原来的地址不方便收货了如何换", "ambiguous", ["order_001", "order_002"]),
    ("结算说没支付成功，我应该做什么", "ambiguous", ["payment_002", "payment_003"]),
    ("到货有故障，我想办售后", "ambiguous", ["returns_001", "returns_002"]),
    ("退的钱到底何时能收到", "ambiguous", ["refund_001", "refund_002"]),
    ("如何撤销我刚买的订单", "ambiguous", ["order_003", "order_004"]),
    ("开票时应准备哪些抬头信息", "ambiguous", ["invoice_002", "invoice_010"]),
    ("怎么查询寄送进度记录", "ambiguous", ["delivery_002", "warranty_009"]),
]


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    data = ROOT / "data"
    if (data / "freeze.json").exists():
        raise SystemExit("Already frozen; create a versioned revision rather than overwriting.")
    archive = data / "archive_v01"
    archive.mkdir(exist_ok=True)
    for name in ("knowledge_base.json", "queries_draft.jsonl", "manifest.json", "review_sheet.csv"):
        if (data / name).exists() and not (archive / name).exists():
            shutil.copy2(data/name, archive/name)
    held = {line.split("|")[0]: line.split("|")[1:] for line in HELD.splitlines()}
    fixes = {
        "shipping_001": ["普通现货付了钱啥时候寄出来？", "现货下单后要等几天才发？"],
        "returns_003": ["退换货申请需要交什么资料？", "退换货应该先准备哪些东西？"],
        "payment_001": ["付款可以用什么方式？", "演示结算支持哪些电子支付渠道？"],
        "refund_003": ["正常退款默认回到哪个支付渠道？", "退的钱默认会打到哪个原支付账号？"],
        "warranty_003": ["申请保修需提交哪些购买及设备凭证？", "送修需要准备订单号和序列号吗？"],
    }
    rows = []
    for line in SEED.splitlines():
        parts = line.split("|")
        fid = parts[0]
        if fid in fixes:
            parts[5:7] = fixes[fid]
        rows.append(parts+held[fid])
    rows.extend(line.split("|") for line in EXTRA.splitlines())
    kb, splits = [], {"train": [], "val": [], "test": []}
    def query(split, text, kind, rel, candidates, family, augmented=False):
        return dict(query_id=f"{split}_{len(splits[split])+1:04d}", text=text, query_type=kind, relevant_faq_ids=rel, candidate_faq_ids=candidates, expected_action={"answerable":"answer","unanswerable":"reject","ambiguous":"clarify"}[kind], source_group=family, split=split, review_status="ai_reviewed", reviewer="assistant", authorship="AI-generated synthetic", human_reviewed=False, augmented=augmented)
    for fid, category, question, answer, condition, t1, t2, val, test in rows:
        kb.append(dict(faq_id=fid, category=category, question=question, answer="【虚拟店铺演示规则】"+answer, conditions=condition, source="AI编写并复核的虚拟店铺规则；未经人工审核", version="0.2-synthetic-pilot", review_status="ai_reviewed", human_reviewed=False))
        for j, text in enumerate((t1,t2)):
            family=f"train_ai_root_{fid}_{j}"
            for augmented, sentence in ((False,text), (True,"客服你好，"+text)):
                splits["train"].append(query("train",sentence,"answerable",[fid],[],family,augmented))
        for split,text in (("val",val),("test",test)):
            splits[split].append(query(split,text,"answerable",[fid],[],f"{split}_ai_batch_{fid}"))
    for split, specials in (("val",SPECIAL_VAL),("test",SPECIAL_TEST)):
        for i,(text,kind,candidates) in enumerate(specials):
            splits[split].append(query(split,text,kind,[],candidates,f"{split}_special_{i}"))
    dump(data/"knowledge_base.json",kb)
    for split,items in splits.items():
        (data/f"{split}.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in items),encoding="utf-8")
    dump(data/"manifest.json",dict(version="0.2-synthetic-pilot",faq_count=len(kb),split_counts={s:len(v) for s,v in splits.items()},unique_train_roots=160,augmented_train_rows=160,human_reviewed=False,independent_human_test=False,limitations=["All text authored and audited by the same AI assistant; separate batches do not guarantee statistical independence", "Synthetic held-out test is not a real-user test", "Prefix augmentation does not add independent semantic samples", "Test must remain sealed until final model/decision configuration is frozen"],index_fields=["question"],scene="虚拟数码配件店"))
    with (data/"review_sheet_v02.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["id","type","text","answer_or_labels","review_status","human_notes"])
        for r in kb:w.writerow([r["faq_id"],"faq",r["question"],r["answer"],r["review_status"],""])
        # Deliberately exclude sealed test text from the day-to-day review sheet.
        for split in ("train","val"):
            for r in splits[split]:w.writerow([r["query_id"],r["query_type"],r["text"],json.dumps(r["relevant_faq_ids"]+r["candidate_faq_ids"]),r["review_status"],""])
    files=["knowledge_base.json","manifest.json","train.jsonl","val.jsonl","test.jsonl"]
    dump(data/"freeze.json",{"version":"0.2-synthetic-pilot","sha256":{name:hashlib.sha256((data/name).read_bytes()).hexdigest() for name in files},"test_evaluation_authorized":False})
    print(json.dumps({"faq":len(kb),"splits":{s:len(v) for s,v in splits.items()}},ensure_ascii=False))


if __name__=="__main__":main()
