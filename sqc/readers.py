"""两种读法，交出来的东西一样：每个条款对应邮件里的一句原话。

read_by_rules：只用关键词。
read_by_model：本机大模型抄原话；程序在邮件里找不到的，丢掉。
原话变成数字，两种读法用同一套程序（clauses.py）。
"""
from __future__ import annotations

import re

from . import clauses as c
from .numbers import digits, plain

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界

FIELDS = ["price_lines", "trade_term", "moq", "lead_time", "payment", "warranty", "certificates", "valid_until", "extra_costs"]

WITHDRAW = re.compile(r"\bwithdraw|\bwithdrawn\b|(?:disregard|ignore|cancel|void)\s+(?:our|my|the|this|that)\s+(?:\w+\s+){0,3}(?:offer|quot\w+|price|prices|proposal|e?mail|sheet|figures|numbers)|(?:offer|quotation|quote)\s+(?:is|has been|was)\s+(?:cancelled|withdrawn|void)|no longer (?:able to )?(?:offer|supply|produce)|"
                      r"(?:can ?not|can't|unable to|not able to) (?:supply|take (?:new |any )?orders|accept (?:new |any )?orders|fulfil)|(?:are|is) withdrawn|"
                      r"作废|撤回|撤销报价|取消(?:本次|这次|之前的)?报价|无法供货|供不了货|接不了单|不能接单|不再(?:生产|供应)", I)
GO_BACK = re.compile(r"(?:original|earlier|first|previous|prior|initial)\s+(?:\w+\s+){0,2}(?:quot\w+|offer|price|sheet|terms|proposal)[^.\n]{0,40}(?:stands?|remains?|holds?|still (?:valid|applies)|applies|is binding|in force)|"
                     r"(?:go|going) back to (?:our|the) (?:original|earlier|first|previous)|revert(?:ing)? to (?:our|the) (?:original|earlier|first|previous)|"
                     r"(?:原来|最初|原先|第一[次份封]|之前|上[次一]?[次份封]?)的?(?:那[份封])?(?:报价|价格)[^。\n]{0,8}(?:为准|继续有效|仍然有效|还有效)|恢复原报价|(?:还是|仍)按(?:原|最初|之前|第一)|(?:还是|仍|继续)按[^。\n]{0,16}(?:报价|价格)[^。\n]{0,6}(?:执行|为准|走)|(?:报价[函单]?|价格)[^。\n]{0,4}(?:继续|仍然?|依然|还)有效|"
                     r"(?:quot\w+|offer|sheet)\s+(?:dated|of|from)\s+[^.\n]{0,24}(?:stands?|remains?|still (?:valid|applies|holds)|is (?:still )?valid|applies|in force)", I)
# 收回的是后来那次改价，不是整个报价
UNDO = re.compile(r"(?:withdraw\w*|retract\w*|scrap|cancel|disregard|ignore|void|drop|take back)\s+(?:(?:our|the|my|that|this|those)\s+)?(?:\w+\s+){0,2}?(?:revis\w+|improved|updated?|new|second|latest|last|amended|reduced)\b|"
                  r"(?:revis\w+|improved|updated|new|second|latest|amended|reduced)\s+(?:\w+\s+){0,2}(?:is|are|was|were)\s+(?:withdrawn|cancelled|void|no longer valid|retracted)|"
                  r"(?:proceed|work|go|stay|stick|hold|refer)\s+(?:on|with|from|by|to|at)\s+our\s+(?:\w+\s+){0,2}(?:quotation|quote|offer)\s+(?:dated|of)|"
                  r"(?:作废|撤回|取消|忽略|别看|不要看)[^。\n]{0,6}(?:修改|更新|新|改后|改过|第二)[^。\n]{0,4}(?:报价|价格|价|那封)|(?:新|修改后|更新后?|改后|改过)的?(?:报价|价格|价|那封)[^。\n]{0,8}(?:作废|撤回|取消|不算|算错)", I)
SAME_REST = re.compile(r"unchanged|(?:other|remaining|rest|all)[^.\n]{0,30}(?:remain|stay|as before|the same|same as)|as (?:previously )?quoted before|其他[^。\n]{0,8}不变|其余[^。\n]{0,8}不变|(?:价格|条件|条款)[^。\n]{0,4}不变", I)
CHANGE = re.compile(r"revis|correct(?:ion|ed)|amend|typo|mistake|updated? (?:price|quot|offer)|instead of|forgot|更正|改成|改为|改从|调整|补充|写错|打错|新价|忘了|调价", I)
SUPERSEDE = re.compile(r"supersed|replaces? (?:our|the|my)|instead of (?:our|the) (?:earlier|previous)|以(?:这|本|此)[封份次]?[^。\n]{0,6}为准", I)


