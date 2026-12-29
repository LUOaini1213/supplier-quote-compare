"""让别的本机模型照着程序出的标准表写报价邮件，免得题目全是同一种口气。

    python scripts/write_practice.py --set R7 --budget 500      gemma3:4b 写，瑜伽垫
    python scripts/write_practice.py --set R10 --budget 500     qwen2.5:3b 写，竹砧板

标准表按固定随机种子生成，写到 data/dev/<集合>/table.json；邮件逐封写进 raw.json，断了能续。
小模型会漏写、写错，所以写完要逐封核对，核对后和标准表不一样的地方记在 data/dev/source/<集合>_check.json。
"""
import argparse
import json
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sqc.llm import OPTIONS, _post, layers_that_fit   # noqa: E402

SETS = {"R7": {"model": "gemma3:4b", "seed": 77, "qty": 3000, "item": "mats", "one": "mat", "product": "yoga mats (TPE, 6 mm)", "to": "Rotterdam", "usd": (3.2, 5.6), "cert": "REACH", "steps": (1000, 3000, 6000)},
        "R10": {"model": "qwen2.5:3b", "seed": 1010, "qty": 2000, "item": "boards", "one": "board", "product": "bamboo cutting boards (38 x 25 cm)", "to": "Felixstowe", "usd": (2.1, 4.4), "cert": "LFGB", "steps": (500, 2000, 5000)}}
S = SETS["R7"]
FIRMS = [("Brookvale Fitness Supply Ltd", "Hannah Reid"), ("Mattora Sports Co., Ltd", "Eric Pan"), ("宁波舒展运动用品有限公司", "赵敏"), ("Zenfold Industries", "Priya Nair"), ("厦门乐伽体育用品有限公司", "林晓"),
         ("Pinewood Leisure GmbH", "Jonas Keller"), ("义乌市千步工艺品厂", "小马"), ("Oakline Trading", "Tom Whitby"), ("东莞市展悦橡塑制品厂", "黄先生"), ("Solstice Mats Ltd", "Grace Oduya"),
         ("青岛海舒橡胶有限公司", "姜工"), ("Tanaka Sport KK", "Yuki Tanaka"), ("Kaveri Rubber Works", "Arvind Iyer"), ("苏州柔伽新材料有限公司", "顾小姐"), ("Lotus & Reed Co.", "May Chen"), ("Vantaa Fitness Oy", "Mikko Laine"),
         ("广州康体达贸易有限公司", "阿杰"), ("Stretchwell Ltd", "Nina Patel"), ("福州舒博日用品厂", "陈师傅"), ("Highland Mat Company", "Fergus Boyd"), ("上海伽一实业有限公司", "Selina 沈"), ("Mekong Eco Mats", "Linh Tran"),
         ("温州步云鞋垫厂", "老叶"), ("Coral Bay Sports", "Dina Farouk")]
PORTS = {"FOB": ["Ningbo", "Shanghai", "Shenzhen", "Qingdao", "Xiamen"], "EXW": ["Dongguan", "Yiwu", "Suzhou"]}
STYLES = ["a casual chat message, short sentences, friendly", "a formal business email with a greeting and a signature", "a quick message typed on a phone, a bit messy, no table",
          "an email that lists the terms line by line", "a relaxed message that puts all terms into two or three flowing sentences"]
DROP = ["currency", "named_place", "moq", "lead_time", "payment", "warranty", "certificates", "named_place", "currency", "named_place"]      # 24 封里 10 封各缺一项


