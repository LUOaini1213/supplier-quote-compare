"""三种结论：可以比；不符合（写明哪条）；还不能比（写明缺什么）。缺了需要的条款，就不给到手成本。"""
from __future__ import annotations

import re

from . import clauses as c
from .cost import TableGap, landed_cost
from .numbers import digits, plain
from .timeline import price_for, tier_floor

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界

DEFAULT_MUST = ["unit_price", "currency", "trade_term", "named_place", "moq", "lead_time", "payment"]
NAMES = {"unit_price": "单价", "currency": "币种", "pack_size": "一箱（包）有几件", "unit_weight": "每件多重", "trade_term": "交货条件", "named_place": "交货地点或港口",
         "moq": "起订量", "lead_time": "交期", "payment": "付款方式", "warranty": "质保", "certificates": "证书", "quote_valid": "报价有效期", "spec": "规格"}
RULE_ORDER = ["withdrawn", "quote_valid", "spec", "certificates", "payment", "lead_time", "moq", "warranty", "price_limit", "trade_term"]


def must_state(req: dict) -> list[str]:
    """这次采购需要供应商写明哪些条款。"""
    if req.get("must_state") is not None:
        return list(req["must_state"])
    r, need = req.get("rules", {}), list(DEFAULT_MUST)
    if r.get("min_warranty_months"):
        need.append("warranty")
    if r.get("required_certificates"):
        need.append("certificates")
    return need + [f"spec:{s['name']}" for s in r.get("specs", [])]


def flat_fields(state: dict, req: dict) -> dict:
    """整理成对外的条款表：每项有值、原话、邮件号。"""
    out: dict = {}
    if "price" in state:
        rows, p = state["price"]["value"], price_for(state["price"]["value"], req["quantity"])
        src = {"quote": p["quote"], "mail_id": state["price"]["mail_id"]}
        if p["min_qty"] and p["min_qty"] > req["quantity"] and "moq" in state and state["moq"]["value"] <= req["quantity"]:
            p = {**p, "each": None, "missing": "unit_price"}      # 起订量够了，但最低一档的起点比要买的还多：这个数量没报价
        if p["each"] is not None:
            out["unit_price"] = {"value": p["each"], **src, **({"how": p["how"]} if p["how"] else {})}
        elif p["missing"]:
            out["_missing_unit"] = {"value": p["missing"], "per_word": p["per_word"], **src}
        if p["currency"]:
            out["currency"] = {"value": p["currency"], **src, **({"how": p["note"]} if p["note"] else {})}
        elif p["note"]:
            out["_currency_note"] = {"value": p["note"], **src}
        if len(rows) > 1 or rows[0].get("max_qty"):
            out["price_steps"] = {"value": [{"from": r["min_qty"], "to": r.get("max_qty"), "each": r["each"], "currency": r["currency"]} for r in rows], **src}
        if "moq" not in state and tier_floor(rows):
            out["moq"] = {"value": tier_floor(rows), **src, "how": "阶梯价的最低一档"}
    if "term" in state:
        t = state["term"]
        src = {"quote": t["quote"], "mail_id": t["mail_id"]}
        out["trade_term"] = {"value": t["value"]["code"], **src}
        if t["value"].get("place") and not t["value"].get("conflict"):
            out["named_place"] = {"value": t["value"]["place"], "at_door": t["value"].get("at_door", False), **src}
        elif t["value"].get("conflict"):
            out["_place_conflict"] = {"value": t["value"]["place"], "zh": t["value"].get("zh", t["value"]["place"]), "near_us": t["value"].get("near_us", False), **src}
    for k in ("moq", "lead_time", "payment", "warranty", "certificates", "valid_until", "extras"):
        if k in state:
            out[{"lead_time": "lead_time_days", "warranty": "warranty_months"}.get(k, k)] = state[k]
    return out


KEY = {"lead_time": "lead_time_days", "warranty": "warranty_months"}


