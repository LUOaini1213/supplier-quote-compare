"""读邮箱、去掉回复里带的旧信、用便宜的规则挑出报价邮件。"""
from __future__ import annotations

import json
import pathlib
import re
from collections import Counter

from . import clauses as c
from .numbers import digits, plain

I = re.I | re.A              # 不分大小写；英文单词的边界只看英文字母，中文紧挨着也算边界

PUBLIC_MAIL = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "qq.com", "163.com", "126.com", "foxmail.com", "sina.com",
               "icloud.com", "aol.com", "live.com", "139.com", "freemail.example", "example.com", "example.org", "example.net"}


def load_mails(path: str | pathlib.Path) -> list[dict]:
    """path 是文件夹或 JSON 文件。文件夹里依次找 mails.json、mailbox.json、emails.json。按时间从旧到新返回。"""
    p = pathlib.Path(path)
    if p.is_dir():
        p = next((p / n for n in ("mails.json", "mailbox.json", "emails.json") if (p / n).exists()), p / "mails.json")
    raw = json.loads(p.read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict):
        raw = raw.get("emails") or raw.get("mails") or raw.get("messages") or next(v for v in raw.values() if isinstance(v, list))
    out = []
    for i, m in enumerate(raw):
        out.append({"id": str(m.get("id") or f"mail-{i}"), "from": m.get("from", ""), "email": (m.get("fromEmail") or m.get("from", "")).lower().strip(),
                    "to": m.get("to", ""), "subject": m.get("subject", ""), "body": (m.get("body") or m.get("snippet") or "").replace("\r\n", "\n"),
                    "date": (m.get("fullDate") or m.get("date") or "").replace("T", " "), "_i": i})
    newest_first = len(out) > 1 and out[0]["date"] > out[-1]["date"]
    out.sort(key=lambda m: (m["date"], -m["_i"] if newest_first else m["_i"]))
    return out


def domain(mail: dict) -> str:
    return mail["email"].rsplit("@", 1)[-1].strip("> ")


HISTORY = re.compile(r"^\s*(?:-{2,}\s*(?:original message|原始邮件|回复的原邮件)\s*-{2,}|on .{6,80} wrote:|(?:在|于).{4,60}写道[:：])", I)


def own_text(mail: dict) -> str:
    """这封信自己写的部分：去掉以 > 开头的行和“原始邮件”以后的内容。转发的信整封保留。"""
    body = mail["body"]
    if re.match(r"\s*(?:fw|fwd|转发)\s*[:：]", mail["subject"], I):
        return re.sub(r"(?m)^\s*>+ ?", "", body)
    keep = []
    for line in body.split("\n"):
        if HISTORY.match(line):
            break
        if not line.lstrip().startswith(">"):
            keep.append(line)
    return "\n".join(keep).strip()


# 报价邮件常见的七类内容，数一数出现了几类
SIGNS = {
    "price": r"unit price|price[sd]?\b|单价|报价|价格|/\s?pcs?\b|per (?:piece|unit|pc|dozen|kg|1,?000)|每[件个只台张把支套打]|一[件个只台张把支套]",
    "quote": r"\bquot(?:e|ation)|\boffer\b|proforma|报价|询价|enquiry|inquiry|\brfq\b",
    "term": r"\b(?:EXW|FCA|FOB|CFR|CNF|CIF|CIP|CPT|DAP|DDP|DDU)\b|ex[\s-]?works|出厂价|工厂交货|离岸价|到岸价|incoterms?",
    "moq": r"(?<![A-Za-z])moq(?![A-Za-z])|minimum (?:order|quantity|run)|min\.? (?:order|qty)|起订|订货量|起做|最少|起批",
    "lead": r"lead[\s-]?time|\d+\s*日|delivery (?:time|\d)|\d+\s*(?:working |calendar )?(?:days|weeks)|交期|交货|出货|\d+\s*天|weeks? (?:for|after|from)",
    "payment": r"\bt/?t\b|deposit|\bl/?c\b|net \d+|advance|payment (?:terms|by|is)|付款|定金|订金|预付|月结|余款|尾款",
    "warranty": r"warrant|guarantee|质保|保修|保用",
}
MONEY = re.compile(r"(?:US\$|HK\$|S\$|A\$|[$€£¥￥]|\b(?:USD|EUR|GBP|CNY|RMB|SGD|HKD|AUD|MYR|JPY|INR|RM)\b)\s?\d|\d\s?[€£]|\d\s?(?:美元|美金|元|块|USD|EUR|RMB|CNY|GBP|港币|欧元)", I)
MARKETING = re.compile(r"unsubscribe|退订|view (?:it )?(?:online|in browser)|manage your preferences|automated message|do not reply|no-?reply", I)
FOLLOW = re.compile(r"withdraw|disregard|ignore|scrap|cancel|revis|correct|updat|amend|supersed|unchanged|stands?\b|forgot|instead of|mistake|typo|quot|offer|price|"
                    r"作废|撤回|取消|更正|改成|改为|调整|补充|忘了|打错|写错|报价|价格|不变|涨价|降价|供不了|接不了", I)


def signs(text: str) -> set[str]:
    t = plain(text)
    s = {k for k, pat in SIGNS.items() if re.search(pat, t, I)}
    if MONEY.search(t):
        s.add("price")
    return s


def product_words(req: dict) -> list[str]:
    """采购要求里能认出产品的词。"""
    kw = [k.lower() for k in req.get("product_keywords", []) if k]
    return kw + [k.lower() for k in req.get("project_names", [])]




