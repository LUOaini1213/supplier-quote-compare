"""三种结论，以及“缺条款就不给价格”。"""
import json

import pytest

from sqc import ask
from sqc.cost import load_tables
from sqc.judge import judge, must_state
from sqc.readers import SCHEMA, clean_find, read_by_model
from sqc.timeline import build, read_fields

T = load_tables()
REQ = {"product": "desk lamp", "quantity": 3000, "unit": "pcs", "destination": {"place": "Hamburg"}, "today": "2026-11-20", "volume_m3_per_unit": 0.006, "duty_percent": 3.7,
       "report_currency": "USD", "rules": {"max_lead_days": 40, "max_deposit_percent": 40, "min_warranty_months": 12, "required_certificates": ["CE", "RoHS"]}}
GOOD = {"price_lines": ["USD 6.35 per piece"], "trade_term": "FOB Shenzhen", "moq": "MOQ 1,000 pcs", "lead_time": "35 days", "payment": "30% deposit, 70% before shipment",
        "warranty": "2 years warranty", "certificates": "CE and RoHS certificates", "valid_until": "", "extra_costs": [], "company": "", "status": "", "product": "desk lamp"}


class Fake:
    """假的大模型：直接交出写好的回答。"""
    def __init__(self, answer):
        self.answer = answer

    def json(self, prompt, schema):
        assert schema is SCHEMA
        return self.answer


def run(change=None, body=None, req=REQ, invent=None):
    a = {**GOOD, **(change or {})}
    text = body if body is not None else ". ".join(x for v in a.values() for x in (v if isinstance(v, list) else [v]) if x)
    m = {"id": "m", "from": "Amy", "email": "a@x.example", "subject": "desk lamp", "date": "2026-11-10 09:00", "body": text}
    r = read_by_model(m, text, req, Fake({**a, **(invent or {})}))
    b = build([{"mail": m, "reading": r, "text": text, "sender_key": "x", "fields": read_fields(r, m, text, req, T, "CN")}], req)
    return judge(b, req, T, [("m", text)], "CN"), r


def test_complete_offer_is_comparable():
    r, _ = run()
    assert r["verdict"] == "comparable" and r["missing"] == [] and r["landed_cost"]["per_unit"] > 6.35


@pytest.mark.parametrize("change,missing", [
    ({"price_lines": ["6.35 per piece"]}, "currency"), ({"trade_term": "FOB"}, "named_place"), ({"trade_term": ""}, "trade_term"), ({"moq": ""}, "moq"),
    ({"lead_time": ""}, "lead_time"), ({"payment": ""}, "payment"), ({"warranty": ""}, "warranty"), ({"certificates": ""}, "certificates"),
    ({"price_lines": ["USD 120 per carton"]}, "pack_size"), ({"price_lines": []}, "unit_price"), ({"trade_term": "CIF Shenzhen"}, "named_place"), ({"payment": "T/T"}, "payment"),
    ({"certificates": "CE certificate"}, "certificates")])      # 只提了 CE，没提 RoHS：不当成没有，去问
def test_one_gap_means_no_price(change, missing):
    r, _ = run(change)
    assert missing in r["missing"] and r["landed_cost"] is None and r["verdict"] == "cannot_compare_yet"


@pytest.mark.parametrize("change,rule", [
    ({"moq": "MOQ 5,000 pcs"}, "moq"), ({"lead_time": "60 days"}, "lead_time"), ({"payment": "50% deposit, 50% before shipment"}, "payment"), ({"warranty": "6 months warranty"}, "warranty"),
    ({"certificates": "CE yes, RoHS pending"}, "certificates"), ({"certificates": "CE certificate, no RoHS report"}, "certificates"), ({"valid_until": "valid until 10 November 2026"}, "quote_valid")])
def test_a_broken_rule_is_named_with_its_sentence(change, rule):
    r, _ = run(change)
    assert r["verdict"] == "does_not_meet" and [x["rule"] for x in r["reasons"]] == [rule] and r["reasons"][0]["quote"]


