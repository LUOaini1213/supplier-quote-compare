"""几封信叠在一起：改价、补充、撤回、退回原报价。"""
import json

from sqc.cost import load_tables
from sqc.judge import flat_fields, judge
from sqc.mailbox import own_text
from sqc.readers import read_by_rules
from sqc.timeline import build, read_fields

T = load_tables()
REQ = {"product": "camping chair", "quantity": 1000, "unit": "pcs", "destination": {"place": "Singapore"}, "today": "2026-11-20", "volume_m3_per_unit": 0.02,
       "report_currency": "USD", "rules": {"max_lead_days": 45}}
FIRST = "Camping chair USD 8.60 per piece, CIF Singapore. MOQ 500 pcs. Lead time 30 days. Payment 30% deposit, 70% before shipment."


def after(*mails, req=REQ, sender="a.example"):
    items = []
    for i, body in enumerate(mails):
        sender_, body = body if isinstance(body, tuple) else (sender, body)
        m = {"id": f"m{i}", "from": "Amy", "email": f"amy@{sender_}", "subject": "chairs", "date": f"2026-11-1{i} 09:00", "body": body}
        text = own_text(m)
        r = read_by_rules(m, text, req)
        items.append({"mail": m, "reading": r, "text": text, "sender_key": sender_, "fields": read_fields(r, m, text, req, T, "CN")})
    b = build(items, req)
    return b, judge(b, req, T, [(it["mail"]["id"], it["text"]) for it in items], "CN")


def price(res):
    return res["fields"]["unit_price"]["value"]


def test_first_offer():
    _, r = after(FIRST)
    assert r["verdict"] == "comparable" and price(r) == 8.6


def test_a_correction_keeps_the_other_terms():
    _, r = after(FIRST, "Sorry, a typo. The price is 8.06, not 8.60. Everything else stays the same.")
    assert price(r) == 8.06 and r["fields"]["currency"]["value"] == "USD" and r["fields"]["moq"]["value"] == 500 and r["verdict"] == "comparable"
    assert r["fields"]["unit_price"]["mail_id"] == "m1" and r["fields"]["moq"]["mail_id"] == "m0"


def test_a_later_mail_fills_a_gap():
    a = "Camping chair USD 8.60 per piece, FOB. MOQ 500 pcs. Lead time 30 days. Payment 30% deposit, 70% before shipment."
    _, r = after(a)
    assert r["missing"] == ["named_place"] and r["landed_cost"] is None
    _, r = after(a, "Forgot to say, it is FOB Ningbo.")
    assert r["missing"] == [] and r["fields"]["named_place"]["value"] == "Ningbo" and r["landed_cost"]


def test_withdrawn():
    _, r = after(FIRST, "We must withdraw our quotation, the mill has stopped.")
    assert r["verdict"] == "does_not_meet" and r["reasons"][0]["rule"] == "withdrawn" and r["landed_cost"] is None
    _, r = after("折叠椅 8.60 美元/张，CIF 新加坡，起订 500 张，交期 30 天，30% 定金", "不好意思，之前的报价作废，我们不做了。")
    assert r["reasons"][0]["rule"] == "withdrawn"


def test_withdrawn_then_offered_again():
    _, r = after(FIRST, "We must withdraw our quotation.", "New offer: USD 9.10 per piece, FOB Ningbo, MOQ 600 pcs, lead time 40 days, 30% deposit.")
    assert r["verdict"] == "comparable" and price(r) == 9.1 and r["fields"]["moq"]["value"] == 600


def test_void_and_replaced_does_not_inherit():
    _, r = after(FIRST, "Please disregard our earlier offer. New price USD 7.90 per piece, FOB Ningbo, MOQ 900 pcs.")
    assert price(r) == 7.9 and "lead_time" in r["missing"] and "payment" in r["missing"] and r["landed_cost"] is None


def test_back_to_the_original():
    _, r = after(FIRST, "Revised price USD 7.50 per piece.", "Please ignore the revised price. Our original quotation stands.")
    assert price(r) == 8.6
    _, r = after(FIRST, "调价：8.1 美元/张", "那个新价算错了，还是按原来的报价。")
    assert price(r) == 8.6


