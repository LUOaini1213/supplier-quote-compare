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
    ("阶梯价总取最便宜的一档", "sqc/timeline.py", "return (fit or tiers)[-1 if fit else 0]", "return tiers[-1]"),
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
