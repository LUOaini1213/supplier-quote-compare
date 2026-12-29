"""认公司：至少两样特征对得上才合并。"""
import pytest

from sqc.companies import company_name, country_of, group, norm_phone, same_address, shared, traits
from sqc.cost import load_tables


def mail(i, email, body, name="Amy", subject="quote", date="2026-01-01 10:00"):
    return {"id": i, "from": name, "email": email, "to": "", "subject": subject, "body": body, "date": date}


def groups(*mails):
    return sorted(sorted(g["mail_ids"]) for g in group(list(mails), {m["id"]: m["body"] for m in mails}))


@pytest.mark.parametrize("a,b,want", [
    ("Bldg 7, Jinhai Rd, Pudong, Shanghai", "No.7 Jin Hai Road, Pudong District, Shanghai, China", True),
    ("No. 18 Hubin Road, Yinzhou District, Ningbo", "No.18 Hubin Rd., Yinzhou Dist., Ningbo", True),
    ("Shanghai, Pudong, Jinhai Road 7", "7 Jinhai Road, Pudong, Shanghai", True),
    ("宁波市鄞州区湖滨路18号", "鄞州区湖滨路 18 号", True),
    ("Bldg 7, Lotus Industrial Park, Dongguan", "Bldg 12, Lotus Industrial Park, Dongguan", False),
    ("No. 18 Hubin Road, Ningbo", "No. 18 Tianhe Avenue, Guangzhou", False),
])
def test_addresses(a, b, want):
    assert same_address(a, b) is want


@pytest.mark.parametrize("a,b", [("+86 574 5550 0132", "0574-55500132"), ("(0574) 5550-0132 ext. 8", "+86-574-55500132"), ("86.574.5550.0132", "0574 5550 0132 转 12")])
def test_phones(a, b):
    assert norm_phone(a) == norm_phone(b) != ""


def test_placeholder_phones_prove_nothing():
    assert [norm_phone(x) for x in ("+86 138 8888 8888", "010-12345678", "+86 21 0000 0000")] == ["", "", ""]


def test_traits_from_a_footer():
    t = traits(mail("1", "a@x.example", ""), "Lotus Metal Co., Ltd\nWorks: Bldg 7, Jinhai Rd, Pudong, Shanghai\nTel: +86 21 5550 0101  Fax: +86 21 5550 0102\n"
               "Settlement: beneficiary Shanghai Lotus Metal Products Co., Ltd, account 6222 0000 1111 2222\nExport licence: SH-3100-7788")
    assert t["address"] and set(t["phone"]) == {"55500101", "55500102"} and t["licence"] == ["SH31007788"]
    assert t["beneficiary"] == ["Shanghai Lotus Metal Products Co., Ltd"]


A = "Tel: +86 574 5550 0132\nAdd: No. 18 Hubin Road, Ningbo\nExport licence: 3302-556701"


def test_two_traits_merge_different_senders():
    assert groups(mail("1", "amy@lake.example", A), mail("2", "jo@hubin.example", "Phone 0574-55500132\nNo.18 Hubin Rd., Ningbo")) == [["1", "2"]]


def test_one_trait_does_not_merge_but_is_reported():
    ms = [mail("1", "amy@lake.example", A), mail("2", "jo@hubin.example", "Phone 0574-55500132\nAdd: 5 Other Street, Wuxi")]
    g = group(ms, {m["id"]: m["body"] for m in ms})
    assert len(g) == 2 and all(x["near"] for x in g)


def test_same_name_is_not_enough():
    assert groups(mail("1", "a@lotus.example", "Lotus Metal Co., Ltd\nTel 021-55500101"), mail("2", "b@lotus-metal.example", "Lotus Metal Co., Ltd\nTel 021-55509999")) == [["1"], ["2"]]


