"""python -m sqc run <文件夹> [--method full|rules|onestep|lowest] [--out 文件] [--budget 秒] [--model 名字]"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

from .llm import LLM, LLMDown, preload
from .pipeline import METHODS, run


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="sqc", description="读供应商报价，缺条款就不给确定价格")
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("folder", help="里面要有 request.json 和 mails.json，可以另放 tables.json")
    ap.add_argument("--method", choices=METHODS, default="full")
    ap.add_argument("--out", help="默认写到 <文件夹>/result_<做法>.json")
    ap.add_argument("--budget", type=float, help="大模型最多用多少秒，到点停，下次接着跑")
    ap.add_argument("--model", default="qwen3.5:4b")
    ap.add_argument("--gpu-layers", type=int, help="先装好模型，并指定放几层到显卡；显卡有别人在用时写 8 到 12")
    a = ap.parse_args()
    out = pathlib.Path(a.out) if a.out else pathlib.Path(a.folder) / f"result_{a.method}.json"
    llm = LLM(a.model, budget=a.budget)
    try:
        if a.gpu_layers is not None and a.method in ("full", "onestep"):
            preload(a.model, a.gpu_layers)
        res = run(a.folder, a.method, llm)
    except TimeoutError as e:
        print(e, f"（本次新读 {llm.calls} 封，已存 {llm.hits} 封）", file=sys.stderr)
        return 75
    except LLMDown as e:
        print(e, file=sys.stderr)
        return 3
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"邮箱 {res['mailbox']['total']} 封，挑出 {len(res['mailbox']['picked'])} 封。结果：{out}")
    for r in res["companies"]:
        cost = r["landed_cost"]
        print({"comparable": "可以比  ", "does_not_meet": "不符合  ", "cannot_compare_yet": "还不能比"}[r["verdict"]], r["company"],
              f"每件 {cost['per_unit']:.4f} {cost['currency']}" if cost else "", "；".join(x["text"] or x["rule"] for x in r["reasons"]),
              ("缺：" + "、".join(r["missing"])) if r["missing"] else "")
    print("选中：", res.get("chosen_company"))
    return 0


sys.exit(main())
