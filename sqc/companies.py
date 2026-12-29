"""认出哪些邮件来自同一家公司。

四样特征：地址、电话、收款户名、出口许可证。发件人不同时，至少两样对得上才算同一家；名字像、网址像都不算。
"""
from __future__ import annotations

import re

from .clauses import places_in
from .mailbox import MONEY, PUBLIC_MAIL, domain
from .numbers import plain

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界

PAYEE_CUT = r"(?:,?\s*(?:bank|a/?c|account|swift|开户行|账号)\b)|(?<!\bCo)(?<!\bSdn)(?<!\bPte)(?<!\bPvt)(?<!\bPty)\.\s+(?=[A-Z])|。"


def payee(s: str) -> str:
    """收款户名：有引号就取引号里的，没有就到这一句为止。"""
    m = re.match(r'\s*"([^"]{3,80})"', s)
    return (m.group(1) if m else re.split(PAYEE_CUT, s, flags=I)[0]).strip(" .,\"")


def licence_no(s: str) -> str:
    """许可证号到这一句为止；“SIM849531. Phone 0085…”里后面的电话不算。"""
    return re.split(r"[.,;]\s*(?=[A-Za-z]{3})", s)[0]


TRAIT_NAMES = {"address": "地址", "phone": "电话", "beneficiary": "收款户名", "licence": "出口许可证"}

PHONE_LINE = re.compile(r"(?:\btel|\bphone|\bfax|\bmob|\bcell|whatsapp|\bt:|\bf:|\bm:|\bph\b|电话|手机|传真|座机|联系方式|[+(]\d{1,3}\)?[\s-]?\d|(?<!\d)0\d{2,3}-\s?\d{4}\s?\d{3,4})", I)
PHONE = re.compile(r"\+?\(?\d[\d\s\-().]{6,20}\d")
EXT = re.compile(r"\s*(?:ext\.?|extension|x|转|分机|#)\s*\d{1,5}\b.*$", I)
BANK = re.compile(r"(?:beneficiary(?:\s*name)?|account (?:name|holder)|a/?c name|payee|in favou?r of|收款(?:户名|人|单位|方)|户名|开户名称?)\s*(?:is\b|为|是)?\s*[:：\-]?\s*([^\n;|]+)", I)
LICENCE = re.compile(r"(?:export(?:er)?\s*(?:licen[cs]e|lic\.?|permit)|licen[cs]e\s*(?:no|number|#)|exp\.?\s*lic\.?|出口许可证|出口许可|许可证)\s*(?:no\.?|number|#|编?号)?\s*(?:is\b|为|是)?\s*[:：.#]*\s*([A-Z0-9][A-Z0-9\-/. ]*\d)", I)
ADDRESS_LABEL = re.compile(r"^\W*(?:add(?:r|ress)?|factory(?: address)?|works|plant|office|registered address|地址|厂址|公司地址|工厂地址)\s*[:：.]\s*(.+)$", I)
ROADISH = re.compile(r"\b(?:road|rd|street|st|avenue|ave|lane|highway|hwy|boulevard|estate|industrial (?:park|zone|area|estate)|zone|district|dist|building|bldg|block|blk|jalan|crescent|drive|dr|way|ul)\b|路|街道|大道|工业[区园]|园区|镇|村", I)
LEGAL = re.compile(r"\b(?:co\.?,?\s*ltd|co\.|company|limited|ltd|inc|llc|corp(?:oration)?|gmbh|s\.?a\.?|s\.?r\.?l|b\.?v|pte|pty|sdn\s*bhd|lda|sp\.?\s*z\s*o\.?\s*o|pvt|plc|industries|manufactur\w+|"
                   r"mills|exports?|trading|works|factory|group|textiles?|enterprises?)\b|有限公司|股份|集团|厂$|厂\b|公司|工贸|商行|包装|电器|照明|户外", I)
BEHALF = re.compile(r"(?:on behalf of|for and on behalf of|for our principal|our principal|representing|代表|受)\s*(?:our (?:principal|client|factory|partner)\s*,?\s*(?:the\s+)?)?[:：,]?\s*([A-Z][^\n;:()]{2,70}?|[\u4e00-\u9fa5（）]{4,30}?)"
                    r"(?=\s*(?:[,;:(\n]|\.\s|\.$|we\b|please|here|find|委托|报价|向|$))", I)


def _lines(text: str) -> list[str]:
    return [x.strip() for x in text.split("\n") if x.strip()]