def test_same_domain_joins_colleagues_unless_the_details_disagree():
    assert groups(mail("1", "amy@lake.example", A), mail("2", "boss@lake.example", "new price USD 4")) == [["1", "2"]]
    b = "Tel: +86 20 5559 8888\nAdd: No. 5 Tianhe Avenue, Guangzhou\nExport licence: 4401-999999"
    assert groups(mail("1", "amy@portal.example", A), mail("2", "li@portal.example", b)) == [["1"], ["2"]]


def test_public_mail_domain_is_not_a_company():
    assert groups(mail("1", "amy@freemail.example", "price USD 4"), mail("2", "li@freemail.example", "price USD 5")) == [["1"], ["2"]]


def test_a_shared_platform_domain_is_not_a_company():
    ms = [mail(str(i), f"seller{i}@portal.example", f"price USD {i}") for i in range(1, 6)]
    assert groups(*ms) == [[str(i)] for i in range(1, 6)]
    ms = [mail(str(i), f"seller{i}@example.com", f"price USD {i}") for i in range(1, 3)]
    assert groups(*ms) == [["1"], ["2"]]


def test_one_address_with_offers_from_two_companies():
    ms = [mail("1", "desk@relay.example", "USD 4 per piece\nLotus Metal Co., Ltd"), mail("2", "desk@relay.example", "USD 5 per piece\nPeony Hardware Co., Ltd"),
          mail("3", "desk@relay.example", "Sorry, Lotus withdraws the offer")]
    assert ["1"] in groups(*ms[:2]) and ["2"] in groups(*ms[:2])


def test_agent_writes_for_two_principals():
    x = "We write on behalf of our principal Lotus Metal Co., Ltd.\nExport licence: 3100-111111\nBeneficiary: Lotus Metal Co., Ltd"
    y = "We write on behalf of our principal Peony Metal Co., Ltd.\nExport licence: 3100-222222\nBeneficiary: Peony Metal Co., Ltd"
    ms = [mail("1", "t@agent.example", x), mail("2", "t@agent.example", y), mail("3", "a@lotus.example", "Lotus\nExport licence 3100-111111\nBeneficiary: Lotus Metal Co Ltd")]
    assert groups(*ms) == [["1", "3"], ["2"]]
    assert company_name(ms[0], x) == "Lotus Metal Co., Ltd"


def test_names_and_countries():
    t = load_tables()
    assert company_name(mail("1", "a@b.example", ""), "Regards\nAmy\nLakeside Outdoor (Ningbo) Co., Ltd.\nTel 1") == "Lakeside Outdoor (Ningbo) Co., Ltd"
    assert company_name(mail("1", "a@b.example", ""), "谢谢\n远途户外用品有限公司\n地址：") == "远途户外用品有限公司"
    assert company_name(mail("1", "a@b.example", ""), "谢谢\n邵总 海盐县宏达标准件有限公司") == "海盐县宏达标准件有限公司"
    assert company_name(mail("1", "a@b.example", ""), "x\nLakeside Outdoor (Ningbo) Co., Ltd.", "Lakeside Outdoor") == "Lakeside Outdoor (Ningbo) Co., Ltd"
    footer = "Finish: gray\n\nOrchid Forge Metalworks Co., Ltd.\nFactory: Bldg 7, Jinhai Rd, Ningbo\nProforma settlement: beneficiary Orchid Holdings Ltd, Bank of Example"
    assert company_name(mail("1", "a@b.example", ""), footer) == "Orchid Forge Metalworks Co., Ltd"
    assert company_name(mail("1", "a@b.example", ""), "Amy\nBeneficiary: Orchid Holdings Ltd, Bank of Example") == "Orchid Holdings Ltd"
    assert country_of("Tel +65 5550 7741", [], t) == "SG" and country_of("", ["Lot 12, Jalan 3, Klang, Malaysia"], t) == "MY"
    assert shared({"address": [], "phone": [], "beneficiary": [], "licence": []}, {"address": [], "phone": [], "beneficiary": [], "licence": []}) == []
