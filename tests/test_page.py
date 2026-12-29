"""网页：和 Python 算得一样；离线能用；标明是模拟数据。"""
import functools
import json
import pathlib
import re
import shutil
import subprocess

import pytest

from sqc.llm import LLM
from sqc.pipeline import load_request, run

ROOT = pathlib.Path(__file__).resolve().parent.parent
SETS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"]
NODE = shutil.which("node")
SCRIPT = """
const { recompute } = require(process.argv[1]);
let s = ""; process.stdin.on("data", d => s += d).on("end", () => {
  const { result, req, fx, rates } = JSON.parse(s);
  console.log(JSON.stringify(recompute(result, req, fx, rates).map(c => ({ company: c.company, verdict: c.verdict, rules: c.reasons.map(r => r.rule).sort(), cost: c.landed_cost && c.landed_cost.per_unit, lines: c.landed_cost && c.landed_cost.lines.map(x => x.total) }))));
});"""


def in_page(result, req, fx, rates=None):
    got = subprocess.run([NODE, "-e", SCRIPT, str(ROOT / "web" / "engine.js")], input=json.dumps({"result": result, "req": req, "fx": fx, "rates": rates or {}}),
                         capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def in_python(tmp_path, name, change):
    d = tmp_path / name
    shutil.copytree(ROOT / "data" / "dev" / name, d, dirs_exist_ok=True)
    req = load_request(d)
    for k, v in change.items():
        (req["rules"] if k in ("max_lead_days", "max_deposit_percent", "min_warranty_months") else req)[k] = v
    (d / "request.json").write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
    return req, run(d, "full", LLM(budget=0.001))


@functools.lru_cache
def stored(name):
    """网页里存的那份结果，带上各段费用。"""
    from scripts.build_all import with_basis
    res = json.loads((ROOT / "results" / "runs" / f"full_{name}.json").read_text(encoding="utf-8"))
    return with_basis(res, ROOT / "data" / "dev" / name, "full", LLM(budget=0.001))


@pytest.mark.skipif(not NODE, reason="没有 node")
@pytest.mark.parametrize("name", SETS)
@pytest.mark.parametrize("change", [{}, {"quantity": 700}, {"quantity": 25000}, {"max_lead_days": 21, "max_deposit_percent": 20, "min_warranty_months": 18}, {"min_warranty_months": None}, {"duty_percent": 12.5}])
def test_page_and_python_agree(tmp_path, name, change):
    base = stored(name)
    tables = json.loads((ROOT / "tables" / "tables.json").read_text(encoding="utf-8"))
    req, want = in_python(tmp_path, name, change)
    got = {c["company"]: c for c in in_page(base, req, tables["fx_to_usd"])}
    for c in want["companies"]:
        g = got[c["company"]]
        assert g["verdict"] == c["verdict"], c["company"]
        assert g["rules"] == sorted(r["rule"] for r in c["reasons"])
        assert (g["cost"] is None) == (c["landed_cost"] is None)
        if c["landed_cost"]:
            assert g["cost"] == pytest.approx(c["landed_cost"]["per_unit"], abs=6e-5)
            assert g["lines"] == pytest.approx([x["total"] for x in c["landed_cost"]["lines"]], abs=1e-3)


@pytest.mark.skipif(not NODE, reason="没有 node")
def test_changing_a_rate_on_the_page():
    base = stored("R1")
    tables, req = json.loads((ROOT / "tables" / "tables.json").read_text(encoding="utf-8")), load_request(ROOT / "data" / "dev" / "R1")
    before = {c["company"]: c["cost"] for c in in_page(base, req, tables["fx_to_usd"])}
    dearer = {c["company"]: c["cost"] for c in in_page(base, req, tables["fx_to_usd"], {"main_freight|asia_east>asia_se": {"per_m3": 142}})}
    exw = next(c["company"] for c in base["companies"] if c["fields"].get("trade_term", {}).get("value") == "EXW")
    cif = next(c["company"] for c in base["companies"] if c["fields"].get("trade_term", {}).get("value") == "CIF")
    # 每立方米贵 100 美元，每件 0.02 立方米，多 2 美元；再加 9% 的进口税
    assert dearer[exw] - before[exw] == pytest.approx(2 * 1.09, abs=1e-6) and dearer[cif] == before[cif]


def test_page_is_one_offline_file():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<(?:script|link|img|iframe)[^>]+(?:src|href)\s*=", html)
    assert "fetch(" not in html and "XMLHttpRequest" not in html and "http://" not in html
    assert "模拟数据" in html and 'name="viewport"' in html
    assert (ROOT / "docs" / ".nojekyll").exists()


def test_every_number_on_the_page_has_its_sentence_in_the_mail():
    for name in SETS:
        mails = {m["id"]: m["subject"] + "\n" + m["body"] for m in json.loads((ROOT / "data" / "dev" / name / "mails.json").read_text(encoding="utf-8"))}
        for c in json.loads((ROOT / "results" / "runs" / f"full_{name}.json").read_text(encoding="utf-8"))["companies"]:
            for k, f in c["fields"].items():
                for q in f["quote"].split(" … "):
                    assert q and q in mails[f["mail_id"]], (name, c["company"], k, q)
            if c["missing"]:
                assert c["landed_cost"] is None