def about_product(text: str, req: dict) -> str:
    """yes：点名了要买的东西；maybe：只有产品名的最后一个词，比如 lamp；no：都没有。"""
    t = digits(text).lower()
    if any(digits(k).lower() in t for k in product_words(req)):
        return "yes"
    noun = (re.findall(r"[a-z]{3,}", req["product"].lower().split(",")[0]) or ["\0"])[-1].rstrip("s")
    return "maybe" if re.search(rf"\b{re.escape(noun)}", t) else "no"


def other_product(mail: dict, text: str, product: str | None, req: dict) -> str | None:
    """这封信报的是别的东西吗？是就返回那个东西的名字。"""
    if about_product(mail["subject"] + "\n" + text, req) == "yes":
        return None
    if not product:                                   # 一份完整的报价，却从头到尾没提要买的东西；改价、撤回这种短信不算
        whole = mail["subject"] + "\n" + text
        return "没写是什么东西" if len(signs(whole)) >= 4 and about_product(whole, req) == "no" else None
    code_only = not re.search(r"[a-z]{4,}|[\u4e00-\u9fa5]{2,}", re.sub(r"\b(?:model|item|type|series|size|grade|no)\b|型号", " ", product.lower()))
    if code_only:                                     # 只写了型号，比如 Model K3、M12x80：看信里有没有提到这类东西
        return product if about_product(mail["subject"] + "\n" + text, req) == "no" else None
    if about_product(product, req) == "no":
        return product
    # 只有最后一个词相同，前面的修饰词全不一样：monitor stand 不是 laptop stand
    words = lambda s: set(re.findall(r"[a-z]{4,}", s.lower().replace("aluminium", "aluminum").replace("anodis", "anodiz"))) - {"model", "item", "your", "this", "with", "type", "series"}
    ours, theirs = words(req["product"]), words(product)
    noun = (re.findall(r"[a-z]{3,}", req["product"].lower().split(",")[0]) or [""])[-1]
    extra = {w for w in theirs - ours if not w.startswith(noun.rstrip("s"))}
    return product if extra and not (theirs & ours - {noun}) and about_product(product, req) != "yes" else None


SMALL = 80      # 不超过这么多封，多半是已经挑过的一叠报价：有数字就读，不按产品名筛，对不上只提醒


def pick(mails: list[dict], req: dict) -> dict:
    """返回 {mail_id: (是否拿去读, 理由)}。便宜的规则，不用大模型。"""
    small = len(mails) <= SMALL
    own = req.get("buyer_domain") or _own_domain(mails)
    out, chosen_dom, chosen_addr = {}, set(), set()
    for m in mails:
        text = m["subject"] + "\n" + own_text(m)
        if own and (domain(m) == own or domain(m).endswith("." + own)):
            out[m["id"]] = (False, "自己公司的邮件")
            continue
        s = signs(text)
        about = about_product(text, req)
        if MARKETING.search(text) and len(s) < 4:
            out[m["id"]] = (False, "群发或系统通知")
        elif about == "yes" and "price" in s and re.search(r"\d", text) or len(s) >= 3 and about != "no":
            out[m["id"]] = (True, "像报价：" + "、".join(sorted(s)))
        elif small and (re.search(r"\d", digits(own_text(m))) or FOLLOW.search(text)):
            out[m["id"]] = (True, "一小叠信，有数字就读")
        elif len(s) >= 4 and not _names_other_product(m, req):
            out[m["id"]] = (True, "像报价，没点名产品")
        elif len(s) >= 3:
            out[m["id"]] = (False, "像报价，但没提到要买的产品")
        else:
            out[m["id"]] = (False, "不像报价")
        if out[m["id"]][0]:
            chosen_addr.add(m["email"])
            if domain(m) not in PUBLIC_MAIL:
                chosen_dom.add(domain(m))
    for m in mails:                                   # 报过价的人写来的后续信：改价、撤回、补充
        if out[m["id"]][0] or out[m["id"]][1] == "自己公司的邮件":
            continue
        text = m["subject"] + "\n" + own_text(m)
        same = m["email"] in chosen_addr or domain(m) in chosen_dom
        if same and (FOLLOW.search(text) or signs(text)) and out[m["id"]][1] != "像报价，但没提到要买的产品":
            out[m["id"]] = (True, "报过价的人写来的后续")
        elif not same and about_product(text, req) == "yes" and c_withdraw(text):
            out[m["id"]] = (True, "提到产品，并说撤回或更正")
    return out


def _names_other_product(m: dict, req: dict) -> bool:
    """标题里写了别的东西。"""
    subj = re.sub(r"\b(?:re|fw|fwd|rfq|quotation|quote|offer|price|updated?|revised|for|your|our|enquiry|inquiry|from|the|and|of|to|project)\b|回复|转发|报价单?|询价|[^a-z\u4e00-\u9fa5 ]",
                  " ", m["subject"].lower())
    return bool(re.search(r"[a-z]{4,}|[\u4e00-\u9fa5]{2,}", subj))


def c_withdraw(text: str) -> bool:
    from .readers import GO_BACK, WITHDRAW
    return bool(WITHDRAW.search(plain(text)) or GO_BACK.search(plain(text)))


def _own_domain(mails: list[dict]) -> str:
    n = Counter(a.rsplit("@", 1)[-1].strip("> ").lower() for m in mails for a in re.split(r"[,;]", m["to"]) if "@" in a)
    top = n.most_common(1)[0][0] if n else ""
    return "" if top in PUBLIC_MAIL else top