def norm_phone(s: str) -> str:
    """最后 8 位，去掉国家码、区号和分机。12345678、88888888 这种占位号码不算。"""
    d = re.sub(r"\D", "", EXT.sub("", s))[-8:]
    return "" if len(d) < 8 or len(set(d)) <= 2 or d in "0123456789012345" or d in "9876543210" else d


def norm_name(s: str) -> str:
    s = plain(s).lower()
    s = re.sub(r"\b(?:co|company|ltd|limited|inc|llc|corp|corporation|gmbh|pte|pty|sdn|bhd|pvt|the|and)\b|&|有限责任公司|有限公司|股份", " ", s)
    return re.sub(r"[\W_]+", "", s)


FILLER = re.compile(r"\b(?:no|nr|road|rd|street|str|st|avenue|ave|lane|ln|building|bldg|block|blk|unit|floor|fl|flr|room|rm|district|dist|city|province|prov|town|county|china|prc|p\.?r\.?|industrial|industry|ind|zone|park|estate|area|"
                    r"south|north|east|west|new|the|of|at|add|address|factory|works|plant)\b|省|市|区|县|镇|街道|路|号|村|栋|楼|室|工业|园|中国|大道|街", I)


def norm_address(s: str) -> tuple[frozenset, str]:
    """（门牌数字，去掉虚词后的字母或汉字）。邮编那种五位以上的数字不算门牌。"""
    t = plain(s).lower()
    nums = frozenset(n for n in re.findall(r"\d+", t) if len(n) <= 4)
    t = FILLER.sub(" ", re.sub(r"\d+(?:st|nd|rd|th|f)?|#", " ", t))
    return nums, re.sub(r"[\W_]+", "", t)


def _dice(a: str, b: str) -> float:
    A, B = {a[i:i + 2] for i in range(len(a) - 1)}, {b[i:i + 2] for i in range(len(b) - 1)}
    return 2 * len(A & B) / (len(A) + len(B)) if A and B else 0.0


def same_address(a: str, b: str) -> bool:
    (na, la), (nb, lb) = norm_address(a), norm_address(b)
    if not na or not nb or not (na <= nb or nb <= na):
        return False
    A, B = {la[i:i + 2] for i in range(len(la) - 1)}, {lb[i:i + 2] for i in range(len(lb) - 1)}
    contained = len(A & B) / min(len(A), len(B)) if A and B else 0
    return _dice(la, lb) >= 0.55 or contained >= 0.8


def traits(mail: dict, text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"address": [], "phone": [], "beneficiary": [], "licence": []}
    t = plain(text)
    for line in _lines(t):
        lic = LICENCE.search(line)
        if lic:
            out["licence"].append(re.sub(r"[^A-Z0-9]", "", licence_no(lic.group(1)).upper()))
        bank = BANK.search(line)
        if bank:
            name = payee(bank.group(1))
            if name and (LEGAL.search(name) or name[0].isupper() or re.match(r"[\u4e00-\u9fa5]", name)) and not re.search(r"\bon file\b|\bas before\b|unchanged|一样|相同|不变|同上", name, I):
                out["beneficiary"].append(name)       # “the same beneficiary on file”不是户名
        rest = line
        if PHONE_LINE.search(line):
            for m in PHONE.finditer(re.sub(r"\s*(?:ext\.?|extension|\bx|转|分机)\s*\d{1,5}", " ; ", line, flags=I)):
                n = norm_phone(m.group())
                if n and not (lic and n in re.sub(r"\D", "", licence_no(lic.group(1)))):
                    out["phone"].append(n)
            rest = PHONE.sub(" ", line)
        lab = ADDRESS_LABEL.match(line)
        cand = lab.group(1) if lab else rest
        for part in re.split(r"\s[|/]\s|;", cand):
            if (lab or (ROADISH.search(part) and len(part) < 160 and not re.search(r"\b(?:we|you|your|please|is|are|will|have|for|minimum|packed)\b|我们|您", part, I))) and re.search(r"\d", part) and len(re.sub(r"\W", "", part)) >= 6:
                if not bank and not (lic and not lab) and not re.search(r"\b(?:usd|eur|moq|fob|exw|cif|days|pcs|deposit)\b|美元|交期|起订", part, I):
                    out["address"].append(part.strip(" ."))
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


def shared(a: dict, b: dict) -> list[str]:
    """两封信有哪几样特征对得上。"""
    got = []
    if any(same_address(x, y) for x in a["address"] for y in b["address"]):
        got.append("address")
    if set(a["phone"]) & set(b["phone"]):
        got.append("phone")
    if {norm_name(x) for x in a["beneficiary"]} & {norm_name(x) for x in b["beneficiary"]} - {""}:
        got.append("beneficiary")
    if set(a["licence"]) & set(b["licence"]):
        got.append("licence")
    return got