def test_broken_rule_and_gap_gives_no_price():
    r, _ = run({"moq": "MOQ 5,000 pcs", "price_lines": ["6.35 per piece"]})
    assert r["verdict"] == "does_not_meet" and r["missing"] == ["currency"] and r["landed_cost"] is None


def test_exact_limits_pass():
    r, _ = run({"moq": "MOQ 3,000 pcs", "lead_time": "40 days", "payment": "40% deposit, 60% before shipment", "warranty": "12 months warranty"})
    assert r["verdict"] == "comparable"


def test_invented_words_are_dropped():
    """大模型写了邮件里没有的话：丢掉，按没写处理。"""
    body = "desk lamp. USD 6.35 per piece. FOB. MOQ 1,000 pcs. 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates"
    r, reading = run(body=body, invent={"trade_term": "FOB Shenzhen"})
    assert {"field": "trade_term", "text": "FOB Shenzhen"} in reading["dropped"]
    assert r["landed_cost"] is None and "named_place" in r["missing"]


def test_dollar_sign_alone():
    m = {"id": "m", "from": "S", "email": "s@x.example", "subject": "desk lamp", "date": "2026-11-10 09:00", "body": ""}
    text = "$6.35 per piece"
    fields = lambda country: read_fields(read_by_model(m, text, REQ, Fake({**GOOD, "price_lines": [text]})), m, text, REQ, T, country)["price"]["value"][0]["currency"]
    assert fields("CN") == "USD" and fields("SG") is None and fields("AU") is None
    text = "$6.35 per piece\nAll prices are quoted in US dollars."
    assert read_fields(read_by_model(m, text, REQ, Fake({**GOOD, "price_lines": ["$6.35 per piece"]})), m, text, REQ, T, "SG")["price"]["value"][0]["currency"] == "USD"


def test_quotes_are_found_despite_spacing_but_not_despite_changes():
    text = "单价：７.８５ 美元/张（FOB）\nMOQ  1,000 pcs"
    assert clean_find("单价: 7.85美元/张(FOB)", text) == "单价：７.８５ 美元/张（FOB）"
    assert clean_find("MOQ 1,000 pcs", text) == "MOQ  1,000 pcs"
    assert clean_find("MOQ 1000 pcs", text) is None and clean_find("", text) is None


def test_a_quote_must_be_whole_words_and_whole_numbers():
    text = "With reference to your enquiry: ready in 130 days, USD 14.20. CE, 30 days credit"
    assert clean_find("CE", text) == "CE" and text.index("CE, 30") > 0
    assert clean_find("ce", "With reference to your enquiry") is None
    assert clean_find("30 days", "ready in 130 days") is None and clean_find("4.20", "USD 14.20") is None and clean_find("14", "USD 14.20") is None
    assert clean_find("30 days", text) == "30 days" and clean_find("起订500", "起订500只") == "起订500"


def test_specs():
    req = {**REQ, "rules": {"specs": [{"name": "finish", "accept": ["matte black"], "reject": ["glossy"], "words": ["finish", "painted"]}]}, "must_state": ["unit_price", "currency", "trade_term"]}
    base = "desk lamp. USD 6.35 per piece. FOB Shenzhen. "
    keep = {k: "" for k in ("moq", "lead_time", "payment", "warranty", "certificates")}
    for extra, verdict in (("Finish: black, matte.", "comparable"), ("Finish: silver painted.", "does_not_meet"), ("Glossy black.", "does_not_meet"), ("", "cannot_compare_yet")):
        assert run(keep, body=base + extra, req=req)[0]["verdict"] == verdict, extra


def test_either_certificate_and_a_dated_version():
    either = {**REQ, "rules": {"required_certificates": ["CE|UL"]}}
    assert run({"certificates": "UL listed"}, req=either)[0]["verdict"] == "comparable"
    dated = {**REQ, "rules": {"required_certificates": ["ISO 9001:2015"]}}
    for words, want in (("ISO 9001:2015 certified", "comparable"), ("ISO 9001:2008 certified", "does_not_meet"), ("ISO 9001 certified", "cannot_compare_yet")):
        assert run({"certificates": words}, req=dated)[0]["verdict"] == want, words


