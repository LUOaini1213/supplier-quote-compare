"""把一句原话变成一个值：各种写法都要读对，没写的不能猜。

每一条都是 (原话, 应该读出的值)。单价写成 (每件价格, 币种, 从多少件起)；读不出装箱数时，价格写成缺的那一项。
"""
from sqc.clauses import (pack_sizes, read_certificates, read_days, read_extra, read_months, read_payment, read_place, read_prices, read_quantity, read_term,
                         read_valid_until, stated_currency)
from sqc.cost import load_tables
from sqc.numbers import cn_number, digits, to_number

T = load_tables()
R = {"product": "folding camping chair", "product_keywords": ["折叠椅"], "quantity": 3000, "unit": "pcs", "weight_kg_per_unit": 2.0,
     "destination": {"place": "Hamburg"}, "rules": {"required_certificates": ["CE", "RoHS"]}}


def check(cases, read):
    wrong = [(s, read(s), want) for s, want in cases if read(s) != want]
    assert not wrong, "\n".join(f"{s!r}: 读成 {g}，应为 {w}" for s, g, w in wrong)


def P(s):
    r = read_prices(s, R, pack_sizes(s), True)
    return [(round(p["amount"] / p["per"], 4) if p["per"] else p["missing"], p["currency"], p["min_qty"]) for p in r]


def test_price():
    check([
        ('Unit price: $4.35/pc (3,000+ pcs)', [(4.35, '$', 3000)]),
        ('our price is 4.35 USD/pc', [(4.35, 'USD', None)]),
        ('USD4.35/PC', [(4.35, 'USD', None)]),
        ('US $ 4.35 per piece', [(4.35, 'USD', None)]),
        ('4.35 per piece', [(4.35, None, None)]),
        ('Price: 4.35', [(4.35, None, None)]),
        ('The unit price is 4.35.', [(4.35, None, None)]),
        ('单价 28.5 元（含税）', [(28.5, 'CNY', None)]),
        ('单价：¥28.50/个', [(28.5, 'CNY', None)]),
        ('RMB 28.5/pc', [(28.5, 'CNY', None)]),
        ('28.5一个', [(28.5, None, None)]),
        ('一口价 4.35 美金', [(4.35, 'USD', None)]),
        ('3000 个的话 4.35 刀一个', [(4.35, '$', 3000)]),
        ('4 块 8 一个', [(4.8, 'CNY', None)]),
        ('12块钱一个', [(12.0, 'CNY', None)]),
        ('€3.95 each', [(3.95, 'EUR', None)]),
        ('3,95 € / Stück', [(3.95, 'EUR', None)]),
        ('EUR 1.234,50 per 1000 pcs', [(1.2345, 'EUR', None)]),
        ('1,000-2,999 pcs: USD 4.60 | 3,000-4,999 pcs: USD 4.35 | 5,000+ pcs: USD 4.10', [(4.6, 'USD', 1000), (4.35, 'USD', 3000), (4.1, 'USD', 5000)]),
        ('1000个 4.6美元，3000个 4.35美元，5000个 4.1美元', [(4.6, 'USD', 1000), (4.35, 'USD', 3000), (4.1, 'USD', 5000)]),
        ('USD 4.60 for 1,000 pcs, USD 4.35 for 3,000 pcs', [(4.6, 'USD', 1000), (4.35, 'USD', 3000)]),
        ('$4.60 @ 1k, $4.35 @ 3k, $4.10 @ 5k', [(4.6, '$', 1000), (4.35, '$', 3000), (4.1, '$', 5000)]),
        ('- 3,000 units and above → USD 4.35 per unit', [(4.35, 'USD', 3000)]),
        ('3000 - 4999: 4.35', [(4.35, None, 3000)]),
        ('3,000 pcs | 4.35', [(4.35, None, 3000)]),
        ('Unit price EUR 9.80, tiered: 1-2,000 units EUR 10.20; 2,001-5,000 units EUR 9.80; above 5,000 units EUR 9.40', [(9.8, 'EUR', None), (10.2, 'EUR', 1), (9.8, 'EUR', 2001), (9.4, 'EUR', 5001)]),
        ('EUR 10.20 (1-2,000 units), EUR 9.80 (2,001+ units)', [(10.2, 'EUR', 1), (9.8, 'EUR', 2001)]),
        ('Volume pricing (USD, FOB Shenzhen): 1–999 pcs $12.40 · 1,000–2,499 pcs $11.60 · 2,500+ pcs $10.90', [(12.4, '$', 1), (11.6, '$', 1000), (10.9, '$', 2500)]),
        ('USD 11.40/unit for 2,001–5,000 units; USD 11.90/unit for up to 2,000 units', [(11.4, 'USD', 2001), (11.9, 'USD', 1)]),
        ('500个以下 4.6美元，500个以上 4.2美元', [(4.6, 'USD', 1), (4.2, 'USD', 500)]),
        ('USD 52.20/dozen', [(4.35, 'USD', None)]),
        ('每打 52.2 美元', [(4.35, 'USD', None)]),
        ('USD 435 / 100 pcs', [(4.35, 'USD', None)]),
        ('USD 87 per carton of 20', [(4.35, 'USD', None)]),
        ('USD 87/ctn (20 pcs/ctn)', [(4.35, 'USD', None)]),
        ('每箱 87 美元，每箱 20 个', [(4.35, 'USD', None)]),
        ('USD 87 per carton', [('pack_size', 'USD', None)]),
        ('USD 2.175 per kg', [(4.35, 'USD', None)]),
        ('USD 2,175 per ton', [(4.35, 'USD', None)]),
        ('we can do USD 4.35, not USD 4.60 as written before', [(4.35, 'USD', None)]),
        ('price goes from USD 4.60 down to USD 4.35', [(4.35, 'USD', None)]),
        ('原来的 4.6 美元改成 4.35 美元', [(4.35, 'USD', None)]),
        ('4.35美元（原价4.6美元）', [(4.35, 'USD', None)]),
        ('HK$34 each', [(34.0, 'HKD', None)]),
        ('新币 5.9 一个', [(5.9, 'SGD', None)]),
        ('JPY 650 per piece', [(650.0, 'JPY', None)]),
        ('¥650', [(650.0, 'CNY', None)]),
        ('Rs. 360 each', [(360.0, 'INR', None)]),
        ('GBP 3.40', [(3.4, 'GBP', None)]),
        ('£3.40 per unit', [(3.4, 'GBP', None)]),
        ('3000 pcs at 4.35 USD each', [(4.35, 'USD', 3000)]),
        ('FOB Ningbo USD 4.35', [(4.35, 'USD', None)]),
        ('USD 4.35 FOB Ningbo for 3000pcs', [(4.35, 'USD', 3000)]),
        ('单价4.35，3000件起', [(4.35, None, 3000)]),
        ('报价是 4.35/件', [(4.35, None, None)]),
        ('价格 4.35 usd/件 FOB宁波', [(4.35, 'USD', None)]),
        ('unit price: USD 4.35 (M6 x 20 mm)', [(4.35, 'USD', None)]),
        ('size 60 x 40 cm, price 4.35', [(4.35, None, None)]),
        ('每个 4.35 美元', [(4.35, 'USD', None)]),
        ('4.35 USD per set (1 set = 1 pc)', [(4.35, 'USD', None)]),
        ('USD 8.70 per pair', [(4.35, 'USD', None)]),
        ('US Dollars 4.35 per piece', [(4.35, 'USD', None)]),
    ], P)


