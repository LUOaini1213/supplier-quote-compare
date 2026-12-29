"""一条命令重算全部结果、网页和说明。

    python scripts/build_all.py            用存好的大模型回答重算，写 results/、docs/index.html、README.md
    python scripts/build_all.py --check    只算不写，和仓里的文件对一遍，有一处不同就报错（CI 用这个）
    python scripts/build_all.py --save     把 .cache/ 里新读的回答并进 results/model_answers.json，再重算

不需要大模型，也不联网。
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eval.score import score, total          # noqa: E402
from sqc.cost import load_tables             # noqa: E402
from sqc.llm import CACHE, LLM, SAVED        # noqa: E402
from sqc.mailbox import load_mails, pick     # noqa: E402
from sqc.pipeline import load_request, run   # noqa: E402

DEV, HELD = ["R1", "R2", "R3", "R4"], ["R5", "R6"]
METHODS = ["full", "rules", "onestep", "lowest"]
ONLY_HELD = {"onestep"}      # 一步作答每家要花半分钟以上，只在留出的题上跑
TITLES = {"R1": "折叠椅", "R2": "可调光 LED 台灯", "R3": "帆布购物袋", "R4": "M12×80 螺栓", "R5": "手动液压搬运车", "R6": "飞机盒（纸盒）"}


def dump(v) -> str:
    return json.dumps(v, ensure_ascii=False, indent=1) + "\n"


def results(llm: LLM) -> tuple[dict[str, str], dict]:
    files, scores, runs = {}, {}, {}
    for method in METHODS:
        for r in HELD if method in ONLY_HELD else DEV + HELD:
            res = run(ROOT / "data" / "dev" / r, method, llm)
            files[f"results/runs/{method}_{r}.json"] = dump(res)
            runs[(method, r)] = res
        if method == "lowest":
            continue
        for name, group in (("dev", DEV), ("held_out", HELD)):
            if name == "dev" and method in ONLY_HELD:
                continue
            parts = [score(json.loads((ROOT / "data" / "dev" / r / "truth.json").read_text(encoding="utf-8")), runs[(method, r)], load_tables()) for r in group]
            scores.setdefault(method, {})[name] = {**total(parts), "detail": [{"set": r, "problems": [x for x in p["rows"] if x["wrong"] or x["invented"] or not x["verdict_ok"] or not x["merged_ok"]
                                                                                or x["missing_extra"] or len(x["missing_found"]) < len(x["missing"])]} for r, p in zip(group, parts)]}
    picks = {}
    for r in DEV + HELD:                              # 选中的公司：标准答案按写对的条款算一遍到手成本
        best = best_by_truth(r)
        have = [m for m in METHODS if (m, r) in runs]
        picks[r] = {"should_be": best["company"], "cost": best["per_unit"], **{m: chosen_ok(runs[(m, r)], best) for m in have},
                    **{f"{m}_company": runs[(m, r)].get("chosen_company") for m in have}}
    scores["chosen"] = {"sets": picks, "right": {m: {"dev": None if m in ONLY_HELD else sum(picks[r][m] for r in DEV), "held_out": sum(picks[r][m] for r in HELD)} for m in METHODS},
                        "all": {m: sum(picks[r][m] for r in DEV + HELD) for m in METHODS if m not in ONLY_HELD}}
    scores["total"] = {"companies": scores["full"]["dev"]["companies"] + scores["full"]["held_out"]["companies"], "mails": sum(len(load_mails(ROOT / "data" / "dev" / r)) for r in DEV + HELD)}
    scores["mailbox"] = mailbox_score()
    scores["quotes"] = {m: {"read": sum(len(runs[(m, r)]["mailbox"]["picked"]) for r in DEV + HELD), "dropped": sum(runs[(m, r)].get("dropped_quotes", 0) for r in DEV + HELD)} for m in ("full",)}
    files["results/scores.json"] = dump(scores)
    return files, {"scores": scores, "runs": runs}


def costs_by_truth(r: str) -> list[dict]:
    """用标准答案里的条款算出每家可以比的公司的到手成本。"""
    from sqc.companies import country_of
    from sqc.cost import landed_cost
    d = ROOT / "data" / "dev" / r
    req, tables, mails = load_request(d), load_tables(d), {m["id"]: m for m in load_mails(d)}
    rows = []
    for c in json.loads((d / "truth.json").read_text(encoding="utf-8"))["companies"]:
        if c["verdict"] != "comparable":
            continue
        f, text = c["fields"], "\n".join(mails[i]["body"] for i in c["mail_ids"])
        cost = landed_cost({"unit_price": f["unit_price"], "currency": f["currency"], "trade_term": f["trade_term"], "named_place": f["named_place"],
                            "extras": [{**f["extras"], "per_unit": False}] if "extras" in f else [], "origin_country": country_of(text, [], tables)}, req, tables)
        rows.append({"company": c["company"], "mail_ids": c["mail_ids"], "per_unit": cost["per_unit"]})
    return rows


def best_by_truth(r: str) -> dict:
    return min(costs_by_truth(r), key=lambda x: x["per_unit"])


def costs_right(res: dict, r: str) -> tuple[int, int]:
    """可以比的公司里，到手成本算对的有几家（差 1% 以内）。"""
    ok = 0
    want = costs_by_truth(r)
    for w in want:
        c = next((c for c in res["companies"] if w["mail_ids"][-1] in c["mail_ids"]), None)
        ok += bool(c and c["landed_cost"] and abs(c["landed_cost"]["per_unit"] - w["per_unit"]) <= 0.01 * w["per_unit"])
    return ok, len(want)


def chosen_ok(res: dict, best: dict) -> bool:
    return res.get("chosen_mail_id") in best["mail_ids"]


def mailbox_score() -> dict:
    d = ROOT / "data" / "dev" / "mailbox"
    want = set(json.loads((d / "truth.json").read_text(encoding="utf-8"))["quotation_mails"])
    got = {i for i, (ok, _) in pick(load_mails(d), load_request(d)).items() if ok}
    return {"mails": len(load_mails(d)), "quotations": len(want), "picked": len(got), "lost": len(want - got), "extra": len(got - want)}


ZH = {"Ho Chi Minh City": "胡志明市", "Port Klang": "巴生港", "Shah Alam": "莎阿南"}
TERMS = {"EXW": "价格只含货，出厂以后都归买家付", "FCA": "卖家送到指定地点并办出口报关", "FAS": "卖家送到船边", "FOB": "卖家付到装上船为止，海运以后归买家",
         "CFR": "卖家付海运费，保险和到港以后归买家", "CPT": "卖家付运费到指定地点", "CIF": "卖家付海运费和保险，到港以后归买家", "CIP": "卖家付运费和保险到指定地点",
         "DAP": "卖家送到指定地点，进口报关和税归买家", "DPU": "卖家送到并卸货，进口报关和税归买家", "DDP": "卖家全包，送到指定地点，税也付了"}
REGION = {"asia_east": "东亚", "asia_se": "东南亚", "asia_south": "南亚", "europe": "欧洲", "middle_east": "中东", "north_america": "北美", "oceania": "大洋洲", "south_america": "南美"}
LAND = {"CN": "中国", "SG": "新加坡", "DE": "德国", "GB": "英国", "MY": "马来西亚", "AU": "澳大利亚", "US": "美国"}


PRICE_TERMS = ["unit_price", "currency", "trade_term", "named_place"]


def with_basis(res: dict, folder: pathlib.Path, method: str, llm: LLM) -> dict:
    """给网页用：另存一份各段费用，好在数量变了、质保要求关掉时重算。缺条款时网页不显示它。"""
    import sqc.pipeline as pl
    req = load_request(folder)
    load, pl.load_request = pl.load_request, lambda _: {**req, "must_state": PRICE_TERMS}
    try:
        cost = {tuple(c["mail_ids"]): c["landed_cost"] for c in run(folder, method, llm)["companies"]}
    finally:
        pl.load_request = load
    return {**res, "companies": [{**c, "basis": cost.get(tuple(c["mail_ids"]))} for c in res["companies"]]}


def page(runs: dict, method: str = "full", llm: LLM | None = None) -> str:
    t = load_tables()
    places = {k: ZH.get(k) or next((a for a in v["aliases"] if re.search("[\u4e00-\u9fa5]", a)), k) for k, v in t["places"].items()}
    lanes = {**{f"{a}>{b}": f"{x}到{y}" for a, x in REGION.items() for b, y in REGION.items()}, "port": "在港口城市", "inland": "在内地", **LAND}
    sets = []
    for r in DEV + HELD:
        d = ROOT / "data" / "dev" / r
        res = with_basis(json.loads(dump(runs[("full", r)])), d, method, llm or LLM(budget=0.001))
        for c in res["companies"]:
            for h in c["history"]:
                h.pop("quote", None)
        sets.append({"title": TITLES[r], "request": load_request(d), "result": {"companies": res["companies"]},
                     "mails": [{k: m[k] for k in ("id", "from", "subject", "date", "body")} for m in load_mails(d)]})
    data = {"sets": sets, "fx": t["fx_to_usd"], "fx_date": t["fx_source"]["date"], "rate_note": t["note"], "places_zh": places, "terms_zh": TERMS, "lanes_zh": lanes}
    html = (ROOT / "web" / "template.html").read_text(encoding="utf-8")
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return html.replace("/*ENGINE*/", (ROOT / "web" / "engine.js").read_text(encoding="utf-8")).replace("/*DATA*/", js)


def fill(template: str, facts: dict) -> str:
    """说明里的 {{路径}} 换成 results/ 里的数。{{x|pct}} 写成百分数，{{x|yes}} 写成 到了/没到。"""
    def one(m):
        path, _, form = m.group(1).partition("|")
        v = facts
        for k in path.split("."):
            v = v[int(k)] if isinstance(v, list) else v[k]
        if form == "pct":
            return f"{v * 100:.1f}%".replace(".0%", "%")
        if form == "yes":
            return "到了" if v else "没到"
        return f"{v:,}" if isinstance(v, int) else str(v)
    return re.sub(r"\{\{([^}]+)\}\}", one, template)


def readme(scores: dict) -> str:
    facts = {**scores}
    facts["mutation"] = json.loads((ROOT / "results" / "mutation.json").read_text(encoding="utf-8"))
    facts["first"] = json.loads((ROOT / "results" / "held_out_first_look.json").read_text(encoding="utf-8"))
    return fill((ROOT / "docs" / "README.template.md").read_text(encoding="utf-8"), facts)


def save_answers(llm: LLM) -> None:
    """只存这次真正用到的回答，按编号排好。"""
    out = {}
    for k in sorted(llm.used):
        f = CACHE / f"{k}.json"
        out[k] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else llm.saved[k]
    SAVED.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    print("存了", len(out), "条大模型回答")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    llm = LLM(budget=0.001)                           # 只用存好的回答，不会去叫大模型
    files, got = results(llm)
    if "--save" in sys.argv:
        save_answers(llm)
    files["docs/index.html"] = page(got["runs"])
    if (ROOT / "docs" / "README.template.md").exists():
        files["README.md"] = readme(got["scores"])
    bad = []
    for name, text in files.items():
        p = ROOT / name
        if "--check" in sys.argv:
            if not p.exists() or p.read_text(encoding="utf-8") != text:
                bad.append(name)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
    if bad:
        print("和重算的不一样：", *bad, sep="\n  ")
        return 1
    print("对上了" if "--check" in sys.argv else "写好了", len(files), "个文件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