def test_buyer_can_choose_what_must_be_stated():
    assert "warranty" in must_state(REQ) and "warranty" not in must_state({**REQ, "rules": {}})
    r, _ = run({"trade_term": "FOB", "payment": ""}, req={**REQ, "must_state": ["unit_price", "currency", "trade_term"], "rules": {}})
    assert r["missing"] == [] and "payment" in r["not_stated"]


def test_follow_up_asks_exactly_what_is_missing():
    r, _ = run({"price_lines": ["6.35 per piece"], "trade_term": "FOB", "warranty": ""})
    en = ask.draft(r, REQ, "X", "Amy", "en", "2026-11-10")
    assert r["missing"] == ["currency", "named_place", "warranty"]
    assert "currency" in en["body"] and "port of loading" in en["body"] and "at least 12 months" in en["body"] and "3 points" in en["subject"]
    zh = ask.draft(r, REQ, "X", "陈小姐", "zh", "2026-11-10")
    assert "什么币种" in zh["body"] and "哪个港口装船" in zh["body"] and "1. " in zh["body"] and "4. " not in zh["body"]
    assert ask.draft(run()[0], REQ, "X", "Amy", "en", "2026-11-10") is None
    json.dumps(en)


def test_the_order_quantity_is_not_the_minimum_order():
    """大模型把购买数量抄成了起订量：旁边没有“起订”这类字，不收。"""
    body = "台灯 3000 台我这边做 41 块一台，EXW，工厂在中山。25 天能好。定金 30%，尾款出货前给。保修一年。CE 和 RoHS 都有。"
    a = {**GOOD, "price_lines": ["41 块一台"], "trade_term": "EXW", "moq": "3000 台", "lead_time": "25 天能好", "payment": "定金 30%，尾款出货前给", "warranty": "保修一年", "certificates": "CE 和 RoHS 都有"}
    r, reading = run(a, body=body)
    assert "moq" in r["missing"] and r["landed_cost"] is None and any(d["field"] == "moq" for d in reading["dropped"])
    r, reading = run(a, body=body + "1000 台起订。")
    assert r["fields"]["moq"]["value"] == 1000 and reading["filled"] == ["moq"]


def test_credit_days_are_not_the_lead_time():
    body = "Desk lamp USD 6.35 per piece. FOB Shenzhen. MOQ 1,000 pcs. Payment net 30 days. 2 years warranty. CE and RoHS certificates."
    r, _ = run({"lead_time": "30 days", "payment": "net 30 days"}, body=body)
    assert "lead_time" in r["missing"] and r["fields"]["payment"]["value"]["credit_days"] == 30


def test_label_on_the_line_above():
    body = "Desk lamp USD 6.35 per piece. FOB Shenzhen.\nMinimum order quantity\n1,000 pcs\nLead time: 35 days\nPayment: 30% deposit, 70% before shipment\nWarranty: 2 years\nCE and RoHS certificates"
    r, _ = run({"moq": "1,000 pcs", "warranty": "2 years"}, body=body)
    assert r["fields"]["moq"]["value"] == 1000 and r["fields"]["warranty_months"]["value"] == 24 and r["missing"] == []


def test_wrong_place_after_the_term_gets_the_right_question():
    r, _ = run({"trade_term": "CIF Shenzhen"})
    assert "Shenzhen is where the goods are loaded" in ask.draft(r, REQ, "X", "Amy", "en", "2026-11-10")["body"]
    assert "深圳 是装货的地方" in ask.draft(r, REQ, "X", "Amy", "zh", "2026-11-10")["body"]
    r, _ = run({"trade_term": "CIF Rotterdam"})
    assert "What is your price to Hamburg?" in ask.draft(r, REQ, "X", "Amy", "en", "2026-11-10")["body"]


