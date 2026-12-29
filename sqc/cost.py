"""到手成本：货到买家仓库，每件一共花多少钱。只做加法和乘法，每一段都留下算式。

交货条件决定哪几段已经含在报价里，哪几段要买家自己付（Incoterms 2020）。
"""
from __future__ import annotations

import json
import pathlib

TABLES = pathlib.Path(__file__).resolve().parent.parent / "tables" / "tables.json"

LEGS = ["origin_inland", "export_clearance", "origin_loading", "main_freight", "insurance",
        "dest_port", "import_clearance", "duty", "import_tax", "dest_inland"]
LEG_NAMES = {"origin_inland": "工厂到装货港", "export_clearance": "出口报关", "origin_loading": "装船",
             "main_freight": "海运", "insurance": "货运保险", "dest_port": "目的港卸货",
             "import_clearance": "进口报关", "duty": "关税", "import_tax": "进口环节税", "dest_inland": "目的港到仓库",
             "local_tax": "本地销售税", "extra": "一次性费用"}
IMPORT = ["import_clearance", "duty", "import_tax"]

# 买家自己付的段。没列出来的，就是已经含在报价里。
BUYER_PAYS = {
    "EXW": LEGS,
    "FCA": ["origin_loading", "main_freight", "insurance", "dest_port", *IMPORT, "dest_inland"],
    "FAS": ["origin_loading", "main_freight", "insurance", "dest_port", *IMPORT, "dest_inland"],
    "FOB": ["main_freight", "insurance", "dest_port", *IMPORT, "dest_inland"],
    "CFR": ["insurance", "dest_port", *IMPORT, "dest_inland"],
    "CPT": ["insurance", "dest_port", *IMPORT, "dest_inland"],
    "CIF": ["dest_port", *IMPORT, "dest_inland"],
    "CIP": ["dest_port", *IMPORT, "dest_inland"],
    "DAP": [*IMPORT],
    "DPU": [*IMPORT],
    "DDP": [],
}
ORIGIN_TERMS = {"EXW", "FCA", "FAS", "FOB"}      # 后面跟的是装货地
DEST_TERMS = {"CFR", "CPT", "CIF", "CIP", "DAP", "DPU", "DDP"}   # 后面跟的是目的地


class TableGap(Exception):
    """买家自己的费用表或采购要求缺一格，不是供应商漏写。"""


def load_tables(folder: str | pathlib.Path | None = None) -> dict:
    """默认用仓里的表；文件夹里有 tables.json 的，逐项盖过去。"""
    t = json.loads(TABLES.read_text(encoding="utf-8"))
    own = pathlib.Path(folder) / "tables.json" if folder else None
    if own and own.exists():
        for k, v in json.loads(own.read_text(encoding="utf-8")).items():
            if k == "legs":
                t["legs"].update(v)
            elif k in ("fx_to_usd", "places"):
                t[k] = {**t[k], **v}
            else:
                t[k] = v
    return t


def find_place(name: str, tables: dict) -> dict | None:
    for std, p in tables["places"].items():
        if name and name.lower() in (a.lower() for a in p["aliases"]):
            return {"name": std, **p}
    return None


def destination(req: dict, tables: dict) -> dict:
    d = req["destination"]
    p = find_place(d["place"], tables) or {}
    port = d.get("port") or p.get("port") or d["place"]
    country = d.get("country") or p.get("country") or (find_place(port, tables) or {}).get("country", "")
    return {"place": p.get("name", d["place"]), "port": (find_place(port, tables) or {}).get("name", port),
            "country": country, "kind": p.get("kind", "inland")}


def _rate(tables: dict, leg: str, keys: list[str]) -> tuple[str, dict]:
    """找到适用的那一格，返回（格子的名字，价格）。先找具体的，再找默认的。"""
    table = tables["legs"].get(leg, {})
    for k in [*keys, "default"]:
        if k in table:
            return f"{leg}|{k}", table[k]
    raise TableGap(f"费用表里没有「{LEG_NAMES[leg]}」的价（{'，'.join(k for k in keys if k) or '默认'}）")


def _amount(rate: dict, req: dict, goods: float, base: float) -> tuple[float, str]:
    """按一格价格算整票多少美元。base 是关税或税的计算基数。"""
    qty = req["quantity"]
    if "tiers" in rate:
        for t in rate["tiers"]:
            if t.get("up_to") is None or qty <= t["up_to"]:
                return _amount({k: v for k, v in t.items() if k != "up_to"}, req, goods, base)
    total, parts = 0.0, []
    if rate.get("per_shipment"):
        total += rate["per_shipment"]
        parts.append(f"每票 {rate['per_shipment']:g}")
    if rate.get("per_m3"):
        if not req.get("volume_m3_per_unit"):
            raise TableGap("采购要求里没填每件体积，按体积算的运费算不出来")
        m3 = req["volume_m3_per_unit"] * qty
        total += rate["per_m3"] * m3
        parts.append(f"每立方米 {rate['per_m3']:g} × {m3:g} 立方米")
    if rate.get("per_unit"):
        total += rate["per_unit"] * qty
        parts.append(f"每件 {rate['per_unit']:g} × {qty:,} 件")
    if rate.get("percent_of_goods"):
        total += rate["percent_of_goods"] / 100 * goods
        parts.append(f"货款 {goods:,.2f} × {rate['percent_of_goods']:g}%")
    pct = rate.get("percent_of_customs_value", rate.get("percent_of_customs_value_and_duty"))
    if pct:
        total += pct / 100 * base
        parts.append(f"计税基数 {base:,.2f} × {pct:g}%")
    return total, " + ".join(parts) or "0"


