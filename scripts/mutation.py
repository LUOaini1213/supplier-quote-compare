"""故意改坏关键代码，看测试会不会变红。结果写进 results/mutation.json。

    python scripts/mutation.py [从第几处开始] [做几处]     分批做，做完一处存一处
每一处都从干净的代码开始，只改一个地方。测试里排除 test_repo.py（它会重算全部结果，改哪里都会红，不算本事）。
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = ROOT / ".mutation_work"
OUT = ROOT / "results" / "mutation.json"
M = [  # (说明, 文件, 原来的, 改成)
    ("FOB 的海运算成卖家付", "sqc/cost.py", '"FOB": ["main_freight", "insurance",', '"FOB": ["insurance",'),
    ("CIF 的保险又加一次", "sqc/cost.py", '"CIF": ["dest_port",', '"CIF": ["insurance", "dest_port",'),
    ("汇率用反了", "sqc/cost.py", 'unit_usd = quote["unit_price"] * fx[quote["currency"]]', 'unit_usd = quote["unit_price"] / fx[quote["currency"]]'),
    ("进口税没把关税算进基数", "sqc/cost.py", 'base = customs + duty if leg == "import_tax" else customs', "base = customs"),
    ("海运分档的边界差一", "sqc/cost.py", 'qty <= t["up_to"]', 'qty < t["up_to"]'),
    ("一次性费用当成每件都收", "sqc/cost.py", '(qty if e.get("per_unit") else 1)', "qty"),
    ("缺条款也照样算价格", "sqc/judge.py", "    if not missing:\n        quote", '    if "unit_price" in f and "currency" in f and "trade_term" in f:\n        quote'),
    ("起订量刚好相等也判不符合", "sqc/judge.py", 'f["moq"]["value"] > qty', 'f["moq"]["value"] >= qty'),
    ("过期的报价照收", "sqc/judge.py", 'if v and v["value"] < req["today"]:', "if False:"),
    ("在办的证书当成已有", "sqc/clauses.py", "(lacking if NO_CERT.search(clause) else vague", "(vague"),
    ("CIF 后面写装货港也放行", "sqc/clauses.py", 'if term in DEST_TERMS and dest["country"] and p["country"] != dest["country"]:', "if False:"),
    ("一打当 10 件", "sqc/clauses.py", 'r"dozens?|doz|dz|打": 12', 'r"dozens?|doz|dz|打": 10'),
    ("没写一箱几件也当 1 件", "sqc/clauses.py", 'return None, "pack_size"', "return 1, None"),
    ("工作日当日历天", "sqc/clauses.py", "d = -(-n * 7 // 5)", "d = n"),
    ("交期取下限", "sqc/clauses.py", "n = to_number(m.group(2) or m.group(1))\n        d = n *", "n = to_number(m.group(1))\n        d = n *"),
    ("新加坡供应商只写 $ 也当美元", "sqc/timeline.py", "if country in c.DOLLAR_COUNTRIES else", "if False else"),
    ("阶梯价总取最便宜的一档", "sqc/timeline.py", "hit = (fit or tiers)[-1 if fit else 0]", "hit = tiers[-1]"),
    ("大模型说是起订量就信", "sqc/readers.py", "            if not fits(f, found, whole):", "            if False:"),
    ("只写了海上走几天也当交期", "sqc/clauses.py", "int(max(days)) if whole_trip else None", "int(max(days))"),
    ("撤回信不起作用", "sqc/timeline.py", 'status = "withdrawn"', 'status = "live"'),
    ("改价以后把其他条款清空", "sqc/timeline.py", 'if fresh and not (kind == "replace" and same):', "if True:"),
    ("退回原报价时退到最近一份", "sqc/timeline.py", "        return saved[0]\n    return saved[-2]", "        return saved[-1]\n    return saved[-1]"),
    ("一样特征相同就合并公司", "sqc/companies.py", "join = len(same) >= 2 or ((same_box", "join = len(same) >= 1 or ((same_box"),
    ("地址不看门牌号", "sqc/companies.py", "if not na or not nb or not (na <= nb or nb <= na):", "if not na or not nb:"),
    ("邮件里没有的话也收下", "sqc/readers.py", '                dropped.append({"field": f, "text": item})\n                continue', '                q[f].append(item)\n                continue'),
    ("回复里引用的旧信照读", "sqc/mailbox.py", 'if not line.lstrip().startswith(">"):', "if True:"),
    ("报过价的人的后续信不要了", "sqc/mailbox.py", "same = m[\"email\"] in chosen_addr or domain(m) in chosen_dom", "same = False"),
    ("追问漏掉最后一项", "sqc/ask.py", 'for i, q in enumerate(qs, 1))', "for i, q in enumerate(qs[:-1], 1))"),
    ("网页里定金上限不起作用", "web/engine.js", "f.payment.value.deposit_percent > r.max_deposit_percent", "false"),
    ("网页里海运没算进计税基数", "web/engine.js", "if (before.includes(old.leg)) customs += usd;", ""),
    # 下面 40 处是考官另外出的，冻结版的测试抓到 29 处，漏掉的 11 处后来补了测试
    ("FCA 在内陆交货时漏掉到港口的运费", "sqc/cost.py", 'if term == "FCA" and kind == "inland":', "if False:"),
    ("DAP 只送到港口时，港口到仓库没人付", "sqc/cost.py", '(["dest_inland"] if term == "DPU" else ["dest_port", "dest_inland"])', "[]"),
    ("CIP 送到门口还再加一次到仓库", "sqc/cost.py", 'if term in ("CPT", "CIP") and at_door:', "if False:"),
    ("CFR 漏掉保险", "sqc/cost.py", '"CFR": ["insurance", "dest_port"', '"CFR": ["dest_port"'),
    ("DDP 让买家再付一次关税", "sqc/cost.py", '"DDP": [],', '"DDP": ["duty"],'),
    ("换成报告币种时乘反了", "sqc/cost.py", "k = 1 / fx[cur]", "k = fx[cur]"),
    ("美国也按到岸价算关税", "sqc/cost.py", 'tables["customs_value"].get(dest["country"], tables["customs_value"]["default"])', 'tables["customs_value"]["default"]'),
    ("本地供货工厂交货不算送货", "sqc/cost.py", 'legs = [] if term in DEST_TERMS else ["dest_inland"]', "legs = []"),
    ("交期刚好等于上限也判不符合", "sqc/judge.py", 'f["lead_time_days"]["value"] > r["max_lead_days"]', 'f["lead_time_days"]["value"] >= r["max_lead_days"]'),
    ("定金刚好等于上限也判不符合", "sqc/judge.py", 'p["deposit_percent"] > r["max_deposit_percent"]', 'p["deposit_percent"] >= r["max_deposit_percent"]'),
    ("账期刚好够也判不符合", "sqc/judge.py", 'p["credit_days"] < r["min_credit_days"]', 'p["credit_days"] <= r["min_credit_days"]'),
    ("质保刚好够也判不符合", "sqc/judge.py", 'f["warranty_months"]["value"] < r["min_warranty_months"]', 'f["warranty_months"]["value"] <= r["min_warranty_months"]'),
    ("既不符合又缺条款时，只说缺", "sqc/judge.py", '"does_not_meet" if reasons else "cannot_compare_yet" if missing or gaps else "comparable"', '"cannot_compare_yet" if missing or gaps else "does_not_meet" if reasons else "comparable"'),
    ("证书说得含糊就当没事", "sqc/judge.py", '            missing.append("certificates")\n    if "payment" in f:', '            pass\n    if "payment" in f:'),
    ("到手成本上限写反", "sqc/judge.py", 'cost["per_unit"] > limit', 'cost["per_unit"] < limit'),
    ("费用表缺一格也当可以比", "sqc/judge.py", '            gaps.append(str(e))', '            pass'),
    ("三七开读成七成定金", "sqc/clauses.py", '"三七": "30"', '"三七": "70"'),
    ("一周当 5 天", "sqc/clauses.py", 'else 7 if re.search("week|wk|周|星期|礼拜", word)', 'else 5 if re.search("week|wk|周|星期|礼拜", word)'),
    ("一个月当 28 天", "sqc/clauses.py", 'd = n * (30 if re.search("month|月", word)', 'd = n * (28 if re.search("month|月", word)'),
    ("质保一年当 10 个月", "sqc/clauses.py", 'n * (12 if u[0] == "y"', 'n * (10 if u[0] == "y"'),
    ("去年的价当成这次的价", "sqc/clauses.py", 'or TOTAL.search(t[max(0, x["s"] - 14):x["s"]]) or HISTORIC.search(t[:x["s"]]))]', 'or TOTAL.search(t[max(0, x["s"] - 14):x["s"]]))]'),
    ("一万当一千", "sqc/numbers.py", "float(m.group(1)) * 10000", "float(m.group(1)) * 1000"),
    ("小数逗号当千分号", "sqc/numbers.py", 'return float(s.replace(",", "."))\n    if s.count', 'return float(s.replace(",", ""))\n    if s.count'),
    ("改价信没写币种时不沿用上一封", "sqc/timeline.py", 'if r["currency"] is None and same_terms and', 'if False and'),
    ("按日期退回时不看日期", "sqc/timeline.py", "    if hit:\n        return hit", "    if False:\n        return hit"),
    ("改了价，旧的有效期还算数", "sqc/timeline.py", 'state.pop("valid_until", None) ', 'pass '),
    ("再降 5% 变成再涨 5%", "sqc/timeline.py", "return 1 - float(", "return 1 + float("),
    ("电话只比最后 4 位", "sqc/companies.py", 'EXT.sub("", s))[-8:]', 'EXT.sub("", s))[-4:]'),
    ("许可证号的横线和空格也要一样", "sqc/companies.py", 're.sub(r"[^A-Z0-9]", "", licence_no(lic.group(1)).upper())', 'licence_no(lic.group(1)).upper()'),
    ("代理写的信算代理自己的", "sqc/companies.py", "    p = principal(text)\n    if p:", "    p = principal(text)\n    if False:"),
    ("自己公司的邮件当成报价", "sqc/mailbox.py", 'if own and (domain(m) == own or domain(m).endswith("." + own)):', "if False:"),
    ("大邮箱里别的产品的报价也收", "sqc/pipeline.py", "if len(mails) > SMALL: ", "if False: "),
    ("短词可以从别的单词中间抠出来", "sqc/readers.py", "if not _cuts(t, a) and not _cuts(t, b):", "if True:"),
    ("大模型漏抄的不再补找", "sqc/readers.py", "q[f] = [x for x in again[f] if fits(f, x, whole)]", "q[f] = []"),
    ("选了最贵的一家", "sqc/pipeline.py", 'ok = sorted((r for r in rows if r["verdict"] == "comparable"), key=lambda r: r["landed_cost"]["per_unit"])', 'ok = sorted((r for r in rows if r["verdict"] == "comparable"), key=lambda r: -r["landed_cost"]["per_unit"])'),
    ("中文来信用英文追问", "sqc/ask.py", 'return "zh" if', 'return "en" if'),
    ("不符合的公司也去追问", "sqc/ask.py", 'if res["verdict"] != "cannot_compare_yet" or not res["missing"]:', 'if not res["missing"]:'),
    ("网页里数量变了不换阶梯价", "web/engine.js", "const fit = sorted.filter(s => s.from <= qty);", "const fit = sorted;"),
    ("网页里要求质保后还显示价格", "web/engine.js", "if (!c.basis || lacking(c, req).length) return null;", "if (!c.basis) return null;"),
    ("网页里起订量不起作用", "web/engine.js", "if (f.moq && f.moq.value > req.quantity)", "if (false)"),
    # 下面 14 处改坏的是看过考题以后改的地方
    ("阶梯价没写到的数量，拿最后一档顶替", "sqc/timeline.py", 'return {**hit, "each": None, "missing": "unit_price"}', "return hit"),
    ("最低一档的起点比要买的多，也照用", "sqc/judge.py", 'p = {**p, "each": None, "missing": "unit_price"}', "pass"),
    ("补报更高一档时盖掉原来的一档", "sqc/timeline.py", "if not any(r is hit for r in keep):", "if False:"),
    ("没提到的证书算成没有", "sqc/judge.py", 'and (has(x, "lacking") or "any" in cv["lacking"])]', "]"),
    ("后半句说还没证书，前半句照样算有", "sqc/clauses.py", "if just and NOT_YET.search(clause)", "if False and NOT_YET.search(clause)"),
    ("“这一档”的一当成 1 件", "sqc/numbers.py", "这一|那一|", ""),
    ("“比热镀锌便宜”当成热镀锌", "sqc/judge.py", 'n = COMPARED.sub(" ", _norm(sent))', "n = _norm(sent)"),
    ("退回原报价时先看撤回的那个日期", "sqc/timeline.py", "rank = lambda s: 0 if GO_BACK.search(s) else 2 if UNDO.search(s) or WITHDRAW.search(s) else 1", "rank = lambda s: 0"),
    ("“收款人不变”当成户名", "sqc/companies.py", "and not re.search(r\"\\bon file\\b", "and not re.search(r\"\\bNEVER\\b"),
    ("从 1 件起的那一档丢掉", "sqc/clauses.py", 'q["v"] == n and not q.get("hi"):', 'q["v"] == n:'),
    ("许可证号后面的电话也连进去", "sqc/companies.py", 'return re.split(r"[.,;]\\s*(?=[A-Za-z]{3})", s)[0]', "return s"),
    ("证书只抄了一句时不补另一句", "sqc/readers.py", 'q["certificates"] += more', "pass"),
    ("网页里不到最低一档也给价", "web/engine.js", "if (!fit.length && c.fields.moq && c.fields.moq.value <= qty) return null;", ""),
    ("网页里超过最高一档也给价", "web/engine.js", "hit.to && qty > hit.to ? null : hit.each", "hit.each"),
]


def red(page: bool) -> tuple[bool, str]:
    args = ["tests/test_page.py"] if page else ["--ignore=tests/test_repo.py", "--ignore=tests/test_page.py"]
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *args], cwd=WORK, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    first = next((x.split(" - ")[0].replace("FAILED ", "") for x in r.stdout.splitlines() if x.startswith("FAILED")), "")
    return r.returncode != 0, first


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    start, n = (int(sys.argv[1]) if len(sys.argv) > 1 else 0), (int(sys.argv[2]) if len(sys.argv) > 2 else len(M))
    done = json.loads(OUT.read_text(encoding="utf-8"))["list"] if OUT.exists() and start else []
    done = done[:start]
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.copytree(ROOT, WORK, ignore=shutil.ignore_patterns(".git", ".cache", ".mutation_work", "_scratch", "__pycache__", ".pytest_cache"))
    if red(False)[0] or red(True)[0]:                 # 没改坏时必须全绿，不然后面的“变红”什么也说明不了
        raise SystemExit("代码还没改坏，测试就是红的，先修好")
    for i, (what, f, a, b) in enumerate(M[start:start + n], start):
        shutil.rmtree(WORK, ignore_errors=True)
        shutil.copytree(ROOT, WORK, ignore=shutil.ignore_patterns(".git", ".cache", ".mutation_work", "_scratch", "__pycache__", ".pytest_cache"))
        p = WORK / f
        s = p.read_text(encoding="utf-8")
        assert s.count(a) >= 1, f"第 {i} 处找不到要改的代码：{what}"
        p.write_text(s.replace(a, b, 1), encoding="utf-8", newline="\n")
        caught, test = red(f.startswith("web/"))
        done.append({"broken": what, "file": f, "caught": caught, "by": test})
        print(i, "变红" if caught else "没变红！", what, test, flush=True)
        OUT.write_text(json.dumps({"total": len(done), "caught": sum(x["caught"] for x in done), "list": done}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    shutil.rmtree(WORK, ignore_errors=True)
    return 0 if all(x["caught"] for x in done) else 1


if __name__ == "__main__":
    sys.exit(main())
