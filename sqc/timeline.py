"""把一家公司的几封信按时间叠起来：补充、改价、撤回、退回原报价。"""
from __future__ import annotations

import copy
import re

from . import clauses as c
from .numbers import digits, plain
from .readers import GO_BACK, SAME_REST, sentences

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界


def _field(value, quote: str, mail_id: str, how: str = "") -> dict:
    return {"value": value, "quote": quote, "mail_id": mail_id, **({"how": how} if how else {})}


def read_fields(reading: dict, mail: dict, text: str, req: dict, tables: dict, country: str | None) -> dict:
    """把一封信的原话变成值。读不出值的不放进来。"""
    q, mid, out = reading["quotes"], mail["id"], {}
    packs = c.pack_sizes(text, req.get("quantity"))
    whole = mail["subject"] + "\n" + text

    # 单价，可能有几档
    rows, said = [], c.stated_currency(whole)
    for line in q["price_lines"]:
        i = text.find(line)
        before, after = (plain(text[max(0, i - 24):i]), plain(text[i + len(line):i + len(line) + 24])) if i >= 0 else ("", "")
        gone = bool(c.OLD_BEFORE.search(before) or c.OLD_AFTER.search(after))      # “不是 8.60”“4.50 作废”
        got = c.read_prices(line, req, packs, trusted=True)
        if len(got) == 1 and (got[0]["currency"] is None or not got[0]["per_word"]):      # 只抄了“44.28”：连整句一起读，补上币种和“每打”
            whole_line = c.read_prices(_sentence_of(line, text), req, packs, trusted=True)
            got = [{**p, "min_qty": got[0]["min_qty"] or p["min_qty"]} for p in whole_line if p["amount"] == got[0]["amount"]][:1] or got
        for p in got:
            rows.append({**p, "old": p["old"] or gone, "quote": line})
    if rows:
        rows = _settle(rows, text)
        out["price"] = _field(_price_rows(rows, said, country), rows[0]["quote"], mid)

    # 交货条件和地点
    for s in [*q["trade_term"], *([] if q["trade_term"] else q["price_lines"])]:
        hit = c.read_term(s)
        if hit and s in text and c.read_term(_sentence_of(s, text)) is None:
            continue                                  # 整句说的是“FOB 或 CIF 都可以”
        if hit:
            # 同一个条件可能写了几处，港口只在其中一处写明，所以带这个条件的行都看一遍
            place, said_at = None, s
            for line in [_line_of(s, text), s, *text.split("\n")]:
                again = c.read_term(line)
                got = c.read_place(line, hit[0], req, tables, text) if again and again[0] == hit[0] else None
                if got and (place is None or place.get("conflict")):
                    place, said_at = got, s if s in line else line.strip()
                if place and not place.get("conflict"):
                    break
            out["term"] = _field({"code": hit[0], **(place or {"place": None, "at_door": False})}, said_at, mid)
            if place and not place.get("conflict"):
                break
    if "term" not in out or not out["term"]["value"].get("place"):      # “改从上海出”这种只换港口的补充
        m = re.search(r"(?:改从|改在|改到|从|ship(?:ping|ped)? from|load(?:ing|ed)? (?:at|from)|change(?:d)? (?:the )?port to)\s*[^\n，。,.]{0,20}", plain(text), I)
        near = c.places_in(m.group(), tables) if m else []
        if near and "term" not in out:
            out["port_only"] = _field(near[0][2], m.group(), mid)

    price = None
    if out.get("price"):
        r0 = out["price"]["value"][0]
        price = (r0["each"], r0["currency"]) if r0["each"] else None
    for s in q["moq"]:
        v = c.read_quantity(s, req, packs, price, sure=True)
        if v:
            out["moq"] = _field(v, s, mid)
            break
    trip = req.get("rules", {}).get("lead_time_counts") == "to_warehouse"
    for s in q["lead_time"]:
        v = c.read_days(s, trip)
        if v is not None:
            out["lead_time"] = _field(v, s, mid)
            break
    for s in q["payment"]:
        v = c.read_payment(s)
        if v:
            out["payment"] = _field(v, s, mid)
            break
    if "payment" not in out and len(q["payment"]) > 1:
        v = c.read_payment(" ".join(q["payment"]))
        if v:
            out["payment"] = _field(v, " … ".join(q["payment"]), mid)
    for s in q["warranty"]:
        v = c.read_months(s)
        if v is not None:
            out["warranty"] = _field(v, s, mid)
            break
    certs = [(c.read_certificates(_sentence_of(s, text), req), s) for s in q["certificates"]]      # 看整句：“需要 FDA 的话请说”不算有
    certs = [(v, s) for v, s in certs if v]
    if certs:
        lack = [x for v, _ in certs for x in v["lacking"]]
        held = [x for v, _ in certs for x in v["held"] if x not in lack]
        vague = [x for v, _ in certs for x in v["vague"] if x not in lack + held]
        out["certificates"] = _field({"held": list(dict.fromkeys(held)), "lacking": list(dict.fromkeys(lack)), "vague": list(dict.fromkeys(vague))},
                                     " … ".join(s for _, s in certs), mid)
    for s in q["valid_until"]:
        v = c.read_valid_until(s, mail["date"])
        if v:
            out["valid_until"] = _field(v, s, mid)
            break
    cur = out["price"]["value"][0]["currency"] if "price" in out else None
    extra = [(e, s) for s in q["extra_costs"] for e in c.read_extra(s, cur)]
    if extra:
        out["extras"] = _field([e for e, _ in extra], " … ".join(dict.fromkeys(s for _, s in extra)), mid)
    if re.search(r"含税|tax(?:es)? included|incl(?:uding|\.)? (?:gst|vat|tax)|(?:gst|vat) (?:is )?included", plain(text), I) and not re.search("不含税|未税", text):
        out["tax_included"] = _field(True, "", mid)
    return out


