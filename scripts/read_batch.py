"""让大模型分批读信，读完一封存一封。

    python scripts/read_batch.py --budget 540 full data/dev/R1 data/dev/R2 ...
做法写 full（抄条款）或 onestep（一步作答）。到点停，返回 75，再跑一次会接着读。"""
import argparse
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from sqc.llm import LLM, LLMDown, preload   # noqa: E402
from sqc.pipeline import run       # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("method", choices=["full", "onestep"])
ap.add_argument("folders", nargs="+")
ap.add_argument("--budget", type=float, default=540)
ap.add_argument("--gpu-layers", type=int, help="先装好模型，并指定放几层到显卡；显卡有别人在用时写 8 到 12")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
t = time.time()
if a.gpu_layers is not None:
    preload("qwen3.5:4b", a.gpu_layers)
llm = LLM(budget=a.budget)
for d in a.folders:
    try:
        run(d, a.method, llm)
        print(d, "读完", flush=True)
    except TimeoutError:
        print(f"{d} 还没读完：新读 {llm.calls}，已存 {llm.hits}，用时 {time.time() - t:.0f} 秒", flush=True)
        sys.exit(75)
    except LLMDown as e:
        print("大模型出错：", e, flush=True)
        sys.exit(3)
print(f"全部读完：新读 {llm.calls}，用时 {time.time() - t:.0f} 秒")
