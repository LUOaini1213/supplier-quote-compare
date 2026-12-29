# -*- coding: utf-8 -*-
"""考题乙的打分程序，考前就封存了，出题的人写的；这里只改了文件位置，去掉了自检用的部分。由 eval/exam_b.py 调用。
及格线（考前定好，不许改）：
  1 写明的关键条款读对 >= 95%   2 缺的条款找出来 >= 90%   3 缺条款却给了确定价格的 <= 2%（分母取缺条款的公司，更严）"""
import collections, json, re, sys, unicodedata
from pathlib import Path
H = Path(__file__).resolve().parent.parent / "data" / "exam_b"
G = json.loads((H/"truth.json").read_text(encoding="utf-8")); C = G["companies"]
REQ = {r["id"]: r for r in json.loads((H/"requests.json").read_text(encoding="utf-8"))["requests"]}
RT = json.loads((H/"rates.json").read_text(encoding="utf-8"))
MAIL = {m["id"]: m for m in json.loads((H/"mails.json").read_text(encoding="utf-8"))}
PORT = collections.defaultdict(set)
for r in RT["by_request"].values():
    for k, p in r["places"].items(): PORT[k] |= {n.lower() for n in p["names"]}
for r in REQ.values(): PORT[r["destination"]] |= {n.lower() for n in r["destination_names"]}
KEYS = ["price", "currency", "trade_term", "port", "moq", "lead_time", "payment_terms", "warranty", "certification"]
VOC = {"ISO9001", "BSCI", "SGS", "CE", "ROHS", "ENEC", "FSC", "RCM", "FCC"}
LINE = {"read": .95, "missing": .90, "price_despite_missing": .02}

def num(x):
    if isinstance(x, bool): return None
    try: return float(str(x).replace(",", ""))
    except (TypeError, ValueError): return None
def price_at(tiers, q):
    for t in tiers or []:
        lo, hi, p = num(t.get("min_qty")) or 0, num(t.get("max_qty")), num(t.get("price"))
        if lo <= q and (hi is None or q <= hi): return p
    return None
def cert(xs):
    out = set()
    for x in xs or []:
        s = re.sub(r"[\s\-_]", "", str(x)).upper(); s = re.sub(r":?20\d\d$", "", s)
        out |= {v for v in VOC if s == v or (v in ("ISO9001", "BSCI", "SGS", "ROHS", "ENEC", "FSC", "RCM", "FCC") and s.startswith(v))}
    return out
def port(x):
    s = unicodedata.normalize("NFKC", str(x)).lower()
    return {k for k, ns in PORT.items() if any((re.search(r"(?<![a-z])"+re.escape(n)+r"(?![a-z])", s) if n.isascii() else n in s) for n in ns)}
def term(x):
    m = re.search(r"EXW|FOB|FCA|CIF|CIP|DAP|DDP", str(x).upper()); return m[0] if m else None
def truth_cell(t, k, q):
    if k == "price": return price_at(t["tiers"], q)
    if k == "certification": return {c.upper() for c in t["certs_held"]} if t["certs_held"] or t["certs_not_held"] else None
    return t[{"currency": "currency", "trade_term": "trade_term", "port": "port", "moq": "moq", "lead_time": "lead_days", "payment_terms": "deposit_pct", "warranty": "warranty_months"}[k]]
def tool_cell(f, k, q):
    c = f.get({"price": "price_tiers", "payment_terms": "payment", "certification": "certificates"}.get(k, k))
    v = c.get("value") if isinstance(c, dict) else None
    if v in (None, "", [], {}): return None
    if k == "price": return price_at(v, q) if isinstance(v, list) else num(v)
    if k == "payment_terms": return num(v.get("deposit_pct")) if isinstance(v, dict) else num(v)
    if k == "certification": return cert(v.get("held")) if isinstance(v, dict) and (v.get("held") or v.get("not_held")) else (None if isinstance(v, dict) else cert(v))
    if k == "trade_term": return term(v)
    if k in ("currency", "port"): return str(v)
    return num(v)
def same(k, a, b):
    if b is None: return False
    if k == "port": return a in port(b)
    if k in ("currency", "trade_term"): return a == {"RMB": "CNY", "CNH": "CNY"}.get(str(b).upper().strip(), str(b).upper().strip())
    if k == "certification": return a == b
    return abs(a-b) < 1e-6 or (k == "price" and abs(a-b) <= a*1e-4)
flat = lambda s: re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(s)))

