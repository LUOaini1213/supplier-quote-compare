"""第二批说法：聊天口气、中英文混写、缩写、错别扭的排版。"""
from test_clauses import K, L, P, Q, Y, check

from sqc.clauses import read_days, read_months


def test_price():
    check([
        ('3000pcs的话 4.35美金/pc', [(4.35, 'USD', 3000)]),
        ('4.35/pc 不含税', [(4.35, None, None)]),
        ('给到你 4.35 哈', [(4.35, None, None)]),
        ('单价大概 4.35 USD 左右', [(4.35, 'USD', None)]),
        ('1k-3k: 4.6, 3k-5k: 4.35, 5k+: 4.1 (USD)', [(4.6, None, 1000), (4.35, None, 3000), (4.1, None, 5000)]),
        ('≥3000: $4.35', [(4.35, '$', 3000)]),
        ('>5000 pcs $4.10', [(4.1, '$', 5001)]),
        ('QTY 1000 USD4.60 / QTY 3000 USD4.35', [(4.6, 'USD', 1000), (4.35, 'USD', 3000)]),
        ('1000件4.6元，3000件4.35元', [(4.6, 'CNY', 1000), (4.35, 'CNY', 3000)]),
        ('4.35 us dollars a piece', [(4.35, 'USD', None)]),
        ('我们报 RMB31.5 一套', [(31.5, 'CNY', None)]),
        ('¥ 31.50 / 套 (含13%税)', [(31.5, 'CNY', None)]),
        ('31.5元/个（不含税），含税 35.6 元/个', [(31.5, 'CNY', None), (35.6, 'CNY', None)]),
        ('USD 4.35/piece, incl. packaging', [(4.35, 'USD', None)]),
        ('price: 4.35 USD (valid 30 days)', [(4.35, 'USD', None)]),
        ('EUR 4,35 / pc.', [(4.35, 'EUR', None)]),
        ('4.35 欧', [(4.35, 'EUR', None)]),
        ('USD 4.35 x 3000 pcs = USD 13,050', [(4.35, 'USD', None)]),
        ('4.35 per unit', [(4.35, None, None)]),
        ('our best is 4.35', [(4.35, None, None)]),
        ('USD 4.35 net', [(4.35, 'USD', None)]),
        ('今天 4.35 美元，周五以后要涨到 4.5 美元', [(4.35, 'USD', None), (4.5, 'USD', None)]),
        ('$0.85', [(0.85, '$', None)]),
        ('每件 US$4.35', [(4.35, 'USD', None)]),
        ('pcs price USD 4.35', [(4.35, 'USD', None)]),
        ('USD: 4.35', [(4.35, 'USD', None)]),
        ('4.35 (USD)', [(4.35, None, None)]),
        ('2,000–4,999 units @ GBP 3.42', [(3.42, 'GBP', 2000)]),
        ('from 3,000 pcs: EUR 3.95', [(3.95, 'EUR', 3000)]),
        ('up to 2,000 pcs: EUR 4.20', [(4.2, 'EUR', 1)]),
        ('Tier 2 (2,001 - 3,000): USD 4.35', [(4.35, 'USD', 2001)]),
    ], P)


def test_minimum_order():
    check([
        ('起订 500pcs', 500),
        ('MOQ500', 500),
        ('MOQ=500', 500),
        ('moq 500个就行', 500),
        ('500 pcs is our MOQ', 500),
        ('a minimum of 500 units', 500),
        ('至少 500', 500),
        ('最小起订量500PCS', 500),
        ('MOQ: 1x40HQ', None),
        ('500个起步', 500),
        ('最低起订量为 1,000 件/款', 1000),
        ('MOQ 1000 (can be mixed colours)', 1000),
        ('minimum 1k', 1000),
        ('one thousand pieces minimum', 1000),
        ('MOQ 300 sets (1 set = 1 pc)', 300),
        ('起订量500，首单可以300', 500),
        ('MOQ 20 dozen', 240),
    ], Q)


def test_lead_time():
    check([
        ('25天左右', 25),
        ('大概 25-30 天，看订单量', 30),
        ('5 weeks ARO', 35),
        ('approx. 35 days', 35),
        ('35 calendar days', 35),
        ('around 4-5 wks', 35),
        ('收到定金后25个工作日', 35),
        ('一个月内', 30),
        ('4 到 5 周', 35),
        ('lead time：40days', 40),
        ('Delivery: within 45 days upon deposit', 45),
        ('7-10 days after order confirmation', 10),
        ('交期25日', 25),
        ('二十五天左右', 25),
        ('3 months', 90),
        ('45天（含春节）', 45),
        ('30 days EXW', 30),
        ('two to three weeks', 21),
        ('lead time is six weeks', 42),
        ('four to five weeks', 35),
        ('a month', 30),
    ], read_days)


def test_warranty():
    check([
        ('1年质保', 12),
        ('质保 1 年', 12),
        ('warranty 1yr', 12),
        ('24个月质保', 24),
        ('two years', 24),
        ('12 months from delivery', 12),
        ('保修一年', 12),
        ('质保期：18个月', 18),
        ('one-year limited warranty', 12),
        ('warranty is 1.5 years', 18),
        ('3年', 36),
        ('整机质保两年，电机五年', 24),
    ], read_months)


