"""考试的人另外故意改坏 40 处，原来的测试漏掉了几处；这里把漏掉的补上。算例和 test_cost.py 相同，都能用笔算。"""
import pytest

from sqc.cost import landed_cost
from sqc.judge import judge
from tests.test_cost import REQ, T, cost
from tests.test_judge import REQ as JREQ
from tests.test_judge import T as JT
from tests.test_judge import run


def test_fca_at_an_inland_factory_adds_the_road_to_the_port():
    """FCA 东莞：卖家只办出口报关，从东莞到港口归买家。1000+14+10+40+3 = 1067；关税 53.35；税 100.8315；再加 18+90+12。"""
    assert cost("FCA", "Dongguan")["total"] == pytest.approx(1341.18, abs=0.011)
    # FCA 深圳（港口）：少 14。1053；52.65；99.5085；120
    assert cost("FCA", "Shenzhen")["total"] == pytest.approx(1325.16, abs=0.011)


def test_carriage_paid_to_the_door_has_no_port_and_road_cost():
    """CIP 送到仓库门口：只剩进口报关 90、关税 50、税 94.5。只到汉堡港，还要加卸货 18 和到仓库 12。"""
    assert cost("CIP", "Hamburg", at_door=True)["total"] == pytest.approx(1234.5, abs=0.011)
    assert cost("CIP", "Hamburg", at_door=False)["total"] == pytest.approx(1264.5, abs=0.011)


def test_the_customs_value_follows_the_country():
    """同一份 FOB 报价：按到岸价算关税是 1043 的 5%，按离岸价算（美国这样）是 1000 的 5%。"""
    q = {"unit_price": 10, "currency": "USD", "trade_term": "FOB", "named_place": "Shenzhen"}
    duty = lambda t: next(x["total"] for x in landed_cost(q, REQ, t)["lines"] if x["leg"] == "duty")
    assert duty(T) == pytest.approx(52.15) and duty({**T, "customs_value": {"default": "CIF", "DE": "FOB"}}) == pytest.approx(50)


def test_a_local_supplier_at_factory_gate_still_needs_a_truck():
    r = cost("EXW", "Berlin")
    assert [x["leg"] for x in r["lines"]] == ["goods", "dest_inland", "local_tax"] and r["total"] == pytest.approx(1000 + 12 + 90)


def test_exactly_the_credit_days_we_ask_for_is_enough():
    req = {**JREQ, "rules": {"min_credit_days": 30}}
    assert run({"payment": "Payment net 30 days"}, req=req)[0]["verdict"] == "comparable"
    assert run({"payment": "Payment net 15 days"}, req=req)[0]["verdict"] == "does_not_meet"


def test_price_limit_works_in_the_right_direction():
    cheap, _ = run(req={**JREQ, "rules": {"max_landed_cost": 100}})
    dear, _ = run(req={**JREQ, "rules": {"max_landed_cost": 1}})
    assert cheap["verdict"] == "comparable" and [x["rule"] for x in dear["reasons"]] == ["price_limit"]


def test_a_hole_in_our_own_table_is_not_comparable():
    """供应商写全了，是我们自己的汇率表缺一格：不能说可以比，也不能怪供应商漏写。"""
    r, _ = run()
    built = {"status": "live", "history": [], "alive": ["m"], "fields": {}}
    short = {**JT, "fx_to_usd": {"USD": 1.0}}
    f = r["fields"]
    built["fields"] = {"price": {"value": [{"min_qty": None, "each": 40.0, "currency": "CNY", "missing": None, "per_word": "", "quote": "40 元", "how": "", "note": ""}], "quote": "40 元", "mail_id": "m"},
                       "term": {"value": {"code": "FOB", "place": "Shenzhen", "at_door": False}, "quote": "FOB Shenzhen", "mail_id": "m"},
                       "moq": f["moq"], "lead_time": f["lead_time_days"], "payment": f["payment"], "warranty": f["warranty_months"], "certificates": f["certificates"]}
    got = judge(built, JREQ, short, [("m", "")], "CN")
    assert got["verdict"] == "cannot_compare_yet" and got["gaps"] and got["missing"] == [] and got["landed_cost"] is None


