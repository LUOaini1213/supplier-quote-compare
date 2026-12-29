"""把一句原话变成一个值。每个函数只看文字，读不出来就返回 None，不猜。"""
from __future__ import annotations

import re

from .cost import DEST_TERMS, ORIGIN_TERMS, destination, find_place
from .numbers import NUM, digits, plain, to_number

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界

# ---------- 币种 ----------
CUR = [("USD", r"US\s?\$|\bUSD|U\.S\.\s?dollars?|US\s?dollars?|美元|美金|美刀"), ("HKD", r"HK\s?\$|\bHKD|港币|港元|港幣"),
       ("SGD", r"(?<![A-Za-z])S\$|\bSGD|新币|新元|坡币"), ("AUD", r"\bAU?\$|\bAUD|澳元|澳币"), ("CAD", r"\bCA?\$|\bCAD|加元"), ("NZD", r"\bNZ\$|\bNZD|纽元"),
       ("TWD", r"\bNT\s?\$|\bTWD|\bNTD|新台币|台币"), ("EUR", r"€|\bEUR|\beuros?\b|欧元|欧(?![洲盟美])"), ("GBP", r"£|\bGBP|pounds? sterling|英镑"),
       ("JPY", r"\bJPY|\byen\b|日元|日圆|円"), ("MYR", r"\bRM(?=\s?\d)|\bMYR|马币|令吉|ringgit"), ("INR", r"\bINR|\bRs\.?(?=\s?\d)|₹|卢比"),
       ("THB", r"\bTHB|฿|\bbaht\b|泰铢"), ("VND", r"\bVND|₫|越南盾"), ("KRW", r"\bKRW|₩|韩元"), ("TRY", r"\bTRY\b|₺|里拉"), ("IDR", r"\bIDR|印尼盾"),
       ("PHP", r"\bPHP\b|₱|比索"), ("BDT", r"\bBDT|塔卡"), ("AED", r"\bAED|迪拉姆"), ("CHF", r"\bCHF|瑞郎"), ("PLN", r"\bPLN"), ("SEK", r"\bSEK"),
       ("CNY", r"\bCNY|\bRMB|人民币|[¥￥]|\byuan\b|(?<![美港欧日新澳加纽韩])元|块(?!钱?\s*板)"), ("$", r"\$|\bdollars?\b|刀(?!模)")]
CUR_RE = "|".join(f"(?P<{'DOLLAR' if c == '$' else c}{{tag}}>{p})" for c, p in CUR)
DOLLAR_COUNTRIES = {"SG", "AU", "HK", "CA", "NZ", "TW"}      # 本国货币也写成 $ 的地方


def _cur(m: re.Match, tag: str) -> str | None:
    for c, _ in CUR:
        if m.group(("DOLLAR" if c == "$" else c) + tag):
            return c
    return None


# ---------- 单位 ----------
ONE = r"pcs?|pieces?|each|ea|units?|nos?|sets?|items?|个|個|只|件|台|张|把|支|条|套|盏|辆|根|颗|枚|片|本|顶|部|款"
MANY = {r"dozens?|doz|dz|打": 12, r"gross|罗": 144, r"pairs?|双|对": 2, r"hundred": 100, r"thousand": 1000}
WEIGHT = {r"kgs?|kilos?|kilograms?|公斤|千克": 1, r"metric tons?|tonnes?|tons?|mt|吨": 1000, r"lbs?|pounds?|磅": 0.45359, r"斤": 0.5, r"grams?|克": 0.001}
PACK = r"cartons?|ctns?|cases?|bundles?|boxes|box|packs?|packets?|packages?|rolls?|pallets?|bales?|bags?|箱|捆|包|盒|袋|卷|托盘|托|柜"
UNIT = "|".join([ONE, *MANY, *WEIGHT, PACK]).replace(" ", r"\s")
_U = rf"(?:{UNIT})(?![A-Za-z])"
_UQ = _U.replace("each|ea|", "")          # 数量后面不会跟 each


def as_pieces(t: str, req: dict) -> str:
    """把“3000 mats”“3000 块瑜伽垫”里的单位换成“件”。t 是 digits() 处理过的文字。"""
    noun = (re.findall(r"[a-z]{3,}", req.get("product", "").lower().split(",")[0]) or ["\0"])[-1].rstrip("s")
    t = re.sub(rf"(?<=\d)\s*{noun}(?:e?s)?(?![A-Za-z])", " pcs", t, flags=I)
    t = re.sub(r"((?:起订|订货量|订单量|订购数量|订购量)[^\d]{0,6}\d[\d,]*)\s*块(?!钱)", r"\1件", t)
    names = "|".join(re.escape(digits(k)) for k in req.get("product_keywords", []) if not k.isascii()) if "块" in t else ""
    if names:                                         # 3000 块 TPE 瑜伽垫
        t = re.sub(rf"(\d)\s*块(?=[\sA-Za-z]{{0,8}}(?:{names}))", r"\1件", t)
    # “块”既是钱也是量词：同一句另写了币种，或者数字正好是购买数量，就当量词
    other_money = re.search(r"[$€£]|\b(?:USD|EUR|GBP|RMB|CNY|HKD)|美元|美金|欧元|英镑|人民币|港币|(?<!\d)元|\d\s*元", t, I)
    return re.sub(r"(\d[\d,]*)\s*块(?!钱)", lambda m: m.group(1) + "件" if other_money or to_number(m.group(1), True) == req.get("quantity") else m.group(), t)


def pack_sizes(text: str, qty: float | None = None) -> dict:
    """邮件里写明的装箱数：每箱 50 个 / 50 pcs per carton / set of 2。对方把购买数量说成“3000 卷”，那一卷就是一件。"""
    t, out = digits(text), {}
    for m in re.finditer(rf"({NUM})\s*({PACK})(?![A-Za-z])", t, I):
        if qty and to_number(m.group(1), True) == qty:
            out[_pack_key(m.group(2))] = 1
    for m in re.finditer(rf"({PACK}|sets?|套)s?\s+(?:of|contains?|=|holds?|含|装)\s*({NUM})", t, I):
        out[_pack_key(m.group(1))] = to_number(m.group(2), True)
    for m in re.finditer(rf"({NUM})\s*(?:{ONE})\s*(?:/|per|in (?:a|1|each)|a|to a|每|1)\s*({PACK}|sets?|套)(?![A-Za-z])", t, I):
        out[_pack_key(m.group(2))] = to_number(m.group(1), True)
    for m in re.finditer(rf"(?:每|1|/)\s*({PACK}|套)\s*(?:装|是|有|共|=|:|含)?\s*({NUM})\s*(?:{ONE})", t, I):
        out[_pack_key(m.group(1))] = to_number(m.group(2), True)
    return out


