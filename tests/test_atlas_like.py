"""照公开题目的说明仿写的 10 封邮件：换名字再报一次、改价后又收回、代理转发、名字很像的另一家、自己公司的信、别的项目。

邮件是 AI 助手编的，只用关键词规则读，不需要大模型。
"""
import json
import pathlib

import pytest

from sqc.pipeline import run

D = pathlib.Path(__file__).resolve().parent / "data" / "atlas_like"


@pytest.fixture(scope="module")
def res():
    return run(D, "rules")


def row(res, name):
    return next(c for c in res["companies"] if name in c["company"])


def test_only_the_right_mails_are_read(res):
    """邮箱小，有数字的都读，只有自己公司的那封不读；要求改收款账户的那封没有报价，不会变成一家供应商。"""
    assert set(res["mailbox"]["picked"]) == {f"msg-000{i}" for i in range(1, 10)}
    assert not any("msg-0007" in c["mail_ids"] for c in res["companies"])


def test_a_retracted_revision_goes_back_to_the_first_quotation(res):
    c = row(res, "Orchid Forge Metalworks")
    assert c["mail_ids"] == ["msg-0001", "msg-0002", "msg-0003"] and c["binding_mail_id"] == "msg-0001" and c["binding_sender"] == "vera@orchidforge.example"
    assert c["fields"]["unit_price"]["value"] == 11.4
    assert c["landed_cost"]["per_unit"] == pytest.approx(11.4 + 2.5 + 11.4 * 0.045 + 1.15, abs=1e-4)


def test_the_look_alike_is_another_company(res):
    c = row(res, "Orchid Forging")
    assert c["mail_ids"] == ["msg-0004"] and [r["rule"] for r in c["reasons"]] == ["certificates"]


def test_the_agent_is_not_the_supplier(res):
    c = row(res, "Kestrel")
    assert c["company"].startswith("Kestrel Alloy Products GmbH") and c["fields"]["unit_price"]["value"] == 9.8      # 2,500 件落在 2,001 到 5,000 这一档
    assert c["landed_cost"]["per_unit"] == pytest.approx(9.8 * 1.08 * 1.045 + 1.15, abs=1e-4)
    assert res["chosen_company"] == c["company"]


def test_specs_are_checked_on_the_offer_that_is_still_valid(tmp_path):
    """收回的那封改了颜色，不能拿它来判规格。"""
    for f in D.iterdir():
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8").replace("Matte space gray anodized finish.", "Finish: glossy red."), encoding="utf-8")
    c = row(run(tmp_path, "rules"), "Orchid Forge Metalworks")
    assert c["verdict"] == "comparable" and c["reasons"] == []


def test_reasons(res):
    assert [r["rule"] for r in row(res, "Nippon")["reasons"]] == ["payment", "moq"]
    assert [r["rule"] for r in row(res, "Britstand")["reasons"]] == ["spec"]
    json.dumps(res)


def test_in_a_big_mailbox_other_products_stay_out(tmp_path):
    for f in D.iterdir():
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    mails = json.loads((tmp_path / "mails.json").read_text(encoding="utf-8"))
    mails += [{"id": f"ad-{i}", "from": "News", "fromEmail": "news@ads.example", "to": "dana@northbridge.example.com", "subject": "Weekly digest", "body": "Nothing to see.", "fullDate": "2026-04-01 08:00"} for i in range(100)]
    (tmp_path / "mails.json").write_text(json.dumps(mails), encoding="utf-8")
    r = run(tmp_path, "rules")
    assert r["mailbox"]["left_out_but_like_a_quote"] == ["msg-0008"] and len(r["companies"]) == 5