def differ(a: dict, b: dict) -> list[str]:
    """两边都写了、却对不上的特征。"""
    same = shared(a, b)
    return [k for k in TRAIT_NAMES if a[k] and b[k] and k not in same]


BEHALF_FULL = re.compile(BEHALF.pattern.split(r"\s*([A-Z]")[0] + r"\s*([A-Z][^\n;:]{2,60}?(?:Co\.?,?\s*Ltd|Pte\.?\s*Ltd|Pvt\.?\s*Ltd|Sdn\.?\s*Bhd|Limited|Ltd|Inc|LLC|GmbH|Corporation|Corp|Company)\b)", re.I | re.A)


def principal(text: str) -> str | None:
    """代理写的信里，真正报价的那家公司。"""
    m = BEHALF_FULL.search(plain(text)) or BEHALF.search(plain(text))
    return m.group(1).strip(" ,.") if m else None


FULL_NAME = re.compile(r"(?:\b(?:ltd|limited|inc|llc|gmbh|bhd|lda|corp|company)\.?|o\.\s?o\.?|公司|厂)$", I)


def company_name(mail: dict, text: str, told: str | None = None) -> str:
    """公司全称。先看代理写明的委托方，再看大模型抄的，再看签名里带“有限公司、Ltd”这类字样的行，最后用发件人名。"""
    p = principal(text)
    if p:
        return p
    if told and 3 <= len(told) <= 80:
        told = told.strip(" .,，。")
        full = next((x for x in _name_lines(text) if told.lower() in x.lower()), None)
        return told if FULL_NAME.search(told) else full or told
    names = _name_lines(text)
    if names:
        return names[-1]
    dom = domain(mail)
    return mail["from"].split("<")[0].strip() or (dom.split(".")[0] if dom not in PUBLIC_MAIL else mail["email"])


def _name_lines(text: str) -> list[str]:
    """像公司全称的行。地址行、电话行不看；收款户名只在别处没有公司名时才用。"""
    out, payee = [], []
    for line in _lines(plain(text)):
        bank = BANK.search(line)
        if bank:
            payee.append(re.split(r",\s*(?!ltd|inc|llc|co\b)|;|\s(?:bank|a/c)\b", bank.group(1), flags=I)[0].strip(" .,"))
            continue
        if ADDRESS_LABEL.match(line) or LICENCE.search(line):
            continue
        line = re.sub(r"^\s*(?:supplier|company|from|供应商|公司名?称?|厂名)\s*:\s*", "", line, flags=I)
        for part in re.split(r"\s[|/]\s|[,，](?!\s*(?:ltd|inc|llc|co\b|limited))", line, flags=I):
            part = part.strip(" .:")
            zh = [x for x in part.split() if LEGAL.search(x)]
            if re.search("[\u4e00-\u9fa5]", part) and len(zh) == 1:      # “周敏 天禾照明”“正明灯饰有限公司 外贸部”：只留公司那一截
                part = zh[0]
            words = part.split()
            m = LEGAL.search(part)
            if m and 3 <= len(part) <= 64 and len(words) <= 9 and not re.search(r"\d{2}|[。;]|@|https?:|\b(?:we|our|is|are|your|the|for|from|have|direct)\b|我们|您|贵|报价|在", part, I):
                if part[:1].isupper() or re.search(r"[\u4e00-\u9fa5]", part[:1]):
                    out.append(part)
    return out or [x for x in payee if x]


def _other_name(a: dict, b: dict) -> bool:
    """两封信都写了公司名，而且明显不是同一个。"""
    x, y = a["name"], b["name"]
    return bool(x and y) and x not in y and y not in x and _dice(x, y) < 0.5


