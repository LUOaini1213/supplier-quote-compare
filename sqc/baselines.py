"""两种对照：同一个大模型一步作答；直接选标价最低。"""
from __future__ import annotations

import re

from . import companies
from .clauses import pack_sizes, read_prices
from .judge import must_state
from .readers import read_by_rules

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界

FIELDS = ["unit_price", "currency", "trade_term", "named_place", "moq", "lead_time_days", "deposit_percent", "credit_days", "warranty_months", "certificates"]
S, N = {"type": "string"}, {"type": ["number", "null"]}
ONE = {"type": "object", "properties": {
    "unit_price": N, "currency": S, "trade_term": S, "named_place": S, "moq": N, "lead_time_days": N, "deposit_percent": N, "credit_days": N, "warranty_months": N,
    "certificates": {"type": "array", "items": S, "maxItems": 5},
    "missing": {"type": "array", "maxItems": 8, "items": {"type": "string", "enum": ["unit_price", "currency", "trade_term", "named_place", "pack_size", "moq", "lead_time", "payment", "warranty", "certificates"]}},
    "verdict": {"type": "string", "enum": ["comparable", "does_not_meet", "cannot_compare_yet"]},
    "reason": {"type": "string", "enum": ["none", "withdrawn", "quote_valid", "spec", "certificates", "payment", "lead_time", "moq", "warranty"]},
    "landed_cost_per_unit": N}}
ONE["required"] = list(ONE["properties"])

ONE_TEXT = """You compare supplier quotations for a buyer. Read the purchase request, the cost tables and all emails from ONE supplier, oldest first. Later emails change or cancel earlier ones.
Work out the values that are valid now and return JSON.
- unit_price is the price of ONE piece at the requested quantity, in the quoted currency. moq is in pieces. lead_time_days is in calendar days, the upper end. deposit_percent is what is paid before production.
- Use null or "" for anything the supplier did not state. List every needed term that is not stated in "missing". A delivery term such as FOB without a named port has a missing named_place.
- verdict: does_not_meet if a stated term breaks a rule or the offer is withdrawn or expired (give the reason); otherwise cannot_compare_yet if a needed term is missing; otherwise comparable.
- landed_cost_per_unit: the full cost in {cur} of one piece delivered to the destination, adding the legs the buyer pays under the delivery term (Incoterms 2020). Give null if anything needed is missing.
"""


def _brief(req: dict, tables: dict, currencies: set[str]) -> str:
    legs = tables["legs"]
    from .cost import destination
    d = destination(req, tables)
    r = req["rules"]
    keep = {k: (v if len(v) < 12 else {kk: vv for kk, vv in v.items() if kk.endswith(">" + str(tables["regions"].get(d["country"])))}) for k, v in legs.items()}
    if req.get("duty_percent") is not None:
        keep["duty"] = {"default": {"percent_of_customs_value": req["duty_percent"]}}
    keep["import_tax"] = {"percent_of_customs_value_and_duty": legs.get("import_tax", {}).get(d["country"], {"percent_of_customs_value_and_duty": 0}).get("percent_of_customs_value_and_duty", 0)}
    fx = {c: tables["fx_to_usd"][c] for c in sorted(currencies | {"USD", req["report_currency"]}) if c in tables["fx_to_usd"]}
    m3 = req.get("volume_m3_per_unit")
    return (f"Purchase request: {req['product']}, {req['quantity']} pcs, to {d['place']} ({d['country']}) via port {d['port']}, today {req['today']}. "
            f"Volume {m3} m3 and weight {req.get('weight_kg_per_unit')} kg per piece. Rules: {r}. Needed terms: {', '.join(must_state(req))}.\n"
            f"Exchange rates to USD: {fx}\nCost legs in USD for the whole order: {keep}\n")


def onestep(mails: list[dict], texts: dict, req: dict, tables: dict, llm) -> dict:
    groups: dict[str, list[dict]] = {}
    for m in mails:
        groups.setdefault(m["email"], []).append(m)
    rows = []
    for sender, gm in groups.items():
        letters = "\n".join(f"--- email {m['date'][:10]}, subject: {m['subject']} ---\n{texts[m['id']]}" for m in gm)
        cur = {"CNY", "EUR", "GBP", "SGD", "AUD", "HKD", "MYR"}
        a = llm.json(ONE_TEXT.replace("{cur}", req["report_currency"]) + "\n" + _brief(req, tables, cur) + f"\nSupplier emails:\n{letters}\n--- end ---\nReturn the JSON.", ONE)
        f = {k: {"value": a.get(k)} for k in ("unit_price", "currency", "trade_term", "named_place", "moq", "lead_time_days", "warranty_months") if a.get(k) not in (None, "", [])}
        if a.get("deposit_percent") is not None or a.get("credit_days"):
            f["payment"] = {"value": {"deposit_percent": float(a.get("deposit_percent") or 0), "credit_days": int(a.get("credit_days") or 0)}}
        if a.get("certificates"):
            f["certificates"] = {"value": {"held": a["certificates"], "lacking": [], "vague": []}}
        cost = a.get("landed_cost_per_unit")
        rows.append({"company": companies.company_name(gm[-1], texts[gm[-1]["id"]]), "other_names": [], "senders": [sender], "mail_ids": [m["id"] for m in gm],
                     "verdict": a.get("verdict") or "cannot_compare_yet", "reasons": [{"rule": a["reason"], "text": "", "quote": ""}] if a.get("reason") not in (None, "none") else [],
                     "missing": a.get("missing") or [], "fields": f, "landed_cost": {"per_unit": round(float(cost), 4), "currency": req["report_currency"], "lines": []} if cost else None})
    ok = sorted((r for r in rows if r["verdict"] == "comparable" and r["landed_cost"]), key=lambda r: r["landed_cost"]["per_unit"])
    return {"chosen_company": ok[0]["company"] if ok else None, "chosen_landed_cost": ok[0]["landed_cost"]["per_unit"] if ok else None,
            "chosen_mail_id": ok[0]["mail_ids"][-1] if ok else None, "runner_up": ok[1]["company"] if len(ok) > 1 else None, "companies": rows}


def lowest(mails: list[dict], texts: dict, req: dict, tables: dict) -> dict:
    """只看标价：每封信第一个像单价的数字，换成美元，没写币种的当美元，不看单位、条款和缺项。"""
    best = []
    for m in mails:
        text = texts[m["id"]]
        lines = read_by_rules(m, text, req)["quotes"]["price_lines"]
        got = [p for line in lines for p in read_prices(line, req, pack_sizes(text, req["quantity"]), trusted=True)]
        if got:
            p = got[0]
            best.append((p["amount"] * tables["fx_to_usd"].get(p["currency"] or "USD", 1.0), m, text))
    best.sort(key=lambda x: x[0])
    if not best:
        return {"chosen_company": None, "companies": []}
    price, m, text = best[0]
    return {"chosen_company": companies.company_name(m, text), "chosen_mail_id": m["id"], "listed_price_usd": round(price, 4), "companies": []}
