# -*- coding: utf-8 -*-
"""考题乙：把考题的文件换成本程序要的样子，跑完再换回考题规定的样子，然后打分。

    python -m eval.exam_b                      现在的程序，用存好的大模型回答（看过考题以后的成绩）
    python -m eval.exam_b --frozen             冻结版当时交的卷，重新打一遍分（正式成绩）
    python -m eval.exam_b --method rules       只用关键词规则

换算时定的几件事，是考官在看到任何成绩之前定的：
1. 考题说「没重复写规格，既不算不符合，也不算缺」，本程序会要求写。所以带规格要求的一遍只取「规格不符合」这个原因，其他都看不带规格要求的一遍。
2. 规格的 words：属性名（中英文）加上每个可接受说法的最后一个词。不写 reject，因为考题没给。
3. today 用最后一封信的日期。
4. 逐封的条款，用程序自己的 read_all、read_fields、flat_fields，取这一封信读出来的值。
"""
from __future__ import annotations

import argparse
import ast
import json
import pathlib
import sys
import tempfile

from sqc import companies, pipeline
from sqc.cost import load_tables
from sqc.judge import flat_fields
from sqc.llm import LLM
from sqc.mailbox import own_text
from sqc.timeline import read_fields

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXAM, STORED = ROOT / "data" / "exam_b", ROOT / "results" / "exam"
KEYWORDS = {"R1": ["支架", "bracket"], "R2": ["合页", "hinge"], "R3": ["面板灯", "panel light", "led panel"], "R4": ["飞机盒", "mailer box", "mailer", "纸盒"], "R5": ["适配器", "adapter", "adaptor"]}
WORDS = {"material": ["material", "材质", "steel"], "surface finish": ["finish", "surface", "表面", "galvanized", "galvanised", "镀锌"]}
CERT = {"ISO9001": "ISO 9001"}
LEG = {"origin": "origin_inland", "freight": "main_freight", "duty": "duty", "destination": "dest_port"}
REASON = {"spec": "spec", "certificates": "certification", "payment": "payment_terms", "lead_time": "lead_time", "moq": "moq", "warranty": "warranty"}
MISS = {"unit_price": "price", "pack_size": "price", "unit_weight": "price", "currency": "currency", "trade_term": "trade_term", "named_place": "port", "moq": "moq", "lead_time": "lead_time",
        "payment": "payment_terms", "warranty": "warranty", "certificates": "certification"}
VERDICT = {"comparable": "comparable", "does_not_meet": "not_eligible", "cannot_compare_yet": "cannot_compare"}


def load(p: pathlib.Path):
    return json.loads(p.read_text(encoding="utf-8"))


def request_for(r: dict, today: str) -> dict:
    must, rules = ["unit_price", "currency", "trade_term", "named_place", "moq", "lead_time"], {"max_lead_days": r["max_lead_days"]}
    if r["max_deposit_pct"] is not None or r["min_credit_days"] is not None:
        must.append("payment")
    for ours, theirs in (("max_deposit_percent", "max_deposit_pct"), ("min_credit_days", "min_credit_days")):
        if r[theirs] is not None:
            rules[ours] = r[theirs]
    if r["min_warranty_months"] is not None:
        rules["min_warranty_months"] = r["min_warranty_months"]
        must.append("warranty")
    if r["required_certificates"]:
        rules["required_certificates"] = [CERT.get(x, x) for x in r["required_certificates"]]
        must.append("certificates")
    if r["spec"]:
        rules["specs"] = [{"name": s["item"], "accept": s["accept"], "words": WORDS[s["item"]]} for s in r["spec"]]
    return {"id": r["id"], "product": r["item"], "product_keywords": KEYWORDS[r["id"]], "quantity": r["quantity"], "unit": "pcs", "destination": {"place": r["destination"]}, "today": today,
            "report_currency": "USD", "must_state": must, "rules": rules}