def Q(s):
    return read_quantity(s, R, pack_sizes(s), (4.0, "USD"))


def test_minimum_order():
    check([
        ('MOQ: 500 pcs', 500),
        ('MOQ 1,000', 1000),
        ('MOQ is 1000pcs/color', 1000),
        ('minimum order quantity of 2,000 units', 2000),
        ('起订量 500 个', 500),
        ('起订量：3千', 3000),
        ('最低起订 1 万个', 10000),
        ('500 个起订', 500),
        ('500起', 500),
        ('500 个起做', 500),
        ('最少要 800 件', 800),
        ('we need at least 1,200 pieces per order', 1200),
        ('nothing below 2,000 pieces please', 2000),
        ('MOQ 100 dozen', 1200),
        ('MOQ 50 cartons (20 pcs/carton)', 1000),
        ('MOQ 50 ctns', None),
        ('MOQ 1 ton', 500),
        ('minimum order value USD 2,000', 500),
        ('no MOQ', 1),
        ('没有起订量要求', 1),
        ('MOQ：5k', 5000),
        ('min. order 300 sets', 300),
        ('一千个起', 1000),
        ('两千起订', 2000),
        ('MOQ is one 20ft container', None),
        ('起订 3000 只，可以混色', 3000),
        ('For 3000 pcs, MOQ 1000 pcs', 1000),
        ('MOQ for this item: 1,500 pcs (mixed colours ok)', 1500),
        ('起订量是500件，返单300件', 500),
        ('Minimum order quantity (MOQ): 1,000 pieces', 1000),
        ('可以接受 3000 个，起订 1000 个', 1000),
    ], Q)


