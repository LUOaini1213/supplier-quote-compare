"""说明里的数字和 results/ 一致；公开文字里没有不该有的词。"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_everything_can_be_rebuilt():
    r = subprocess.run([sys.executable, "scripts/build_all.py", "--check"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env={**__import__("os").environ, "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stdout + r.stderr


def test_readme_has_no_leftover_placeholder():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "{{" not in text and "模拟" in text[:600] and "CC BY 4.0" in text


def test_dev_data_is_made_up():
    for p in (ROOT / "data" / "dev").rglob("mails.json"):
        for m in json.loads(p.read_text(encoding="utf-8")):
            assert m["fromEmail"].endswith(".example"), m["fromEmail"]


def test_the_released_table_names_its_source():
    t = json.loads((ROOT / "data" / "public_task_tables" / "tables.json").read_text(encoding="utf-8"))
    assert "Accio-org" in t["source"] and "CC BY 4.0" in t["source"]


def test_no_private_contact_details():
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in {".md", ".py", ".html", ".json", ".txt", ".js", ".yml"} and not {".cache", "_scratch", ".git", ".mutation_work"} & set(p.relative_to(ROOT).parts):
            text = p.read_text(encoding="utf-8")
            for a in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text):
                assert a.endswith(".example") or a.endswith("@users.noreply.github.com") or a.startswith("actions/") or "example" in a, (p, a)