def check_specs(req: dict, texts: list[tuple[str, str]]) -> tuple[list[dict], list[str]]:
    """规格：accept 里的说法，词都出现在同一句就算符合；提到这个属性却对不上，算不符合；完全没提，算缺。"""
    bad, missing = [], []
    for s in req.get("rules", {}).get("specs", []):
        ok, said = None, None
        words = s.get("words") or [s["name"]]
        for mid, text in reversed(texts):
            for sent in [x for x in re.split(r"\n|(?<=[。；;!！])|(?<=[a-z)])\.\s", text) if x.strip()]:
                n = COMPARED.sub(" ", _norm(sent))        # “比热镀锌便宜”说的不是自己
                if any(_has(n, a) for a in s.get("reject", [])):
                    said = said or (mid, sent.strip())
                elif any(_has(n, a) for a in s.get("accept", [])):
                    ok = ok or (mid, sent.strip())
                elif any(_norm(w) in n for w in words):
                    said = said or (mid, sent.strip())
            if ok or said:
                break
        if ok and not (said and any(_has(_norm(said[1]), a) for a in s.get("reject", []))):
            continue
        if said:
            bad.append({"rule": "spec", "text": f"{s['name']}：要的是「{(s.get('accept') or ['—'])[0]}」，对方写的不一样", "mail_id": said[0], "quote": said[1]})
        else:
            missing.append(f"spec:{s['name']}")
    return bad, missing


COMPARED = re.compile(r"\b(?:than|instead of|rather than|not)\b[^,.;]{0,40}|(?:比|不是|而非)[^,。;]{0,12}", re.I)


def _norm(s: str) -> str:
    s = plain(s).lower().replace("anodis", "anodiz").replace("grey", "gray").replace("colour", "color").replace("aluminium", "aluminum")
    return re.sub(r"[\s\-_/]+", " ", s)


def _has(sentence: str, phrase: str) -> bool:
    return all(w in sentence for w in _norm(phrase).split())