def _pack_key(w: str) -> str:
    w = w.lower().rstrip("s") if re.match(r"[a-z]", w, I) else w
    return {"ctn": "carton", "boxe": "box", "packet": "pack", "package": "pack", "箱": "carton", "case": "carton", "包": "pack",
            "捆": "bundle", "盒": "box", "卷": "roll", "袋": "bag", "套": "set", "托盘": "pallet", "托": "pallet"}.get(w, w)


def pieces_per(word: str, req: dict, packs: dict) -> tuple[float | None, str | None]:
    """一个计价单位等于几件。返回 (件数, 缺什么)。"""
    w = word.lower().strip()
    product = (req.get("product", "") + " " + " ".join(req.get("product_keywords", []))).lower()
    for pat, n in MANY.items():
        if re.fullmatch(pat, w):
            return (1 if req.get("unit", "pcs").startswith(w[:4]) else n), None
    for pat, kg in WEIGHT.items():
        if re.fullmatch(pat, w):
            if re.fullmatch(pat, req.get("unit", "pcs"), I):
                return 1, None
            each = req.get("weight_kg_per_unit")
            return (kg / each, None) if each else (None, "unit_weight")
    if re.fullmatch(r"sets?|套", w):
        return packs.get("set", 1), None
    if re.fullmatch(PACK, w):
        if _pack_key(w) in packs:
            return packs[_pack_key(w)], None
        if re.search(rf"(?<![a-z]){re.escape(w[:-2] if w.endswith('xes') else w.rstrip('s'))}", product) and w not in ("箱", "carton", "cartons", "ctn"):
            return 1, None                                    # 买的就是盒子、袋子
        return None, "pack_size"
    return 1, None


# ---------- 单价 ----------
_A = CUR_RE.replace("{tag}", "1")
_B = CUR_RE.replace("{tag}", "2").replace("|(?<![美港欧日新澳加纽韩])元|块(?!钱?\\s*板)", "")      # 元、块只写在数字后面
_C = CUR_RE.replace("{tag}", "3")
TIME = r"(?:calendar|working|business|natural|个)?\s*(?:days?|weeks?|months?|years?|hrs?|hours?|天|日|工作日|周|星期|礼拜|月|年|小时)"
DIMS = r'(?:mm|cm|m|"|oz|gsm|watts?|w|v|volts?|lm|k(?=\s*(?:led|lumen))|°c|d|安|级|寸|ml|l|litres?|inch(?:es)?|microns?|度)(?![A-Za-z])'
TOKEN = re.compile(rf"""
  (?P<m1>(?P<n1>(?:\d+\.\d{{1,4}}|0,\d+|\d+,\d{{1,2}})(?!\d))\s*(?:{_A}))
 |(?P<m2>(?:{_B})\s*(?:价格?|报价)?\s*[:：]?\s*(?P<n2>{NUM}))
 |(?P<m3>(?P<n3>{NUM})\s*(?:{_C})(?!\s*\d*[.,]?\d*\s*(?:\d+[.,]\d+)))
 |(?P<pct>{NUM}\s*(?:%|成|percent))
 |(?P<ratio>\b\d0\s*[/:]\s*\d0\b)
 |(?P<date>20\d\d\s*[-/.年]\s*\d{{1,2}}\s*[-/.月]\s*\d{{1,2}})
 |(?P<time>{NUM}(?:\s*(?:-|to|~|至|到)\s*{NUM})?\s*{TIME}(?![A-Za-z]))
 |(?P<per>\(?1\s*dozen\b\)?|(?:/|\bper\b|\bevery\b|\bfor\b(?=\s*1\s)|每|\ba\b|\ban\b|(?<![\d.,])1(?=\s*(?:个|個|只|件|台|张|把|支|条|套|盏|辆|根|颗|打|箱|双|对|公斤|吨|千克|包|盒|捆|卷)))\s*
     (?P<pn>{NUM})?\s*(?P<pu>{_U}(?:\s+of\s+(?P<pof>\d+))?|[a-z]+(?=\b)))
 |(?P<each>\beach\b|\bapiece\b|\bea\b)
 |(?P<range>(?P<r1>{NUM})\s*(?P<rk>k)?\s*(?:-|~|to|至|到)\s*(?P<r2>{NUM})\s*k?\s*(?:{_UQ})?)
 |(?P<dim>(?:\bm|\bdn|\bphi|\bx|(?<=\d)\s*[x*×])\s*\d+(?:\.\d+)?(?:\s*[x*×]\s*\d+(?:\.\d+)?)*|{NUM}\s*(?:[x*×]\s*{NUM}\s*)+(?:mm|cm|m)?|{NUM}\s*{DIMS})
 |(?P<qty>(?:(?P<ge>[≥≧>]=?)\s*)?(?P<q>{NUM})\s*(?P<qk>k(?![A-Za-z]))?\s*(?P<qu>{_UQ})?\s*(?P<dn>以下|以内|or\s+less|or\s+fewer|and\s+below)?(?P<up>\+|以上|起|and\s+up|and\s+above|or\s+more|up\b)?)
""", I | re.X)

NOT_UNIT_PRICE = re.compile(r"sample|mould|mold|tooling|courier|setup|set-up|plate charge|样品|样板|打样|模具|刀模|开模|版费|制版|快递|"
                            r"deposit of|minimum order value|discount of|sea freight|ocean freight|海运费约", I)
OLD_BEFORE = re.compile(r"(?:不是|并非|而不是|instead of|rather than|\bnot\b|\bfrom\b|\bwas\b|\bwere\b|previously|原价|原来|原先|原为|由|(?<!不)从|超过|above your target of)[^\d]{0,14}$", I)
TOTAL = re.compile(r"(?:total|amount|sum|in all|合计|总价|总计|总额|共计|一共|=)\s*(?:is|of|约|是|为)?\s*:?\s*$", I)
SIDE_COST = re.compile(r"^\s*(?:for (?:the |all |a )*(?:lot|whole|order|total|full)|in total|total|altogether|总共|合计)|^[^\d,;。]{0,8}(?:for (?:a |the |one )?(?:sample|mould|mold|tooling)|sample|mould|样品|模具|刀模)", I)
# 去年的价、上次的价、别家的价、对方的目标价：不管旁边有没有新价，都不是这次的报价
HISTORIC = re.compile(r"(?:last (?:year|month|time|season|order)|used to|in the past|previous order|market price|competitor|your target|target price|去年|上次|上回|以前|往年|同行|市场价|别家|目标价|您说的|你说的)[^;。\n]{0,46}$", I)
OLD_AFTER = re.compile(r"^[^\d,;。\n]{0,10}(?:作废|不算数?|取消|报错|写错|打错|算错|is void|(?:is|was) (?:wrong|a typo|a mistake|cancelled|withdrawn)|no longer)", I)
SWAPPED = re.compile(r"有误|错误|错了|正确|应为|应该是|改成|改为|更正|mistake|error|typo|wrong|oops|should (?:now )?be|correct[^,;.]{0,20}(?:\bis\b|:)|instead", I)      # 出现在两个价中间：前一个作废
PRICE_WORD = re.compile(r"price|quote|quotation|offer|rate|cost|单价|报价|价格|价|报|@|\bat\b|\bdo\b|\bis\b|给你|算|:|：", I)