def clean_find(quote: str, text: str) -> str | None:
    """在原文里找这句话。空格、全角半角、大小写、加粗的星号可以不同，其他都要一样。返回原文里的那一段。"""
    q = re.sub(r"[\s*]+", "", plain(quote)).lower().strip("\"'")
    if len(q) < 2:
        return None
    t = plain(text)
    chars = [(ch.lower(), i) for i, ch in enumerate(t) if not ch.isspace() and ch != "*"]
    if any(len(ch) != 1 for ch, _ in chars):
        chars = [(ch[0], i) for ch, i in chars]
    joined, k, hits = "".join(ch for ch, _ in chars), -1, []
    while (k := joined.find(q, k + 1)) >= 0:
        a, b = chars[k][1], chars[k + len(q) - 1][1] + 1
        if not _cuts(t, a) and not _cuts(t, b):       # “CE”不能是 reference 里的 ce，“30 天”不能是 130 天里的一截
            hits.append(text[a:b])
    same_case = plain(quote).strip("\"' \n")
    return next((h for h in hits if plain(h) == same_case), hits[0] if hits else None)


def by_number(item: str, text: str) -> str | None:
    """大模型把价钱抄对了、旁边的字改了：找邮件里带这个数字的那一小句。所有数字都要在同一句里。"""
    nums = re.findall(r"\d+(?:[.,]\d+)*", plain(item))
    if not any(re.search(r"[.,]\d", n) for n in nums):
        return None                                   # 只有整数，容易碰巧对上，不找
    return next((s for s in sentences(text) if all(clean_find(n, s) for n in nums)), None)


def _cuts(t: str, i: int) -> bool:
    """在第 i 个字前面切一刀，会不会把一个英文单词或一个数字切断。"""
    if not 0 < i < len(t):
        return False
    a, b = t[i - 1], t[i]
    return a.isascii() and b.isascii() and (a.isalpha() and b.isalpha() or a.isdigit() and b.isdigit() or a in ".," and b.isdigit() and i > 1 and t[i - 2].isdigit()
                                            or a.isdigit() and b in ".," and i + 1 < len(t) and t[i + 1].isdigit())


def sentences(text: str) -> list[str]:
    """按行，再按句号、分号切开。小数点和千分号不切。"""
    out = []
    for line in text.split("\n"):
        out += [x.strip() for x in re.split(r"(?<=[。；;!！])|(?<=[.?])(?<!\b[Mm]in\.)(?<!\b[Nn]o\.)(?<!\bCo\.)\s+(?=[A-Z\u4e00-\u9fa5])", line) if x.strip()]
    return out