def _sentence_of(s: str, text: str) -> str:
    return next((x for x in sentences(text) if s in x), s)


def _line_of(s: str, text: str) -> str:
    i = text.find(s)
    if i < 0:
        return s
    a, b = text.rfind("\n", 0, i) + 1, text.find("\n", i + len(s))
    return text[a:b if b >= 0 else len(text)]


FINAL = re.compile(r"改成|改为|应为|应该|实际|错误|正确|有误|actually|mistake|error|oops|最终|最后|特价|申请|可以做到|更正|应该是|新价|作废|\bps\b|p\.s|correct|revis|final|best (?:price|we can)|instead|now\b|special", I)


def _settle(rows: list[dict], text: str) -> list[dict]:
    """同一封信里写了几个价：去掉已经作废的；同一档写了两次，后写的算；另写了一个最终价，就用最终价。"""
    rows = [r for r in rows if not r["old"]] or rows
    steps, single = [r for r in rows if r["min_qty"]], [r for r in rows if not r["min_qty"]]
    if single and len(rows) > 1:
        last = rows[-1]
        if not last["min_qty"] and FINAL.search(_line_of(last["quote"], text)):
            return [last]
        if len({r["min_qty"] for r in steps}) < 2:
            return rows[:1]
        rows = steps
    by_step = {r["min_qty"]: r for r in rows}           # 同一档，后写的盖住前面的
    return list(by_step.values()) if len(steps) == len(rows) else rows


def _price_rows(rows: list[dict], said, country) -> list[dict]:
    """每一行：从多少件起、每件多少钱、什么币种，以及换算算式。"""
    out = []
    for r in rows:
        cur, note = r["currency"], ""
        if cur is None and said:
            cur, note = said[0], f"币种写在：{said[1]}"
        if cur == "CNY" and country == "JP" and re.search("[¥￥]", r["quote"]):
            cur, note = "JPY", "日本供应商写的 ¥ 按日元算"
        if cur == "$" and said:
            cur, note = said[0], f"币种写在：{said[1]}"
        if cur == "$":
            cur, note = (None, "只写了 $，供应商所在地的本国货币也写成 $") if country in c.DOLLAR_COUNTRIES else ("USD", "只写了 $，按美元算")
        each = r["amount"] / r["per"] if r["per"] else None
        how = f"{r['amount']:g} ÷ {r['per']:.6g} 件" if r["per"] and abs(r["per"] - 1) > 1e-9 else ""
        out.append({"min_qty": r["min_qty"], "max_qty": r.get("max_qty"), "each": round(each, 6) if each is not None else None, "currency": cur, "missing": r["missing"],
                    "per_word": r["per_word"], "quote": r["quote"], "how": how, "note": note})
    return out


