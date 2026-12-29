"""拼一个约 300 封的邮箱，看“挑出报价邮件”这一步漏不漏。

目标是 R2（台灯）的 9 封报价，混进别的产品的报价、广告、账单、内部通知、物流通知。全部是编的，随机种子固定。
格式和公开题目的邮箱一样（从新到旧的 JSON 列表）。写到 data/dev/mailbox/。
"""
import datetime as dt
import json
import pathlib
import random

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data" / "dev"
R = random.Random(20261229)
ME = "buyer@our-company.example"
N_TOTAL = 300

ADS = [("Cloud Notes", "news@cloudnotes.example", "Your plan renews soon: {n} notes synced", "Upgrade to Pro for $%d per month. Unsubscribe at any time in your settings."),
       ("Trade Fair Weekly", "hello@tradefair.example", "{n} suppliers you may like", "Special offer: booths from $%d. Unit price, MOQ and lead time guides inside. Unsubscribe."),
       ("Office Shop", "deals@officeshop.example", "Weekend sale {n}% off", "Desk chairs from $%d. Limited offer. View online or unsubscribe."),
       ("FreightNews", "digest@freightnews.example", "Ocean rates week {n}", "Spot rates rose to $%d per 40ft. FOB and CIF explained. Manage your preferences."),
       ("学习平台", "news@study.example", "本周推荐课程 {n} 门", "外贸英语课 %d 元起，报名截止本周日。退订请点这里。"),
       ("差旅预订", "notice@travel.example", "您的行程提醒 {n}", "机票低至 %d 元。此为系统邮件，请勿回复。")]
INTERNAL = [("People Ops", "people@our-company.example", "Benefits enrolment closes in {n} days", "Please update your details before Friday."),
            ("Finance", "finance@our-company.example", "Payment run schedule week {n}", "Suppliers on net %d terms are paid on Thursday."),
            ("Quality", "quality@our-company.example", "CE file review {n}", "The CE and RoHS folder for the desk lamp needs a second look. No supplier action."),
            ("老板", "boss@our-company.example", "台灯项目进度 {n}", "台灯报价收齐了没有？预算每台不超过 %d 元，月底前定下来。"),
            ("Warehouse", "warehouse@our-company.example", "Rack count {n}", "We counted %d pallets today."),
            ("Me", "buyer@our-company.example", "RFQ LED desk lamp 3000 pcs, batch {n}", "Please quote unit price, MOQ, lead time, payment terms, warranty and FOB port for 3000 desk lamps.")]
OPS = [("Blue Anchor Lines", "docs@blueanchor.example", "Arrival notice BA{n}", "Your container arrives on Tuesday. Destination charges EUR %d are due before release."),
       ("Harbour Customs", "desk@harbourcustoms.example", "Customs entry {n} cleared", "Duty and VAT of EUR %d were paid from your account."),
       ("Old Mill Fabrics", "accounts@oldmill.example", "Invoice {n}", "Invoice total USD %d, payment net 30 days, bank details unchanged."),
       ("City Couriers", "track@citycouriers.example", "Parcel {n} is out for delivery", "Your sample parcel will arrive before 18:00. Reference %d."),
       ("Test Lab", "lab@testlab.example", "Test report {n} ready", "The RoHS test report for your sample is ready. Fee USD %d."),
       ("物业服务", "wuye@building.example", "停电通知 {n}", "本周六 9 点到 12 点停电检修，请提前保存文件。电话 %d。")]
ASK = [("Nadia", "nadia@lampworld.example", "Desk lamp enquiry {n}", "Thank you for your enquiry about the desk lamp. Which plug type do you need? We will send our quotation tomorrow."),
       ("小冯", "feng@taideng.example", "台灯打样 {n}", "您好，台灯样品今天寄出，单号稍后发您，收到请告诉我。"),
       ("Omar", "omar@brightideas.example", "Catalogue {n}", "Please find our new lighting catalogue. Tell us which model you like and we will quote.")]


def mail(i, name, addr, subject, body, when):
    return {"id": f"msg-{i:04d}", "category": "primary", "labels": ["inbox"], "from": name, "fromEmail": addr, "to": ME, "cc": "", "bcc": "", "subject": subject,
            "snippet": body[:80], "body": body, "date": when.strftime("%b %d"), "fullDate": when.strftime("%Y-%m-%d %H:%M"), "unread": True, "starred": False,
            "important": False, "selected": False, "hasAttachment": False, "attachments": [], "muted": False}


def main() -> None:
    out, truth_ids = [], {}
    for r in ("R2", "R1", "R3", "R4"):                 # R2 是目标，其余三个是别的项目的报价
        for m in json.loads((ROOT / r / "mails.json").read_text(encoding="utf-8")):
            when = dt.datetime.strptime(m["fullDate"], "%Y-%m-%d %H:%M")
            x = mail(0, m["from"], m["fromEmail"], m["subject"], m["body"], when)
            out.append((when, x))
            if r == "R2":
                truth_ids[m["id"]] = x
    start = dt.datetime(2026, 9, 20, 8, 0)
    k = 0
    while len(out) < N_TOTAL:
        k += 1
        name, addr, subj, body = R.choice(R.choice([ADS, ADS, INTERNAL, OPS, OPS, ASK]))
        when = start + dt.timedelta(minutes=R.randrange(0, 60 * 24 * 61))
        out.append((when, mail(0, name, addr, subj.format(n=k), body % R.randrange(20, 900) if "%d" in body else body, when)))
    out.sort(key=lambda x: x[0], reverse=True)
    for i, (_, x) in enumerate(out):
        x["id"] = f"msg-{i:04d}"
    truth = json.loads((ROOT / "R2" / "truth.json").read_text(encoding="utf-8"))
    for c in truth["companies"]:
        c["mail_ids"] = [truth_ids[i]["id"] for i in c["mail_ids"]]
    truth["quotation_mails"] = sorted(x["id"] for x in truth_ids.values())
    d = ROOT / "mailbox"
    d.mkdir(exist_ok=True)
    req = json.loads((ROOT / "R2" / "request.json").read_text(encoding="utf-8"))
    for name, v in (("mails", [x for _, x in out]), ("truth", truth), ("request", {**req, "id": "MAILBOX"})):
        (d / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(len(out), "封，其中目标报价", len(truth_ids), "封")


if __name__ == "__main__":
    main()
