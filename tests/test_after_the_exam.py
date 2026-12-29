"""冻结版在考题乙上读错、判错的地方，每种一条测试。句子是另外写的，不是考题原句。"""
import pytest

from sqc.clauses import read_certificates, stated_currency
from sqc.companies import shared, traits
from sqc.judge import check_specs
from sqc.numbers import digits
from sqc.pipeline import run as run_folder
from sqc.readers import GO_BACK, read_by_model
from tests.test_gaps_found_by_the_examiner import TERMS, folder
from tests.test_judge import GOOD, Fake
from tests.test_judge import REQ as JREQ

CHAIR = {**JREQ, "rules": {k: v for k, v in JREQ["rules"].items()}}


def one(tmp_path, *mails, req=JREQ):
    got = run_folder(folder(tmp_path, list(mails), req), "rules")["companies"]
    assert len(got) == 1, [c["company"] for c in got]
    return got[0]


def test_price_steps_that_stop_below_our_quantity_give_no_price(tmp_path):
    """要 3,000 件，阶梯价只写到 1,999 件：不能拿最后一档顶替。"""
    body = "Desk lamp prices, FOB Shenzhen:\n200-999 pcs: USD 6.90\n1000-1999 pcs: USD 6.40\nfor bigger orders I have to ask my boss.\nMOQ 200 pcs. Lead time 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates."
    c = one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", body))
    assert c["verdict"] == "cannot_compare_yet" and c["missing"] == ["unit_price"] and c["landed_cost"] is None
    assert "stop at 1,999 pcs" in c["follow_up"]["body"] and "3,000 pcs" in c["follow_up"]["body"]
    more = one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", body), ("Amy", "2026-11-04 09:00", "Desk lamp", "Boss agreed. Updated price for the desk lamp: 2000-4999 pcs: USD 6.10."))
    assert more["verdict"] == "comparable" and more["fields"]["unit_price"]["value"] == 6.1


def test_an_open_top_step_still_covers_a_large_order(tmp_path):
    body = "Desk lamp prices, FOB Shenzhen:\n200-999 pcs: USD 6.90\n1000 pcs and above: USD 6.40\n" + TERMS.replace(" FOB Shenzhen.", "")
    assert one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", body))["fields"]["unit_price"]["value"] == 6.4


def test_a_certificate_nobody_mentioned_is_a_question_not_a_failure(tmp_path):
    c = one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", "Desk lamp USD 6.10 per piece." + TERMS.replace("CE and RoHS certificates", "CE certificate available")))
    assert c["verdict"] == "cannot_compare_yet" and c["missing"] == ["certificates"] and c["landed_cost"] is None
    assert "RoHS" in c["follow_up"]["body"] and "CE" not in c["follow_up"]["body"]


@pytest.mark.parametrize("text,held,lacking", [
    ("FDA: testing is still going on at the lab", [], ["FDA"]),
    ("About FDA, the sample is in the lab, we do not have the certificate yet", [], ["FDA"]),
    ("FDA 样品送实验室了，还没拿到证书", [], ["FDA"]),
    ("We have FDA, and we do not charge for the certificate copy", ["FDA"], []),
    ("CE is ready, FDA is in the lab, we do not have the certificate yet", ["CE"], ["FDA"]),
    ("ENEC and RCM approved", ["ENEC", "RCM"], [])])
def test_certificates_still_in_the_lab(text, held, lacking):
    got = read_certificates(text, {"rules": {"required_certificates": ["FDA"]}})
    assert sorted(got["held"]) == held and got["lacking"] == lacking


def test_the_second_certificate_sentence_is_not_lost():
    """大模型只抄了一句证书，另一句由关键词补上。"""
    text = "Desk lamp USD 6.35 per piece. CE certificate is attached. The RoHS report has expired."
    m = {"id": "m", "from": "Amy", "email": "a@x.example", "subject": "desk lamp", "date": "2026-11-10 09:00", "body": text}
    r = read_by_model(m, text, JREQ, Fake({**GOOD, "certificates": "The RoHS report has expired"}))
    assert any("CE certificate" in x for x in r["quotes"]["certificates"]) and "certificates" in r["filled"]


def test_withdrawing_the_later_price_brings_back_the_dated_one(tmp_path):
    first = "台灯单价 41.00 元，FOB 深圳。起订量 1000 台，交期 35 天，定金 30%，尾款发货前付。质保两年，CE、RoHS 证书都有。"
    mails = [("Chen", "2026-11-02 09:00", "台灯报价", first), ("Chen", "2026-11-06 09:00", "台灯报价", "台灯新价：单价 37.50 元，其他不变。"),
             ("Chen", "2026-11-09 09:00", "台灯报价", "抱歉，11 月 6 日的特价现予撤回。仍按 11 月 2 日的报价单执行。")]
    c = one(tmp_path, *mails)
    assert c["verdict"] == "comparable" and c["fields"]["unit_price"]["value"] == 41
    assert GO_BACK.search("Our quotation dated 2 November remains valid") and GO_BACK.search("上一份报价单继续有效")


def test_this_step_is_not_the_number_one(tmp_path):
    """“500-1999 这一档”里的“一”不是一件。"""
    assert "1" not in digits("这一档") + digits("那一款") and "3" in digits("三个")
    first = "台灯报价，人民币：\n100-499 台：45.00 元\n500-1999 台：42.00 元\n2000 台以上：40.00 元\nFOB 深圳。最少 100 台起订，交期 35 天，定金 30%，尾款发货前付。质保两年，CE、RoHS 证书都有。"
    c = one(tmp_path, ("Chen", "2026-11-02 09:00", "台灯报价", first), ("Chen", "2026-11-03 09:00", "台灯报价", "更正：500-1999 台这一档应该是 43.50 元。其他不变。"), req={**JREQ, "quantity": 800})
    assert c["fields"]["unit_price"]["value"] == 43.5


