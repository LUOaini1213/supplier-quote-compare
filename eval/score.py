"""把结果和标准答案对一遍。

    python -m eval.score <文件夹或 truth.json> <result.json> [更多的 truth 和 result 成对写]

标准答案的格式见 docs/formats.md。公司按邮件号对应，不看名字怎么写。
"""
from __future__ import annotations

import json
import pathlib
import sys

from sqc.cost import find_place, load_tables

KEYS = ["unit_price", "currency", "trade_term", "named_place", "moq", "lead_time_days", "payment", "warranty_months", "certificates"]
GATES = {"field_accuracy": (0.95, "ge"), "missing_recall": (0.90, "ge"), "firm_price_when_missing": (0.02, "le")}


def same(key: str, want, got, tables: dict) -> bool:
    if got is None:
        return False
    if key == "unit_price":
        return abs(float(got) - want) <= 0.005 * want
    if key == "moq":
        return abs(float(got) - want) <= max(1, 0.01 * want)
    if key == "lead_time_days":
        return abs(float(got) - want) <= 1
    if key == "warranty_months":
        return abs(float(got) - want) <= 0.5
    if key == "payment":
        return abs(got["deposit_percent"] - want["deposit_percent"]) < 0.5 and int(got["credit_days"]) == int(want["credit_days"])
    if key == "certificates":
        held = {x.upper().replace(" ", "") for x in got["held"]}
        return all(any(w.upper().replace(" ", "") in h or h in w.upper().replace(" ", "") for h in held) for w in want)
    if key == "named_place":
        a = find_place(str(want), tables)              # 写得更细也算对，比如 "Dongguan, China"
        return any(x.lower() in str(got).lower() for x in (a["aliases"] if a else [str(want)]))
    return str(got).upper() == str(want).upper()


def score(truth: dict, res: dict, tables: dict) -> dict:
    rows, used = [], set()
    for t in truth["companies"]:
        ids = set(t["mail_ids"])
        hit = [i for i, r in enumerate(res["companies"]) if ids & set(r["mail_ids"])]
        last = t["mail_ids"][-1]
        i = next((i for i in hit if last in res["companies"][i]["mail_ids"]), hit[0] if hit else None)
        used |= set(hit)
        r = res["companies"][i] if i is not None else {"fields": {}, "missing": [], "verdict": None, "reasons": [], "landed_cost": None, "mail_ids": []}
        f = {k: (r["fields"].get(k) or {}).get("value") for k in KEYS}
        stated = [k for k in KEYS if k in t["fields"]]
        wrong = [{"field": k, "want": t["fields"][k], "got": f[k]} for k in stated if not same(k, t["fields"][k], f[k], tables)]
        invented = [{"field": k, "got": f[k]} for k in KEYS if k not in t["fields"] and f[k] is not None and not (k == "certificates" and not f[k]["held"])] if t.get("rule") != "withdrawn" else []
        rules = [x["rule"] for x in r["reasons"]]
        rows.append({"company": t["company"], "found": i is not None, "stated": len(stated), "right": len(stated) - len(wrong), "wrong": wrong, "invented": invented,
                     "missing": t["missing"], "missing_found": [m for m in t["missing"] if m in r["missing"]], "missing_extra": [m for m in r["missing"] if m not in t["missing"]],
                     "firm_price": bool(r["landed_cost"]), "verdict": t["verdict"], "verdict_got": r["verdict"], "verdict_ok": r["verdict"] == t["verdict"],
                     "rule": t.get("rule"), "rule_ok": (t.get("rule") in rules) if t.get("rule") else None, "merged_ok": len(hit) <= 1 and set(r["mail_ids"]) <= ids})
    lack = [r for r in rows if r["missing"]]
    ruled = [r for r in rows if r["rule"]]
    n = lambda xs, k: sum(x[k] for x in xs)
    return {"companies": len(rows), "stated_fields": n(rows, "stated"), "right_fields": n(rows, "right"), "field_accuracy": round(n(rows, "right") / max(1, n(rows, "stated")), 4),
            "invented_fields": sum(len(r["invented"]) for r in rows),
            "missing_terms": sum(len(r["missing"]) for r in rows), "missing_found": sum(len(r["missing_found"]) for r in rows),
            "missing_recall": round(sum(len(r["missing_found"]) for r in rows) / max(1, sum(len(r["missing"]) for r in rows)), 4),
            "missing_extra": sum(len(r["missing_extra"]) for r in rows),
            "companies_with_missing": len(lack), "firm_price_given": n(lack, "firm_price"), "firm_price_when_missing": round(n(lack, "firm_price") / max(1, len(lack)), 4),
            "verdict_right": n(rows, "verdict_ok"), "rules_broken": len(ruled), "rules_right": sum(bool(r["rule_ok"]) for r in ruled),
            "grouping_right": n(rows, "merged_ok"), "extra_companies": len(res["companies"]) - len(used), "rows": rows}


def total(parts: list[dict]) -> dict:
    keys = ["companies", "stated_fields", "right_fields", "invented_fields", "missing_terms", "missing_found", "missing_extra", "companies_with_missing", "firm_price_given",
            "verdict_right", "rules_broken", "rules_right", "grouping_right", "extra_companies"]
    t = {k: sum(p[k] for p in parts) for k in keys}
    t["field_accuracy"] = round(t["right_fields"] / max(1, t["stated_fields"]), 4)
    t["missing_recall"] = round(t["missing_found"] / max(1, t["missing_terms"]), 4)
    t["firm_price_when_missing"] = round(t["firm_price_given"] / max(1, t["companies_with_missing"]), 4)
    t["gates"] = {k: (t[k] >= v if op == "ge" else t[k] <= v) for k, (v, op) in GATES.items()}
    return t


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    parts = []
    for tp, rp in zip(a[::2], a[1::2]):
        tp = pathlib.Path(tp)
        folder = tp if tp.is_dir() else tp.parent
        truth = json.loads((tp / "truth.json" if tp.is_dir() else tp).read_text(encoding="utf-8"))
        s = score(truth, json.loads(pathlib.Path(rp).read_text(encoding="utf-8")), load_tables(folder))
        parts.append(s)
        for r in s["rows"]:
            if r["wrong"] or r["invented"] or not r["verdict_ok"] or r["missing_extra"] or not r["merged_ok"] or r["rule_ok"] is False or len(r["missing_found"]) < len(r["missing"]):
                print(f"[{folder.name}] {r['company']}: 应为 {r['verdict']}{'/' + r['rule'] if r['rule'] else ''}，得到 {r['verdict_got']}；读错 {r['wrong']}；多出 {r['invented']}；"
                      f"漏报缺项 {[m for m in r['missing'] if m not in r['missing_found']]}；误报缺项 {r['missing_extra']}；合并{'对' if r['merged_ok'] else '错'}")
    print(json.dumps(total(parts), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
