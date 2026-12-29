"""到手成本：每个数都能用笔算出来。

算例：买 100 件，每件 10 美元，每件 0.01 立方米，一共 1 立方米。
工厂到港口 14，报关 60，装船 10，海运 40，保险按货款 0.3%，目的港卸货 18，进口报关 90，关税 5%，进口税 9%，到仓库 12。
"""
import json
import pathlib

import pytest

from sqc.cost import BUYER_PAYS, LEGS, TableGap, landed_cost, load_tables

ROOT = pathlib.Path(__file__).resolve().parent.parent
T = {"fx_to_usd": {"USD": 1, "CNY": 0.14, "EUR": 1.08}, "regions": {"CN": "asia", "DE": "europe", "SG": "asia"},
     "places": {"Dongguan": {"country": "CN", "kind": "inland", "port": "Shenzhen", "aliases": ["Dongguan", "东莞"]},
                "Shenzhen": {"country": "CN", "kind": "port", "port": "Shenzhen", "aliases": ["Shenzhen"]},
                "Hamburg": {"country": "DE", "kind": "port", "port": "Hamburg", "aliases": ["Hamburg"]},
                "Berlin": {"country": "DE", "kind": "inland", "port": "Hamburg", "aliases": ["Berlin"]}},
     "legs": {"origin_inland": {"default": {"per_m3": 14}}, "export_clearance": {"default": {"per_shipment": 60}}, "origin_loading": {"default": {"per_m3": 10}},
              "main_freight": {"asia>europe": {"per_m3": 40}}, "insurance": {"default": {"percent_of_goods": 0.3}}, "dest_port": {"default": {"per_m3": 18}},
              "import_clearance": {"default": {"per_shipment": 90}}, "duty": {"default": {"percent_of_customs_value": 5}},
              "import_tax": {"default": {"percent_of_customs_value_and_duty": 9}}, "dest_inland": {"default": {"per_m3": 12}}},
     "customs_value": {"default": "CIF"}}
REQ = {"product": "x", "quantity": 100, "unit": "pcs", "destination": {"place": "Hamburg"}, "volume_m3_per_unit": 0.01}


def cost(term, place, **kw):
    q = {"unit_price": 10, "currency": "USD", "trade_term": term, "named_place": place, **kw}
    return landed_cost(q, REQ, T)


@pytest.mark.parametrize("term,place,total", [
    # EXW：1000 + 14 + 60 + 10 + 40 + 3 = 1127；关税 56.35；税 (1127+56.35)×9% = 106.5015；再加 18 + 90 + 12
    ("EXW", "Dongguan", 1409.85),
    # FOB：1000 + 40 + 3 = 1043；关税 52.15；税 98.5635；再加 18 + 90 + 12
    ("FOB", "Shenzhen", 1313.71),
    # CFR：1000 + 3 = 1003；关税 50.15；税 94.7835；再加 120
    ("CFR", "Hamburg", 1267.93),
    # CIF：关税 50；税 94.5；再加 120
    ("CIF", "Hamburg", 1264.50),
    # DAP 送到门口：90 + 50 + 94.5
    ("DAP", "Hamburg", 1234.50),
    ("DDP", "Hamburg", 1000.00),
])
def test_each_term_by_hand(term, place, total):
    assert cost(term, place)["total"] == pytest.approx(total, abs=0.011)


def test_fewer_legs_as_the_seller_does_more():
    order = [cost(t, p)["total"] for t, p in (("EXW", "Dongguan"), ("FOB", "Shenzhen"), ("CFR", "Hamburg"), ("CIF", "Hamburg"), ("DAP", "Hamburg"), ("DDP", "Hamburg"))]
    assert order == sorted(order, reverse=True)


