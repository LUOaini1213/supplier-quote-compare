"""本机 Ollama 的最小客户端。温度 0，不开思考，用 JSON Schema 约束输出。

每条回答存进 .cache/，同样的问题不问第二遍，所以断了能接着跑。只用标准库。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:11434"
CACHE = pathlib.Path(__file__).resolve().parent.parent / ".cache"
SAVED = pathlib.Path(__file__).resolve().parent.parent / "results" / "model_answers.json"    # 练习题的回答，随仓保存
OPTIONS = {"temperature": 0, "seed": 7, "num_ctx": 4096}


class LLMDown(RuntimeError):
    pass


def _post(path: str, body: dict, timeout: float) -> dict:
    r = urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=timeout)
    return json.loads(r.read())


def layers_that_fit() -> int:
    """看显卡还剩多少显存，算能放几层：模型以外要占约 800 MB，每层约 65 MB，最多 34 层。没有显卡就是 0。"""
    try:
        free = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20).stdout
        return max(0, min(34, (int(free.split()[0]) - 800) // 65))
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 0


def preload(model: str, gpu_layers: int | None = None) -> None:
    """先把模型装进内存，指定放几层到显卡。显卡被别人占着时放少一点，放多了两边抢显存会卡死。只影响快慢，不影响答案。"""
    if gpu_layers is None:
        _post("/api/generate", {"model": model, "keep_alive": 0}, 60)
        time.sleep(3)
        gpu_layers = layers_that_fit()
    _post("/api/generate", {"model": model, "keep_alive": 0}, 60)
    _post("/api/generate", {"model": model, "keep_alive": "5m", "options": {**OPTIONS, "num_gpu": gpu_layers}}, 180)


class LLM:
    def __init__(self, model: str = "qwen3.5:4b", timeout: float = 150, budget: float | None = None, max_tokens: int = 700, gpu_layers: int | None = None):
        self.model, self.timeout, self.max_tokens, self.gpu_layers = model, timeout, max_tokens, gpu_layers
        self.ready = False                                          # 第一次真要用时才装模型；答案都存好了就不用装
        self.used: set[str] = set()                                 # 这次用到了哪几条，存档时用
        self.stop_at = time.time() + budget if budget else None      # 到点就停，下次接着跑
        self.calls = self.hits = 0
        self.saved = json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {}

    def json(self, prompt: str, schema: dict) -> dict:
        body = {"model": self.model, "messages": [{"role": "user", "content": prompt}], "stream": False, "think": False, "keep_alive": "5m",
                "format": schema, "options": {**OPTIONS, "num_predict": self.max_tokens}}
        key = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
        f = CACHE / f"{key}.json"
        if key in self.saved:
            self.hits += 1
            self.used.add(key)
            return self.saved[key]["answer"]
        if f.exists():
            self.used.add(key)
            self.hits += 1
            return json.loads(f.read_text(encoding="utf-8"))["answer"]
        if self.stop_at and time.time() > self.stop_at:
            raise TimeoutError("这一批的时间用完了，已读的都存好了，再跑一次会接着来")
        t = time.time()
        for left in (2, 1, 0):                         # 换模型、抢显存时会超时：重新量显存、重新装，再试，最多三次
            try:
                if not self.ready:
                    preload(self.model, self.gpu_layers)
                    self.ready = True
                msg = _post("/api/chat", body, self.timeout)
                break
            except (urllib.error.URLError, OSError, ValueError) as e:
                self.ready = False
                if not left:
                    raise LLMDown(f"本机大模型没有回应：{e}") from e
                time.sleep(5)
        text = msg["message"]["content"]
        try:
            answer = json.loads(text)
        except ValueError:                             # 写到一半被截断：当作什么也没读到
            answer = {}
        self.calls += 1
        self.used.add(key)
        CACHE.mkdir(exist_ok=True)
        f.write_text(json.dumps({"model": self.model, "seconds": round(time.time() - t, 1), "prompt_tokens": msg.get("prompt_eval_count"),
                                 "answer_tokens": msg.get("eval_count"), "answer": answer}, ensure_ascii=False, indent=1), encoding="utf-8")
        return answer
