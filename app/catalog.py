"""Seed catalogue for the KUBAY'S storefront.

Brand: KUBAY'S — Air Science Laboratory.  Hero product: PET ODOR RESET
pet odor care concentrate, 6.76 fl oz (200ml), bundled with a white
continuous fine-mist trigger spray bottle.  Product facts (dilution,
ingredients, use cases) come from the owner's product images/copy;
prices are configurable demo placeholders pending owner confirmation —
they are NOT claimed to be Amazon prices.  Product photos are the
owner's own images, web-optimised under app/static/assets/.
Variants encode pack size / bundle configuration.
"""
from __future__ import annotations

CATEGORIES = [
    # slug, name_zh, name_en, tagline_zh, tagline_en
    ("odor-care", "除臭护理", "Odor Care", "治源头，不掩盖",
     "Treat the source, not just the air"),
    ("bundles", "套装组合", "Bundles", "一瓶用约三个月",
     "One bottle, about three months"),
    ("accessories", "配件补充", "Accessories", "喷雾瓶与量杯盖",
     "Spray bottles & measuring caps"),
]

# sku, name_zh, name_en, price_usd, compare_usd, category, rating, reviews,
# badge, icon, hue, desc_zh, desc_en, specs_zh, specs_en,
# variants: [(variant_id, label_zh, label_en, price_delta_usd, stock)], image
PRODUCTS = [
    ("KUB-001", "PET ODOR RESET 宠物除臭浓缩液套装",
     "PET ODOR RESET Concentrate Kit",
     24.99, 32.99, "odor-care", 4.8, 0, "best-seller", "spray", 150,
     "分子级分解异味，治源头不掩盖。低香，宠物、儿童与家居安全；"
     "无刺激化学品、无人工香精、无氧化剂无漂白，织物家具不褪色。",
     "Breaks down odors at the molecular level — treats the source, not "
     "just the air. Low scent, safe for pets, kids & home; no harsh "
     "chemicals or artificial fragrance, no oxidizers or bleach, color-safe.",
     "净含量 6.76 fl oz (200ml) · 含连续细雾喷雾瓶 · 128x 强效 / 512x 日常稀释",
     "Net 6.76 fl oz (200ml) · fine-mist spray bottle included · "
     "128x strong / 512x daily dilution",
     [("KUB-001-STD", "标准套装（浓缩液+喷雾瓶）",
       "Standard kit (concentrate + spray bottle)", 0, 420),
      ("KUB-001-DBL", "双瓶套装（2×浓缩液+喷雾瓶）",
       "Double kit (2× concentrate + spray bottle)", 16.0, 210)],
     "hero-main.jpg"),
    ("KUB-002", "PET ODOR RESET 浓缩液补充装",
     "PET ODOR RESET Concentrate Refill",
     19.99, 24.99, "odor-care", 4.7, 0, "", "spray", 150,
     "已有喷雾瓶？补充装直接续上。128x 强效（4ml+水至500ml）、"
     "512x 日常（2ml+水至1000ml），量杯盖刻度 2/3/4ml。",
     "Already have the bottle? Refill and keep going. 128x strong "
     "(4ml + water to 500ml), 512x daily (2ml + water to 1000ml), "
     "measuring cap marked 2/3/4ml.",
     "净含量 6.76 fl oz (200ml) · 一瓶约用 3 个月（品牌口径）",
     "Net 6.76 fl oz (200ml) · about 3 months per bottle (brand claim)",
     [("KUB-002-1", "单瓶补充装", "Single refill", 0, 600),
      ("KUB-002-2", "双瓶补充装", "2-pack refill", 15.0, 320),
      ("KUB-002-3", "三瓶补充装", "3-pack refill", 28.0, 180)],
     "dilution.jpg"),
    ("KUB-003", "猫砂盆区域除臭套装", "Litter Box Area Odor Kit",
     29.99, 38.99, "bundles", 4.8, 0, "new", "spray", 140,
     "针对猫砂盆区域与狗尿味：稀释后喷洒异味源头，细雾均匀覆盖，"
     "不掩盖、真分解。",
     "For litter box areas and dog urine odor: spray the source with "
     "fine, even mist that breaks odor down instead of masking it.",
     "浓缩液 200ml + 细雾喷雾瓶 · 适用于猫砂盆/宠物窝/地毯/地板",
     "200ml concentrate + fine-mist bottle · litter boxes, pet beds, "
     "carpets, floors",
     [("KUB-003-STD", "标准套装", "Standard kit", 0, 260),
      ("KUB-003-FAM", "家庭装（双浓缩液）", "Family (double concentrate)",
       16.0, 140)],
     "scene-grid.jpg"),
    ("KUB-004", "地毯与地板织物护理套装", "Carpet & Floor Fabric Care Kit",
     29.99, 38.99, "bundles", 4.7, 0, "", "spray", 165,
     "织物家具不褪色（color-safe），地毯、宠物窝、沙发织物都可用；"
     "低香不刺激。",
     "Color-safe on fabrics and furniture — carpets, pet beds and "
     "upholstery. Low scent, gentle formula.",
     "浓缩液 200ml + 细雾喷雾瓶 · 无氧化剂无漂白",
     "200ml concentrate + fine-mist bottle · no oxidizers, no bleach",
     [("KUB-004-STD", "标准套装", "Standard kit", 0, 230)],
     "scene-carpet.jpg"),
    ("KUB-005", "连续细雾喷雾瓶（配件）",
     "Continuous Fine-Mist Spray Bottle",
     9.99, 13.99, "accessories", 4.6, 0, "", "spray", 175,
     "扳机式连续细雾喷头，雾细非高压水柱，覆盖均匀不滴漏。",
     "Trigger continuous fine-mist sprayer — fine mist, not a harsh jet; "
     "even coverage without dripping.",
     "白色扳机喷头 · 细雾均匀覆盖 · 可重复灌装",
     "White trigger sprayer · even fine mist · refillable",
     [("KUB-005-1", "单只", "Single", 0, 500),
      ("KUB-005-2", "2只装", "2-pack", 7.0, 280)],
     "fine-mist.jpg"),
    ("KUB-006", "量杯盖配件（2/3/4ml 刻度）",
     "Measuring Cap (2/3/4ml)",
     4.99, 6.99, "accessories", 4.5, 0, "", "box", 150,
     "原装量杯盖，2/3/4ml 刻度，128x 与 512x 稀释一次量准。",
     "Original measuring cap with 2/3/4ml marks for exact 128x and "
     "512x dilution.",
     "刻度 2ml / 3ml / 4ml · 与浓缩液瓶适配",
     "2ml / 3ml / 4ml marks · fits concentrate bottle",
     [("KUB-006-1", "单只", "Single", 0, 800)],
     "ingredients.jpg"),
]