def test_a_bare_price_is_judged_by_the_words_around_it():
    """大模型只抄了一个价，前后的话说明它不是这次的单价。"""
    rest = " FOB Shenzhen. MOQ 1,000 pcs. 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates"
    for body in ("Desk lamp. Last year a similar lamp was USD 6.10, I will confirm the new price tomorrow.", "台灯，去年这款是 USD 6.10，新价明天给您。", "Desk lamp samples cost USD 6.10 each.", "Desk lamps, total USD 6.10 for all."):
        r, _ = run({"price_lines": ["USD 6.10"]}, body=body + rest)
        assert r["landed_cost"] is None and "unit_price" in r["missing"], body
    r, _ = run({"price_lines": ["USD 6.60", "USD 6.35"]}, body="Desk lamp USD 6.60 作废，现在是 USD 6.35." + rest)
    assert r["fields"]["unit_price"]["value"] == 6.35
    r, _ = run({"price_lines": ["unit price was 6.60 USD", "it's 6.35 USD now"]}, body="Desk lamp unit price was 6.60 USD, oops! it's 6.35 USD now." + rest)
    assert r["fields"]["unit_price"]["value"] == 6.35


def test_short_quotes_are_read_with_their_sentence():
    rest = " Desk lamp USD 6.35 per piece. MOQ 1,000 pcs. 35 days. 30% deposit, 70% before shipment. 2 years warranty."
    r, _ = run({"certificates": "CE"}, body="FOB Shenzhen. If you need CE and RoHS please tell us, we can ask the lab." + rest)
    assert "certificates" in r["missing"] and r["landed_cost"] is None
    r, _ = run({"trade_term": "FOB"}, body="We can do FOB or CIF, as you like. CE and RoHS certificates." + rest)
    assert "trade_term" in r["missing"] and r["landed_cost"] is None


def test_bold_marks_and_small_rewordings():
    assert clean_find("Unit Price: 3.63 Euros", "- **Unit Price:** 3.63 Euros per board") == "Unit Price:** 3.63 Euros"
    rest = " FOB Shenzhen. MOQ 1,000 pcs. 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates"
    r, reading = run({"price_lines": ["每台6.35美元"]}, body="台灯报价 6.60 美元有误，实际单价应该是6.35美元。" + rest)
    assert r["fields"]["unit_price"]["value"] == 6.35 and "实际单价" in r["fields"]["unit_price"]["quote"]
    r, _ = run({"price_lines": ["每台6.45美元"]}, body="台灯实际单价应该是6.35美元。" + rest)
    assert "unit_price" in r["missing"]                # 数字不在邮件里，就是编的


def test_a_bare_number_is_read_with_its_sentence():
    rest = " FOB Shenzhen. MOQ 1,000 pcs. 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates"
    r, _ = run({"price_lines": ["76.20"]}, body="The price per dozen lamps is USD 76.20, desk lamp model A." + rest)
    assert r["fields"]["unit_price"]["value"] == 6.35 and r["fields"]["currency"]["value"] == "USD"
    r, _ = run({"price_lines": ["76.20"]}, body="The price per dozen lamps is 76.20, desk lamp model A." + rest)
    assert r["fields"]["unit_price"]["value"] == 6.35 and r["missing"] == ["currency"]


def test_very_long_mails_are_shortened_for_the_model_only():
    from sqc.readers import prompt_for, shorten
    body = "\n".join(["Desk lamp USD 6.35 per piece."] + [f"Line {i} about our factory history and values." for i in range(900)] + ["FOB Shenzhen, MOQ 1,000 pcs."])
    short = shorten(body)
    assert short.startswith("Desk lamp USD 6.35") and short.endswith("MOQ 1,000 pcs.") and len(short) < 12000 and "[...]" in short
    assert shorten("a short mail") == "a short mail"
    assert "The buyer wants: desk lamp" in prompt_for({"subject": "x"}, body, REQ)
