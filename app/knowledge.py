"""Seed knowledge base: curated zh/en policy entries (original wording).

32 topics x 2 languages = 64 entries.  This is a seed for the MVP/demo;
the thesis proposal target of >=1000 entries is NOT claimed as achieved.
Each entry: id, category, language, title, content, keywords.
"""
from __future__ import annotations

# (slug, category, zh_title, zh_content, en_title, en_content, keywords)
_TOPICS = [
    ("ship-time-us", "shipping", "美国配送时效", "美国订单标准配送通常为下单后7-12个工作日送达，偏远地区可能延长3-5天；大促期间处理时间增加1-2天。",
     "US delivery time", "Standard delivery to the US usually takes 7-12 business days after ordering; remote areas may add 3-5 days and promotions add 1-2 processing days.", "美国 配送 时效 delivery shipping time US"),
    ("ship-time-eu", "shipping", "欧洲配送时效", "欧洲主要国家标准配送为8-14个工作日，含清关时间；德国、法国、荷兰通常较快。",
     "Europe delivery time", "Standard delivery to major European countries takes 8-14 business days including customs clearance; Germany, France and the Netherlands are usually faster.", "欧洲 配送 时效 Europe delivery"),
    ("ship-time-sea", "shipping", "东南亚配送时效", "东南亚地区（新加坡、马来西亚、泰国）标准配送为5-9个工作日。",
     "Southeast Asia delivery", "Standard delivery to Southeast Asia (Singapore, Malaysia, Thailand) takes 5-9 business days.", "东南亚 配送 新加坡 马来西亚 Thailand Singapore delivery"),
    ("customs-duty", "customs", "关税说明", "部分国家/地区订单可能产生进口关税，税率由目的地海关按商品类别核定；结账页标注含税的订单由平台代缴，未标注的可能需收件人支付。",
     "Customs duties", "Import duties may apply depending on the destination; rates are set by local customs by product category. Orders marked tax-included at checkout are prepaid by the platform.", "关税 海关 customs duty tax"),
    ("vat-eu", "customs", "欧洲增值税VAT", "发往欧盟的订单在结账时已包含增值税（VAT），采用IOSS申报，收件人通常无需再向海关缴税。",
     "EU VAT (IOSS)", "Orders shipped to the EU include VAT at checkout under the IOSS scheme, so recipients normally pay no extra tax to customs.", "VAT 增值税 欧洲 IOSS tax"),
    ("customs-delay", "customs", "清关延迟", "清关一般需要1-3个工作日；如海关抽查或需要补充申报信息，包裹可能延迟，请留意短信或邮件通知并及时配合提供资料。",
     "Customs delay", "Customs clearance usually takes 1-3 business days. Inspections or requests for extra declaration documents can delay a parcel; please watch for SMS or email notices.", "清关 延迟 海关抽查 customs delay clearance"),
    ("return-window", "returns", "退货期限", "签收后30天内可申请无理由退货，商品需保持完好、配件齐全；贴身用品和定制商品不支持无理由退货。",
     "Return window", "You may return items within 30 days of delivery if they are intact with all accessories. Personal-care and customised items are excluded.", "退货 期限 30天 return window days"),
    ("refund-timeline", "returns", "退款到账时间", "退货签收并质检通过后，退款将在3-5个工作日内原路退回；信用卡到账可能再延长至10个工作日，取决于发卡行。",
     "Refund timeline", "After the returned item is received and inspected, refunds are issued to the original payment method within 3-5 business days; card issuers may take up to 10 business days.", "退款 到账 时间 refund timeline days"),
    ("return-shipping-fee", "returns", "退货运费", "质量问题退货由平台承担退回运费；无理由退货的退回运费由买家承担，可使用平台提供的预付面单并在退款中扣除。",
     "Return shipping fee", "Return shipping is covered by the platform for quality issues. For change-of-mind returns the buyer pays, or can use a prepaid label deducted from the refund.", "退货 运费 return shipping fee label"),
    ("exchange", "returns", "换货政策", "签收后30天内可申请换货（如尺码、颜色），换货商品发出前需先寄回原商品；库存不足时可转为退款。",
     "Exchange policy", "Exchanges for size or colour are available within 30 days of delivery; the original item must be sent back first. If stock runs out, the exchange becomes a refund.", "换货 尺码 颜色 exchange size colour"),
    ("warranty", "aftersales", "保修政策", "电子产品享12个月有限保修，覆盖非人为损坏的功能故障；保修期内可免费维修或更换同型号产品。",
     "Warranty policy", "Electronics include a 12-month limited warranty covering functional defects not caused by misuse, with free repair or same-model replacement.", "保修 12个月 warranty months repair"),
    ("damaged-item", "aftersales", "商品破损处理", "签收时发现破损请在48小时内拍照并联系客服，我们将安排补发或退款，无需寄回破损商品（高价值商品除外）。",
     "Damaged item", "If an item arrives damaged, take photos within 48 hours and contact support. We will reship or refund; returning the damaged item is usually not required.", "破损 损坏 拍照 damaged broken photo"),
    ("lost-package", "logistics", "包裹丢失", "物流超过预计送达时间7天仍无更新，可申请包裹丢失调查；确认丢失后全额退款或免费补发。",
     "Lost package", "If tracking has not updated 7 days past the estimated delivery date, you can open a lost-package investigation. Confirmed losses are fully refunded or reshipped free.", "包裹 丢失 lost package investigation"),
    ("address-change", "order", "修改收货地址", "订单发货前可免费修改收货地址；发货后如需改址需联系承运商，可能产生改址费且不保证成功。",
     "Change delivery address", "The delivery address can be changed free of charge before dispatch. After dispatch, redirection depends on the carrier and may incur a fee.", "修改 地址 改址 address change"),
    ("cancel-order", "order", "取消订单", "订单处于待处理状态时可直接取消并全额退款；已发货订单无法取消，可在签收后申请退货。",
     "Cancel order", "Orders in processing can be cancelled directly with a full refund. Shipped orders cannot be cancelled but can be returned after delivery.", "取消 订单 cancel order refund"),
    ("payment-methods", "payment", "支付方式", "支持信用卡、PayPal及部分地区本地支付方式；所有支付均通过加密通道处理，平台不保存完整卡号。",
     "Payment methods", "We accept credit cards, PayPal and selected local payment methods. Payments are processed over encrypted channels and full card numbers are never stored.", "支付 信用卡 PayPal payment card"),
    ("currency", "payment", "结算货币", "商品价格按收货国家/地区货币显示，实际扣款货币以支付机构汇率为准，可能产生少量汇兑差额。",
     "Settlement currency", "Prices are shown in the destination currency. The charged amount follows your payment provider's exchange rate, so small differences may occur.", "货币 汇率 currency exchange rate"),
    ("tracking-update", "logistics", "物流信息更新", "包裹离境、清关、派送等节点会更新物流信息，国际段可能有2-4天无更新，属正常现象。",
     "Tracking updates", "Tracking updates at departure, customs and out-for-delivery. Gaps of 2-4 days during international transit are normal.", "物流 更新 tracking update transit"),
    ("delivery-failed", "logistics", "派送失败", "派送失败通常因地址不详或无人签收，承运商会尝试二次派送或暂存自提点，保留期一般为5-7天。",
     "Failed delivery", "Failed deliveries are usually caused by incomplete addresses or absence. The carrier retries or holds the parcel at a pickup point for 5-7 days.", "派送 失败 自提 failed delivery pickup"),
    ("ddp", "customs", "含税专线DDP", "含税专线（DDP）由物流商负责清关与税费，收件人无需额外缴费，时效比普通邮政快2-3天。",
     "DDP tax-included line", "With the DDP line the carrier handles customs and taxes, so recipients pay nothing extra; it is typically 2-3 days faster than postal service.", "DDP 含税 专线 tax included"),
    ("remote-area", "shipping", "偏远地区附加费", "部分偏远邮编可能产生偏远地区附加费，结账时会自动计算并明示，不会在签收时额外收费。",
     "Remote area surcharge", "Some remote postcodes incur a surcharge, calculated and shown at checkout. It is never charged extra on delivery.", "偏远 附加费 remote surcharge"),
    ("authenticity", "product", "正品保障", "平台商品均来自品牌授权渠道，支持防伪码验证；如鉴定为假货，平台承诺假一赔三。",
     "Authenticity guarantee", "All products come from authorised brand channels and support anti-counterfeit code checks. Counterfeit items are compensated at three times the price.", "正品 防伪 authenticity genuine"),
    ("invoice", "order", "发票开具", "订单完成后可在订单详情申请电子发票，企业抬头发票需提供税号，发票将在1-3个工作日内发送至邮箱。",
     "Invoice", "E-invoices can be requested from the order details after completion. Company invoices need a tax ID and are emailed within 1-3 business days.", "发票 invoice tax id"),
    ("coupon", "payment", "优惠券使用", "优惠券在结账页选择使用，每单限用一张；退货后优惠券不退回，退款按实际支付金额计算。",
     "Coupons", "Select a coupon at checkout; one coupon per order. Coupons are not returned after a refund, which is calculated on the amount actually paid.", "优惠券 coupon discount"),
    ("voltage-plug", "product", "电压与插头", "电子产品支持100-240V宽电压，插头规格按收货国家/地区适配（美规、欧规、英规），详情页有标注。",
     "Voltage and plug", "Electronics support 100-240V wide voltage. Plug types (US/EU/UK) are matched to the destination country and noted on the product page.", "电压 插头 voltage plug"),
    ("manual-language", "product", "说明书语言", "产品说明书提供英文版，扫码可获取中文、西班牙语、德语等电子版说明书。",
     "Manual languages", "Printed manuals are in English; scan the QR code for electronic manuals in Chinese, Spanish, German and more.", "说明书 语言 manual language"),
    ("spare-parts", "aftersales", "配件补发", "缺失或损坏的小配件（线缆、耳塞、螺丝等）可在签收后15天内免费申请补发。",
     "Spare parts", "Missing or damaged small accessories such as cables, ear tips or screws can be resent free within 15 days of delivery.", "配件 补发 spare parts accessories"),
    ("preorder", "product", "预售商品", "预售商品按详情页标注日期发货，预售订单可随时取消并全额退款，尾款支付提醒会提前3天发送。",
     "Pre-orders", "Pre-order items ship on the date shown on the product page. Pre-orders can be cancelled anytime for a full refund; balance reminders are sent 3 days ahead.", "预售 preorder ship date"),
    ("stock", "product", "库存与补货", "商品页显示的库存为实时库存；缺货商品可登记到货通知，补货后邮件提醒。",
     "Stock and restock", "Stock shown on product pages is real-time. Out-of-stock items support restock notifications by email.", "库存 补货 stock restock"),
    ("price-match", "payment", "价格保护", "下单后7天内同款商品降价，可申请退还差价至原支付方式，每单限申请一次。",
     "Price protection", "If the same item drops in price within 7 days of ordering, you can claim the difference back to your original payment method, once per order.", "价保 降价 差价 price protection"),
    ("privacy", "account", "隐私与数据", "平台仅收集完成订单与客服所必需的信息，不会出售个人数据；用户可在账户设置中导出或删除个人数据。",
     "Privacy and data", "We only collect data needed for orders and support and never sell personal data. You can export or delete your data in account settings.", "隐私 数据 privacy data delete"),
    ("account-security", "account", "账户安全", "建议开启两步验证并使用独立密码；客服不会以任何理由索要密码或短信验证码。",
     "Account security", "Enable two-factor authentication and use a unique password. Support will never ask for your password or SMS verification code.", "账户 安全 密码 account security password"),
    # --- KUBAY'S PET ODOR RESET product knowledge (owner product facts) ---
    ("dilution-128", "product", "128x 强效稀释", "强效除臭用 128x 稀释：量取 4ml 原液（量杯盖顶线）入喷雾瓶，加水至 500ml，摇匀后喷洒异味区域。建议使用过滤水或纯净水。",
     "128x strong dilution", "For strong odor, dilute 128x: measure 4ml of concentrate (top line of the cap) into the spray bottle, add water to 500ml, shake and spray the odor area. Filtered or purified water is recommended.", "128x 稀释 强效 4ml 500ml dilution strong"),
    ("dilution-512", "product", "512x 日常稀释与用法", "日常维护用 512x 稀释：量取 2ml 原液（量杯盖底线），加水至 1000ml。用法四步：摇匀原液、量取入盖、加水稀释、摇匀后喷洒异味区域。稀释液建议 24 小时内用完。",
     "512x daily dilution & how to use", "For daily care, dilute 512x: 2ml of concentrate (bottom cap line) plus water to 1000ml. Steps: shake concentrate, measure into cap, add water, shake and spray odor areas. Use diluted mix within 24 hours.", "512x 稀释 日常 2ml 1000ml 用法 dilution daily how to use"),
    ("odor-surfaces", "product", "适用表面与场景", "适用于猫砂盆区域、狗尿味、宠物窝、地毯、地板、沙发织物与车内；织物家具不褪色（color-safe），无氧化剂无漂白。喷洒异味源头而非只喷空气。",
     "Surfaces and use cases", "For litter box areas, dog urine odor, pet beds, carpets, floors, upholstery and car interiors. Color-safe on fabrics and furniture, no oxidizers or bleach. Spray the odor source, not just the air.", "适用 表面 猫砂盆 地毯 地板 宠物窝 surfaces litter carpet floor"),
    ("pet-safety", "product", "宠物与儿童安全", "配方低香、无刺激化学品、无人工香精，宠物、儿童与家居安全。分子级分解异味，治源头不掩盖。敏感个体建议先小面积试用并保持通风。",
     "Pet and kid safety", "Low-scent formula with no harsh chemicals or artificial fragrance; safe for pets, kids and home. Breaks down odors at the molecular level. For sensitive individuals, patch-test first and ventilate.", "宠物 安全 儿童 低香 无刺激 pet safe kids low scent"),
    ("ingredients", "product", "成分说明", "主要成分：去离子水、非离子表面活性剂、生物酶复合物（bio-enzyme blend）、过氧化氢酶（catalase）、葡萄糖氧化酶（glucose oxidase）。",
     "Ingredients", "Key ingredients: deionized water, non-ionic surfactants, bio-enzyme blend, catalase and glucose oxidase.", "成分 生物酶 过氧化氢酶 葡萄糖氧化酶 ingredients enzyme catalase"),
    ("fine-mist-tips", "product", "细雾喷洒技巧", "套装喷雾瓶为扳机式连续细雾喷头，雾细非高压水柱，覆盖均匀。喷洒时距表面约 20-30cm 均匀扫过，异味重的区域可重点喷洒源头并停留片刻再擦拭或自然干。",
     "Fine-mist spraying tips", "The kit's trigger sprayer makes a continuous fine mist, not a harsh jet. Spray evenly from about 20-30cm, focus on the odor source for strong smells, let it sit briefly, then wipe or air-dry.", "细雾 喷洒 技巧 喷头 mist spray tips nozzle"),
    ("concentrate-value", "product", "一瓶能用多久", "净含量 6.76 fl oz（200ml）浓缩液，按日常稀释用量一瓶约可用 3 个月（品牌宣传口径）；普通 32oz 即用型喷雾约用 3 周（品牌对比口径）。",
     "How long one bottle lasts", "The 6.76 fl oz (200ml) concentrate lasts about 3 months at daily dilution (brand claim), versus about 3 weeks for a typical 32oz ready-to-use spray (brand comparison).", "一瓶 用多久 三个月 200ml how long lasts months"),
    ("diluted-storage", "product", "稀释液保存", "稀释液建议使用过滤水或纯净水调配，并在 24 小时内用完以保证效果；原液请置于阴凉处并远离儿童。",
     "Storing diluted mix", "Mix with filtered or purified water and use within 24 hours for best effect. Store concentrate in a cool place away from children.", "保存 24小时 稀释液 storage diluted 24 hours"),
]


def load_knowledge() -> list[dict]:
    entries: list[dict] = []
    for i, (slug, category, zh_t, zh_c, en_t, en_c, kw) in enumerate(_TOPICS, start=1):
        entries.append({
            "id": f"KB-{i:03d}-zh", "slug": slug, "category": category,
            "language": "zh", "title": zh_t, "content": zh_c, "keywords": kw,
        })
        entries.append({
            "id": f"KB-{i:03d}-en", "slug": slug, "category": category,
            "language": "en", "title": en_t, "content": en_c, "keywords": kw,
        })
    return entries