def buyer_legs(term: str, place: dict | None, dest: dict, at_door: bool, tables: dict) -> list[str]:
    """这个交货条件下，买家还要自己付哪几段。"""
    legs = list(tables.get("buyer_pays", {}).get(term, BUYER_PAYS[term]))
    if "buyer_pays" in tables and term in tables["buyer_pays"]:
        return legs
    kind = (place or {}).get("kind")
    if term == "FCA" and kind == "inland":          # 在卖方所在地交货：从工厂到港口归买家
        legs = ["origin_inland", *legs]
    if term in ("CPT", "CIP") and at_door:          # 运费付到门口
        legs = [x for x in legs if x not in ("dest_port", "dest_inland")]
    if term in ("DAP", "DPU", "DDP") and not at_door:   # 只送到港口：港口到仓库归买家
        legs = legs + (["dest_inland"] if term == "DPU" else ["dest_port", "dest_inland"])
    return [x for x in LEGS if x in legs]


def landed_cost(quote: dict, req: dict, tables: dict) -> dict:
    """quote: unit_price, currency, trade_term, named_place, at_door, extras=[{amount,currency,per_unit}], origin_country"""
    qty, cur = req["quantity"], req.get("report_currency", "USD")
    fx = tables["fx_to_usd"]
    for c in [quote["currency"], cur, *[e["currency"] for e in quote.get("extras", [])]]:
        if c not in fx:
            raise TableGap(f"汇率表里没有 {c}")
    term, dest = quote["trade_term"], destination(req, tables)
    place = find_place(quote.get("named_place") or "", tables)
    at_door = bool(quote.get("at_door")) or (term not in ("CPT", "CIP") and (quote.get("named_place") or "").lower() in (dest["place"].lower(), ""))
    unit_usd = quote["unit_price"] * fx[quote["currency"]]
    goods = unit_usd * qty
    lines = [{"leg": "goods", "name": "货款", "total_usd": goods,
              "formula": f"{quote['unit_price']:g} {quote['currency']} × {fx[quote['currency']]:g}（1 {quote['currency']} 换多少美元） × {qty:,} 件"}]
    for e in quote.get("extras", []):
        usd = e["amount"] * fx[e["currency"]] * (qty if e.get("per_unit") else 1)
        lines.append({"leg": "extra", "name": LEG_NAMES["extra"], "total_usd": usd,
                      "formula": f"{e['amount']:g} {e['currency']} × {fx[e['currency']]:g}" + (f" × {qty:,} 件" if e.get("per_unit") else "")})

    legs, notes = buyer_legs(term, place, dest, at_door, tables), []
    origin_country = place["country"] if place and term in ORIGIN_TERMS else quote.get("origin_country")
    domestic = bool(origin_country) and origin_country == dest["country"] and "buyer_pays" not in tables
    if domestic:                                     # 本地供货：不进口，没有关税，但有本地税
        legs = [] if term in DEST_TERMS else ["dest_inland"]
        notes.append("供应商和仓库在同一个国家，按本地供货算，不加进口的几段；请确认货已经清过关")
    lane = [f"{(place or {}).get('port', '')}>{dest['port']}", f"{origin_country}>{dest['country']}",
            f"{tables['regions'].get(origin_country)}>{tables['regions'].get(dest['country'])}"]
    keys = {"origin_inland": [(place or {}).get("name", ""), (place or {}).get("kind", "inland")], "export_clearance": [origin_country or ""],
            "origin_loading": [origin_country or ""], "main_freight": lane, "insurance": [], "dest_port": [dest["country"]],
            "import_clearance": [dest["country"]], "duty": [dest["country"]], "import_tax": [dest["country"]],
            "dest_inland": [dest["place"], dest["kind"]]}
    basis = tables["customs_value"].get(dest["country"], tables["customs_value"]["default"])
    before = {"CIF": ["origin_inland", "export_clearance", "origin_loading", "main_freight", "insurance"],
              "FOB": ["origin_inland", "export_clearance", "origin_loading"], "unit_price": []}[basis]
    customs, duty = goods, 0.0
    for leg in legs:
        if leg == "duty" and req.get("duty_percent") is not None:
            key, rate = "duty|request", {"percent_of_customs_value": req["duty_percent"]}
        else:
            key, rate = _rate(tables, leg, keys[leg])
        base = customs + duty if leg == "import_tax" else customs
        usd, how = _amount(rate, req, goods, base)
        if leg in before:
            customs += usd
        if leg == "duty":
            duty = usd
        lines.append({"leg": leg, "name": LEG_NAMES[leg], "total_usd": usd, "formula": how, "rate_key": key, "rate": rate})
    if domestic and term != "DDP" and not quote.get("tax_included"):
        key, tax = _rate(tables, "import_tax", [dest["country"]])
        usd, how = _amount(tax, req, goods, goods)
        lines.append({"leg": "local_tax", "name": LEG_NAMES["local_tax"], "total_usd": usd, "formula": how, "rate_key": key, "rate": tax})

    k = 1 / fx[cur]
    for x in lines:
        x["total"] = round(x.pop("total_usd") * k, 4)
        x["per_unit"] = round(x["total"] / qty, 6)
        if cur != "USD":
            x["formula"] += f"，再除以 {fx[cur]:g}（1 {cur} 换多少美元）"
    total = sum(x["total"] for x in lines)
    return {"currency": cur, "per_unit": round(total / qty, 4), "total": round(total, 2), "quantity": qty, "lines": lines,
            "seller_pays": [LEG_NAMES[x] for x in LEGS if x not in legs] if not domestic else [],
            "customs_value_basis": basis, "notes": notes}