def judge(built: dict, req: dict, tables: dict, texts: list[tuple[str, str]], origin_country: str | None = None) -> dict:
    """返回 verdict、reasons、missing、fields、landed_cost。"""
    if built["status"] == "withdrawn":
        h = next(x for x in reversed(built["history"]) if x["what"] == "撤回报价")
        return {"verdict": "does_not_meet", "reasons": [{"rule": "withdrawn", "text": "供应商撤回了报价", "mail_id": h["mail_id"], "quote": h.get("quote", "")}],
                "missing": [], "not_stated": [], "fields": {}, "landed_cost": None, "gaps": []}
    f, r, qty = flat_fields(built["fields"], req), req.get("rules", {}), req["quantity"]
    reasons, missing, gaps = [], [], []

    def broken(rule: str, text: str, key: str) -> None:
        reasons.append({"rule": rule, "text": text, "mail_id": f[key]["mail_id"], "quote": f[key]["quote"]})

    v = f.get("valid_until")
    if v and v["value"] < req["today"]:
        broken("quote_valid", f"报价只到 {v['value']}，今天是 {req['today']}，已经过期", "valid_until")
    bad, spec_missing = check_specs(req, texts)
    reasons += bad
    need_cert = r.get("required_certificates", [])
    if need_cert and "certificates" in f:
        cv = f["certificates"]["value"]
        has = lambda x, bag: any(a.strip() in cv[bag] for a in x.split("|"))
        vague = [x for x in need_cert if not has(x, "held") and has(x, "vague")]
        lack = [x.replace("|", " 或 ") for x in need_cert if not has(x, "held") and not has(x, "vague") and (has(x, "lacking") or "any" in cv["lacking"])]
        silent = [x for x in need_cert if not has(x, "held") and not has(x, "vague") and not has(x, "lacking")]      # 只列了别的证书，没提这一张：不猜，要问
        if lack:
            broken("certificates", f"要 {'、'.join(need_cert)}，对方没有 {'、'.join(lack)}", "certificates")
        elif vague or silent:
            missing.append("certificates")
    if "payment" in f:
        p = f["payment"]["value"]
        if r.get("max_deposit_percent") is not None and p["deposit_percent"] > r["max_deposit_percent"]:
            broken("payment", f"要先付 {p['deposit_percent']:g}%，超过上限 {r['max_deposit_percent']:g}%", "payment")
        elif r.get("min_credit_days") and p["credit_days"] < r["min_credit_days"]:
            broken("payment", f"账期 {p['credit_days']} 天，少于要求的 {r['min_credit_days']} 天", "payment")
        elif r.get("allow_lc") is False and p.get("lc"):
            broken("payment", "对方要求信用证，采购要求不接受", "payment")
    if "lead_time_days" in f and r.get("max_lead_days") is not None and f["lead_time_days"]["value"] > r["max_lead_days"]:
        broken("lead_time", f"交期 {f['lead_time_days']['value']} 天，超过上限 {r['max_lead_days']} 天", "lead_time_days")
    if "moq" in f and f["moq"]["value"] > qty:
        broken("moq", f"起订量 {f['moq']['value']:,} 件，大于要买的 {qty:,} 件", "moq")
    if "warranty_months" in f and r.get("min_warranty_months") and f["warranty_months"]["value"] < r["min_warranty_months"]:
        broken("warranty", f"质保 {f['warranty_months']['value']} 个月，少于要求的 {r['min_warranty_months']} 个月", "warranty_months")
    if "trade_term" in f and r.get("allowed_terms") and f["trade_term"]["value"] not in r["allowed_terms"]:
        broken("trade_term", f"交货条件是 {f['trade_term']['value']}，要求 {'、'.join(r['allowed_terms'])}", "trade_term")

    not_stated = [k for k in [*DEFAULT_MUST, "warranty", "certificates"] if KEY.get(k, k) not in f]
    for k in must_state(req):
        if k.startswith("spec:"):
            continue
        if KEY.get(k, k) not in f and k not in missing:
            if k == "unit_price" and "_missing_unit" in f:
                missing.append(f["_missing_unit"]["value"])
            else:
                missing.append(k)
    missing += spec_missing
    if "unit_price" not in f and not any(k in missing for k in ("unit_price", "pack_size", "unit_weight")):
        missing.insert(0, "unit_price")
    for k in ("currency", "trade_term"):              # 算钱离不开这两项，采购要求里没列也一样
        if KEY.get(k, k) not in f and k not in missing:
            missing.append(k)

    cost = None
    if not missing:
        quote = {"unit_price": f["unit_price"]["value"], "currency": f["currency"]["value"], "trade_term": f["trade_term"]["value"],
                 "named_place": f.get("named_place", {}).get("value"), "at_door": f.get("named_place", {}).get("at_door", False),
                 "extras": f.get("extras", {}).get("value", []), "origin_country": origin_country, "tax_included": "tax_included" in built["fields"]}
        try:
            cost = landed_cost(quote, req, tables)
        except TableGap as e:
            gaps.append(str(e))
    limit = r.get("max_landed_cost")
    if cost and limit and cost["per_unit"] > limit:
        reasons.append({"rule": "price_limit", "text": f"到手成本每件 {cost['per_unit']:g}，超过上限 {limit:g}", "mail_id": f["unit_price"]["mail_id"], "quote": f["unit_price"]["quote"]})
    reasons.sort(key=lambda x: RULE_ORDER.index(x["rule"]))
    verdict = "does_not_meet" if reasons else "cannot_compare_yet" if missing or gaps else "comparable"
    return {"verdict": verdict, "reasons": reasons, "missing": missing, "not_stated": not_stated, "fields": f, "landed_cost": cost, "gaps": gaps}


def missing_name(k: str) -> str:
    return f"规格：{k[5:]}" if k.startswith("spec:") else NAMES.get(k, k)
