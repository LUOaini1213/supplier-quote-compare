"""从一个文件夹（采购要求 + 邮件）到一份结果。三种做法共用同一个输出格式。"""
from __future__ import annotations

import json
import pathlib
import re

from . import ask, companies
from .cost import load_tables
from .judge import judge
from .llm import LLM
from .mailbox import PUBLIC_MAIL, SMALL, domain, load_mails, other_product, own_text, pick
from .readers import read_by_model, read_by_rules
from .timeline import build, read_fields

METHODS = {"full": "大模型抄原话，程序核对和计算", "rules": "只用关键词规则", "onestep": "同一个大模型一步作答", "lowest": "直接选标价最低"}


def load_request(folder: str | pathlib.Path) -> dict:
    req = json.loads((pathlib.Path(folder) / "request.json").read_text(encoding="utf-8-sig"))
    for k in ("product", "quantity", "destination", "today"):
        if k not in req:
            raise SystemExit(f"request.json 里缺 {k}")
    req.setdefault("unit", "pcs")
    req.setdefault("report_currency", "USD")
    req.setdefault("rules", {})
    return req


def read_all(mails: list[dict], req: dict, method: str, llm: LLM | None) -> dict[str, dict]:
    out = {}
    for m in mails:
        text = own_text(m)
        out[m["id"]] = read_by_model(m, text, req, llm) if method == "full" else read_by_rules(m, text, req)
    return out


def run(folder: str | pathlib.Path, method: str = "full", llm: LLM | None = None) -> dict:
    folder = pathlib.Path(folder)
    req, tables, mails = load_request(folder), load_tables(folder), load_mails(folder)
    picked = pick(mails, req)
    use = [m for m in mails if picked[m["id"]][0]]
    texts = {m["id"]: own_text(m) for m in mails}
    mailbox = {"total": len(mails), "picked": [m["id"] for m in use],
               "left_out_but_like_a_quote": [i for i, (ok, why) in picked.items() if not ok and why == "像报价，但没提到要买的产品"],
               "why": {i: why for i, (ok, why) in picked.items() if ok}}
    if method == "onestep":
        from .baselines import onestep
        return {**_head(req, method, mailbox), **onestep(use, texts, req, tables, llm)}
    if method == "lowest":
        from .baselines import lowest
        return {**_head(req, method, mailbox), **lowest(use, texts, req, tables)}

    readings = read_all(use, req, method, llm)
    others = {m["id"]: other_product(m, texts[m["id"]], readings[m["id"]].get("product"), req) for m in use}
    if len(mails) > SMALL:                               # 大邮箱里，读过才知道报的是别的东西的，拿掉；小文件夹里只提醒
        use = [m for m in use if not others[m["id"]]]
    mailbox["picked"], mailbox["other_products"] = [m["id"] for m in use], {i: p for i, p in others.items() if p}
    by_id = {m["id"]: m for m in use}
    rows = []
    for g in companies.group(use, texts):
        gm = [by_id[i] for i in g["mail_ids"]]
        country = companies.country_of("\n".join(texts[m["id"]] for m in gm), g["traits"]["address"], tables)
        items = [{"mail": m, "reading": readings[m["id"]], "text": texts[m["id"]], "sender_key": m["email"] if domain(m) in PUBLIC_MAIL else domain(m),
                  "fields": read_fields(readings[m["id"]], m, texts[m["id"]], req, tables, country)} for m in gm]
        if not any(it["fields"].get("price") or it["fields"].get("term") for it in items) and not any(it["reading"]["kind"] in ("withdrawal", "go_back") for it in items):
            continue                                  # 问问题、寄样品之类，没有报价
        built = build(items, req)
        res = judge(built, req, tables, [(m["id"], texts[m["id"]]) for m in gm if m["id"] in built["alive"]], country)
        rows.append(_company_row(g, gm, readings, built, res, req, texts))
        rows[-1]["warnings"] += [f"邮件 {i} 报的是「{others[i]}」，和要买的产品名对不上，请核对" for i in g["mail_ids"] if others[i]]
    rows = _same_names(rows)
    return {**_head(req, method, mailbox), **_choose(rows), "companies": rows,
            "dropped_quotes": sum(len(r["dropped"]) for r in readings.values())}