def _tokens(line: str) -> list[dict]:
    out = []
    for m in TOKEN.finditer(line):
        k = m.lastgroup
        g = m.groupdict()
        if g["m1"] or g["m2"] or g["m3"]:
            i = "1" if g["m1"] else "2" if g["m2"] else "3"
            out.append({"k": "money", "v": to_number(g["n" + i]), "cur": _cur(m, i), "s": m.start(), "e": m.end()})
        elif g["per"] and g["pu"] is None:            # “12 units (1 dozen)”
            out.append({"k": "per", "n": 1, "of": None, "u": "dozen", "s": m.start(), "e": m.end(), "word": "dozen"})
        elif g["per"]:
            word = re.sub(r"\s+of\s+\d+$", "", g["pu"], flags=I)
            known = re.fullmatch(UNIT, word, I)
            out.append({"k": "per", "n": to_number(g["pn"], True) if g["pn"] else 1, "of": float(g["pof"]) if g["pof"] else None,
                        "u": word if known else "", "s": m.start(), "e": m.end(), "word": g["pu"]})
        elif g["each"]:
            out.append({"k": "per", "n": 1, "of": None, "u": "each", "s": m.start(), "e": m.end(), "word": "each"})
        elif g["range"]:
            mul = 1000 if g["rk"] else 1
            out.append({"k": "qty", "v": to_number(g["r1"], True) * mul, "hi": to_number(g["r2"], True) * mul, "s": m.start(), "e": m.end(), "sure": True})
        elif g["qty"]:
            below = bool(g["dn"] or re.search(r"(?:under|below|less than|fewer than|up to|不到|小于|低于)\s*$", line[:m.start()], I))
            over = bool(g["qu"]) and (g["ge"] == ">" or bool(re.search(r"(?:above|over|more than|exceeding|超过|大于|高于)\s*$", line[:m.start()], I)))
            out.append({"k": "qty" if g["qu"] or g["qk"] or g["up"] or g["dn"] or g["ge"] else "bare", "v": to_number(g["q"], bool(g["qu"] or g["qk"])) * (1000 if g["qk"] else 1) + over,
                        "raw": g["q"], "u": g["qu"] or "", "s": m.start(), "e": m.end(), "below": below, "sure": bool(g["qk"] or g["up"] or g["dn"] or g["ge"] or g["qu"])})
        else:
            out.append({"k": k or "other", "s": m.start(), "e": m.end()})
    return out


def read_prices(line: str, req: dict, packs: dict, trusted: bool = False) -> list[dict]:
    """一行里的价格。trusted：这行已经由大模型认定是单价行，没写币种的数字也收。"""
    t = as_pieces(digits(line), req)
    toks = _tokens(t)
    money = [x for x in toks if x["k"] == "money" and not (NOT_UNIT_PRICE.search(t[max(0, x["s"] - 16):x["s"]]) or SIDE_COST.search(t[x["e"]:x["e"] + 14])
                                                         or TOTAL.search(t[max(0, x["s"] - 14):x["s"]]) or HISTORIC.search(t[:x["s"]]))]      # 样品价、总价、去年的价都不是单价
    if len(money) > 1:
        keep = [x for i, x in enumerate(money) if not OLD_BEFORE.search(t[max(0, x["s"] - 24):x["s"]]) and not OLD_AFTER.search(t[x["e"]:x["e"] + 24])
                and not (i + 1 < len(money) and SWAPPED.search(t[x["e"]:money[i + 1]["s"]]))]
        money = keep or money
    if not money:
        bare = [x for x in toks if x["k"] == "bare" and x["v"] > 0 and not HISTORIC.search(t[:x["s"]])]
        bare = [x for x in bare if not OLD_BEFORE.search(t[max(0, x["s"] - 24):x["s"]])] or bare
        after_per = [x for x in bare if any(p["k"] == "per" and (p["u"] or trusted) and 0 <= p["s"] - x["e"] <= 2 for p in toks)]
        dec = [x for x in bare if re.search(r"[.,]\d{1,4}$", x["raw"])]
        tier = [x for x in bare if any(q["k"] == "qty" and q["e"] <= x["s"] for q in toks)] if trusted or "|" in t else []
        said = [x for x in bare if PRICE_WORD.search(t[max(0, x["s"] - 10):x["s"]])] if trusted or re.search(r"单价|unit price|price", t, I) else []
        money = after_per or [x for x in dec if trusted or PRICE_WORD.search(t[:x["s"]]) or tier] or tier[-1:] or said[-1:]
        money = [{**x, "cur": None} for x in money]
    out = []
    qtys = [q for q in toks if q["k"] == "qty" or q["k"] == "bare" and q["v"] >= 10 and any(0 <= m["s"] - q["e"] <= 3 for m in money)]
    close = lambda a, b: 0 <= b - a <= 20 and not re.search(r"[,;。|/·•]\s", t[a:b])
    before = sum(any(close(q["e"], m["s"]) for q in qtys) for m in money)          # 数量写在价格前面的有几处
    behind = sum(any(close(m["e"], q["s"]) for q in qtys) for m in money)          # 写在后面的有几处
    first_is_money = bool(money) and behind > before or not any(q["e"] <= m["s"] for m in money[:1] for q in qtys) and before == 0
    for i, m in enumerate(money):
        if not trusted and NOT_UNIT_PRICE.search(t[max(0, m["s"] - 40):m["e"] + 25]):
            continue
        lo = money[i - 1]["e"] if i else 0
        hi = money[i + 1]["s"] if i + 1 < len(money) else len(t)
        per = next((p for p in toks if p["k"] == "per" and m["e"] <= p["s"] < min(hi, m["e"] + 16) and not re.search(r"[,;；。]", t[m["e"]:p["s"]])), None)
        if per is None:
            per = next((p for p in reversed(toks) if p["k"] == "per" and lo <= p["e"] <= m["s"] and m["s"] - p["e"] <= 14 and p["u"]), None)
        n, miss = 1.0, None
        if per:
            n, miss = pieces_per(per["u"], req, packs) if per["u"] else (1, None)
            if per["of"]:
                n, miss = per["of"], None
            if n is not None:
                n *= per["n"]
        q = None
        if first_is_money:
            q = next((x for x in toks if x["k"] == "qty" and m["e"] <= x["s"] < hi and x.get("sure")), None)
        else:
            q = next((x for x in reversed(toks) if x["k"] in ("qty", "bare") and lo <= x["s"] < m["s"]), None)
        if q and per and n and q["v"] == n and not q.get("hi"):      # “每箱 20 个”里的 20 不是购买数量；“1-2,999 件”是一档
            q = None
        out.append({"amount": m["v"], "currency": m["cur"], "per": n, "missing": miss, "per_word": (per or {}).get("word", ""),
                    "min_qty": None if not q else 1 if q.get("below") else q["v"], "max_qty": None if not q else q["v"] if q.get("below") else q["hi"] if q.get("hi", 0) > q["v"] else None, "old": bool(OLD_AFTER.search(t[m["e"]:m["e"] + 24]) or OLD_BEFORE.search(t[max(0, m["s"] - 24):m["s"]])), "text": t[m["s"]:m["e"]].strip()})
    return out


