"""从约 300 封里挑报价邮件。"""
import json
import pathlib

from sqc.mailbox import load_mails, other_product, own_text, pick
from sqc.pipeline import load_request

BOX = pathlib.Path(__file__).resolve().parent.parent / "data" / "dev" / "mailbox"


def test_no_quotation_is_lost_and_little_else_gets_in():
    mails, req = load_mails(BOX), load_request(BOX)
    want = set(json.loads((BOX / "truth.json").read_text(encoding="utf-8"))["quotation_mails"])
    got = {i for i, (ok, _) in pick(mails, req).items() if ok}
    assert len(mails) == 300 and want <= got and len(got - want) <= 2


def test_order_and_ids():
    mails = load_mails(BOX)
    assert [m["date"] for m in mails] == sorted(m["date"] for m in mails) and len({m["id"] for m in mails}) == 300


def m(i, sender, subject, body, date="2026-11-10 09:00"):
    return {"id": i, "from": "x", "email": sender, "to": "me@buyer.example", "subject": subject, "body": body, "date": date}


REQ = {"product": "LED desk lamp", "product_keywords": ["desk lamp", "台灯"], "quantity": 100}
QUOTE = "Desk lamp USD 6 per piece, FOB Ningbo, MOQ 100 pcs, lead time 30 days, 30% deposit."


def test_follow_ups_come_along():
    box = [m("1", "amy@lamp.example", "Quote", QUOTE), m("2", "amy@lamp.example", "Re: Quote", "We must withdraw our offer, sorry."), m("3", "boss@lamp.example", "price", "New price USD 5.80."),
           m("4", "zoe@other.example", "lunch", "See you on Friday")]
    assert [i for i, (ok, _) in pick(box, REQ).items() if ok] == ["1", "2", "3"]


def test_own_mails_and_adverts_stay_out():
    box = [m("1", "colleague@buyer.example", "RFQ", "Please quote desk lamp, MOQ, lead time, FOB port, price USD"), m("2", "news@shop.example", "Desk lamp sale", "Only $49! Unsubscribe here.")]
    assert not any(ok for ok, _ in pick(box, REQ).values())


def test_quoted_history_and_forwards():
    assert own_text(m("1", "a@b.example", "Re: x", "Price is 5\n\nOn 3 May 2026, Bo <bo@c.example> wrote:\n> Price is 4")) == "Price is 5"
    assert "Price is 4" in own_text(m("1", "a@b.example", "Fwd: x", "FYI\n> Price is 4"))
    assert own_text(m("1", "a@b.example", "回复", "好的\n-----原始邮件-----\n单价 4 元")) == "好的"


def test_other_product():
    mail = m("1", "a@b.example", "Offer", "")
    assert other_product(mail, "Bolts USD 1 per piece", "Bolts", REQ) == "Bolts"
    assert other_product(mail, "Model GY-20, the desk lamp", "GY-20", REQ) is None
    assert other_product(mail, "New price USD 5.80, the rest as before", None, REQ) is None
    assert other_product(mail, "USD 6 per piece, FOB Ningbo, MOQ 100, 30 days, 30% deposit", None, REQ) == "没写是什么东西"
    assert other_product(m("1", "a@b.example", "Quotation KW lamps", ""), "Model K3, dimmable, USD 6.60", "Model K3", REQ) is None
    assert other_product(mail, "M12x80 USD 0.1", "M12x80", REQ) == "M12x80"
    assert other_product(mail, "Floor lamp USD 6 per piece", "Floor lamp", REQ) == "Floor lamp"
    assert other_product(mail, "The lamp costs USD 6", "The lamp", REQ) is None and other_product(mail, "LED lamp, LL-20", "LED lamp", REQ) is None


def test_a_short_chat_offer_is_still_picked():
    assert pick([m("1", "li@x.example", "台灯", "台灯 52 块一台，要的话跟我说")], REQ)["1"][0]


def test_buyer_on_a_public_mail_domain():
    box = [{**m("1", "li@example.com", "Quote", QUOTE), "to": "buyer@example.com"}]
    assert pick(box, REQ)["1"][0]


def test_follow_ups_come_along_in_a_big_mailbox_too():
    noise = [m(f"n{i}", f"team{i}@office.example", "minutes", "See the notes from Monday.") for i in range(100)]
    box = noise + [m("1", "amy@lamp.example", "Quote", QUOTE), m("2", "amy@lamp.example", "Re: Quote", "We must withdraw our offer, sorry."), m("3", "boss@lamp.example", "price", "New price USD 5.80."),
                   m("4", "zoe@other.example", "Re: bolts", "We must withdraw our offer, sorry.")]
    assert [i for i, (ok, _) in pick(box, REQ).items() if ok] == ["1", "2", "3"]