def test_payment():
    check([
        ('30%定金，70%尾款', (30, 0)),
        ('30% deposit, balance before delivery', (30, 0)),
        ('老规矩，三成定金', (30, 0)),
        ('T/T 30% down, 70% against BL copy', (30, 0)),
        ('预付三成，见提单付七成', (30, 0)),
        ('40/60 TT', (40, 0)),
        ('定金 50% 尾款 50%', (50, 0)),
        ('full payment in advance', (100, 0)),
        ('LC at sight ok', (0, 0)),
        ('net-45', (0, 45)),
        ('OA 60 days', (0, 60)),
        ('30 days open account', (0, 30)),
        ('payment 30 days after delivery', (0, 30)),
        ('款到生产', (100, 0)),
        ('发货前付清全款', (100, 0)),
        ('先付 40%，剩下的发货前', (40, 0)),
        ('20% with order, 80% net 30', (20, 30)),
        ('50% TT advance + 50% before shipment', (50, 0)),
        ('We need 30 percent up front', (30, 0)),
        ('deposit of 30% to start production, rest against docs', (30, 0)),
        ('支付方式：TT，30%预付', (30, 0)),
        ('付款方式 T/T 30/70', (30, 0)),
        ('30% / 70%', (30, 0)),
        ('PayPal or T/T', None),
        ('分三次付：30% 定金，40% 发货前，30% 到货', (30, 0)),
        ('three tenths up front', None),
        ('30天月结', (0, 30)),
        ('L/C 60 days usance', (0, 60)),
        ('Net 45, no deposit', (0, 45)),
        ('EOM + 30', None),
        ('cash against documents', (0, 0)),
        ('首付 30%，余款 70% 见提单复印件', (30, 0)),
    ], Y)


def test_certificates():
    check([
        ('CE, RoHS', (['CE', 'RoHS'], [])),
        ('CE&RoHS', (['CE', 'RoHS'], [])),
        ('CE/ROHS证书都有', (['CE', 'RoHS'], [])),
        ('CE、rohs 都过了', (['CE', 'RoHS'], [])),
        ('我们有CE，RoHS也有', (['CE', 'RoHS'], [])),
        ('RoHS有，CE还没做', (['RoHS'], ['CE'])),
        ('CE in hand, RoHS expected in March', (['CE'], ['RoHS'])),
        ('No CE', ([], ['CE'])),
        ('not CE certified', ([], ['CE'])),
        ('CE 认证过期了', ([], ['CE'])),
        ('EU CE + RoHS reports by TUV', (['CE', 'RoHS', 'TUV'], [])),
    ], K)


def test_term_and_place():
    check([
        ('FOB深圳', ('FOB', 'Shenzhen', False)),
        ('FOB SZ', ('FOB', 'SZ', False)),
        ('fob ningbo', ('FOB', 'Ningbo', False)),
        ('深圳FOB价', ('FOB', 'Shenzhen', False)),
        ('FOB Yantian, Shenzhen', ('FOB', 'Shenzhen', False)),
        ('F.O.B. Ningbo', ('FOB', 'Ningbo', False)),
        ('FOB（宁波）', ('FOB', 'Ningbo', False)),
        ('FOB Ningbo/Shanghai', ('FOB', 'Ningbo', False)),
        ('CIF 到汉堡', ('CIF', 'Hamburg', False)),
        ('CIF Hamburg port, Germany', ('CIF', 'Hamburg', False)),
        ('CIF价', ('CIF', None, False)),
        ('CIF 欧洲', ('CIF', None, False)),
        ('CIF Europe main port', ('CIF', None, False)),
        ('DAP 汉堡仓库', ('DAP', 'Hamburg', True)),
        ('DDP 到你们仓库', ('DDP', 'Hamburg', True)),
        ('DDP', ('DDP', None, False)),
        ('DDP Germany', ('DDP', None, False)),
        ('EXW 东莞', ('EXW', 'Dongguan', False)),
        ('EXW our factory (Dongguan)', ('EXW', 'Dongguan', False)),
        ('ExWorks Dongguan factory', ('EXW', 'Dongguan', False)),
        ('EXW, 工厂自提', ('EXW', None, False)),
        ('EXW价，不含运费', ('EXW', None, False)),
        ('FOB, port TBD', ('FOB', None, False)),
        ('FOB 港口待定', ('FOB', None, False)),
        ('FOB terms', ('FOB', None, False)),
        ('Incoterms 2020: FOB Ningbo', ('FOB', 'Ningbo', False)),
        ('FOB nearest port', ('FOB', None, False)),
        ('FOB South China', ('FOB', None, False)),
        ('FOB 华南', ('FOB', None, False)),
        ('FOB Port of Ningbo', ('FOB', 'Ningbo', False)),
        ('CFR汉堡', ('CFR', 'Hamburg', False)),
        ('CIF Hamburg, 起订 500', ('CIF', 'Hamburg', False)),
        ('USD 4.35 FOB', ('FOB', None, False)),
        ('FOB USD4.35 Ningbo', ('FOB', 'Ningbo', False)),
        ('离岸价，宁波', ('FOB', 'Ningbo', False)),
        ('FOB Hai Phong', ('FOB', 'Haiphong', False)),
        ('FOB Vietnam', ('FOB', None, False)),
        ('FOB Dear', ('FOB', None, False)),
        ('FOB Lead', ('FOB', None, False)),
    ], L)