def currency_near(line: str) -> str | None:
    """这一行里紧挨着数字的币种。"""
    return next((x["cur"] for x in _tokens(digits(line)) if x["k"] == "money" and x["cur"]), None)


BANKISH = re.compile(r"account|bank|swift|iban|beneficiary|收款|账户|账号|户名|开户|汇款路线", I)
PRICEISH = re.compile(r"\bper (?:piece|pc|pcs|unit|set|each)\b|/\s?(?:piece|pc|unit)|price|quot|offer|figure|amount|currency|rate|单价|报价|价格|币种|价|计价|\b(?:EXW|FCA|FOB|CFR|CIF|DAP|DDP)\b", I)


def stated_currency(text: str) -> tuple[str, str] | None:
    """单独写明的币种，比如“以上价格为美元”“Unit price (USD)”。银行账户那一行的不算。返回 (币种, 那一行)。"""
    for line in text.split("\n"):
        t = plain(line)
        if BANKISH.search(t) or not PRICEISH.search(t) or re.search(r"汇率|exchange rate", t, I):
            continue
        for m in re.finditer(CUR_RE.replace("{tag}", "9"), t, I):
            c = _cur(m, "9")
            near = t[max(0, m.start() - 2):m.end() + 3]
            if c and c != "$" and not re.search(r"\d", near) and not (c == "CNY" and m.group() in ("元", "块")):
                return c, line.strip()
    return None


# ---------- 交货条件和地点 ----------
TERM_WORDS = [("DDP", r"\bDDP(?![A-Za-z])|delivered,? duty paid|完税后交货|双清包税|包税到门"), ("DAP", r"\bDAP(?![A-Za-z])|\bDDU(?![A-Za-z])|delivered at place|目的地交货"),
              ("DPU", r"\bDPU\b|\bDAT\b|delivered at place unloaded"), ("CIP", r"\bCIP\b|carriage and insurance paid"), ("CPT", r"\bCPT\b|carriage paid to"),
              ("CIF", r"\bC\.?I\.?F(?![A-Za-z])\.?|到岸价|cost,? insurance,?(?: and|&)? freight"), ("CFR", r"\bC\.?F\.?R(?![A-Za-z])\.?|\bCNF(?![A-Za-z])|\bC\s?&\s?F\b|\bC\+F\b|成本加运费|cost and freight"),
              ("FAS", r"\bFAS\b|free alongside"), ("FOB", r"\bF\.?O\.?B(?![A-Za-z])\.?|离岸价|free on board"), ("FCA", r"\bFCA\b|free carrier|货交承运人"),
              ("EXW", r"\bEXW(?![A-Za-z])|\bex[\s-]?works?\b|\bex[\s-]?factory\b|出厂价|工厂交货|工厂自提|到厂自提|自提价|厂价")]
DOOR = re.compile(r"your (?:own )?(?:\w+ )?(?:door|warehouse|address|site|premises|dc|distribution cent\w+|facility)|to (?:the )?door|你们?(?:仓库|公司|指定)|贵司(?:仓库|指定)|您(?:的|们)?仓库|送到门|到门|送货上门|到仓", I)
NOT_A_PLACE = re.compile(r"^(?:price|prices|terms?|basis|value|and|with|per|usd|eur|cny|rmb|gbp|sgd|hkd|aud|myr|jpy|moq|china|vietnam|india|malaysia|taiwan|thailand|"
                         r"turkey|germany|main|any|port|ports|our|your|the|for|at|to|is|as|or|incoterms?|offer|quotation|unit|each|only|by|sea|air|in|on|from|"
                         r"minimum|lead|delivery|payment|t/t|warranty|dear|regards|best|sorry|tbc|tbd|tba|cost|shipment|freight|both|all|gst|vat|tax|taxes|duty|duties|incl|including|customs|europe|european|eu|usa?|uk|asia|asian|africa|south|north|east|west|chinese|nearest|own|main|origin|factory|warehouse|please|pls|let|hope|thank|thanks|sincerely|sample|balance|deposit|production|valid|packing|package|total|also|we|i|you|this|that|if|no|not|yes|ok)$", I)


EITHER = re.compile(r"\bor\b|either|up to you|whatever|as you (?:like|prefer|wish)|your choice|或者?|都可以|都行|都能|随[您你]|看[您你]", I)


def read_term(text: str) -> tuple[str, int, int] | None:
    """这句话里写的交货条件。“FOB 或 CIF 都可以”不算写明。"""
    t = plain(text)
    hits = [(m.start(), m.end(), code) for code, pat in TERM_WORDS for m in re.finditer(pat, t, I)]
    if not hits:
        return None
    if len({h[2] for h in hits}) > 1 and EITHER.search(t) and not re.search(r"\d", t[min(hits)[0]:max(hits)[1]]):
        return None
    s, e, code = min(hits)
    return code, s, e


def places_in(text: str, tables: dict) -> list[tuple[int, int, str]]:
    """文字里出现的已知地名，长的优先。"""
    out, used = [], []
    t = plain(text)
    names = sorted(((a, std) for std, p in tables["places"].items() for a in p["aliases"]), key=lambda x: -len(x[0]))
    for alias, std in names:
        ascii_ = alias.isascii()
        flags = 0 if ascii_ and alias.isupper() else I
        for m in re.finditer(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])" if ascii_ else re.escape(alias), t, flags):
            if not any(a < m.end() and m.start() < b for a, b in used):
                used.append((m.start(), m.end()))
                out.append((m.start(), m.end(), std))
    return sorted(out)