def tables_for(r: dict, rates: dict) -> dict:
    """考题的每件费用表，换成本程序的分段费用表；用不到的段设成 0。"""
    base, x = load(ROOT / "tables" / "tables.json"), rates["by_request"][r["id"]]
    places, origin, freight = {}, {}, {}
    for p, v in x["places"].items():
        old = base["places"].get(p, {})
        places[p] = {**old, "aliases": list(dict.fromkeys([*old.get("aliases", []), *v["names"]])), "port": p, "country": old.get("country", "CN"), "kind": old.get("kind", "inland")}
    d = r["destination"]
    places[d] = {**base["places"][d], "aliases": list(dict.fromkeys([*base["places"][d]["aliases"], *[n for n in r["destination_names"] if n != "Long Beach"]]))}
    for p, v in x["places"].items():
        origin[p] = {"per_unit": v["origin"]}
        freight[f"{p}>{places[d].get('port', d)}"] = {"tiers": [{"up_to": t["up_to_qty"], "per_unit": t["usd"]} for t in v["freight"]]}
    legs = {**{k: {"default": {}} for k in base["legs"]}, "origin_inland": origin, "main_freight": freight,
            "duty": {"default": {"percent_of_customs_value": x["duty_rate"] * 100}}, "dest_port": {"default": {"per_unit": x["destination"]}}}
    return {"note": "由考题乙的 rates.json 换来，全部是假设值", "fx_to_usd": rates["fx_to_usd"], "customs_value": {"default": "unit_price"},
            "buyer_pays": {k: [LEG[i] for i in v] for k, v in rates["buyer_pays"].items()}, "places": places, "legs": legs}


