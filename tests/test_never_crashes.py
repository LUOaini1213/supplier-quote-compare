"""乱七八糟的邮件也不能让程序停下来：把练习邮件打碎、错行、混在一起再读。只检查不出错，以及缺条款时没有价格。"""
import json
import pathlib
import random
import string

from sqc.pipeline import run

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_scrambled_mails(tmp_path):
    rnd = random.Random(5)
    for name in ("R1", "R2", "R3", "R4"):
        src = ROOT / "data" / "dev" / name
        mails = json.loads((src / "mails.json").read_text(encoding="utf-8"))
        lines = [x for m in mails for x in m["body"].split("\n") if x.strip()]
        (tmp_path / "request.json").write_text((src / "request.json").read_text(encoding="utf-8"), encoding="utf-8")
        for _ in range(2):
            box = []
            for i in range(25):
                pick = rnd.sample(lines, rnd.randint(0, 9))
                pick = [x[: rnd.randint(1, len(x))] if rnd.random() < 0.3 else x for x in pick]
                if rnd.random() < 0.3:
                    pick.append("".join(rnd.choices(string.printable + "，。；：￥％元千百万两三", k=60)))
                box.append({"id": str(i), "from": rnd.choice(["Amy", "", "王经理", "A <b"]), "fromEmail": rnd.choice(["a@x.example", "b@y.example", "", "c"]), "to": "", "subject": rnd.choice(["Re: quote", "", "报价"]),
                            "body": "\n".join(pick), "fullDate": f"2026-11-{rnd.randint(1, 28):02d} 10:00"})
            (tmp_path / "mails.json").write_text(json.dumps(box), encoding="utf-8")
            for c in run(tmp_path, "rules")["companies"]:
                assert not (c["missing"] and c["landed_cost"])
                assert c["verdict"] != "comparable" or c["landed_cost"]
            run(tmp_path, "lowest")


def test_odd_but_legal_mailboxes(tmp_path):
    (tmp_path / "request.json").write_text(json.dumps({"product": "lamp", "quantity": 10, "destination": {"place": "Nowhere"}, "today": "2026-01-01"}), encoding="utf-8")
    for box in ([], [{"id": 1, "subject": "x"}], {"emails": [{"id": "a", "fromEmail": None, "body": None, "subject": "lamp USD 5"}]}):
        (tmp_path / "mails.json").write_text(json.dumps(box), encoding="utf-8")
        assert run(tmp_path, "rules")["chosen_company"] is None