def test_lead_time():
    check([
        ('Lead time: 30 days after deposit', 30),
        ('25-30 days', 30),
        ('about 4 weeks', 28),
        ('4 to 6 weeks', 42),
        ('交期 30-35 天', 35),
        ('一个半月左右', 45),
        ('20 个工作日', 28),
        ('15 working days', 21),
        ('within one month', 30),
        ('三周', 21),
        ('两个月', 60),
        ('30天内出货', 30),
        ('ex stock', 0),
        ('现货', 0),
        ('ready in ten days', 10),
        ('production 25 days, sailing 18 days', 25),
        ('交货期45天', 45),
        ('a fortnight', 14),
        ('6-8周', 56),
        ('20 days production after sample approval', 20),
    ], read_days)


def test_lead_time_to_the_warehouse():
    check([
        ('production 25 days, sailing 18 days', 43),
        ('43 days door to door (25 days production + 18 days sea freight)', 43),
        ('38 days from PO to your DC', 38),
        ('生产 20 天，海运 25 天', 45),
        ('lead time 30 days incl. delivery', 30),
    ], lambda s: read_days(s, True))


def test_warranty():
    check([
        ('1 year warranty', 12),
        ('two-year warranty', 24),
        ('18 months', 18),
        ('质保一年', 12),
        ('质保两年', 24),
        ('保修 18 个月', 18),
        ('一年半质保', 18),
        ('三年保修', 36),
        ('no warranty', 0),
        ('12-month guarantee', 12),
        ('warranty: 24 mths', 24),
        ('质保半年', 6),
        ('We guarantee the goods for a full year', 12),
        ('5 yrs', 60),
        ('90 days warranty', 3),
    ], read_months)


def Y(s):
    r = read_payment(s)
    return r and (r["deposit_percent"], r["credit_days"])


def test_payment():
    check([
        ('30% deposit, 70% before shipment', (30, 0)),
        ('T/T 30/70', (30, 0)),
        ('30% T/T in advance, balance against copy of B/L', (30, 0)),
        ('100% T/T in advance', (100, 0)),
        ('payment in full before shipment', (100, 0)),
        ('L/C at sight', (0, 0)),
        ('net 30', (0, 30)),
        ('Net 60 days', (0, 60)),
        ('30 days net after delivery', (0, 30)),
        ('O/A 45 days', (0, 45)),
        ('月结30天', (0, 30)),
        ('月结 60 天', (0, 60)),
        ('三成定金，尾款发货前付清', (30, 0)),
        ('定金 30%，余款见提单付清', (30, 0)),
        ('款到发货', (100, 0)),
        ('先付一半，发货前付一半', (50, 0)),
        ('half up front, half before it leaves', (50, 0)),
        ('50% deposit / 50% balance', (50, 0)),
        ('no deposit, 30 days after invoice', (0, 30)),
        ('货到付款', (0, 0)),
        ('20% down, 80% on delivery', (20, 0)),
        ('30%预付，70%发货前', (30, 0)),
        ('payment: 40% advance and balance against documents', (40, 0)),
        ('30% on order, 70% prior to shipping', (30, 0)),
        ('70% before shipment, 30% deposit', (30, 0)),
        ('deposit 30%', (30, 0)),
        ('T/T', None),
        ('we accept T/T or L/C', (0, 0)),
        ('100% after inspection', (0, 0)),
        ('全款发货', (100, 0)),
        ('付款 3/7', (30, 0)),
        ('30 % deposit with PO, balance net 30 days after shipment', (30, 30)),
        ('预付 30%，货到 30 天内付清', (30, 30)),
        ('账期 45 天', (0, 45)),
        ('payment within 14 days of invoice', (0, 14)),
        ('30天账期', (0, 30)),
        ('prepayment 100%', (100, 0)),
        ('TT 30% 定金 70% 尾款', (30, 0)),
        ('一半定金', (50, 0)),
        ('two thirds', None),
    ], Y)


def K(s):
    r = read_certificates(s, R)
    return r and (sorted(r["held"]), sorted(r["lacking"]))