def price_for(rows: list[dict], qty: int) -> dict:
    """按要买的数量取对应的一档。最高一档写了上限、要买的又超过它，就是这个数量没报价，不拿上一档顶替。"""
    tiers = sorted((r for r in rows if r["min_qty"]), key=lambda r: r["min_qty"])
    if len(rows) > 1 and len(tiers) == len(rows) and len({r["min_qty"] for r in tiers}) == len(tiers):
        fit = [r for r in tiers if r["min_qty"] <= qty]
        hit = (fit or tiers)[-1 if fit else 0]
    else:
        hit = rows[0]
    if hit is (tiers[-1] if len(rows) > 1 and tiers else hit) and hit.get("max_qty") and hit["min_qty"] and qty > hit["max_qty"]:
        return {**hit, "each": None, "missing": "unit_price"}
    return hit


def tier_floor(rows: list[dict]) -> int | None:
    """有阶梯价时，最低一档的起点就是起订量。"""
    q = [r["min_qty"] for r in rows if r["min_qty"]]
    if q and min(q) <= 1:                             # 最低一档写的是“500 件以下”，看不出起订量
        return None
    return int(min(q)) if len(rows) > 1 and len(q) == len(rows) and len(set(q)) == len(q) else None


def relative_change(text: str) -> float | None:
    """“在原价上再降 5%”。返回乘数。"""
    t = digits(text)
    m = re.search(r"(?:reduc\w+|lower\w*|discount|cut|off|降|优惠|让利|下调)[^\d%\n]{0,30}(\d+(?:\.\d+)?)\s*%|(\d+(?:\.\d+)?)\s*%\s*(?:off|discount|less|lower)", t, I)
    if m:
        return 1 - float(m.group(1) or m.group(2)) / 100
    m = re.search(r"(?:increas\w+|rais\w+|rise|涨|上调|加价)[^\d%\n]{0,30}(\d+(?:\.\d+)?)\s*%|(\d+(?:\.\d+)?)\s*%\s*(?:higher|more|increase)", t, I)
    return 1 + float(m.group(1) or m.group(2)) / 100 if m else None


def _merge_price(old: dict | None, new: dict, qty: int, same_terms: bool) -> dict:
    if not old:
        return new
    rows, was = copy.deepcopy(new["value"]), old["value"]
    for r in rows:                                    # 改价的信常常不再写币种和单位，沿用上一封
        if r["currency"] is None and same_terms and "$" not in r["note"]:
            r["currency"] = was[0]["currency"]
            r["note"] = "币种沿用上一封" if was[0]["currency"] else r["note"]
    if len(rows) == 1 and tier_floor(was) and rows[0]["min_qty"]:
        keep = copy.deepcopy(was)
        hit = price_for(keep, int(rows[0]["min_qty"]))
        if not any(r is hit for r in keep):           # 补报了原来没有的更高一档
            return {**new, "value": keep + rows}
        hit.update({k: rows[0][k] for k in ("each", "currency", "quote", "how", "note", "missing")})
        return {**new, "value": keep}
    return {**new, "value": rows}


