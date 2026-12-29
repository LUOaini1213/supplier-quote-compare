# 文件格式和运行办法

一个采购要求放一个文件夹：

```
某个文件夹/
  request.json   必须：采购要求
  mails.json     必须：邮件（也认 mailbox.json、emails.json）
  tables.json    可选：自己的汇率、运费、关税表，写了哪项就盖过默认表的哪项
  truth.json     可选：标准答案，只有打分时用
```

## 一条命令跑一个文件夹

```
python -m sqc run <文件夹>                       大模型加程序（本方案），结果写到 <文件夹>/result_full.json
python -m sqc run <文件夹> --method rules        只用关键词规则，不需要大模型
python -m sqc run <文件夹> --method onestep      同一个大模型一步作答
python -m sqc run <文件夹> --method lowest       直接选标价最低
```

常用选项：`--out 文件` 指定结果写到哪；`--budget 秒` 限制大模型用多久，到点就停并返回 75，再跑一次会接着读，读过的不重读。

用大模型的两种做法要先装 Ollama，并下载 `qwen3.5:4b`。读过的回答存在 `.cache/`，换一台机器要重新读。

## 打分

```
python -m eval.score <文件夹> <结果文件> [<文件夹2> <结果文件2> ...]
```

给几对就合在一起算。先逐条列出不对的地方，最后是总数和三条及格线。

## request.json

```json
{
  "id": "R2",
  "product": "dimmable LED desk lamp",
  "product_keywords": ["desk lamp", "led lamp", "台灯"],
  "quantity": 3000,
  "unit": "pcs",
  "destination": {"place": "Hamburg"},
  "today": "2026-11-20",
  "report_currency": "USD",
  "volume_m3_per_unit": 0.006,
  "weight_kg_per_unit": 0.9,
  "duty_percent": 3.7,
  "rules": {
    "max_lead_days": 40,
    "max_deposit_percent": 40,
    "min_warranty_months": 12,
    "required_certificates": ["CE", "RoHS"]
  }
}
```

| 字段 | 说明 |
|---|---|
| `product`、`quantity`、`destination`、`today` | 必填。`product` 会写进给大模型的提示词，请写英文或中文的全名，最后一个词是东西本身（desk lamp、laptop stand） |
| `product_keywords` | 认产品用的词，中英文都写。邮箱里有别的产品的报价时很重要，同义词尽量写全（laptop stand、notebook stand、laptop riser）。项目名也可以写进来 |
| `destination` | `place` 是仓库所在地；仓库不在港口时另写 `port`；地名不在表里时写 `country`（两位代码，如 US） |
| `unit` | 默认 `pcs`。按重量买就写 `kg` |
| `volume_m3_per_unit` | 每件体积，立方米。运费按体积算时必填 |
| `weight_kg_per_unit` | 每件重量。有人按公斤报价时要用 |
| `duty_percent` | 关税税率。不写就用费用表里的 |
| `buyer_domain` | 自己公司的邮箱后缀。不写就用收件地址里最常见的那个。自己公司的信不算报价 |
| `must_state` | 需要供应商写明的条款。不写时是 `unit_price`、`currency`、`trade_term`、`named_place`、`moq`、`lead_time`、`payment`，`rules` 里提到质保、证书、规格的再加上。**费用表不分港口时，请自己写一份，去掉 `named_place`** |
| `rules.max_lead_days` | 交期上限，天 |
| `rules.lead_time_counts` | 写 `to_warehouse` 时，生产和运输分开写的天数会加起来 |
| `rules.max_deposit_percent`、`min_credit_days`、`allow_lc` | 定金上限；账期下限；`allow_lc: false` 表示不接受信用证 |
| `rules.min_warranty_months` | 质保下限，月 |
| `rules.required_certificates` | 要的证书。写明没有、过期、在办的，算不符合；没提到的，算缺，要问。`"ISO 9001:2015"` 要求版本一致；`"BSCI\|SEDEX"` 表示有一样就行 |
| `rules.specs` | 规格，见下 |
| `rules.allowed_terms`、`max_landed_cost` | 只收哪几种交货条件；到手成本上限 |

规格的写法：

```json
"specs": [{"name": "finish", "accept": ["matte black"], "reject": ["glossy"], "words": ["finish", "coated", "painted"]}]
```

`accept` 里的一个说法，几个词都出现在同一句里就算符合。出现了 `reject` 里的说法，或者有一句提到 `words` 里的词、却对不上 `accept`，算不符合。一句都没提到，算缺。

## mails.json

UTF-8 的 JSON 列表，每封信一项，和公开题目 CommerceAgentBench 的邮箱格式一样。程序只用下面几个字段，其他字段可以没有：

| 字段 | 说明 |
|---|---|
| `id` | 邮件编号 |
| `from`、`fromEmail` | 发件人名字、地址 |
| `to` | 收件地址 |
| `subject`、`body` | 标题、正文（纯文本，`\n` 换行） |
| `fullDate` | `YYYY-MM-DD HH:MM`，排先后用 |