def test_certificates():
    check([
        ('CE and RoHS certified', (['CE', 'RoHS'], [])),
        ('CE/RoHS/FCC', (['CE', 'FCC', 'RoHS'], [])),
        ('有 CE、RoHS 证书', (['CE', 'RoHS'], [])),
        ('CE yes, RoHS pending', (['CE'], ['RoHS'])),
        ('CE is available but RoHS has expired', (['CE'], ['RoHS'])),
        ('We do not have CE yet', ([], ['CE'])),
        ('CE 有，RoHS 正在办', (['CE'], ['RoHS'])),
        ('certificates on request', None),
        ('证书齐全', None),
        ('the goods reach you soon', None),
        ('ISO9001 factory, CE marked', (['CE', 'ISO 9001'], [])),
        ('没有 CE 证书', ([], ['CE'])),
        ('CE certificate no. 12345, RoHS report no. 88', (['CE', 'RoHS'], [])),
        ('RoHS compliant; CE test not done', (['RoHS'], ['CE'])),
    ], K)


def L(s, whole=""):
    r = read_term(s)
    if not r:
        return None
    p = read_place(s, r[0], R, T, whole)
    return (r[0], p and (("!" if p.get("conflict") else "") + p["place"]), bool(p and p["at_door"]))


def test_term_and_place():
    check([
        ('FOB Ningbo', ('FOB', 'Ningbo', False)),
        ('FOB: Ningbo port', ('FOB', 'Ningbo', False)),
        ('FOB (Shenzhen)', ('FOB', 'Shenzhen', False)),
        ('FOB', ('FOB', None, False)),
        ('FOB price', ('FOB', None, False)),
        ('FOB China', ('FOB', None, False)),
        ('FOB any Chinese port', ('FOB', None, False)),
        ('FOB 宁波港', ('FOB', 'Ningbo', False)),
        ('宁波 FOB', ('FOB', 'Ningbo', False)),
        ('Ningbo FOB', ('FOB', 'Ningbo', False)),
        ('FOB价，宁波港出', ('FOB', 'Ningbo', False)),
        ('FOB USD 4.35, port of loading Ningbo', ('FOB', 'Ningbo', False)),
        ('CIF Hamburg', ('CIF', 'Hamburg', False)),
        ('CIF 汉堡港', ('CIF', 'Hamburg', False)),
        ('CIF Ningbo', ('CIF', '!Ningbo', False)),
        ('CIF', ('CIF', None, False)),
        ('DDP Hamburg', ('DDP', 'Hamburg', True)),
        ('DDP your warehouse', ('DDP', 'Hamburg', True)),
        ('DAP Port of Hamburg', ('DAP', 'Hamburg', False)),
        ('delivered duty paid to your door', ('DDP', 'Hamburg', True)),
        ('EXW Dongguan', ('EXW', 'Dongguan', False)),
        ('EXW', ('EXW', None, False)),
        ('ex works, our factory in Dongguan', ('EXW', 'Dongguan', False)),
        ('出厂价', ('EXW', None, False)),
        ('东莞工厂交货', ('EXW', 'Dongguan', False)),
        ('FOB, we ship to Hamburg every week', ('FOB', None, False)),
        ('USD 4.35 FOB Jiujiang', ('FOB', 'Jiujiang', False)),
        ('CNF Hamburg', ('CFR', 'Hamburg', False)),
        ('C&F Hamburg', ('CFR', 'Hamburg', False)),
        ('CIF Rotterdam', ('CIF', '!Rotterdam', False)),
        ('FOB 九江港', ('FOB', '九江', False)),
        ('FOB Shanghai or Ningbo', ('FOB', 'Shanghai', False)),
        ('FOB Ho Chi Minh', ('FOB', 'Ho Chi Minh City', False)),
        ('FCA Shenzhen', ('FCA', 'Shenzhen', False)),
        ('FOB Hamburg', ('FOB', '!Hamburg', False)),
        ('FOB USD 4.35/pc', ('FOB', None, False)),
        ('FOB, MOQ 500', ('FOB', None, False)),
        ('双清包税到门', ('DDP', 'Hamburg', True)),
        ('CIF to your port', ('CIF', None, False)),
        ('Terms: CIF. Payment: T/T', ('CIF', None, False)),
        ('FOB 主要港口', ('FOB', None, False)),
    ], L)


def test_valid_until():
    check([
        ('valid until 31 December 2026', '2026-12-31'),
        ('报价有效期至 2026 年 11 月 10 日', '2026-11-10'),
        ('valid for 30 days', '2026-12-01'),
        ('30 天内有效', '2026-12-01'),
        ('valid till Nov 15', '2026-11-15'),
        ('有效期到 12 月 5 日', '2026-12-05'),
        ('valid through 2026-11-30', '2026-11-30'),
        ('valid until 15/12/2026', '2026-12-15'),
        ('prices hold for two weeks', '2026-11-15'),
        ('有效期一个月', '2026-12-01'),
    ], lambda s: read_valid_until(s, "2026-11-01"))