def group(mails: list[dict], texts: dict[str, str]) -> list[dict]:
    """把邮件并成公司。返回 [{mail_ids, traits, because, near}]。"""
    info = {}
    for m in mails:
        text = texts[m["id"]]
        lines = _name_lines(text) or ([m["from"]] if LEGAL.search(m["from"]) else [])
        info[m["id"]] = {"mail": m, "traits": traits(m, text), "principal": principal(text), "name": norm_name(lines[-1]) if lines else "", "price": bool(MONEY.search(plain(text)))}
    crowd = {d for d in map(domain, mails) if len({m["email"] for m in mails if domain(m) == d}) > 3}      # 四个以上的人共用的网址，多半是平台，不当成一家公司
    ids = [m["id"] for m in mails]
    boss = {i: i for i in ids}

    def root(i):
        while boss[i] != i:
            i = boss[i]
        return i
    because: dict[str, set] = {i: set() for i in ids}
    near = []
    for x, i in enumerate(ids):
        for j in ids[:x]:
            a, b = info[i], info[j]
            same, bad = shared(a["traits"], b["traits"]), differ(a["traits"], b["traits"])
            agent = a["principal"] or b["principal"]
            same_box = bool(a["mail"]["email"]) and a["mail"]["email"] == b["mail"]["email"]
            same_dom = "@" in a["mail"]["email"] and domain(a["mail"]) == domain(b["mail"]) and domain(a["mail"]) not in PUBLIC_MAIL | crowd
            two_offers = _other_name(a, b) and a["price"] and b["price"] and not same      # 同一个地址，却替两家报了价
            if agent:
                both = a["principal"] and b["principal"] and norm_name(a["principal"]) == norm_name(b["principal"])
                join = len(same) >= 2 or (both and (same_box or same_dom))
            else:
                join = len(same) >= 2 or ((same_box or same_dom) and not (len(bad) >= 2 and not same) and not two_offers)
            if join:
                boss[root(i)] = root(j)
                if a["mail"]["email"] != b["mail"]["email"]:
                    because[i] |= set(same) if len(same) >= 2 else {"domain"}
            elif len(same) == 1:
                near.append((i, j, same[0]))
    out: dict[str, dict] = {}
    for i in ids:
        g = out.setdefault(root(i), {"mail_ids": [], "traits": {k: [] for k in TRAIT_NAMES}, "because": set(), "near": []})
        g["mail_ids"].append(i)
        g["because"] |= because[i]
        for k in TRAIT_NAMES:
            g["traits"][k] += [v for v in info[i]["traits"][k] if v not in g["traits"][k]]
    for i, j, k in near:
        if root(i) != root(j):
            out[root(i)]["near"].append((j, k))
            out[root(j)]["near"].append((i, k))
    return list(out.values())


COUNTRY_WORDS = {"CN": r"\bchina\b|\bprc\b|中国|[省市县]", "MY": r"malaysia|马来西亚|sdn\.? bhd", "SG": r"singapore|新加坡|\bpte\b", "HK": r"hong ?kong|香港|\(HK\)", "TW": r"taiwan|台湾",
                 "VN": r"viet ?nam|越南", "IN": r"\bindia\b|印度|pvt\.? ltd", "TH": r"thailand|泰国", "AU": r"australia|澳大利亚|\bpty\b", "GB": r"united kingdom|\bengland\b|\buk\b|英国",
                 "DE": r"germany|deutschland|德国|\bgmbh\b", "US": r"\busa\b|united states|美国", "TR": r"turkey|türkiye|土耳其", "BD": r"bangladesh|孟加拉", "ID": r"indonesia|印尼",
                 "KR": r"korea|韩国", "JP": r"japan|日本", "PL": r"poland|波兰", "IT": r"\bitaly\b|意大利", "PT": r"portugal|葡萄牙", "CA": r"\bcanada\b|加拿大", "NZ": r"new zealand|新西兰"}
CODES = {"86": "CN", "60": "MY", "65": "SG", "852": "HK", "886": "TW", "84": "VN", "91": "IN", "66": "TH", "61": "AU", "44": "GB", "49": "DE", "90": "TR", "880": "BD", "62": "ID", "82": "KR",
         "81": "JP", "48": "PL", "39": "IT", "351": "PT", "64": "NZ"}


def country_of(text: str, addresses: list[str], tables: dict) -> str | None:
    """公司在哪个国家：先看地址，再看电话区号，再看公司名和落款。"""
    for a in addresses:
        near = places_in(a, tables)
        if near:
            return tables["places"][near[-1][2]]["country"]
        for c, pat in COUNTRY_WORDS.items():
            if re.search(pat, a, I):
                return c
    m = re.search(r"(?:\+|\b00)\s?(\d{2,3})", plain(text))
    if m:
        for k in (m.group(1)[:3], m.group(1)[:2]):
            if k in CODES:
                return CODES[k]
    tail = "\n".join(_lines(text)[-6:])
    for c, pat in COUNTRY_WORDS.items():
        if re.search(pat, tail, I) and c != "CN":
            return c
    return "CN" if re.search(r"有限公司|厂|\bchina\b", tail, I) else None