def test_a_total_is_not_a_unit_price():
    assert P("total USD 13,050 for 3,000 pcs") == []
    assert [x[0] for x in P("单价 4.35 美元，3000 个合计 13050 美元")] == [4.35]


def test_list_marks_are_not_numbers():
    assert P("1.  **单价:** 5.18欧元/个") == [(5.18, "EUR", None)] and P("*   **Unit Price:** $4.33 USD per mat") == [(4.33, "$", None)]
    assert Q("2.  **Minimum Order (最低订货量):** 1000个") == 1000 and Q("3) MOQ: 500") == 500


def test_the_product_itself_as_a_unit():
    assert P("Unit Price: 5.84 for 1000 to 2999 chairs, 5.41 from 3000 chairs, 5.14 from 6000 chairs") == [(5.84, None, 1000), (5.41, None, 3000), (5.14, None, 6000)]
    assert Q("we need an order of 2000 chairs at least") == 2000


def test_kuai_is_money_or_a_counting_word():
    assert P("41 块一台") == [(41.0, "CNY", None)] and P("3000 块的话每块 4.2 美元") == [(4.2, "USD", 3000)]
    assert P("关于您这 5000 块折叠椅的需求") == []
    assert P("您要的 3000 块，单价 4.2 欧元") == [(4.2, "EUR", 3000)]
    assert P("最低起订量为1000块。") == [] and Q("最低起订1500块") == 1500 and Q("满 2000 块起订") == 2000


def test_a_roll_can_be_the_thing_itself():
    from sqc.clauses import pack_sizes, read_prices
    from test_clauses import R
    text = "您要的 3000 卷，每十二卷 284.40 RMB"
    p = read_prices("每十二卷 284.40 RMB", R, pack_sizes(text, 3000), True)[0]
    assert round(p["amount"] / p["per"], 2) == 23.7
    assert read_prices("每十二卷 284.40 RMB", R, pack_sizes("每十二卷 284.40 RMB", 3000), True)[0]["missing"] == "pack_size"


def test_reach_next_to_chinese():
    assert K("我们持有REACH证书")[0] == ["REACH"] and K("已通过REACH认证")[0] == ["REACH"] and K("the goods reach you soon") is None


def test_more_voices():
    assert P("美金价 2.33，到墨尔本港 CIF 哈") == [(2.33, "USD", None)] and P("HK$17.8/個") == [(17.8, "HKD", None)]
    assert [x[0] for x in P("$11,750 for the lot of 5,000, so $2.35 a chair")] == [2.35]
    assert Y("付款三七，见提单") == (30, 0) and Y("30% 訂金 + 70% 出貨前") == (30, 0)
    assert read_days("大概四个礼拜") == 28 and read_days("交貨期 30 日") == 30
    assert K("FDA 没做过，要做的话另外送检")[1] == ["FDA"] and K("fda cert yes")[0] == ["FDA"] and K("ce certified")[0] == ["CE"] and K("once the goods are ready") is None
    assert L("delivered to your door in Hamburg, that's DDP, GST and duty on us") == ("DDP", "Hamburg", True)
    assert L("到汉堡港 CIF 哈，运费保险都含了") == ("CIF", "Hamburg", False)


def test_abbreviated_minimum():
    from sqc.readers import read_by_rules
    from test_clauses import R
    text = "Terms: FOB Mundra\nMin. Qty: 10,000 pcs\nWe won't run fewer than 2,500 of the red ones."
    assert Q(read_by_rules({"id": "1"}, text, R)["quotes"]["moq"][0]) == 10000


def test_third_batch_of_voices():
    assert [(x[0]) for x in P("The price for 12 units (1 dozen) is 40.80 euros.")] == [3.4]
    assert P("单价：32.34元/块（因之前的报价有误，正确价格应为29.40元/块）") == [(29.4, "CNY", None)]
    assert P("Unit Price: 2.50 Euros (This unit price was a mistake and should now be stated as 2.27 Euros)") == [(2.27, "EUR", None)]
    assert P("USD 4.35 is the correct price, USD 0.20 more than before")[0][0] == 4.35 and P("USD 4.35 is correct") == [(4.35, "USD", None)]
    assert read_months("12mo warranty") == 12 and read_days("with a 30-day lead time") == 30
    assert Q("最小订单量为2000块") == 2000 and Q("we only ship in lots of 1000 or more") == 1000 and Q("最低订购数量：800块") == 800
    assert Y("在预付款之后，您需要在发货前支付剩余款项") is None and Y("payment before shipment") == (100, 0)
