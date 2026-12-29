"""一条命令重算全部结果、网页和说明。

    python scripts/build_all.py            用存好的大模型回答重算，写 results/、docs/index.html、README.md
    python scripts/build_all.py --check    只算不写，和仓里的文件对一遍，有一处不同就报错（CI 用这个）
    python scripts/build_all.py --save     把 .cache/ 里新读的回答并进 results/model_answers.json，再重算

不需要大模型，也不联网。
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eval.score import score, total          # noqa: E402
from sqc.cost import load_tables             # noqa: E402
from sqc.llm import CACHE, LLM, SAVED        # noqa: E402
from sqc.mailbox import load_mails, pick     # noqa: E402
from sqc.pipeline import load_request, read_all, run   # noqa: E402

GROUPS = {"dev": ["R1", "R2", "R3", "R4"], "held_out": ["R5", "R6"], "second_author": ["R7"], "voices": ["R8"], "decoys": ["R9"], "third_author": ["R10"]}
ALL = [r for g in GROUPS.values() for r in g]
METHODS = ["full", "rules", "onestep", "lowest"]
ONLY = {"onestep": GROUPS["held_out"]}      # 一步作答每家要十几秒到半分钟，只在留出的题上跑
TITLES = {"R1": "折叠椅", "R2": "可调光 LED 台灯", "R3": "帆布购物袋", "R4": "M12×80 螺栓", "R5": "手动液压搬运车", "R6": "飞机盒（纸盒）", "R7": "TPE 瑜伽垫", "R8": "保温午餐包", "R9": "陶瓷马克杯", "R10": "竹砧板"}


def dump(v) -> str:
    return json.dumps(v, ensure_ascii=False, indent=1) + "\n"


def results(llm: LLM) -> tuple[dict[str, str], dict]:
    files, scores, runs = {}, {}, {}
    for method in METHODS:
        for r in ONLY.get(method, ALL):
            res = run(ROOT / "data" / "dev" / r, method, llm)
            files[f"results/runs/{method}_{r}.json"] = dump(res)
            runs[(method, r)] = res
    for method in ("full", "rules", "onestep"):
        scores[method] = {}
        for name, sets in [*GROUPS.items(), ("all", ALL)]:
            if any((method, r) not in runs for r in sets):
                continue
            parts = [score(truth(r), runs[(method, r)], load_tables()) for r in sets]
            costs = [costs_right(runs[(method, r)], r) for r in sets]
            t = total(parts)
            t.pop("gates")
            scores[method][name] = {**t, "costs_right": sum(x for x, _ in costs), "costs_total": sum(n for _, n in costs),
                                    "problems": [{"set": r, **{k: x[k] for k in ("company", "wrong", "invented", "missing", "missing_found", "missing_extra", "verdict", "verdict_got")}}
                                                 for r, p in zip(sets, parts) for x in p["rows"] if x["wrong"] or x["invented"] or not x["verdict_ok"] or x["missing_extra"] or len(x["missing_found"]) < len(x["missing"])]}
    picks = {}
    for r in ALL:                                     # 选中的公司对不对：和按标准答案算出来的最低一家比
        best, have = best_by_truth(r), [m for m in METHODS if (m, r) in runs]
        picks[r] = {"should_be": best["company"], "cost": best["per_unit"], **{m: chosen_ok(runs[(m, r)], best) for m in have}, **{f"{m}_company": runs[(m, r)].get("chosen_company") for m in have}}
    scores["chosen"] = {"sets": picks, "n": len(ALL), "right": {m: sum(picks[r].get(m, False) for r in ALL) for m in METHODS}}
    box = ROOT / "data" / "dev" / "mailbox"             # 从 300 封里挑信，一直走到结论
    res = run(box, "full", llm)
    files["results/runs/full_mailbox.json"] = dump(res)
    t = score(json.loads((box / "truth.json").read_text(encoding="utf-8")), res, load_tables())
    scores["mailbox"] = {**mailbox_score(), **{k: t[k] for k in ("companies", "verdict_right", "extra_companies", "stated_fields", "right_fields")}, "chosen": res["chosen_company"]}
    scores["quotes"] = dict(zip(("mails", "dropped", "filled"), quote_counts(llm)))
    scores["total"] = {"sets": len(ALL), "companies": scores["full"]["all"]["companies"], "mails": sum(len(load_mails(ROOT / "data" / "dev" / r)) for r in ALL)}
    files["results/scores.json"] = dump(scores)
    return files, {"scores": scores, "runs": runs}


def exam(llm: LLM) -> dict:
    """考题乙：冻结版交的卷重新打一遍分；现在的程序再答一遍（看过考题以后，不算成绩）。考题甲只有存下来的数，不在仓里重算。"""
    from eval.exam_b import STORED, answer, load, marks
    names = {"read": "关键条款读对", "found": "缺项找出来", "priced": "缺条款却给了确定价格", "verdict": "结论判对", "cost": "可比的里到手成本误差1%内", "chosen": "选对供应商"}

    def short(m: dict) -> dict:
        out = {}
        for k, zh in names.items():
            frac, _, pct = m[zh].partition(" = ")
            out[k] = {"n": int(frac.split("/")[0]), "of": int(frac.split("/")[1]), "pct": pct}
        return {**out, "passed": m["及格线"], "wrong": m["读错的"], "misjudged": m["判错的"]}
    frozen = {m: load(STORED / f"b_{m}_frozen.json") for m in METHODS if (STORED / f"b_{m}_frozen.json").exists()}
    b = {"note": "考题乙。frozen 是正式成绩，用考前封存的标准答案打；frozen_with_corrected_key 是改正了一格漏标以后；after_seeing_the_exam 是看过考题、改过程序以后，不能当成绩",
         "frozen": {m: short(marks(r, corrected=False)) for m, r in frozen.items()}, "frozen_with_corrected_key": {"full": short(marks(frozen["full"]))},
         "after_seeing_the_exam": {m: short(marks(answer(m, llm))) for m in ("full", "rules")}}
    return b


def truth(r: str) -> dict:
    return json.loads((ROOT / "data" / "dev" / r / "truth.json").read_text(encoding="utf-8"))


def quote_counts(llm: LLM) -> tuple[int, int, int]:
    """大模型读了几封；程序丢掉几句（邮件里找不到，或旁边的字对不上）；用关键词补了几项。"""
    n = dropped = filled = 0
    for r in ALL:
        d = ROOT / "data" / "dev" / r
        for x in read_all(load_mails(d), load_request(d), "full", llm).values():
            n, dropped, filled = n + 1, dropped + len(x["dropped"]), filled + len(x["filled"])
    return n, dropped, filled


def costs_by_truth(r: str) -> list[dict]:
    """用标准答案里的条款算出每家可以比的公司的到手成本。"""
    from sqc.companies import country_of
    from sqc.cost import landed_cost
    d = ROOT / "data" / "dev" / r
    req, tables, mails = load_request(d), load_tables(d), {m["id"]: m for m in load_mails(d)}
    rows = []
    for c in truth(r)["companies"]:
        if c["verdict"] != "comparable":
            continue
        f, text = c["fields"], "\n".join(mails[i]["body"] for i in c["mail_ids"])
        cost = landed_cost({"unit_price": f["unit_price"], "currency": f["currency"], "trade_term": f["trade_term"], "named_place": f["named_place"],
                            "extras": [{**f["extras"], "per_unit": False}] if "extras" in f else [], "origin_country": country_of(text, [], tables)}, req, tables)
        rows.append({"company": c["company"], "mail_ids": c["mail_ids"], "per_unit": cost["per_unit"]})
    return rows


def best_by_truth(r: str) -> dict:
    """该选哪一家。一家都不能比的时候，正确答案是谁都不选。"""
    return min(costs_by_truth(r), key=lambda x: x["per_unit"], default={"company": None, "per_unit": None, "mail_ids": [None]})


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


def exam_words(b: dict) -> str:
    f = b["frozen"]["full"]
    return (f"程序冻结以后，用别人出的 40 家模拟报价考了一次。写明的条款读对 {f['read']['n']} / {f['read']['of']}（{f['read']['pct']}，要求 95%）；缺的条款找出 {f['found']['n']} / {f['found']['of']}（{f['found']['pct']}，要求 90%）；"
            f"{f['priced']['of']} 家缺条款的里面，有 {f['priced']['n']} 家还是给了价格（要求不超过 2%，也就是一家都不能有）。三条及格线只过了 {sum(f['passed'].values())} 条。")


def page(runs: dict, method: str = "full", llm: LLM | None = None, exam_text: str = "") -> str:
    t = load_tables()
    places = {k: ZH.get(k) or next((a for a in v["aliases"] if re.search("[\u4e00-\u9fa5]", a)), k) for k, v in t["places"].items()}
    lanes = {**{f"{a}>{b}": f"{x}到{y}" for a, x in REGION.items() for b, y in REGION.items()}, "port": "在港口城市", "inland": "在内地", **LAND}
    sets = []
    for r in sorted(ALL, key=lambda r: r != "R2"):    # 台灯这一组最能说明问题，放第一个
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
    return html.replace("<!--EXAM-->", exam_text).replace("/*ENGINE*/", (ROOT / "web" / "engine.js").read_text(encoding="utf-8")).replace("/*DATA*/", js)


def fill(template: str, facts: dict) -> str:
    """说明里的 {{路径}} 换成 results/ 里的数。{{x|pct}} 写成百分数，{{x|yes}} 写成 到了/没到。"""
    def one(m):
        path, _, form = m.group(1).partition("|")
        v = facts
        for k in path.split("."):
            v = v[int(k)] if isinstance(v, list) else v[k]
        if form == "pct":
            return f"{math.floor(v * 1000 + 1e-9) / 10:.1f}%".replace(".0%", "%")      # 舍去，不进位：94.95% 不写成 95%
        if form == "yes":
            return "到了" if v else "没到"
        return f"{v:,}" if isinstance(v, int) else str(v)
    return re.sub(r"\{\{([^}]+)\}\}", one, template)


def readme(scores: dict, name: str = "README") -> str:
    facts = {**scores}
    facts["mutation"] = json.loads((ROOT / "results" / "mutation.json").read_text(encoding="utf-8"))
    facts["a"] = json.loads((ROOT / "results" / "exam" / "a_scores.json").read_text(encoding="utf-8"))
    facts["first"] = json.loads((ROOT / "results" / "first_looks.json").read_text(encoding="utf-8"))
    groups = [g for g in facts["first"].values() if isinstance(g, dict)]
    keys = ("companies", "stated_fields", "right_fields", "missing_terms", "missing_found", "companies_with_missing", "firm_price_given", "verdict_right")
    facts["sum"] = {m: {k: sum(g[m][k] for g in groups) for k in keys} for m in ("full", "rules")}
    for m in facts["sum"].values():
        m["field_accuracy"] = m["right_fields"] / m["stated_fields"]
        m["missing_recall"] = m["missing_found"] / m["missing_terms"]
        m["firm_price_when_missing"] = m["firm_price_given"] / m["companies_with_missing"]
    return fill((ROOT / "docs" / f"{name}.template.md").read_text(encoding="utf-8"), facts)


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
    b = got["scores"]["b"] = exam(llm)
    files["results/exam/b_scores.json"] = dump(b)
    if "--save" in sys.argv:
        save_answers(llm)
    files["docs/index.html"] = page(got["runs"], exam_text=exam_words(b))
    files["README.md"], files["docs/practice.md"] = readme(got["scores"]), readme(got["scores"], "practice")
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