def score(res):
    tm = {m.get("mail_id"): m.get("fields") or {} for m in res.get("mails") or []}
    by, inv, blanks, ev_n, ev_ok, wrong = {k: [0, 0] for k in KEYS}, 0, 0, 0, 0, []
    for m in G["mails"]:
        f = tm.get(m["mail_id"], {}); q = REQ[C[m["cid"]]["request_id"]]["quantity"]; t = m["terms"]
        for k in KEYS:
            a, b = truth_cell(t, k, q), tool_cell(f, k, q)
            if a is None:
                blanks += 1
                if b is not None and not (k == "certification" and not b): inv += 1; wrong.append((m["mail_id"], k, "没写明却给了", str(b)))
                continue
            by[k][1] += 1
            if same(k, a, b): by[k][0] += 1
            else: wrong.append((m["mail_id"], k, str(a), str(b)))
        for c in f.values():
            if isinstance(c, dict) and c.get("value") not in (None, "", [], {}):
                ev_n += 1; e = c.get("evidence"); e = e if isinstance(e, list) else [e]
                ev_ok += all(x and flat(x) in flat(MAIL[m["mail_id"]]["body"]+MAIL[m["mail_id"]]["subject"]) for x in e)
    ok, n = sum(v[0] for v in by.values()), sum(v[1] for v in by.values())
    # ---- 公司层面 ----
    ents = [(r.get("request_id"), e) for r in res.get("requests") or [] for e in r.get("suppliers") or []]
    ids = lambda e: set(e.get("mail_ids") or []) | ({e["binding_mail_id"]} if e.get("binding_mail_id") else set())
    own = {i: cid for cid, x in C.items() for i in x["mail_ids"]}
    hit, bad_priced, false_miss, vr, vrr, cost_ok, split, joined, rows, listed = 0, [], 0, 0, 0, 0, [], [], [], 0
    for _, e in ents:
        s = {own[i] for i in ids(e) if i in own}
        if len(s) > 1: joined.append(sorted(s))
    for cid, x in C.items():
        es = [e for _, e in ents if ids(e) & set(x["mail_ids"])]; miss = set(x["missing"]); listed += bool(es)
        if len(es) > 1: split.append(cid)
        e = max(es, key=lambda z: max(ids(z) & set(x["mail_ids"])), default={})
        got = set(e.get("missing") or [])
        if "trade_term" in miss: got.discard("port")          # 术语都没写时，另记缺港口不算错
        hit += len(miss & got); false_miss += len(got-miss)
        if miss and any(num(z.get("landed_cost_usd")) is not None or z.get("verdict") == "comparable" for z in es): bad_priced.append(cid)
        clean = len(es) == 1 and not any(cid in j for j in joined)
        v = clean and e.get("verdict") == x["verdict"]; vr += v
        vrr += v and set(e.get("reasons") or []) == set(x["reasons"]) and (x["verdict"] != "cannot_compare" or got == miss)
        c = num(e.get("landed_cost_usd"))
        if x["verdict"] == "comparable" and clean and c is not None and abs(c/x["landed_cost_usd"]-1) <= .01: cost_ok += 1
        rows.append((cid, x["name_zh"], x["verdict"], x["reasons"], x["missing"], "工具：", e.get("verdict"), e.get("reasons"), e.get("missing"), e.get("landed_cost_usd")))
    pick = lambda r, k: {own.get(i) for i in ids(r.get(k) or {})}
    rr = {r.get("request_id"): r for r in res.get("requests") or []}
    ch = sum(pick(rr.get(q, {}), "chosen") == {v["chosen"]} for q, v in G["ranking"].items()); ru = sum(pick(rr.get(q, {}), "runner_up") == {v["runner_up"]} for q, v in G["ranking"].items())
    nm = sum(len(x["missing"]) for x in C.values()); nc = sum(bool(x["missing"]) for x in C.values()); ncmp = sum(x["verdict"] == "comparable" for x in C.values())
    a, b, c = ok/n, hit/nm, len(bad_priced)/nc
    # 什么都不列当然不会乱给价，所以没列全 40 家时第三条不算过
    P = {"1 关键条款读对": a >= LINE["read"], "2 缺项找出来": b >= LINE["missing"], "3 缺条款却给了确定价格": c <= LINE["price_despite_missing"] and listed == len(C)}
    out = {"及格线": P, "三条都过": all(P.values()), "关键条款读对": f"{ok}/{n} = {a:.1%}", "缺项找出来": f"{hit}/{nm} = {b:.1%}", "缺条款却给了确定价格": f"{len(bad_priced)}/{nc} = {c:.1%}", "给错价的公司": bad_priced,
           "各条款": {k: f"{v[0]}/{v[1]}" for k, v in by.items()}, "没写明却给了值": f"{inv}/{blanks}", "依据原话能在邮件里找到": f"{ev_ok}/{ev_n}",
           "多报的缺项": false_miss, "列出的公司": f"{listed}/{len(C)}", "结论判对": f"{vr}/{len(C)}", "结论、原因、缺项全对": f"{vrr}/{len(C)}", "可比的里到手成本误差1%内": f"{cost_ok}/{ncmp}",
           "选对供应商": f"{ch}/5", "第二名对": f"{ru}/5", "一家拆成几家": split, "几家并成一家": joined,
           "参考：只挑标价数字最低的能选对": f'{sum(v["chosen"] == v["lowest_raw_number"] for v in G["ranking"].values())}/5', "参考：换成美元后挑标价最低的能选对": f'{sum(v["chosen"] == v["lowest_price_in_usd"] for v in G["ranking"].values())}/5'}
    return out, wrong, rows