def build(items: list[dict], req: dict) -> dict:
    """items 按时间排好：[{mail, reading, fields, text, sender_key}]。返回最后有效的一份报价和经过。"""
    state: dict = {}
    alive: list[str] = []                             # 现在这份报价由哪几封信组成
    saved: list[tuple[str, str, dict, list]] = []     # (日期, 邮件号, 当时的状态, 当时的 alive)
    status, history, sender = "none", [], None
    for it in items:
        kind, f, mid, date = it["reading"]["kind"], dict(it["fields"]), it["mail"]["id"], it["mail"]["date"][:10]
        full = "price" in f and "term" in f and len(set(f) & {"moq", "lead_time", "payment", "warranty"}) >= 2
        if kind == "go_back" and len(saved) < 2 and not GO_BACK.search(plain(it["text"])):
            kind = "withdrawal"                       # 只报过一次，收回的就是那一次
        if kind == "go_back" and saved and not full:
            back = _which_earlier(it["text"], saved)
            state, status, alive = copy.deepcopy(back[2]), "live", list(back[3])
            saved.append((date, mid, copy.deepcopy(state), list(alive)))
            history.append({"mail_id": mid, "date": date, "what": f"退回 {back[0]} 的报价（{back[1]}）"})
            continue
        if kind == "withdrawal":
            status = "withdrawn"
            history.append({"mail_id": mid, "date": date, "what": "撤回报价", "quote": _status_quote(it)})
            continue
        mult = relative_change(it["text"]) if "price" not in f and state.get("price") and kind == "change" else None
        if not f and not mult:
            history.append({"mail_id": mid, "date": date, "what": "没有新的条款"})
            continue
        fresh = kind == "replace" or status == "withdrawn" or not state or (full and sender and it["sender_key"] != sender)
        same = kind == "change" or bool(SAME_REST.search(plain(it["text"])))
        if fresh and not (kind == "replace" and same):
            what = "第一次报价" if not saved else "重新报价，前面的作废" if kind == "replace" or status == "withdrawn" else "同一家公司换了发件人报价，用这一份"
            state, alive = {}, []
        else:
            what = "改了：" + "、".join(_NAMES[k] for k in f if k in _NAMES)
        if "port_only" in f:
            p = f.pop("port_only")
            if state.get("term"):
                state["term"] = {**p, "value": {**state["term"]["value"], "place": p["value"], "conflict": False}}
        if mult:
            old = copy.deepcopy(state["price"])
            for r in old["value"]:
                if r["each"] is not None:
                    r["how"] = f"{r['each']:g} × {mult:g}"
                    r["each"] = round(r["each"] * mult, 6)
            state["price"] = {**old, "mail_id": mid, "quote": _status_quote(it)}
            what = f"在原价上乘以 {mult:g}"
        if "price" in f and "valid_until" not in f:
            state.pop("valid_until", None)            # 有了新价，旧价的有效期就不算了
        for k, v in f.items():
            if k == "price":
                state[k] = _merge_price(state.get(k), v, req["quantity"], same)
            elif k == "term" and not v["value"].get("place") and state.get("term", {}).get("value", {}).get("code") == v["value"]["code"]:
                continue                              # 后来的信只写了 FOB，港口沿用前面的
            elif k == "certificates" and state.get(k):
                a, b = state[k]["value"], v["value"]
                held = [x for x in dict.fromkeys(a["held"] + b["held"]) if x not in b["lacking"]]
                state[k] = {**v, "value": {"held": held, "lacking": [x for x in dict.fromkeys(a["lacking"] + b["lacking"]) if x not in b["held"]],
                                           "vague": [x for x in dict.fromkeys(a["vague"] + b["vague"]) if x not in held]}}
            else:
                state[k] = v
        status, sender, alive = "live", it["sender_key"], [*alive, mid]
        saved.append((date, mid, copy.deepcopy(state), list(alive)))
        history.append({"mail_id": mid, "date": date, "what": what})
    return {"status": status, "fields": state, "history": history, "alive": alive}


_NAMES = {"price": "单价", "term": "交货条件", "moq": "起订量", "lead_time": "交期", "payment": "付款", "warranty": "质保", "certificates": "证书",
          "valid_until": "有效期", "extras": "一次性费用", "port_only": "港口"}


def _status_quote(it: dict) -> str:
    from .readers import WITHDRAW
    if it["reading"].get("status"):
        return it["reading"]["status"]
    return next((s for s in sentences(it["text"]) if WITHDRAW.search(plain(s)) or GO_BACK.search(plain(s)) or relative_change(s)), "")


def _which_earlier(text: str, saved: list) -> tuple:
    """退回哪一份：写了日期就按日期，写了 original、最初就用第一份，否则用上一份。"""
    from .readers import UNDO, WITHDRAW
    rank = lambda s: 0 if GO_BACK.search(s) else 2 if UNDO.search(s) or WITHDRAW.search(s) else 1      # 先看说“仍按某日报价”的那一句，最后才看说撤回的那一句
    dated = [(rank(plain(s)), c.read_valid_until(s, saved[-1][0])) for s in sentences(text) if re.search(r"\d", s)]
    day = next((d for _, d in sorted((x for x in dated if x[1]), key=lambda x: x[0])), None)
    hit = next((s for s in saved if day and s[0] == day), None)
    if hit:
        return hit
    if re.search(r"original|first|initial|原来|最初|原先|第一|原报价", text, I) or len(saved) < 2:
        return saved[0]
    return saved[-2]