def small_clauses(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[，；。]|,(?!\d{3}\b)|;|(?<!\b[Mm]in)(?<!\b[Nn]o)(?<!\bMOQ)\.\s|(?<=\D)\.$", s) if x.strip()]


LEAD = re.compile(r"lead[\s-]?time|deliver|production|ready in|ship(?:ment|ped)?\b|from order|after (?:deposit|order|po)|from (?:receipt|po)|交期|交货|出货|货期|能好|可以出|生产|发货|大货|排产", I)
NOT_LEAD = re.compile(r"warrant|guarantee|质保|保修|保用|[保包](?:[一二两三四五六\d]+|半)\s*(?:年|个月)|valid|有效|credit|\bnet\b|invoice|月结|账期|reply|回复|答复|"
                      r"(?:sample|样品|打样)(?![^,;。]{0,12}(?:approv|confirm|确认|封样|ok))|transit|sailing|by sea|on the water|海运|航程|船期|海上", I)
MUST_NOT = re.compile(r"warrant|guarantee|质保|保修|保用|valid|有效|(?:sample|样品|打样)(?![^,;。]{0,12}(?:approv|confirm|确认|封样|ok))", I)
TIME = re.compile(r"\d+(?:\s*(?:-|to|~|至|到)\s*\d+)?[\s-]*(?:working |calendar |business |个)?(?:days?|weeks?|wks?|months?|天|日(?!期)|工作日|周|星期|礼拜|个月)", I)
PAY = re.compile(r"payment|deposit|advance|\bt/?t\b|\bl/?c\b|letter of credit|net \d+|up\s?front|\bdown\b|days credit|付款|定金|订金|预付|月结|款到|先付|尾款|余款|信用证|账期|三七|四六|五五开|\d\s*%[^\n]{0,24}(?:before|on order|with order|发货前|出货前)", I)
MOQ = re.compile(r"(?<![A-Za-z])moq(?![A-Za-z])|minimum|\bmin\.?\s|at least|起订|订货量|订单量|订购数量|订购量|起做|最少|最低|最小|起批|in lots of|smallest|(?:start|begin) (?:from|at)|(?:won't|don't|do not|cannot|can't) (?:run|make|take|accept|go) (?:fewer|less|below|under)|fewer than|就不接|接单|\bfrom \d[\d,]* ?(?:pcs|pieces|units|sets) (?:up )?we (?:can )?(?:accept|take)|accept (?:the |an |your )?orders?|we (?:need|require|ask for)\b[^.;,]{0,14}\d[^.;]{0,16}(?:or more|minimum|at least)|(?<=[张个只台支把件万套条包\d])\s?起(?![来初])", I)
WARRANTY = re.compile(r"warrant|guarantee|\bcover\b|we (?:will )?replace|质保|保修|保用|质量保证|包换|保固|[保包](?:[一二两三四五六\d]+|半)\s*(?:年|个月)", I)
VALID = re.compile(r"valid|expir|有效期|有效至|天内有效", I)
EXTRA = re.compile(r"mould|mold|tooling|plate charge|setup|set-up|surcharge|handling fee|document(?:ation)? fee|模具费|刀模费|开模费|制版费|版费|附加费|手续费", I)


# 大模型抄来的话在原文里找到以后，还要看旁边的字：说是起订量，旁边就得有“起订、MOQ、minimum”这类字。
# 不然它会把“3000 台的话”这种购买数量当成起订量，把账期当成交期。
SHOWS = {"moq": re.compile(MOQ.pattern + r"|nothing (?:below|under)|less than|below|fewer|smallest|no order under|不少于|低于|少于|(?<!一)起(?![来初])", I),
         "warranty": re.compile(WARRANTY.pattern + r"|cover|free replacement|replace|三包", I),
         "valid_until": re.compile(VALID.pattern + r"|until|till|holds?\b|good for|有效|截止|过期|之前", I)}
CLASH = {"lead_time": NOT_LEAD}


def fits(field: str, quote: str, text: str) -> bool:
    """原话所在的小句（以及前面不带数字的小句）里，有没有该有的字、有没有不该有的字。"""
    if quote not in text or field not in SHOWS and field not in CLASH and field != "price_lines":
        return True
    spots = [m.start() for m in re.finditer(re.escape(quote), text)]      # 同样的字可能出现几次，有一处对得上就行
    return any(_fits_at(field, quote, plain(text), i) for i in spots)


def _fits_at(field: str, quote: str, t: str, i: int) -> bool:
    if field == "price_lines":                        # 只抄了“USD 1.10”，前面却写着“去年”“样品”“总价”
        before = digits(re.split(r"[;。\n]|\.\s", t[max(0, i - 80):i])[-1])
        return not (c.HISTORIC.search(before) or c.TOTAL.search(before) or c.NOT_UNIT_PRICE.search(before[-16:]))
    cut = [m.end() for m in re.finditer(r"[;。\n]|,(?!\d{3})|(?<!\b[Mm]in)(?<!\b[Nn]o)\.\s", t[:i])]
    a = cut[-1] if cut else 0
    end = re.search(r"[;。\n]|,(?!\d{3})|\.\s", t[i + len(quote):])
    b = i + len(quote) + (end.start() if end else len(t))
    while a and cut and not re.search(r"\d", digits(t[(cut[-2] if len(cut) > 1 else 0):a])) and len(cut) > 0 and a - (cut[-2] if len(cut) > 1 else 0) < 60:
        cut.pop()
        a = cut[-1] if cut else 0
    around = t[a:b]
    if field in SHOWS:
        return bool(SHOWS[field].search(around))
    return not CLASH[field].search(around) or not MUST_NOT.search(around) and bool(re.search(r"deposit|lead[\s-]?time|deliver|交期|交货|定金", around, I))


def read_by_rules(mail: dict, text: str, req: dict, loose: bool = True) -> dict:
    """只用关键词。loose：没有交期字样、但有一个天数时，也当成交期。给大模型补漏时不这么猜。"""
    q: dict = {f: [] for f in FIELDS}
    packs = c.pack_sizes(text, req.get("quantity"))
    tierish = []
    for s in sentences(text):
        if EXTRA.search(s) and c.currency_near(s):
            q["extra_costs"].append(s)
        elif c.read_prices(s, req, packs):
            q["price_lines"].append(s)
        elif re.fullmatch(r"[|\s]*[\d,.]+\s*k?\s*(?:pcs|个|件|只|台)?[+\s以上起|:：]*\d+[.,]\d+[|\s元]*", plain(s), I):
            tierish.append(s)
        if c.read_term(s):
            q["trade_term"].append(s)
        for x in small_clauses(s):
            d = digits(x)
            if MOQ.search(x) and re.search(r"\d", d):          # 直接写了“起订、MOQ”的排在前面
                q["moq"].insert(0 if re.search(r"moq|起订|订货量|订单量|minimum|min\.? ?(?:order|qty)", x, I) and not any(re.search(r"moq|起订|订货量|minimum", y, I) for y in q["moq"]) else len(q["moq"]), x)
            if TIME.search(d) and LEAD.search(x) and not NOT_LEAD.search(x):
                q["lead_time"].append(x)
            if WARRANTY.search(x) and re.search(r"\d|year|半年", d):
                q["warranty"].append(x)
            if VALID.search(x) and re.search(r"\d", d):
                q["valid_until"].append(x)
        if PAY.search(s) and c.read_payment(s):
            q["payment"].append(s)
        if c.read_certificates(s, req):
            q["certificates"].append(s)
    if loose and not q["lead_time"]:
        q["lead_time"] = [x for s in sentences(text) for x in small_clauses(s) if TIME.search(digits(x)) and not NOT_LEAD.search(x)][:1]
    if len(tierish) >= 2:
        q["price_lines"] = tierish
    return {"kind": kind_by_rules(text, q["price_lines"], bool(q["trade_term"])), "quotes": q, "dropped": [], "by": "rules"}


NEW_PRICE = re.compile(r"新价|新的?报价|改成|改为|现在|以这|以此|为准|重新报|\bnew\b|\bnow\b|revised|instead|replace|below|following", I)


def kind_by_rules(text: str, price_lines: list[str], has_term: bool) -> str:
    """这封信是第一次报价、改价、重报、撤回，还是退回原报价。"""
    t = plain(text)
    # 撤回信里常提到旧价（“撤回 7.60 美元的报价”），那不是新价
    around = lambda line: next((s for s in sentences(text) if line in s or s in line), line)
    has_price = any(not WITHDRAW.search(plain(around(x))) or NEW_PRICE.search(plain(around(x))) for x in price_lines)
    if (GO_BACK.search(t) or UNDO.search(t)) and not (has_price and has_term) and not (has_price and NEW_PRICE.search(t) and not GO_BACK.search(t)):
        return "go_back"
    if WITHDRAW.search(t):
        return "replace" if has_price and has_term else "change" if has_price else "withdrawal"
    if SUPERSEDE.search(t) and has_price and has_term and not SAME_REST.search(t):
        return "replace"
    if CHANGE.search(t) or SAME_REST.search(t):
        return "change"
    return "quotation"


# ---------- 大模型 ----------
INSTRUCTIONS = """You help a buyer read one supplier email. The email may be in English, Chinese or both.
Copy the exact words from the email. Never translate, correct, calculate or explain. If the email does not say it, return an empty string "" or an empty list [].

What to copy:
- product: the words that name the product this email quotes.
- price_lines: the full line or sentence that gives the unit price of the product the buyer wants. If there is a price table with quantity steps, copy every row, one item per row, with quantity and price together. Leave out sample prices, mould fees, old prices that were replaced, and prices of other models.
- trade_term: the words that give the delivery term (EXW, FCA, FOB, CFR, CIF, DAP, DDP, or the same thing said in Chinese) and the port or place that follows it. If the email gives a term without a place, copy only the term.
- moq: the words that give the minimum order quantity.
- lead_time: the words that say how long until the goods are ready or delivered.
- payment: the words that say when and how the buyer pays, both deposit and balance.
- warranty: the words that give the warranty or guarantee period.
- certificates: the words about certificates or test reports, also when one is missing or still in progress.
- valid_until: the words that say how long this offer is valid.
- extra_costs: words about an extra one-time charge the buyer must pay, such as a mould fee.
- company: the full name of the supplier company. If the writer is an agent writing on behalf of another company, copy the name of that other company.
- status: the words that say an earlier offer is withdrawn, corrected or replaced. Empty if this is simply a first offer.
"""
STR, LST = {"type": "string"}, {"type": "array", "items": {"type": "string"}, "maxItems": 8}
SCHEMA = {"type": "object", "properties": {"product": STR, "price_lines": LST, "trade_term": STR, "moq": STR, "lead_time": STR, "payment": STR, "warranty": STR,
                                           "certificates": STR, "valid_until": STR, "extra_costs": {**LST, "maxItems": 3}, "company": STR, "status": STR},
          "required": ["product", "price_lines", "trade_term", "moq", "lead_time", "payment", "warranty", "certificates", "valid_until", "extra_costs", "company", "status"]}


def shorten(text: str, limit: int = 2600) -> str:
    """太长的信只给大模型看头和尾，免得超出它一次能读的长度、把前面的说明挤掉。核对原话时仍用整封信。"""
    size = lambda s: sum(0.3 if ch.isascii() else 1.0 for ch in s)      # 粗算：英文约 3 到 4 个字母一个词元，中文约一个字一个
    if size(text) <= limit:
        return text
    head, tail, used = [], [], 0.0
    lines = text.split("\n")
    while lines and used < limit * 0.7:
        used += size(lines[0]) + 1
        head.append(lines.pop(0))
    while lines and used < limit:
        used += size(lines[-1]) + 1
        tail.insert(0, lines.pop())
    return "\n".join([*head, "[...]", *tail])


def prompt_for(mail: dict, text: str, req: dict) -> str:
    text = shorten(text)
    return (f"{INSTRUCTIONS}\nThe buyer wants: {req['product']}\n\nSubject: {mail['subject']}\n--- email starts ---\n{text}\n--- email ends ---\n"
            "Return the JSON.")


def read_by_model(mail: dict, text: str, req: dict, llm) -> dict:
    raw = llm.json(prompt_for(mail, text, req), SCHEMA)
    q: dict = {f: [] for f in FIELDS}
    dropped = []
    whole = mail["subject"] + "\n" + text
    for f in FIELDS:
        items = raw.get(f) or []
        for item in items if isinstance(items, list) else [items]:
            if not isinstance(item, str) or not item.strip():
                continue
            found = clean_find(item, whole)
            if found is None and f == "price_lines":  # 改了几个字，但数字在邮件里：用邮件里带这个数字的原句
                found = by_number(item, text)
            if found is None:                         # 整段对不上，就一行一行、一句一句地找
                parts = [clean_find(p, whole) for p in re.split(r"\n|(?<=[。；;])|(?<=\.)\s", item) if p.strip()]
                if parts and all(parts):
                    q[f] += parts
                    continue
                dropped.append({"field": f, "text": item})
                continue
            if not fits(f, found, whole):
                dropped.append({"field": f, "text": item, "why": "旁边的字对不上"})
                continue
            q[f].append(found)
    # 大模型没抄到的，用关键词再找一遍。单价不补：别的型号、样品的价容易混进来
    again = read_by_rules(mail, text, req, loose=False)["quotes"]
    said = lambda xs: {n for x in xs for bag in (c.read_certificates(x, req) or {}).values() for n in bag}
    known = said(q["certificates"])
    more = [x for x in again["certificates"] if q["certificates"] and said([x]) - known]      # 证书分两句写、它只抄了一句的，把另一句也拿来
    q["certificates"] += more
    filled = [f for f in FIELDS if f not in ("price_lines", "extra_costs") and not q[f] and again[f]]
    for f in filled:
        q[f] = [x for x in again[f] if fits(f, x, whole)]
    company = clean_find(raw.get("company", ""), mail["from"] + "\n" + whole) if raw.get("company") else None
    status = clean_find(raw.get("status", ""), whole) if raw.get("status") else None
    if raw.get("company") and not company:
        dropped.append({"field": "company", "text": raw["company"]})
    product = clean_find(raw.get("product", ""), whole) if raw.get("product") else None
    kind = kind_by_rules(text, q["price_lines"], bool(q["trade_term"]))
    return {"kind": kind, "quotes": q, "dropped": dropped, "by": "model", "company": company, "status": status, "product": product,
            "filled": [f for f in filled if q[f]] + (["certificates"] if more else [])}