def test_ways_to_take_back_a_revision():
    revised = "Improved offer: USD 7.50 per piece, other terms unchanged."
    for words in ("Please scrap our improved sheet; our original quotation stands.", "We have to retract the revised price, sorry for the confusion.",
                  "The improved figures are withdrawn. Please work from our quotation dated 10 November.", "Please disregard the revised figures of yesterday and proceed on our quotation of 10 November 2026.",
                  "改后的报价作废，按之前的报价为准。", "请忽略更新后的那封报价，不好意思。", "新价算错了，还是按原来的报价。"):
        _, r = after(FIRST, revised, words)
        assert price(r) == 8.6 and r["verdict"] == "comparable", words
    _, r = after(FIRST, "We have to withdraw our latest offer.")
    assert r["reasons"][0]["rule"] == "withdrawn"
    _, r = after(FIRST, revised, "Those numbers are withdrawn, use the terms below. USD 7.90 per piece, FOB Ningbo, MOQ 800 pcs, lead time 33 days, 30% deposit.")
    assert price(r) == 7.9 and r["fields"]["moq"]["value"] == 800


def test_percent_change():
    _, r = after(FIRST, "Good news, we can reduce the price by 5%. Other terms unchanged.")
    assert price(r) == 8.17


def test_another_sender_of_the_same_company_starts_again():
    _, r = after(FIRST, ("b.example", "Camping chair USD 9.05 per piece CIF Singapore. MOQ 300 pcs. 35 days after deposit."))
    assert price(r) == 9.05 and r["missing"] == ["payment"]


def test_price_steps():
    body = "1,000-1,999 pcs USD 8.35\n2,000 pcs and up USD 7.95\n500-999 pcs USD 8.90\nFOB Ningbo. Lead time 30 days. 30% deposit."
    for qty, want in ((500, 8.9), (999, 8.9), (1000, 8.35), (1999, 8.35), (2000, 7.95), (9000, 7.95)):
        _, r = after(body, req={**REQ, "quantity": qty})
        assert price(r) == want
    _, r = after(body, req={**REQ, "quantity": 400})
    assert r["reasons"][0]["rule"] == "moq" and r["fields"]["moq"]["value"] == 500


def test_quoted_history_is_not_read():
    _, r = after(FIRST, "Any news on my offer?\n\n> Camping chair USD 1.00 per piece, FOB Ningbo")
    assert price(r) == 8.6


def test_facts_keep_their_sentence():
    b, r = after(FIRST)
    json.dumps(b)
    for k in ("unit_price", "currency", "trade_term", "moq", "lead_time_days", "payment"):
        assert r["fields"][k]["quote"] in FIRST
    assert flat_fields(b["fields"], REQ)["payment"]["value"]["deposit_percent"] == 30


def one(body, qty=3000):
    return after(body, req={**REQ, "quantity": qty})[1]


REST = " MOQ 500 pcs. Lead time 30 days. Payment 30% deposit, 70% before shipment."


def test_two_prices_in_one_mail():
    assert price(one("折叠椅 4.50 美元/张，FOB 宁波。\nPS：刚跟老板申请，单价可以做到 4.20 美元，上面的 4.50 美元作废。" + REST)) == 4.2
    assert price(one("Camping chair USD 4.50 per piece FOB Ningbo.\nPS: my boss agreed to a special price of USD 4.20 per piece." + REST)) == 4.2
    assert price(one("1000-2999 pcs USD 4.50\n3000 pcs and up USD 4.30\nFOB Ningbo. For 3000 pcs we can now do USD 4.20." + REST)) == 4.2


def test_steps_written_as_below_and_above():
    body = "5000 张以下 4.50 美元，5000 张以上 4.20 美元，FOB 宁波。交期 30 天，30% 定金。"
    r = one(body)
    assert price(r) == 4.5 and r["missing"] == ["moq"]
    assert price(one(body, 5000)) == 4.2


def test_void_price_with_a_new_one_is_not_a_withdrawal():
    _, r = after(FIRST, "刚才 8.60 美元的价格作废，新价 8.20 美元一张。")
    assert price(r) == 8.2 and r["fields"]["moq"]["value"] == 500 and r["verdict"] == "comparable"
    _, r = after(FIRST, "We withdraw our offer of USD 8.60 per piece.")
    assert r["reasons"][0]["rule"] == "withdrawn"


def test_the_old_expiry_date_does_not_follow_a_new_price():
    _, r = after(FIRST + " Valid until 11 November 2026.", "Our new price is USD 8.30 per piece. Other terms unchanged.")
    assert r["verdict"] == "comparable" and price(r) == 8.3
    _, r = after(FIRST + " Valid until 11 November 2026.")
    assert r["reasons"][0]["rule"] == "quote_valid"


def test_the_port_may_stand_next_to_a_second_mention_of_the_term():
    r = one("Our FOB price is USD 4.20 per piece.\nMOQ 500 pcs. Lead time 30 days.\nTerms: FOB Ningbo, 30% deposit, 70% before shipment.")
    assert r["fields"]["named_place"]["value"] == "Ningbo" and r["missing"] == []
