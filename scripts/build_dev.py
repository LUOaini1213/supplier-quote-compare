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


if __name__ == "__main__":
    for p in sorted((ROOT / "source").glob("R*.txt")):
        req, mails, rows = parse(p.read_text(encoding="utf-8"))
        d = ROOT / req["id"]
        d.mkdir(exist_ok=True)
        for name, v in (("request", req), ("mails", mails), ("truth", {"note": "模拟数据，AI 助手编写", "companies": rows})):
            (d / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(req["id"], len(mails), "封", len(rows), "家")