TERMS = " FOB Shenzhen. MOQ 1,000 pcs. Lead time 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates."


def folder(tmp_path, bodies, req=JREQ):
    """bodies：[(发件人, 日期, 标题, 正文)]，写成一个能直接跑的文件夹。"""
    import json
    (tmp_path / "request.json").write_text(json.dumps({**req, "product_keywords": ["desk lamp", "台灯"]}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "mails.json").write_text(json.dumps([{"id": f"m{i}", "from": who, "fromEmail": f"{who.lower()}@{who.lower()}.example", "to": "buyer@buyer.example", "subject": s, "body": b, "fullDate": d}
                                                     for i, (who, d, s, b) in enumerate(bodies)], ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_going_back_to_the_offer_of_a_given_day(tmp_path):
    from sqc.pipeline import run as run_folder
    mails = [("Amy", "2026-11-02 09:00", "Desk lamp", "Desk lamp USD 6.10 per piece." + TERMS), ("Amy", "2026-11-05 09:00", "Desk lamp", "Revised price for the desk lamp: USD 5.90 per piece."),
             ("Amy", "2026-11-07 09:00", "Desk lamp", "Revised price for the desk lamp: USD 5.70 per piece."),
             ("Amy", "2026-11-08 09:00", "Desk lamp", "Revised price for the desk lamp: USD 5.50 per piece."),
             ("Amy", "2026-11-10 09:00", "Desk lamp", "Please disregard our new price. The earlier offer dated 5 November 2026 still applies.")]
    c = run_folder(folder(tmp_path, mails), "rules")["companies"][0]
    assert c["fields"]["unit_price"]["value"] == 5.9


def test_a_big_mailbox_leaves_out_a_quotation_that_names_no_product(tmp_path):
    from sqc.pipeline import run as run_folder
    news = [("News", f"2026-10-{1 + i % 28:02d} 08:00", "Weekly news", "Unsubscribe here. Nothing to buy.") for i in range(85)]
    mails = news + [("Amy", "2026-11-02 09:00", "Desk lamp", "Desk lamp USD 6.10 per piece." + TERMS), ("Bob", "2026-11-03 09:00", "Quotation", "USD 2.10 per piece." + TERMS)]
    res = run_folder(folder(tmp_path, mails), "rules")
    assert [c["senders"] for c in res["companies"]] == [["amy@amy.example"]] and list(res["mailbox"]["other_products"]) == ["m86"]


def test_the_follow_up_uses_the_suppliers_language_and_only_goes_to_open_offers(tmp_path):
    from sqc.pipeline import run as run_folder
    mails = [("Chen", "2026-11-02 09:00", "台灯报价", "台灯单价 6.35，FOB 深圳。起订量 1000 台，交期 35 天，定金 30%，尾款发货前付。质保两年，CE、RoHS 证书都有。"),
             ("Amy", "2026-11-02 10:00", "Desk lamp", "Desk lamp USD 6.10 per piece." + TERMS.replace("FOB Shenzhen", "FOB")),
             ("Bob", "2026-11-02 11:00", "Desk lamp", "Desk lamp USD 6.10 per piece." + TERMS.replace("FOB Shenzhen", "FOB").replace("1,000", "9,000"))]
    got = {c["senders"][0][:3]: c for c in run_folder(folder(tmp_path, mails), "rules")["companies"]}
    assert got["che"]["follow_up"]["language"] == "zh" and "什么币种" in got["che"]["follow_up"]["body"]
    assert got["amy"]["follow_up"]["language"] == "en" and "port of loading" in got["amy"]["follow_up"]["body"]
    assert got["bob"]["verdict"] == "does_not_meet" and got["bob"]["missing"] == ["named_place"] and got["bob"]["follow_up"] is None
