"""大模型客户端：存过的不重读；到点就停；卡住了会重试；连不上会说清楚。不需要真的大模型。"""
import json

import pytest

from sqc import llm as L

ANSWER = {"message": {"content": '{"a": "x"}'}, "prompt_eval_count": 1, "eval_count": 1}


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(L, "SAVED", tmp_path / "none.json")
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    monkeypatch.setattr(L, "layers_that_fit", lambda: 5)


def test_answers_are_kept(monkeypatch):
    sent = []
    monkeypatch.setattr(L, "_post", lambda path, body, timeout: sent.append(path) or ANSWER)
    assert L.LLM().json("hi", {}) == {"a": "x"} and L.LLM().json("hi", {}) == {"a": "x"}
    assert sent.count("/api/chat") == 1
    assert L.LLM(budget=0.0001).json("hi", {}) == {"a": "x"}
    with pytest.raises(TimeoutError):
        stopped = L.LLM(budget=0.0001)
        stopped.stop_at -= 1
        stopped.json("new", {})


def test_a_stuck_call_is_retried(monkeypatch):
    calls = []

    def post(path, body, timeout):
        calls.append(path)
        if path == "/api/chat" and calls.count("/api/chat") < 3:
            raise TimeoutError("stuck")
        return ANSWER
    monkeypatch.setattr(L, "_post", post)
    assert L.LLM().json("hi", {}) == {"a": "x"} and calls.count("/api/chat") == 3


def test_no_server(monkeypatch):
    def post(path, body, timeout):
        raise OSError("refused")
    monkeypatch.setattr(L, "_post", post)
    with pytest.raises(L.LLMDown):
        L.LLM().json("hi", {})


def test_a_cut_off_answer_counts_as_nothing(monkeypatch):
    monkeypatch.setattr(L, "_post", lambda *a: {"message": {"content": '{"a": "x'}})
    assert L.LLM().json("hi", {}) == {}
    json.dumps({})