def test_kuai_mao_and_the_last_digit():
    assert "4.27元" in digits("4块2毛7一个") and "26.5元" in digits("26块5一把")


def test_company_details_inside_a_sentence():
    a = {"id": "a", "from": "A", "email": "a@a.example", "subject": ""}
    one_ = traits(a, "Tel: +86 755 5550 2187\nA/C name: Shenzhen Brightway Lamp Co., Ltd\nExport licence SZ881204")
    two = traits(a, 'Please pay to the account name "Shenzhen Brightway Lamp Co., Ltd". Our export licence is SZ-881204.')
    three = traits(a, "Export licence SZ881204. Phone 0086-755-5550-2187.")
    assert shared(one_, two) == ["beneficiary", "licence"] and shared(one_, three) == ["phone", "licence"]


def test_a_comparison_with_the_wanted_finish_is_not_the_wanted_finish():
    req = {"rules": {"specs": [{"name": "finish", "accept": ["powder coated"], "words": ["finish", "coated", "painted"]}]}}
    bad, missing = check_specs(req, [("m", "The finish is wet painted, it looks better than powder coated and is cheaper.")])
    assert [x["rule"] for x in bad] == ["spec"] and missing == []
    assert check_specs(req, [("m", "Finish: powder coated, not painted.")]) == ([], [])


def test_currency_in_the_table_head_and_minimum_in_a_plain_sentence(tmp_path):
    assert stated_currency("| Quantity | USD per piece |")[0] == "USD"
    c = one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", "Desk lamp USD 6.10 per piece." + TERMS.replace("MOQ 1,000 pcs", "From 300 pcs we accept the order")))
    assert c["fields"]["moq"]["value"] == 300


# ---------- 下面三条是考题甲暴露的。考题甲是公开题目，原句和公司名不放进来，例子都是另外编的 ----------
def test_a_first_step_that_starts_at_one_piece(tmp_path):
    """“1-999 件”这一档原来被丢掉，买 800 件时错拿了下一档。"""
    body = "Desk lamp, FOB Shenzhen. 1-999 pcs: USD 7.10/pc; 1,000-2,999 pcs: USD 6.70/pc; 3,000+ pcs: USD 6.30/pc. MOQ 500 pcs. Lead time 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates."
    c = one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", body), req={**JREQ, "quantity": 800})
    assert c["fields"]["unit_price"]["value"] == 7.1


def test_steps_that_start_above_our_quantity_give_no_price(tmp_path):
    body = "Desk lamp, FOB Shenzhen. 1,000-2,999 pcs: USD 6.70/pc; 3,000+ pcs: USD 6.30/pc. MOQ 500 pcs. Lead time 35 days. 30% deposit, 70% before shipment. 2 years warranty. CE and RoHS certificates."
    c = one(tmp_path, ("Amy", "2026-11-02 09:00", "Desk lamp", body), req={**JREQ, "quantity": 800})
    assert c["missing"] == ["unit_price"] and c["landed_cost"] is None and "start at 1,000 pcs" in c["follow_up"]["body"]


def test_same_words_about_the_bank_are_not_the_same_bank(tmp_path):
    """两家在同一个园区，信里都写“收款人不变”这种套话：不是同一家。"""
    say = "Same plant as before, same beneficiary on file. Our terms are unchanged:\nDesk lamp USD {p} per piece." + TERMS + "\nWorks: No.8 Lake Road, Hillside Park, Ningbo\nTel: +86 574 5550 {t}\nBeneficiary: {b}"
    mails = [("Amy", "2026-11-02 09:00", "Desk lamp", say.format(p="6.10", t="1123", b="Hillside Lamps Co., Ltd")), ("Bob", "2026-11-03 09:00", "Desk lamp", say.format(p="6.40", t="7781", b="Hillside Lighting Group Ltd"))]
    got = run_folder(folder(tmp_path, mails), "rules")["companies"]
    assert len(got) == 2 and all(any("只有一样" in w for w in c["warnings"]) for c in got)
    m = {"id": "m", "from": "A", "email": "a@a.example", "subject": ""}
    for words in ("Beneficiary: Unchanged, see our records", "Beneficiary: On file with you", "收款人和上次一样", "收款户名：同上"):
        assert traits(m, words)["beneficiary"] == [], words
    assert traits(m, "收款户名：宁波湖畔照明有限公司")["beneficiary"] == ["宁波湖畔照明有限公司"]


def test_scrapping_the_improved_offer_goes_back_to_the_first_not_to_the_scrapped_one(tmp_path):
    mails = [("Amy", "2026-11-02 09:00", "Desk lamp", "Desk lamp USD 6.40 per piece." + TERMS), ("Amy", "2026-11-06 09:00", "Desk lamp", "Improved offer. Desk lamp USD 5.90 per piece." + TERMS),
             ("Amy", "2026-11-09 09:00", "Desk lamp", "Sorry, please scrap our improved offer of November 6, the numbers were wrong. The original offer we sent on November 2, with its price and warranty, is what stands.")]
    c = one(tmp_path, *mails)
    assert c["fields"]["unit_price"]["value"] == 6.4 and "2026-11-02" in c["history"][-1]["what"]