def table() -> list[dict]:
    r, rows = random.Random(S["seed"]), []
    for i, (firm, person) in enumerate(FIRMS):
        zh = any("\u4e00" <= ch <= "\u9fa5" for ch in firm)
        term = r.choice(["FOB", "FOB", "FOB", "CIF", "EXW", "CFR", "DAP", "DDP"])
        cur = "CNY" if zh and r.random() < 0.5 else r.choice(["USD", "USD", "EUR"])
        usd = r.uniform(*S["usd"])
        price = round(usd * {"USD": 1, "EUR": 0.94, "CNY": 6.7}[cur], 2 if cur != "CNY" else 1)
        kind = r.choice(["plain", "plain", "steps", "dozen", "corrected"])
        f = {"unit_price": price, "currency": cur, "trade_term": term, "named_place": r.choice(PORTS.get(term, [S["to"]])), "moq": r.choice([500, 800, 1000, 1500, 2000, 5000]), "lead_time_days": r.choice([18, 21, 25, 30, 35, 40, 55]),
             "deposit_percent": r.choice([20, 30, 30, 40, 50]), "warranty_months": r.choice([6, 12, 12, 18, 24]), "certificates": r.choice([[S["cert"]], [S["cert"]], [S["cert"], "ISO 9001"]])}
        drop = DROP[(i // 5) * 2 + (i % 5 == 3)] if i % 5 in (1, 3) else None
        rows.append({"id": f"{S['id']}-{i + 1:02d}", "company": firm, "person": person, "language": "Chinese" if zh else "English", "mixed": zh and i % 4 == 2, "style": STYLES[i % len(STYLES)], "kind": kind, "drop": drop, "fields": f})
    return rows


def facts(x: dict) -> list[str]:
    f, d, sign = x["fields"], x["drop"], {"USD": "US dollars", "EUR": "euros", "CNY": "RMB"}[x["fields"]["currency"]]
    cur = "" if d == "currency" else f" {sign}"
    p, out = f["unit_price"], []
    if x["kind"] == "steps":
        out.append(f"unit price: {p * 1.08:.2f}{cur} for {S['steps'][0]} to {S['steps'][1] - 1} {S['item']}, {p:.2f}{cur} from {S['steps'][1]} {S['item']}, {p * 0.95:.2f}{cur} from {S['steps'][2]} {S['item']}")
    elif x["kind"] == "dozen":
        out.append(f"price: {p * 12:.2f}{cur} per dozen {S['item']}")
    elif x["kind"] == "corrected":
        out.append(f"first write the unit price as {p * 1.1:.2f}{cur}, then say later in the same message that this was a mistake and the right unit price is {p:.2f}{cur}")
    else:
        out.append(f"unit price: {p:.2f}{cur} per {S['one']}")
    out.append(f"delivery term: {f['trade_term']}" + ("" if d == "named_place" else f" {f['named_place']}"))
    if d != "moq":
        out.append(f"minimum order: {f['moq']} {S['item']}")
    if d != "lead_time":
        out.append(f"lead time: {f['lead_time_days']} days after the deposit" if f["lead_time_days"] % 7 else f"lead time: {f['lead_time_days'] // 7} weeks")
    if d != "payment":
        out.append(f"payment: {f['deposit_percent']}% deposit, the rest before shipment")
    if d != "warranty":
        out.append(f"warranty: {f['warranty_months']} months")
    if d != "certificates":
        out.append("certificates held: " + " and ".join(f["certificates"]))
    return out


def prompt(x: dict) -> str:
    lang = "Chinese, mixed with some English trade words" if x["mixed"] else x["language"]
    no = {"currency": "Do NOT say which currency. Write only the bare number for the price, no currency word or sign.", "named_place": "Do NOT name any port or city for delivery.", "moq": "Do NOT mention a minimum order.",
          "lead_time": "Do NOT mention any lead time or delivery date.", "payment": "Do NOT mention payment.", "warranty": "Do NOT mention a warranty.", "certificates": "Do NOT mention certificates."}.get(x["drop"], "")
    lines = "\n".join("- " + a for a in facts(x))
    return (f"You are {x['person']}, a salesperson at {x['company']}. A buyer asked for {S['qty']} {S['product']}. Write one message with your quotation.\nLanguage: {lang}.\nStyle: {x['style']}.\n"
            f"Say these facts in your own words, each of them, with exactly these numbers:\n{lines}\n{no}\nDo not add other prices, numbers, terms or promises. Do not explain that anything is missing. Output only the message text.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=500)
    ap.add_argument("--set", choices=SETS, default="R7")
    a = ap.parse_args()
    S = {**SETS[a.set], "id": a.set}
    D, MODEL = ROOT / "data" / "dev" / a.set, S["model"]
    sys.stdout.reconfigure(encoding="utf-8")
    D.mkdir(parents=True, exist_ok=True)
    rows = table()
    (D / "table.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    raw_f, t = D / "raw.json", time.time()
    raw = json.loads(raw_f.read_text(encoding="utf-8")) if raw_f.exists() else {}
    if len(raw) < len(rows):
        _post("/api/generate", {"model": MODEL, "keep_alive": "5m", "options": {"num_ctx": 4096, "num_gpu": layers_that_fit()}}, 180)
    for x in rows:
        if x["id"] in raw:
            continue
        if time.time() - t > a.budget:
            sys.exit(75)
        msg = _post("/api/chat", {"model": MODEL, "messages": [{"role": "user", "content": prompt(x)}], "stream": False, "keep_alive": "5m",
                                  "options": {**OPTIONS, "temperature": 0.8, "seed": 100 + int(x["id"][-2:]), "num_predict": 500}}, 150)
        raw[x["id"]] = msg["message"]["content"].strip()
        raw_f.write_text(json.dumps(raw, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(x["id"], round(time.time() - t), flush=True)
    print("写完", len(raw))