def read_place(text: str, term: str, req: dict, tables: dict, whole: str = "") -> dict | None:
    """交货条件后面写的地点。返回 {place, at_door, conflict}；只写了条件、没写地点就返回 None。"""
    hit = read_term(text)
    dest = destination(req, tables)
    t = plain(text)
    found = None
    if hit:
        _, s, e = hit
        after = re.split(r"[;。\n]|\.\s", t[e:e + 60])[0]
        near = places_in(after, tables)
        if near:
            gap = after[:near[0][0]] if term != "EXW" else re.sub(r"factory|works|工厂|厂", "", after[:near[0][0]], flags=I)
            # 条件和地名中间只能有虚词、逗号、括号、价钱，不能隔着另一句话
            if len(gap) <= 26 and not re.search(r"we |ship|every|usually|起订|交期|付款|moq|lead|payment|发货|从|货|工厂|factory|sail|transit|voyage|takes|海运|航程|for (?:your|the)", gap, I):
                if not re.match(r"[^,;。]{0,26}?\d+\s*(?:天|周|days?|weeks?)", after[near[0][1]:]):       # “CIF，到汉堡大概 30 天”说的是航程
                    found = near[0][2]
        if term in DEST_TERMS and not found and DOOR.search(after):
            return {"place": dest["place"], "at_door": True}
        if term in DEST_TERMS and not found:            # “到您墨尔本仓库，DDP”：目的地写在前面
            whole_line = next((x for x in re.split(r"[;。\n]|\.\s", t) if read_term(x) and read_term(x)[0] == term), t)
            if DOOR.search(whole_line) and term in ("DAP", "DPU", "DDP"):
                return {"place": dest["place"], "at_door": True}
            if any(n in (dest["place"], dest["port"]) for _, _, n in places_in(whole_line, tables)) and not re.search(r"\d+\s*(?:天|日|周|days?|weeks?)|every|常", whole_line, I):
                found = next(n for _, _, n in places_in(whole_line, tables) if n in (dest["place"], dest["port"]))
        if not found:
            before = re.split(r"[,;。\n]", t[max(0, s - 14):s])[-1]
            near = places_in(before, tables)
            if near and not before[near[-1][1]:].strip(" -(港的价口岸port"):
                found = near[-1][2]
        if not found:
            m = re.match(r"\s*[:\-(,]?\s*(?:port of\s+)?([A-Z][A-Za-z]+(?:\s[A-Z][a-z]+)?)", after)
            if m and not NOT_A_PLACE.match(m.group(1).split()[0]) and not find_place(m.group(1), tables):
                name = m.group(1)
                if not re.fullmatch(CUR_RE.replace("{tag}", "8"), name):
                    return {"place": name, "at_door": False, "unknown": True}
            m = re.match(r"\s*[:\-(,]?\s*([\u4e00-\u9fa5]{2,4})(?:港|口岸)", after)
            if m and not re.search("主要|任意|任何|中国|基本|指定", m.group(1)):
                return {"place": m.group(1), "at_door": False, "unknown": True}
    for src in (text, whole):                       # 另外写明的装货港、目的港
        if found or not src:
            continue
        p = plain(src)
        pats = (r"(?:port of loading|loading port|shipping port|shipment from|ship(?:ped|ping)? (?:from|ex)|装[运货]港|起运港|发货港|出货港|从|由)\s*[:：]?\s*(?:is\s+)?",) \
            if term in ("FOB", "FAS", "FCA") else \
            (r"(?:工厂|厂|厂址|our (?:factory|works|plant)|factory|works)\s*(?:地址|address)?\s*(?:就)?(?:在|位于|is in|is located in|located in|in|at|:)\s*(?:near\s+)?",) if term == "EXW" else \
            (r"(?:port of (?:discharge|destination)|destination port|目的港|卸货港)\s*[:：]?\s*",)
        for m in re.finditer(pats[0], p, I):
            tail = p[m.end():m.end() + 24]
            near = places_in(tail, tables)
            if near and near[0][0] <= 8 and (term == "EXW" or tables["places"][near[0][2]]["kind"] == "port"):
                found = near[0][2]
                break
    if term == "EXW" and not found:                 # “永康工厂交货”“义乌工厂自提”
        for m in re.finditer(r"工厂|厂", t):
            near = places_in(t[max(0, m.start() - 6):m.start()], tables)
            if near:
                found = near[-1][2]
                break
    if not found:
        return None
    p = tables["places"][found]
    # 装货条件后面写了目的地，或者到货条件后面写了装货地：这个条款没写清楚
    if term in DEST_TERMS and dest["country"] and p["country"] != dest["country"]:
        return {"place": found, "at_door": False, "conflict": True, "near_us": tables["regions"].get(p["country"]) == tables["regions"].get(dest["country"]), "zh": next((a for a in p["aliases"] if not a.isascii()), found)}
    if term in ORIGIN_TERMS and found in (dest["place"], dest["port"]):
        return {"place": found, "at_door": False, "conflict": True, "near_us": tables["regions"].get(p["country"]) == tables["regions"].get(dest["country"]), "zh": next((a for a in p["aliases"] if not a.isascii()), found)}
    says_port = bool(re.search(rf"port of {re.escape(found)}|{re.escape(found)} (?:sea)?port|{re.escape(found)}港", t, I)) or "港" in t
    to_door = bool(DOOR.search(t))
    door = to_door if term in ("CPT", "CIP") else term in ("DAP", "DPU", "DDP") and not (says_port and not to_door) and (found == dest["place"] or to_door)
    return {"place": dest["place"] if door and found == dest["port"] and DOOR.search(t) else found, "at_door": door}