def test_who_pays_which_leg():
    assert BUYER_PAYS["EXW"] == LEGS
    assert "origin_loading" not in BUYER_PAYS["FOB"] and "main_freight" in BUYER_PAYS["FOB"] and "insurance" in BUYER_PAYS["FOB"]
    assert "main_freight" not in BUYER_PAYS["CFR"] and "insurance" in BUYER_PAYS["CFR"]
    assert "insurance" not in BUYER_PAYS["CIF"] and "dest_port" in BUYER_PAYS["CIF"] and "duty" in BUYER_PAYS["CIF"]
    assert BUYER_PAYS["DAP"] == ["import_clearance", "duty", "import_tax"] and BUYER_PAYS["DDP"] == []


def test_currency_is_converted_once():
    assert cost("DDP", "Hamburg", unit_price=70, currency="CNY")["per_unit"] == pytest.approx(9.8)
    r = landed_cost({"unit_price": 10, "currency": "USD", "trade_term": "DDP", "named_place": "Hamburg"}, {**REQ, "report_currency": "EUR"}, T)
    assert r["per_unit"] == pytest.approx(10 / 1.08, abs=1e-4) and r["currency"] == "EUR"


def test_one_time_charge_is_spread_over_the_order():
    r = cost("DDP", "Hamburg", extras=[{"amount": 500, "currency": "CNY", "per_unit": False}])
    assert r["total"] == pytest.approx(1070)


def test_delivered_to_the_port_only():
    r = landed_cost({"unit_price": 10, "currency": "USD", "trade_term": "DAP", "named_place": "Hamburg"}, {**REQ, "destination": {"place": "Berlin"}}, T)
    assert r["total"] == pytest.approx(1234.5 + 18 + 12)


def test_local_supplier_pays_no_import_legs():
    r = cost("DAP", "Hamburg", origin_country="DE")
    assert [x["leg"] for x in r["lines"]] == ["goods", "local_tax"] and r["total"] == pytest.approx(1090) and r["notes"]


def test_lines_add_up():
    r = cost("EXW", "Dongguan")
    assert sum(x["total"] for x in r["lines"]) == pytest.approx(r["total"], abs=0.01)
    assert all(x["formula"] for x in r["lines"])


def test_a_hole_in_our_own_table_is_not_a_price():
    with pytest.raises(TableGap):
        landed_cost({"unit_price": 10, "currency": "THB", "trade_term": "DDP", "named_place": "Hamburg"}, REQ, T)
    with pytest.raises(TableGap):
        landed_cost({"unit_price": 10, "currency": "USD", "trade_term": "FOB", "named_place": "Shenzhen"}, {k: v for k, v in REQ.items() if k != "volume_m3_per_unit"}, T)


@pytest.mark.parametrize("qty,term,want", [
    (2500, "EXW", 10 + 0.85 + 2.50 + 0.45 + 1.15), (2500, "FOB", 10 + 2.50 + 0.45 + 1.15), (2500, "FCA", 10 + 2.50 + 0.45 + 1.15),
    (2000, "FOB", 10 + 2.90 + 0.45 + 1.15), (2001, "FOB", 10 + 2.50 + 0.45 + 1.15), (5001, "FOB", 10 + 1.95 + 0.45 + 1.15), (2500, "CIF", 10 + 0.45 + 1.15), (2500, "DDP", 10)])
def test_flat_rate_table_from_the_public_task(qty, term, want):
    """公开题目给的费用表：每件固定价，海运按总数量分档，关税按单价的 4.5%。"""
    folder = ROOT / "data" / "public_task_tables"
    tables, req = load_tables(folder), json.loads((folder / "request.example.json").read_text(encoding="utf-8"))
    place = {"EXW": "Dongguan", "FOB": "Shenzhen", "FCA": "Dongguan"}.get(term)
    r = landed_cost({"unit_price": 10, "currency": "USD", "trade_term": term, "named_place": place, "origin_country": "CN"}, {**req, "quantity": qty}, tables)
    assert r["per_unit"] == pytest.approx(want, abs=1e-4)
