"""把 data/dev/source/*.txt 拆成每个采购要求一个文件夹：request.json、mails.json、truth.json。"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data" / "dev"


def parse(src: str) -> tuple[dict, list[dict], list[dict]]:
    head, _, truth = src.partition("#truth\n")
    req_text, *mails = re.split(r"(?m)^#mail (\w+)\n", head)
    req = json.loads(req_text.replace("#request", "", 1))
    out = []
    for mid, block in zip(mails[::2], mails[1::2]):
        h, _, body = block.partition("\n\n")
        head_ = dict(line.split(": ", 1) for line in h.split("\n"))
        name, addr = re.match(r"(.*) <(.*)>", head_["From"]).groups()
        out.append({"id": f"{req['id']}-{mid}", "from": name, "fromEmail": addr, "to": "buyer@our-company.example", "cc": "", "bcc": "", "subject": head_["Subject"],
                    "snippet": body.strip().split("\n")[0][:80], "body": body.strip() + "\n", "fullDate": head_["Date"][:16].replace("T", " "), "category": "primary",
                    "labels": ["inbox"], "unread": True, "hasAttachment": False, "attachments": []})
    rows = []
    for line in truth.strip().split("\n"):
        c = [x.strip() for x in line.split("|")]
        kv = dict(x.split("=", 1) for x in c[2:])
        price, cur = kv["price"].split(" ")
        term, place = kv["term"].split(" ", 1)
        f = {}
        for k, v in (("unit_price", price), ("moq", kv["moq"]), ("lead_time_days", kv["lead"]), ("warranty_months", kv["war"])):
            if v != "-":
                f[k] = float(v) if k == "unit_price" else int(v)
        for k, v in (("currency", cur), ("trade_term", term), ("named_place", place)):
            if v != "-":
                f[k] = v
        if kv["pay"] != "-":
            d, days = kv["pay"].split("/")
            f["payment"] = {"deposit_percent": float(d), "credit_days": int(days)}
        if kv["cert"] != "-":
            f["certificates"] = kv["cert"].split(",")
        if "extra" in kv:
            a, c2 = kv["extra"].split(" ")
            f["extras"] = {"amount": float(a), "currency": c2}
        rows.append({"company": c[1], "mail_ids": [f"{req['id']}-{m}" for m in kv["mails"].split(",")], "fields": f,
                     "missing": [x for x in kv["miss"].split(",") if x], "verdict": kv["verdict"], "rule": kv["rule"] or None})
    return req, sorted(out, key=lambda m: m["fullDate"], reverse=True), rows


R7_REQUEST = {"id": "R7", "product": "TPE yoga mat 6 mm", "product_zh": "TPE 瑜伽垫", "product_keywords": ["yoga mat", "瑜伽垫", "tpe mat"], "quantity": 3000, "unit": "pcs", "destination": {"place": "Rotterdam"},
              "today": "2026-11-20", "report_currency": "USD", "volume_m3_per_unit": 0.012, "weight_kg_per_unit": 1.1, "duty_percent": 2.7,
              "rules": {"max_lead_days": 45, "max_deposit_percent": 40, "min_warranty_months": 12, "required_certificates": ["REACH"]}}


R10_REQUEST = {"id": "R10", "product": "bamboo cutting board", "product_zh": "竹砧板", "product_keywords": ["cutting board", "chopping board", "砧板", "菜板", "切菜板", "竹板"], "quantity": 2000, "unit": "pcs",
               "destination": {"place": "London", "port": "Felixstowe"}, "today": "2026-11-20", "report_currency": "USD", "volume_m3_per_unit": 0.002, "weight_kg_per_unit": 0.8, "duty_percent": 4,
               "rules": {"max_lead_days": 45, "max_deposit_percent": 40, "min_warranty_months": 12, "required_certificates": ["LFGB"]}}


def other_author(req: dict) -> tuple[dict, list[dict], list[dict]]:
    """R7、R10：标准表由程序出，邮件由别的本机模型写，逐封核对过。"""
    d = ROOT / req["id"]
    table, raw = json.loads((d / "table.json").read_text(encoding="utf-8")), json.loads((d / "raw.json").read_text(encoding="utf-8"))
    check, rules, mails, rows = json.loads((ROOT / "source" / f"{req['id']}_check.json").read_text(encoding="utf-8")), req["rules"], [], []
    for i, x in enumerate(table, 1):
        mails.append({"id": x["id"], "from": x["person"], "fromEmail": f"sales@maker-{i:02d}.example", "to": "buyer@our-company.example", "subject": "报价" if x["language"] == "Chinese" else "Quotation",
                      "body": raw[x["id"]] + "\n", "fullDate": f"2026-11-{10 + i // 5:02d} {8 + i % 9:02d}:10"})
        c = check.get(x["id"], {})
        t, gone = {**x["fields"], **c.get("wrote_instead", {})}, {x["drop"], *c.get("left_out_by_the_writer", [])} - {None}
        f = {k: v for k, v in {"unit_price": t["unit_price"], "currency": t["currency"], "trade_term": t["trade_term"], "named_place": t["named_place"], "moq": t["moq"], "lead_time_days": t["lead_time_days"],
                               "payment": {"deposit_percent": t["deposit_percent"], "credit_days": 0}, "warranty_months": t["warranty_months"], "certificates": t["certificates"]}.items()
             if {"lead_time_days": "lead_time", "warranty_months": "warranty"}.get(k, k) not in gone and k not in c.get("not_scored", [])}
        broken = [k for k, bad in (("payment", "payment" in f and t["deposit_percent"] > rules["max_deposit_percent"]), ("lead_time", "lead_time_days" in f and t["lead_time_days"] > rules["max_lead_days"]),
                                   ("moq", "moq" in f and t["moq"] > req["quantity"]), ("warranty", "warranty_months" in f and t["warranty_months"] < rules["min_warranty_months"])) if bad]
        rows.append({"company": x["company"], "mail_ids": [x["id"]], "fields": f, "missing": sorted(gone), "verdict": "does_not_meet" if broken else "cannot_compare_yet" if gone else "comparable", "rule": broken[0] if broken else None})
    return req, mails, rows


if __name__ == "__main__":
    sets = [parse(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "source").glob("R*.txt"))]
    for req, mails, rows in [*sets, *(other_author(q) for q in (R7_REQUEST, R10_REQUEST) if (ROOT / q["id"] / "raw.json").exists())]:
        d = ROOT / req["id"]
        d.mkdir(exist_ok=True)
        for name, v in (("request", req), ("mails", mails), ("truth", {"note": "模拟数据", "companies": rows})):
            (d / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(req["id"], len(mails), "封", len(rows), "家")
