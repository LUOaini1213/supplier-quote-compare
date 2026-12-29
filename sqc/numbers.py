"""把文字里的数字读出来：全角字、中文数字、英文数字、千分号、小数逗号。"""
from __future__ import annotations

import re

_FULL = {i: chr(i - 0xFEE0) for i in range(0xFF01, 0xFF5F)} | {0x3000: " ", 0xA0: " ", 0x2013: "-", 0x2014: "-", 0x2212: "-", 0x2011: "-",
                                                                0x201C: '"', 0x201D: '"', 0x2018: "'", 0x2019: "'"}


_FULL |= {ord(a): b for a, b in zip(
    "貨訂報價個為證書質條產發後單數東廣門體運費與關稅幣從來沒會這樣設計號電話戶賬銀類雙機構點說讓請謝謝顧長廠裝還過進遠達選擇單間開閉陽陰難風飛馬魚鳥麗齊龍聯絡優惠僅縣區灣臺學園圖團國際標準",
    "货订报价个为证书质条产发后单数东广门体运费与关税币从来没会这样设计号电话户账银类双机构点说让请谢谢顾长厂装还过进远达选择单间开闭阳阴难风飞马鱼鸟丽齐龙联络优惠仅县区湾台学园图团国际标准")}


def plain(text: str) -> str:
    """全角换半角，常见的繁体字换简体。一个字换一个字，长度不变，所以位置对得上原文。"""
    return text.translate(_FULL)


DIGIT = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
PLACE = {"十": 10, "百": 100, "千": 1000, "万": 10000}
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "fourteen": 14, "fifteen": 15, "twenty": 20, "twenty-five": 25, "thirty": 30,
         "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "a hundred": 100}


def cn_number(s: str) -> float | None:
    """三十五 -> 35；两千 -> 2000；千 -> 1000。连着的平数字（两三天）取后面那个。"""
    if not s or any(c not in DIGIT and c not in PLACE for c in s):
        return None
    total, section, cur = 0, 0, None
    if len(s) > 2 and s[-1] in DIGIT and s[-2] in PLACE and PLACE[s[-2]] >= 100:   # 三千五 -> 3500
        return cn_number(s[:-1]) + DIGIT[s[-1]] * PLACE[s[-2]] / 10
    for c in s:
        if c in DIGIT:
            cur = DIGIT[c]
        elif c == "万":
            total += (section + (cur or 0) or 1) * 10000
            section, cur = 0, None
        else:
            section += (1 if cur is None else cur) * PLACE[c]
            cur = None
    return total + section + (cur or 0)


_SEQ = re.compile("[零〇一二两三四五六七八九十百千万]+")
_NOT_NUMBER = re.compile("一般|一起|一定|一直|统一|万一|一下|一些|一样|第一|唯一|这一|那一|哪一|同一|另一|某一|一档|一次性|一切|一旦|进一步|千万|百分之|一封")


def digits(text: str) -> str:
    """把中文和英文的数字换成阿拉伯数字，只用来读数，不用来当原话。"""
    t = plain(text).replace("**", " ").replace("__", " ")
    t = re.sub(r"(?m)^\s*(?:[*•\-]\s+|\d{1,2}[.)、]\s+)", " ", t)            # 项目符号和“1. 2. 3.”的编号不是数字
    t = _NOT_NUMBER.sub(lambda m: "\ue000" if m.group() == "百分之" else "·" * len(m.group()), t)
    t = re.sub("\ue000([零一二两三四五六七八九十百\\d.]+)", lambda m: f"{cn_number(m.group(1)) or m.group(1)}%", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*万", lambda m: str(int(round(float(m.group(1)) * 10000))), t)
    t = re.sub(r"(\d+)\s*千(?!克|瓦|米)", lambda m: str(int(m.group(1)) * 1000), t)
    t = re.sub(r"半个月", "15天", t)
    t = re.sub(r"([一二两三四五六七八九十\d]+)个半月", lambda m: f"{int(cn_number(m.group(1)) or int(re.sub(r'[^0-9]', '', m.group(1)) or 0)) * 30 + 15}天", t)
    t = re.sub(r"半年", "6个月", t)
    t = re.sub(r"([一二两三\d])年半", lambda m: f"{int((cn_number(m.group(1)) or m.group(1))) * 12 + 6}个月", t)
    t = re.sub(r"(?<=\d)(?=[零一二两三四五六七八九十百])", " ", t)          # 26块5一把：别连成 51
    t = _SEQ.sub(lambda m: str(int(cn_number(m.group()))), t)
    t = re.sub(r"(\d+)\s*(?:又)?半(?=[年])", lambda m: f"{int(m.group(1))}.5", t)
    t = re.sub(r"(\d+)\s*块\s*(\d)\s*毛\s*(\d)(?!\d)分?", lambda m: f"{m.group(1)}.{m.group(2)}{m.group(3)}元", t)       # 6块5毛3 -> 6.53元
    t = re.sub(r"(\d+)\s*块\s*(\d{1,2})(?=\s|$|[,;/毛。])毛?", lambda m: f"{m.group(1)}.{m.group(2)}元", t)   # 26块5 -> 26.5元
    for w in sorted(WORDS, key=len, reverse=True):
        t = re.sub(rf"\b{w}\b", str(WORDS[w]), t, flags=re.I)
    t = re.sub(r"\bhalf a dozen\b", "6", t, flags=re.I)
    t = re.sub(r"\b(a|per) dozen\b", r"\1 dozen", t, flags=re.I)
    return t


NUM = r"(?:\d{1,3}(?:[,.']\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d+(?:[.,]\d+)?)"


def to_number(s: str, is_count: bool = False) -> float:
    """1,250.00 -> 1250；7,40 -> 7.4；10.000 件 -> 10000（数量里三位一点是千分号）。"""
    s = s.strip().replace("'", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s) and not (s.startswith("0,")):
        return float(s.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)", s) or (is_count and re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", s)):
        return float(s.replace(".", "").replace(",", "."))
    if "," in s:
        return float(s.replace(",", "."))
    if s.count(".") > 1:
        return float(s.replace(".", ""))
    return float(s)