def _head(req: dict, method: str, mailbox: dict) -> dict:
    return {"request_id": req.get("id", ""), "method": method, "report_currency": req["report_currency"], "mailbox": mailbox}


def _binding_mail(built: dict, gm: list[dict]) -> dict:
    f = built["fields"].get("price") or built["fields"].get("term")
    return next((m for m in gm if f and m["id"] == f["mail_id"]), gm[-1])


def _company_row(g, gm, readings, built, res, req, texts) -> dict:
    told = {m["id"]: readings[m["id"]].get("company") for m in gm}
    names = [companies.company_name(m, texts[m["id"]], told[m["id"]]) for m in gm]
    main = _binding_mail(built, gm)
    legal = [n for n in names if companies.LEGAL.search(n)] or names
    name = names[gm.index(main)] if companies.LEGAL.search(names[gm.index(main)]) else max(legal, key=len)
    others = [n for n in dict.fromkeys(names) if companies.norm_name(n) != companies.norm_name(name)]
    lang = ask.language([texts[m["id"]] for m in gm])
    warnings = [f"和邮件 {j} 有一样特征相同（{companies.TRAIT_NAMES[k]}），只有一样，没有合并" for j, k in g["near"]]
    if res["landed_cost"]:
        warnings += res["landed_cost"]["notes"]
    return {"company": name, "other_names": others, "senders": list(dict.fromkeys(m["email"] for m in gm)), "mail_ids": [m["id"] for m in gm],
            "binding_mail_id": main["id"], "binding_sender": main["email"],
            "merged_because": sorted(companies.TRAIT_NAMES.get(x, "同一个网址后缀") for x in g["because"]),
            "verdict": res["verdict"], "reasons": res["reasons"], "missing": res["missing"], "not_stated": res["not_stated"], "table_gaps": res["gaps"],
            "fields": res["fields"], "landed_cost": res["landed_cost"], "history": built["history"], "warnings": warnings,
            "follow_up": ask.draft(res, req, name, re.split(r"[<(]", main["from"])[0].strip() or name, lang, main["date"][:10])}


def _same_names(rows: list[dict]) -> list[dict]:
    """名字一样但没有并到一起的，提醒一句。"""
    for r in rows:
        twin = [x["company"] for x in rows if x is not r and companies.norm_name(x["company"]) == companies.norm_name(r["company"])]
        if twin:
            r["warnings"].append("另有一行公司名相同，但对得上的特征不到两样，没有合并，请核对")
    return rows


def _choose(rows: list[dict]) -> dict:
    ok = sorted((r for r in rows if r["verdict"] == "comparable"), key=lambda r: r["landed_cost"]["per_unit"])
    order = {"comparable": 0, "cannot_compare_yet": 1, "does_not_meet": 2}
    rows.sort(key=lambda r: (order[r["verdict"]], r["landed_cost"]["per_unit"] if r["landed_cost"] else 9e9, r["company"]))
    return {"chosen_company": ok[0]["company"] if ok else None, "chosen_mail_id": ok[0]["binding_mail_id"] if ok else None,
            "chosen_sender": ok[0]["binding_sender"] if ok else None, "chosen_landed_cost": ok[0]["landed_cost"]["per_unit"] if ok else None,
            "runner_up": ok[1]["company"] if len(ok) > 1 else None, "runner_up_landed_cost": ok[1]["landed_cost"]["per_unit"] if len(ok) > 1 else None,
            "still_open": [r["company"] for r in rows if r["verdict"] == "cannot_compare_yet"]}
