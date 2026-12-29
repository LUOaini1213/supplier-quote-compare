"""起草追问。固定句式，缺什么问什么，中文来信用中文回，英文来信用英文回。只起草，不发送。"""
from __future__ import annotations

import re

from .cost import ORIGIN_TERMS
from .judge import missing_name


def language(texts: list[str]) -> str:
    t = "\n".join(texts)
    return "zh" if len(re.findall(r"[\u4e00-\u9fa5]", t)) > 0.15 * max(1, len(re.findall(r"[A-Za-z\u4e00-\u9fa5]", t))) else "en"


def _questions(res: dict, req: dict, lang: str) -> list[str]:
    f, zh, out = res["fields"], lang == "zh", []
    price = f.get("unit_price", {}).get("value")
    term = f.get("trade_term", {}).get("value")
    rules = req.get("rules", {})
    held = f.get("certificates", {}).get("value", {}).get("held", [])
    certs = [x.replace("|", "/") for x in rules.get("required_certificates", []) if not any(a.strip() in held for a in x.split("|"))]
    for k in res["missing"]:
        if k == "currency":
            note = f.get("_currency_note")
            if note:
                out.append(f"单价 {price:g} 前面只有 $，请问是美元还是贵国货币？" if zh else f"Your unit price of {price:g} shows only \"$\". Is that US dollars or your local dollar?")
            elif price is not None:
                out.append(f"单价 {price:g} 是什么币种？美元还是人民币？" if zh else f"Which currency is your unit price of {price:g} in?")
            else:
                out.append("报价用什么币种？" if zh else "Which currency is your quotation in?")
        elif k == "named_place":
            bad = f.get("_place_conflict", {}).get("zh" if zh else "value")
            t = term or "FOB"
            if bad and t not in ORIGIN_TERMS and f["_place_conflict"]["near_us"]:
                to = req["destination"]["place"]
                out.append(f"您报的是 {t} {bad}，我们要送到 {to}。到 {to} 的价格是多少？" if zh else f"Your price is {t} {bad}, but we need the goods in {to}. What is your price to {to}?")
            elif bad and t not in ORIGIN_TERMS:
                out.append(f"您写的是 {t} {bad}，{bad} 是装货的地方。{t} 后面应该写目的港，请问是到哪个港？还是想报 FOB {bad}？" if zh
                           else f"You wrote {t} {bad}, but {bad} is where the goods are loaded. {t} needs the port of destination. Which port did you mean, or is this FOB {bad}?")
            elif bad:
                out.append(f"您写的是 {t} {bad}，{bad} 是我们收货的地方。{t} 后面应该写装货的港口，请问从哪个港装船？" if zh
                           else f"You wrote {t} {bad}, but {bad} is our side. Which port of loading does {t} refer to?")
            elif t == "EXW":
                out.append("EXW 的提货地点在哪里？请写明城市和地址。" if zh else "Where do we collect the goods under EXW? Please give the city and address.")
            elif t in ORIGIN_TERMS:
                out.append(f"{t} 是从哪个港口装船？" if zh else f"Which port of loading is your {t} price based on?")
            else:
                out.append(f"{t} 是送到哪个港口或地点？" if zh else f"Which port or place is your {t} price to?")
        elif k == "trade_term":
            out.append("这个价格是什么交货条件？请写明条件和地点，比如 FOB 加装货港，或者 CIF 加目的港。" if zh
                       else "Which delivery term is your price based on? Please name the term and the place, for example FOB plus the port of loading.")
        elif k == "pack_size":
            w = f.get("_missing_unit", {}).get("per_word", "")
            out.append("价格是按箱（包）报的，请问一箱（包）有多少件？" if zh else f"Your price is per {w or 'pack'}. How many pieces are in one {w or 'pack'}?")
        elif k == "unit_weight":
            out.append("价格是按重量报的，请问每件净重多少公斤？" if zh else "Your price is by weight. What is the net weight of one piece?")
        elif k == "unit_price" and f.get("price_steps") and "_missing_unit" in f:
            top, low = max(s["to"] or 0 for s in f["price_steps"]["value"]), min(s["from"] or 0 for s in f["price_steps"]["value"])
            if low > req["quantity"]:
                out.append(f"您的价格从 {low:,.0f} 件起，我们要 {req['quantity']:,} 件，单价是多少？" if zh else f"Your prices start at {low:,.0f} pcs. What is your unit price for {req['quantity']:,} pcs?")
                continue
            out.append(f"您的价格只写到 {top:,.0f} 件，我们要 {req['quantity']:,} 件，单价是多少？" if zh else f"Your prices stop at {top:,.0f} pcs. What is your unit price for {req['quantity']:,} pcs?")
        elif k == "unit_price":
            out.append(f"{req['quantity']:,} 件的单价是多少？请写明币种和计价单位。" if zh else f"What is your unit price for {req['quantity']:,} pcs? Please state the currency and the unit.")
        elif k == "moq":
            out.append(f"起订量是多少？我们这次要 {req['quantity']:,} 件。" if zh else f"What is your minimum order quantity? We need {req['quantity']:,} pcs.")
        elif k == "lead_time":
            d = rules.get("max_lead_days")
            out.append(("从下单到能交货要多少天？" + (f"我们需要在 {d} 天以内。" if d else "")) if zh
                       else "How many days do you need from order to delivery?" + (f" We need it within {d} days." if d else ""))
        elif k == "payment":
            out.append("付款方式是什么？定金多少，尾款什么时候付？" if zh else "What are your payment terms: how much deposit, and when is the balance due?")
        elif k == "warranty":
            m = rules.get("min_warranty_months")
            out.append(("质保多长时间？" + (f"我们要求至少 {m} 个月。" if m else "")) if zh else "How long is your warranty?" + (f" We need at least {m} months." if m else ""))
        elif k == "certificates":
            names = ("、" if zh else ", ").join(certs)
            out.append(f"有没有 {names} 证书？请附上扫描件，写明有效期。" if zh else f"Do you hold {names}? Please attach a copy that shows the validity date.")
        else:
            out.append(f"请写明{missing_name(k)}。" if zh else f"Please state the {k.split(':')[-1]} you are offering.")
    return out


def draft(res: dict, req: dict, company: str, contact: str, lang: str, first_date: str) -> dict | None:
    """缺条款才起草。没有要问的，返回 None。"""
    if res["verdict"] != "cannot_compare_yet" or not res["missing"]:
        return None
    qs = _questions(res, req, lang)
    numbered = "\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1))
    if lang == "zh":
        name = req.get("product_zh", req["product"])
        return {"language": "zh", "subject": f"报价还差 {len(qs)} 项，请补充（{name}，{req['quantity']:,} 件）",
                "body": f"您好，{contact}：\n\n谢谢您 {first_date} 的报价。我们要把几家放在一起比，还差下面 {len(qs)} 项：\n\n{numbered}\n\n麻烦直接回复这封邮件。收到之前，这份报价先不参加比较。\n"}
    s = "" if len(qs) == 1 else "s"
    return {"language": "en", "subject": f"Your quotation: {len(qs)} point{s} to confirm ({req['product']}, {req['quantity']:,} pcs)",
            "body": f"Hello {contact},\n\nThank you for your quotation of {first_date}. Before we can compare it with the other offers, please confirm:\n\n{numbered}\n\nPlease reply to this email. We will hold your offer out of the comparison until then.\n"}
