"""下载欧洲央行每日参考汇率，写进 tables/ecb_rates.json。只在想更新汇率时跑。"""
import json
import pathlib
import re
import urllib.request

URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
xml = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8")
date = re.search(r"time=['\"](\d{4}-\d\d-\d\d)", xml).group(1)
rates = {c: float(v) for c, v in re.findall(r"currency=['\"]([A-Z]{3})['\"] rate=['\"]([\d.]+)", xml)}
out = {"date": date, "source": URL, "license_note": "欧洲央行参考汇率，注明来源即可使用；仅供参考，不是成交价", "per_eur": rates}
p = pathlib.Path(__file__).resolve().parent.parent / "tables" / "ecb_rates.json"
p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(date, len(rates), {k: rates[k] for k in ("USD", "CNY", "SGD", "GBP", "MYR") if k in rates})
