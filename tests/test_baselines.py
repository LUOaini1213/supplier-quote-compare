"""两种对照能跑，而且没有偷偷用本方案的规则。"""
import json
import pathlib

from sqc.baselines import ONE
from sqc.pipeline import run

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Fake:
    calls = 0

    def json(self, prompt, schema):
        assert schema is ONE and "Exchange rates" in prompt and "Purchase request" in prompt and "FOB" in prompt
        Fake.calls += 1
        return {"unit_price": 5.0, "currency": "USD", "trade_term": "FOB", "named_place": "", "moq": 10, "lead_time_days": 20, "deposit_percent": 30, "credit_days": None, "warranty_months": None,
                "certificates": [], "missing": ["named_place"], "verdict": "comparable", "reason": "none", "landed_cost_per_unit": 6.5}


def test_one_step_model_is_taken_at_its_word():
    r = run(ROOT / "data" / "dev" / "R1", "onestep", Fake())
    senders = {m["fromEmail"] for m in json.loads((ROOT / "data" / "dev" / "R1" / "mails.json").read_text(encoding="utf-8"))}
    assert Fake.calls == len(senders) == len(r["companies"])
    assert all(c["verdict"] == "comparable" and c["landed_cost"]["per_unit"] == 6.5 and c["missing"] == ["named_place"] for c in r["companies"])


def test_lowest_listed_price_ignores_everything_else():
    r = run(ROOT / "data" / "dev" / "R1", "lowest")
    assert r["chosen_mail_id"] == "R1-H1" and r["listed_price_usd"] == 7.6      # 这家后来撤回了，只看标价的办法看不出来