def test_currency_said_elsewhere():
    check([
        ('All prices in USD.', 'USD'),
        ('以上价格为人民币', 'CNY'),
        ('Unit price (USD)', 'USD'),
        ('payable to our USD account', None),
        ('报价币种：美元', 'USD'),
        ('prices are quoted in US dollars', 'USD'),
        ('we ship to the US', None),
    ], lambda s: (stated_currency(s) or [None])[0])


def test_factory_address_counts_only_when_it_says_factory():
    assert L("出厂价 28 元", "工厂地址：东莞市厚街镇 8 号") == ("EXW", "Dongguan", False)
    assert L("EXW", "地址：东莞市厚街镇 8 号") == ("EXW", None, False)


def test_untrusted_lines_skip_samples_and_moulds():
    for s in ("Sample: USD 25 each", "mould fee USD 900", "刀模费 800 元"):
        assert read_prices(s, R, {}) == []
    assert read_extra("one-time mould fee of USD 900", "USD") == [{"amount": 900.0, "currency": "USD", "per_unit": False}]
    assert read_extra("mould fee USD 900, refunded after 10,000 pcs", "USD") == []


def test_numbers():
    assert [cn_number(x) for x in ("三十五", "两千", "三千五", "一万二", "十", "百")] == [35, 2000, 3500, 12000, 10, 100]
    assert [to_number(x) for x in ("1,250.00", "7,40", "0,14", "1.234,50")] == [1250, 7.4, 0.14, 1234.5]
    assert to_number("10.000", True) == 10000 and to_number("10.000") == 10
    assert digits("150万") == "1500000" and digits("一起") == "··"


def test_look_alikes_are_not_taken():
    """看着像条款、其实不是的话。这类一旦收下，缺条款就会被盖住。"""
    assert [Q(s) for s in ("最低 4.2 美元", "最低价 4.2", "at least 2 weeks", "最少 25 天", "我们最低也要 4.2")] == [None] * 5
    assert [read_days(s) for s in ("sailing time is about 25 days", "海运大概 25 天", "25 days on the water")] == [None] * 3
    assert L("FOB，货从东莞工厂发") == ("FOB", None, False)
    assert L("CIF，到汉堡大概 30 天") == ("CIF", None, False)
    assert stated_currency("报价按今天的美元汇率算过") is None
    assert P("单价 4.2，样品 USD 30") == [(4.2, None, None)]
    assert P("4.2 per pc, USD 30 for a sample") == [(4.2, None, None)]
    assert K("需要 CE、RoHS 的话请告诉我们") == ([], []) and K("Do you need CE?") == ([], []) and K("CE 可以办") == ([], [])


def test_traps_that_would_hide_a_gap():
    assert P("last year a similar mug was USD 1.10, but clay went up") == [] and P("去年这款是 4.2 美元") == [] and P("your target of USD 3.80 is too low") == []
    assert P("last year it was USD 4.10; now it is USD 4.35 per piece") == [(4.35, "USD", None)]
    assert read_term("The delivery term is up to you, we can do FOB or CIF or whatever you like") is None and read_term("FOB、CIF 都可以") is None
    assert L("FOB Ningbo USD 4.20 or CIF Hamburg USD 4.60") == ("FOB", "Ningbo", False)
    assert L("USD 1.22/pc CIF, sailing to Hamburg takes around 33 days") == ("CIF", None, False)


def test_lead_time_needs_the_right_neighbours():
    from sqc.readers import fits
    for text, quote, want in (("样品 7 天寄出。", "7 天", False), ("Samples in 7 days", "7 days", False), ("样品确认后 35 天出货", "35 天", True), ("35 days after sample approval", "35 days", True),
                              ("offer valid 30 days", "30 days", False), ("net 30 days", "30 days", False), ("delivery 30 days after deposit", "30 days", True), ("质保 365 天", "365 天", False),
                              ("price is firm, 30 days, sea freight extra", "30 days", True)):
        assert fits("lead_time", quote, text) is want, text
    assert fits("moq", "5k", "5k    1.15\n10k   1.02\nMOQ 就按 5k 起。") and not fits("moq", "5k", "5k    1.15\n10k   1.02")