def write_folders(to: pathlib.Path) -> list[str]:
    mails, rates = load(EXAM / "mails.json"), load(EXAM / "rates.json")
    today, ids = max(m["fullDate"] for m in mails)[:10], []
    for r in load(EXAM / "requests.json")["requests"]:
        ids.append(r["id"])
        for name in ("with_spec", "no_spec"):
            f, req = to / name / r["id"], request_for(r, today)
            if name == "no_spec":
                req["rules"].pop("specs", None)
            f.mkdir(parents=True, exist_ok=True)
            for n, v in (("request", req), ("mails", [m for m in mails if m["request_id"] == r["id"]]), ("tables", tables_for(r, rates))):
                (f / f"{n}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    return ids


def cells(f: dict) -> dict:
    """程序的条款表换成考题的写法。"""
    val, ev, out = lambda k: (f.get(k) or {}).get("value"), lambda k: [x for x in str(f[k].get("quote", "")).split(" … ") if x], {}
    if val("unit_price") is not None:
        rows = sorted((r for r in (val("price_steps") or []) if r["from"]), key=lambda r: r["from"])
        tiers = [{"min_qty": r["from"], "max_qty": rows[i + 1]["from"] - 1 if i + 1 < len(rows) else r.get("to"), "price": r["each"]} for i, r in enumerate(rows)] if len(rows) > 1 \
            else [{"min_qty": None, "max_qty": None, "price": val("unit_price")}]
        out["price_tiers"] = {"value": tiers, "evidence": ev("unit_price")}
    for a, b in (("currency", "currency"), ("trade_term", "trade_term"), ("port", "named_place"), ("moq", "moq"), ("lead_time", "lead_time_days"), ("warranty", "warranty_months")):
        if val(b) is not None:
            out[a] = {"value": val(b), "evidence": ev(b)}
    if val("payment"):
        out["payment"] = {"value": {"deposit_pct": val("payment")["deposit_percent"], "credit_days": val("payment")["credit_days"]}, "evidence": ev("payment")}
    c = val("certificates")
    if c and (c["held"] or c["lacking"]):
        out["certificates"] = {"value": {"held": c["held"], "not_held": c["lacking"]}, "evidence": ev("certificates")}
    return out


def per_mail(folder: pathlib.Path, method: str, llm: LLM | None) -> dict:
    """照 pipeline.run 的步骤读每封信，在叠信之前停下。"""
    req, tables, mails = pipeline.load_request(folder), load_tables(folder), pipeline.load_mails(folder)
    use = [m for m in mails if pipeline.pick(mails, req)[m["id"]][0]]
    texts, by, out = {m["id"]: own_text(m) for m in mails}, {m["id"]: m for m in use}, {}
    readings = pipeline.read_all(use, req, method, llm)
    for g in companies.group(use, texts):
        country = companies.country_of("\n".join(texts[i] for i in g["mail_ids"]), g["traits"]["address"], tables)
        for i in g["mail_ids"]:
            out[i] = cells(flat_fields(read_fields(readings[i], by[i], texts[i], req, tables, country), req))
    return out


def answer(method: str = "full", llm: LLM | None = None) -> dict:
    """现在的程序交的卷。"""
    llm, mails, requests = llm or LLM(budget=0.001), [], []
    with tempfile.TemporaryDirectory() as tmp:
        for rid in write_folders(pathlib.Path(tmp)):
            a, b = (pipeline.run(pathlib.Path(tmp) / n / rid, method, llm) for n in ("with_spec", "no_spec"))
            bad_spec = {tuple(sorted(r["mail_ids"])) for r in a["companies"] if any(x["rule"] == "spec" for x in r["reasons"])}
            rows = []
            for r in b["companies"]:
                why = [*(["spec"] if tuple(sorted(r["mail_ids"])) in bad_spec else []), *dict.fromkeys(REASON.get(x["rule"], x["rule"]) for x in r["reasons"])]
                rows.append({"company": r["company"], "mail_ids": r["mail_ids"], "binding_mail_id": r["binding_mail_id"], "verdict": "not_eligible" if why else VERDICT[r["verdict"]], "reasons": why,
                             "missing": list(dict.fromkeys(MISS[k] for k in r["missing"] if k in MISS)), "landed_cost_usd": r["landed_cost"]["per_unit"] if r["landed_cost"] else None})
            best = [{k: s[k] for k in ("company", "mail_ids")} for s in sorted((s for s in rows if s["verdict"] == "comparable"), key=lambda s: s["landed_cost_usd"])]
            requests.append({"request_id": rid, "chosen": best[0] if best else None, "runner_up": best[1] if len(best) > 1 else None, "suppliers": rows})
            fields = per_mail(pathlib.Path(tmp) / "no_spec" / rid, method, llm)
            mails += [{"mail_id": i, "is_quote": True, "request_id": rid, "fields": f} for i, f in fields.items()]
    return {"method": method, "mails": sorted(mails, key=lambda m: m["mail_id"]), "requests": requests}


def marks(result: dict, corrected: bool = True) -> dict:
    """打分。corrected=False：用考前封存的那份标准答案（有一格漏标，见 truth.json 的 corrections）。"""
    from . import exam_b_score as s
    fix = s.G["corrections"]
    for x in fix:
        next(m for m in s.G["mails"] if m["mail_id"] == x["mail_id"])["terms"][x["term"]] = x["now" if corrected else "was"]
    out, wrong, rows = s.score(result)
    wrong = [[f"{{{', '.join(sorted(ast.literal_eval(x)))}}}" if str(x).startswith("{") else x for x in w] for w in wrong]      # 集合的顺序每次不同，排好再写
    return {**out, "读错的": [" ".join(map(str, w)) for w in wrong], "判错的": [" ".join(map(str, r)) for r in rows if r[2] != r[6] or set(r[3]) != set(r[7] or [])]}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["full", "rules", "onestep", "lowest"], default="full")
    ap.add_argument("--frozen", action="store_true", help="给冻结版当时交的卷打分")
    a = ap.parse_args()
    res = load(STORED / f"b_{a.method}_frozen.json") if a.frozen else answer(a.method)
    print(json.dumps(marks(res, corrected=not a.frozen), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