约 300 封的整个邮箱可以直接放进来，程序先用便宜的规则挑出像报价的、又提到要买的东西的，再逐封读。不超过 80 封时，当作已经挑过的一叠报价：有数字就读，不按产品名筛，对不上时只提醒。

## tables.json

默认表在 `tables/tables.json`，照着改。每一段费用可以写 `per_shipment`（每票）、`per_m3`（每立方米）、`per_unit`（每件）、`percent_of_goods`（货款的百分之几），能同时写几种；也可以写 `tiers`，按总数量分档。`buyer_pays` 可以改写每种交货条件下买家付哪几段。`customs_value` 是关税按什么算：`CIF`、`FOB` 或 `unit_price`。例子：`data/public_task_tables/tables.json`，是公开题目自带的费用表。

## 结果

```json
{
  "request_id": "R2", "method": "full", "report_currency": "USD",
  "chosen_company": "……", "chosen_mail_id": "……", "chosen_sender": "……", "chosen_landed_cost": 8.77,
  "runner_up": "……", "runner_up_landed_cost": 9.78,
  "still_open": ["还不能比的公司"],
  "mailbox": {"total": 300, "picked": ["msg-0012"], "other_products": {"msg-0040": "chairs"}},
  "companies": [{
    "company": "……", "other_names": [], "senders": ["……"], "mail_ids": ["……"], "binding_mail_id": "……", "merged_because": ["地址", "电话"],
    "verdict": "comparable | does_not_meet | cannot_compare_yet",
    "reasons": [{"rule": "moq", "text": "起订量 5,000 件，大于要买的 3,000 件", "mail_id": "……", "quote": "MOQ 5,000 pcs"}],
    "missing": ["named_place"], "not_stated": ["named_place", "warranty"], "table_gaps": [],
    "fields": {"unit_price": {"value": 6.35, "quote": "……", "mail_id": "……", "how": "……"}},
    "landed_cost": {"currency": "USD", "per_unit": 8.77, "total": 26310.0, "lines": [{"name": "海运", "total": 1710.0, "per_unit": 0.57, "formula": "……"}]},
    "history": [{"date": "2026-11-10", "mail_id": "……", "what": "第一次报价"}],
    "warnings": [], "follow_up": {"language": "zh", "subject": "……", "body": "……"}
  }]
}
```

- `verdict`：`comparable` 可以比；`does_not_meet` 不符合；`cannot_compare_yet` 还不能比。
- `rule` 有这些：`withdrawn` 撤回、`quote_valid` 过期、`spec` 规格、`certificates` 证书、`payment` 付款、`lead_time` 交期、`moq` 起订量、`warranty` 质保、`price_limit` 到手成本上限、`trade_term` 交货条件。有几条就列几条，按这个顺序排。
- 和公开题目 supplier-rfq-triage 的原因代码对应：`spec`、`lead_time`、`moq`、`warranty` 同名，`certificates` 对 `certification`，`payment` 对 `payment_terms`。
- `missing`：需要而没写的条款。除 `must_state` 里的名字以外，还有 `pack_size`（按箱报价，没写一箱几件）、`unit_weight`（按重量报价，不知道每件多重）、`spec:<名字>`。阶梯价没写到要买的数量，算缺 `unit_price`。只要这里有东西，`landed_cost` 一定是空。
- `not_stated`：九项常用条款里没写的，不管这次需不需要。
- `table_gaps`：供应商写全了，但自己的费用表缺一格，所以算不出。这不算供应商的错。
- `fields` 里的值：`unit_price` 是每件的价（已经按要买的数量取了那一档，按打、按千支报的也换成了每件）；`price_steps` 是阶梯价，`from` 是这一档的起点，`to` 是对方写明的上限，没写上限就是空；`moq` 是件数；`lead_time_days` 是日历天，取上限；`payment` 是 `{"deposit_percent": 30, "credit_days": 0, "lc": false}`；`warranty_months` 是月；`certificates` 是 `{"held": [], "lacking": [], "vague": []}`。

## truth.json

```json
{"companies": [{
  "company": "……", "mail_ids": ["……"],
  "fields": {"unit_price": 6.35, "currency": "USD", "trade_term": "FOB", "named_place": "Shenzhen", "moq": 1000, "lead_time_days": 35,
             "payment": {"deposit_percent": 30, "credit_days": 0}, "warranty_months": 24, "certificates": ["CE", "RoHS"]},
  "missing": [], "verdict": "comparable", "rule": null
}]}
```

没写的条款不要放进 `fields`。`missing` 只列这次采购需要的。打分时按 `mail_ids` 对应公司，不看公司名写法。撤回的报价，`fields` 留空，`rule` 写 `withdrawn`。