# ---------- 数量 ----------
def read_quantity(text: str, req: dict, packs: dict, price: tuple[float, str] | None = None, sure: bool = False) -> int | None:
    """起订量，换成件。sure：已经看过旁边有“起订”这类字，光一个整数也收。"""
    t = re.sub(r"(\d)\s*块(?!钱)", r"\1件", as_pieces(digits(text), req))
    if re.search(r"\bno (?:moq|minimum)|without (?:any )?(?:moq|minimum)|没有起订|无起订|不限(?:起订|数量)|不设起订", t, I):
        return 1
    if re.search(r"container|集装箱|货柜|小柜|大柜|高柜|\b(?:fcl|20gp|40gp|40hq|40hc)\b", t, I) and not re.search(rf"{NUM}\s*(?:pcs|pieces|units|个|件|台|把|张|只|支|套)", t, I):
        return None                                   # 只写了一个柜，不知道是多少件
    m = re.search(r"(?<![A-Za-z])moq(?![A-Za-z])|smallest|start from|minimum|\bmin\b\.?|at least|起订量|订货量|订单量|订购数量|订购量|起订|in lots of|最小|最少|最低|至少|起做|起批|起|below|under|less than|smaller than|fewer than", t, I)
    toks = _tokens(t)
    q = [x for x in toks if x["k"] in ("qty", "bare")]
    val = [x for x in toks if x["k"] == "money"]
    strict = re.search(r"(?<![A-Za-z])moq(?![A-Za-z])|minimum (?:order|qty|quantity|run|lot|value|purchase)|\bmin\.? ?(?:order|qty)|起订|订货量|订单量|订购数量|订购量|in lots of|起做|起批|order of|\bmin\.? ?qty|smallest|fewer than", t, I)
    if not q and val and strict and price and price[0] and price[1] == val[0]["cur"]:
        return int(-(-val[0]["v"] // price[0]))       # 起订金额换成件数，向上取整
    if not q:
        ton = re.search(rf"({NUM})\s*(kgs?|tons?|tonnes?|吨|公斤)(?![A-Za-z])", t, I)
        if not ton:
            return None
        q = [{"v": to_number(ton.group(1), True), "u": ton.group(2), "s": ton.start(), "e": ton.end()}]
    if m and len(q) > 1:
        after = [x for x in q if x["s"] >= m.end() and x["s"] - m.end() <= 25]
        before = [x for x in q if x["e"] <= m.start() + 3 and m.start() - x["e"] <= 6]
        zh_after = re.match(r"起订量|订货量|订单量|订购数量|订购量|最少|最低|最小|至少", m.group()) or (after and after[0]["s"] - m.end() <= 3)
        q = ([*after, *before] if zh_after or m.group()[0].isascii() else [*before, *after]) or q
    q = [x for x in q if x["v"] == int(x["v"]) and x["v"] >= 1 and (x.get("u") or x.get("sure") or strict or sure or (m and 0 <= x["s"] - m.end() <= 4))]
    if not q:                                         # “最低 4.2”说的是价钱
        return None
    x = q[0]
    n, miss = pieces_per(x.get("u") or "pcs", req, packs)
    if miss:
        return None
    return int(round(x["v"] * n))


# ---------- 时间 ----------
TRANSIT = r"sail|transit|on the water|by sea|sea freight|voyage|ocean|vessel|海运|航程|船期|在途|运输|路上|海上"
MAKE = r"produc|manufactur|making|make|factory time|生产|制作|做货|大货|排产"


def _durations(t: str) -> list[tuple[float, str]]:
    """文字里的每个时间长度，换成日历天，连同它周围的字。"""
    out = []
    unit = r"(calendar|working|business|个)?\s*(days?|weeks?|wks?|months?|天|日|工作日|周|星期|礼拜|月)"
    for m in re.finditer(rf"({NUM})(?:\s*(?:-|to|~|至|到|or)\s*({NUM}))?[\s-]*{unit}(?![A-Za-z份])", t, I):
        word = m.group(4).lower()
        if word in ("日", "月") and (m.group(3) != "个" or re.match(r"\s*\d", t[m.end():])):
            if word == "月" or re.search(r"月\s*$|年\s*$", t[:m.start()]):
                continue                              # 11 月 10 日 是日期
        n = to_number(m.group(2) or m.group(1))
        d = n * (30 if re.search("month|月", word) else 7 if re.search("week|wk|周|星期|礼拜", word) else 1)
        if re.search("working|business", (m.group(3) or "").lower()) or word == "工作日":
            d = -(-n * 7 // 5)
        near = re.split(r"[,;。]", t[:m.start()])[-1][-30:] + re.split(r"[,;。]", t[m.end():])[0][:24]
        out.append((d, near))
    return out


def read_days(text: str, whole_trip: bool = False) -> int | None:
    """天数，取上限；工作日按每周 5 天换成日历天。

    whole_trip：交期要算到货进仓库。生产和运输分开写的，加起来；已经写了总数的，用总数。
    """
    t = re.sub(r"\b(?:a )?fortnight\b", "14 days", digits(text), flags=I)
    t = re.sub(r"(?<![\d%] )\b(?:a|1) month\b", "30 days", t, flags=I)
    found = _durations(t)
    if not found:
        return 0 if re.search(r"ex[- ]stock|in stock|ready stock|off the shelf|现货", t, I) else None
    days = [d for d, _ in found]
    transit = [d for d, near in found if re.search(TRANSIT, near, I)]
    if len(days) > 1 and whole_trip:
        top = max(days)
        if abs(sum(days) - 2 * top) < 0.5:            # 总数 = 其余几段之和
            return int(top)
        if transit and re.search(MAKE, t, I):
            return int(sum(days))
        return int(top)
    own = [d for d, near in found if not re.search(TRANSIT, near, I)]
    return int(max(own)) if own else int(max(days)) if whole_trip else None      # 只写了海上走几天，不是交期


def read_months(text: str) -> int | None:
    t = digits(text)
    if re.search(r"no warranty|without warranty|不保修|无质保|没有质保", t, I):
        return 0
    m = re.search(rf"({NUM})\s*-?\s*(个)?\s*(months?|mths?|mos?|years?|yrs?|月|年|days?|天)", t, I)
    if not m:
        return 12 if re.search(r"\b(?:a|full|per) year\b", t, I) else None
    n, u = to_number(m.group(1)), m.group(3).lower()
    return int(round(n * (12 if u[0] == "y" or u == "年" else 1 / 30 if u[0] == "d" or u == "天" else 1)))


# ---------- 付款 ----------
UPFRONT = r"deposit|advance|down(?:\s?payment)?|up\s?front|with (?:the )?order|on order|with po|against po|on confirmation|prepa\w+|to start|定金|订金|预付|首付|先付|下单"
FULL_BEFORE = r"100\s*%|\bfull(?:y)? (?:payment|amount|prepa\w+|paid)|payment in full|全款|全额|款到(?:发货|生产|排产|安排)|先款后货|付清再发|cash in advance|paid in full"


def read_payment(text: str) -> dict | None:
    t = re.sub(r"(二八|三七|四六|五五)(?:开|分)?", lambda m: {"二八": "20", "三七": "30", "四六": "40", "五五": "50"}[m.group(1)] + "%定金,其余尾款", plain(text))
    t = digits(t).replace("·", "")
    t = re.sub(r"(?<![\d.])([1-9])\s*[/:比]\s*([1-9])(?![\d.])", lambda m: f"{m.group(1)}0/{m.group(2)}0" if int(m.group(1)) + int(m.group(2)) == 10 else m.group(), t)
    t = re.sub(r"(\d+)\s*成", lambda m: f"{int(m.group(1)) * 10}%", t)
    t = re.sub(r"\bhalf\b|1半|半", "50%", t, flags=I)
    dep = None
    pct = [(m.start(), m.end(), to_number(m.group(1))) for m in re.finditer(rf"({NUM})\s*(?:%|percent)", t, I)]
    credit = None
    for pat in (r"net\s*-?\s*(\d+)", r"(\d+)\s*days?\s*(?:usance|after sight)", r"usance\D{0,8}(\d+)\s*days?", r"(\d+)\s*days?\s*of\s*(?:the\s*)?(?:invoice|delivery|b/?l|shipment)", r"(\d+)\s*(?:calendar )?days?'?\s*(?:net|credit|after|from|end of|eom|o/?a\b|open)", r"(?:credit|terms|account|o/?a|open account)\D{0,14}(\d+)\s*days?",
                r"(?:月结|账期|票到|货到|见票|收货后|开票后)\D{0,4}(\d+)\s*天", r"(\d+)\s*天\s*(?:账期|月结|信用)"):
        m = re.search(pat, t, I)
        if m and not re.match(r"[^\w,;。]{0,3}(?:days?)?\s*(?:after|from|upon|on|since)?\s*(?:the |your |our |receipt of |receiving |收到|签)*(?:deposit|advance|定金|订金|po\b|order)", t[m.end():], I) and not re.search(r"ship|deliver|production|lead|交期|交货", t[max(0, m.start() - 14):m.start()], I):
            credit = int(m.group(1))
            break
    lc = bool(re.search(r"\bL\s?/?\s?C\b|letter of credit|信用证", t, I))
    none = re.search(r"no (?:deposit|advance|prepayment|down payment)|nothing up\s?front|without deposit|不(?:用|需要|收)(?:付)?(?:定金|订金|预付)|免定金|无需定金|0 deposit", t, I)
    if none:
        dep = 0
    elif pct:
        near = []
        for s, e, v in pct:
            after, before = re.search(UPFRONT, t[e:e + 34], I), re.search(UPFRONT, t[max(0, s - 22):s], I)
            stop = re.search(r"\d", t[e:e + 34])
            if after and not (stop and stop.start() < after.start()):
                near.append(v)
            elif before and not re.search(r"%|[;；。]", t[max(0, s - 22):s][before.end():]):
                near.append(v)
        if near:
            dep = near[0]
        elif len(pct) >= 2 and abs(sum(v for *_, v in pct[:2]) - 100) < 0.5:
            dep = pct[0][2]
        elif pct[0][2] == 100:
            dep = 0 if re.search(r"on delivery|after|货到|against (?:documents|b/?l)|见提单|L\s?/?\s?C|usance", t, I) and not re.search(r"before|发货前|advance", t, I) else 100
        elif re.search(r"balance|rest|remain|余款|尾款", t, I):
            dep = pct[0][2]
    if dep is None:
        r = re.search(r"\b(\d0)\s*[/:\-]\s*(\d0)\b", t)
        if r and int(r.group(1)) + int(r.group(2)) == 100:
            dep = int(r.group(1))
        elif credit is not None or lc or re.search(r"on delivery|货到付款|\bD/?P\b|\bD/?A\b|against documents|\bCOD\b|见提单副本付款|月结|open account", t, I):
            dep = 0
        elif re.search(r"剩余|余款|尾款|余下|balance|\brest\b|remain|预付款|deposit|advance|定金|订金", t, I) and not re.search(FULL_BEFORE, t, I):
            dep = None                                # 说了有定金和尾款，没说各多少：不猜
        elif re.search(FULL_BEFORE, t, I) or re.search(r"(?:payment|pay|paid|付款|结清|付清)\D{0,20}(?:before (?:shipment|dispatch|delivery|loading)|发货前|出货前|提货前)", t, I):
            dep = 100
    if dep is None and credit is None:
        return None
    return {"deposit_percent": float(dep or 0), "credit_days": int(credit or 0), "lc": lc}


# ---------- 证书 ----------
CERT_ALIASES = {
    "CE": r"(?<![A-Za-z])CE(?![A-Za-z])", "ROHS": r"\bRo\s?HS\b", "EN 10204 3.1": r"3\.1(?!\d)", "FSC": r"\bFSC\b", "UL": r"(?<![A-Za-z])c?UL(?:us)?(?![A-Za-z])",
    "FCC": r"\bFCC\b", "FDA": r"\bFDA\b", "LFGB": r"\bLFGB\b", "REACH": r"\bREACH\b", "ISO 9001": r"\bISO\s*-?9001\b", "ISO 14001": r"\bISO\s*-?14001\b",
    "ISO 13485": r"\bISO\s*-?13485\b", "IATF 16949": r"\bIATF\s*-?16949\b", "GOTS": r"\bGOTS\b", "OEKO-TEX": r"\boeko[\s-]?tex\b", "GRS": r"\bGRS\b", "BSCI": r"\bBSCI\b",
    "SEDEX": r"\bSEDEX\b|\bSMETA\b", "UKCA": r"\bUKCA\b", "PSE": r"\bPSE\b", "KC": r"(?<![A-Za-z])KC(?![A-Za-z])", "CCC": r"\b(?:CCC|3C)\b", "ETL": r"\bETL\b", "SAA": r"\bSAA\b",
    "BIFMA": r"\bBIFMA\b", "EN71": r"\bEN\s*-?71\b", "CPSIA": r"\bCPSIA\b", "SGS": r"\bSGS\b", "TUV": r"\bT[UÜ]V\b", "GS": r"(?<![A-Za-z])GS(?![A-Za-z1])", "CB": r"(?<![A-Za-z])CB(?![A-Za-z])",
    "UN38.3": r"\bUN\s*38\.3\b", "ENEC": r"\bENEC\b", "RCM": r"\bRCM\b", "VDE": r"\bVDE\b", "SASO": r"\bSASO\b", "EAC": r"(?<![A-Za-z])EAC(?![A-Za-z])", "BRC": r"\bBRC(?:GS)?\b", "HACCP": r"\bHACCP\b", "BIS": r"\bBIS\b", "ENERGY STAR": r"\benergy star\b"}
NO_CERT = re.compile(r"没有|还没|没做|没办|没测|没过|未做|未测|送检|暂无|尚未|未取得|未办|在做|在办|办理中|申请中|正在|需要另外|另外申请|过期|不能提供|无法提供|not possible|not available|no longer|\bnot\b|\bno\b(?!\.?\s*[:#]?\s*[A-Za-z]{0,4}[-\s]?\d)|without|pending|"
                     r"in progress|in process|going on|on-?going|under test|still testing|being tested|测试中|检测中|认证中|under way|underway|applying|applied for|application|expired|expected|cannot|can't|don't|do not|yet to|haven't|not yet|to be issued|planned", I)


NOT_YET = re.compile(r"(?:do not|don't|does not|doesn't|haven't|have not|has not)\s+(?:yet\s+)?(?:have|hold|got|get|received?)[^,;。]{0,16}(?:certificate|report|approval|\bit\b)|(?:没有|还没|未)[^,;。]{0,8}(?:证书|报告|拿到|下来|出来)", I)
ASK_CERT = re.compile(r"if (?:you )?(?:need|require)|do you (?:need|require)|if required|需要[^,;。]{0,20}的话|如需|如果要|如果需要|要不要|是否需要|需不需要|可以办|能办|可以去办|can (?:apply|be arranged|arrange|obtain|get)|"
                      r"to be confirmed|\btbc\b|will confirm|再确认|确认一下|回头", I)


ALSO_WORDS = {"CE", "REACH", "UL", "GS", "KC", "CB", "ETL", "PSE", "SAA", "BIS", "BRC", "SGS", "TUV"}      # 小写时可能是普通单词的一部分


def cert_pattern(name: str) -> str:
    base = name.split(":")[0].strip()
    return CERT_ALIASES.get(base.upper()) or CERT_ALIASES.get(base) or r"[\s-]*".join(re.escape(x) for x in re.split(r"[\s-]+", base))


def clause_asks(text: str, clause: str) -> bool:
    """这一小句以问号结尾：是在问我们，不是说自己有。"""
    i = text.find(clause)
    return i >= 0 and bool(re.match(r"[^.;。\n]{0,40}\?", text[i + len(clause):])) or clause.strip().endswith("?")


def _cert_clauses(t: str) -> list[tuple[bool, str]]:
    """切成小句；前面一个数说明这是不是新的一句。"""
    out = []
    for sent in re.split(r"[;。\n]|(?<!\bno)(?<!\bNo)\.\s", t):
        out += [(i == 0, x) for i, x in enumerate(re.split(r",|\bbut\b|但是?|不过", sent))]
    return out


def read_certificates(text: str, req: dict) -> dict | None:
    """{held: [...], lacking: [...], vague: [...]}。同一小句里有“还没、在办、no、expired”之类，算没有。"""
    t = plain(text)
    asked = [a.strip() for x in req.get("rules", {}).get("required_certificates", []) for a in x.split("|")]      # "BSCI|SEDEX"：有一样就行
    names = list(dict.fromkeys([*asked, *CERT_ALIASES]))
    held, lacking, vague, just = [], [], [], []
    for end, clause in _cert_clauses(t):
        if just and NOT_YET.search(clause) and not any(re.search(cert_pattern(n), clause, I) for n in names):
            held, lacking = [x for x in held if x not in just], lacking + just      # “RCM 在实验室，我们还没有证书”：后半句说的是前面那张
        fresh, just = True, [] if end else just       # just：离得最近、点了名的那一小句里的证书
        for name in names:
            if name not in asked and any(name.upper() == a.split(":")[0].strip().upper() for a in asked):
                continue                              # 同一个证书只认一次
            m = re.search(cert_pattern(name), clause, re.A if name.upper() in ALSO_WORDS else I)
            if not m and name.upper() in ALSO_WORDS:      # 小写的 ce、reach 后面紧跟着 cert、证书这类字才算
                m = re.search(rf"(?:{cert_pattern(name)})(?=[\s-]*(?:cert|mark|approv|report|test|ok\b|yes\b|认证|证书|报告|有))", clause, I)
            if not m:
                continue
            canon = name
            if ":" in canon:                              # 要的是某一年的版本
                year = re.search(r"\d{4}", clause[m.end():m.end() + 8])
                if not year:
                    vague.append(canon)
                    continue
                if year.group() != canon.split(":")[1].strip():
                    lacking.append(canon)
                    continue
            just, fresh = [*([] if fresh else just), canon], False
            (lacking if NO_CERT.search(clause) else vague if ASK_CERT.search(clause) or clause_asks(t, clause) else held).append(canon)
    held = [x for x in dict.fromkeys(held) if x not in lacking]
    if not held and not lacking and not vague:
        if re.search(r"no certificat|没有证书|无证书|without certificat", t, I):
            return {"held": [], "lacking": ["any"], "vague": []}
        return None
    return {"held": held, "lacking": list(dict.fromkeys(lacking)), "vague": [x for x in dict.fromkeys(vague) if x not in held + lacking]}


# ---------- 有效期 ----------
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def read_valid_until(text: str, sent: str) -> str | None:
    """报价有效到哪天，返回 YYYY-MM-DD。sent 是发信日期。"""
    import datetime as dt
    t = digits(text)
    day0 = dt.date.fromisoformat(sent[:10])

    def make(y, m, d):
        try:
            v = dt.date(int(y) if y else day0.year, int(m), int(d))
        except ValueError:
            return None
        return (v.replace(year=v.year + 1) if not y and (day0 - v).days > 180 else v).isoformat()
    m = re.search(r"(20\d\d)\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})", t)
    if m:
        return make(*m.groups())
    m = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", t)
    if m:
        return make(None, *m.groups())
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s*(20\d\d)?", t, I)
    if m:
        return make(m.group(3), MONTHS[m.group(2).lower()], m.group(1))
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(20\d\d)?", t, I)
    if m:
        return make(m.group(3), MONTHS[m.group(1).lower()], m.group(2))
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d\d)", t)
    if m:                                             # 15/12/2026：先日后月；后一个数大于 12 才当成先月后日
        d, mo = (m.group(2), m.group(1)) if int(m.group(2)) > 12 else (m.group(1), m.group(2))
        return make(m.group(3), mo, d)
    n = read_days(text)
    return (day0 + dt.timedelta(days=n)).isoformat() if n else None


def read_extra(text: str, default_currency: str | None) -> list[dict]:
    """一次性或按件另收的费用。写明免收、可退的不算。"""
    t = digits(text)
    if re.search(r"waived|free of charge|refund|no charge|免收|免费|可退|返还", t, I):
        return []
    out = []
    for x in [x for x in _tokens(t) if x["k"] == "money"][:1]:
        cur = x["cur"] if x["cur"] != "$" else (default_currency or "USD")
        per = bool(re.match(r"\s*(?:/|per|a|each|每|1)\s*(?:pcs?|pieces?|units?|each|个|只|件|台)", t[x["e"]:x["e"] + 12], I))
        out.append({"amount": x["v"], "currency": cur, "per_unit": per})
    return out
