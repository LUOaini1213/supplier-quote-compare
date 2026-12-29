# 供应商报价对比：缺了条款，先问清楚再比价

把几家供应商的报价邮件变成一张能比的表：本机的小模型（qwen3.5:4b）从邮件里抄原话，程序核对、换算、按到手成本排序；条款没写全的，不给价格，直接起草要问的话。
在自己写的模拟题上，留出来没参与开发的 {{first.full.companies}} 家里，写明的条款读对 {{first.full.right_fields}} / {{first.full.stated_fields}}，缺的条款找出 {{first.full.missing_found}} / {{first.full.missing_terms}}，缺条款却给了价格的 {{first.full.firm_price_given}} 家；不过只用关键词规则，成绩也一样。
最大的局限：邮件全是编的，而且出题的和写程序的是同一个 AI 助手，成绩会偏高；没有真实的采购员用过。

![网页截图：能比的按到手成本排好，还不能比的写明缺什么](docs/img/page.png)

## 先看效果

下载后双击 `docs/index.html`，不用安装，不用联网，手机上也能看。

1. 看第一张表：能比的几家按「到手成本」从低到高排，意思是货到仓库每件一共花多少钱。
2. 点任何一个数字，会显示邮件原话（涂黄的那句）和算式。
3. 看中间一组「还不能比」：这里没有价格，只写缺什么。点「看追问」，是写好的中文或英文信，可以复制，不会发出去。
4. 把数量、天数或者运费改一改，表会马上重算。

## 它解决什么

三家报价：甲每件 41 元人民币，工厂交货；乙 6.35 美元，送到深圳港装上船；丙 7.40 欧元，直接送到汉堡仓库。只看数字比不出来，因为后面各要补的运费、保险、报关和税不一样。

比这更常见的麻烦是没写全：只写「FOB」不写哪个港，只写「8.10 一把」不写什么钱。人看的时候容易自己补一个，然后就算错了。所以这里定了一条死规矩：**需要的条款缺一项，就不给到手成本。**

## 一封邮件怎么变成一行

1. **挑信**（程序）：邮箱里有广告、账单、内部通知。看有没有价格和报价常用词、有没有提到要买的东西。报过价的人后来写的信，一起拿来。
2. **抄原话**（大模型）：单价、交货条件和港口、起订量、交期、付款、质保、证书，每项只抄邮件里的字，没有就留空。
3. **核对**（程序）：抄来的话在邮件里找不到，丢掉。
4. **换算**（程序）：「每打 14.40 美元」换成每件 1.20 美元；「起订 1 吨」按每件重量换成多少件；「15 个工作日」换成 21 天；阶梯价按要买的数量取那一档。
5. **叠起来**（程序）：同一家的几封信按时间排，后写的盖住先写的；撤回以后全部作废；说「还是按原来的报价」就退回去。
6. **认公司**（程序）：发件人不同，但地址、电话、收款户名、出口许可证至少两样相同，才算同一家。只有一样相同，不合并，但会提醒。
7. **下结论**（程序）：不符合（写明哪条）、还不能比（写明缺什么）、可以比（算到手成本）。

大模型只管第 2 步。它不算数，也不下结论。

## 到手成本怎么算

一票货从工厂到仓库要花的钱：工厂到港口、出口报关、装船、海运、保险、目的港卸货、进口报关和税、目的港到仓库。交货条件决定卖家付到哪一段，剩下的加到单价上。

| 交货条件 | 报价里已经有 | 买家还要加 |
|---|---|---|
| EXW 工厂交货 | 只有货 | 全部 |
| FOB 装运港 | 到装上船为止 | 海运、保险、卸货、进口报关和税、到仓库 |
| CFR 目的港 | 再加海运 | 保险、卸货、进口报关和税、到仓库 |
| CIF 目的港 | 再加保险 | 卸货、进口报关和税、到仓库 |
| DAP 指定地点 | 一直送到 | 进口报关和税 |
| DDP 指定地点 | 全部 | 没有 |

依据是国际商会 Incoterms 2020 的公开说明（https://iccwbo.org/business-solutions/incoterms-rules/incoterms-2020/ ）。CIF 后面写的是装货港、FOB 后面没写港，都算没写清楚，要问。

汇率是欧洲央行 2026-12-28 的参考汇率。**运费、报关费、保险、税率是为演示假设的整数**，不是任何公司的报价；放一份自己的 `tables.json` 就能换掉。

## 考了多少分

题是自己写的：6 个采购要求，{{total.companies}} 家供应商，{{total.mails}} 封邮件，中文英文大约各一半，配一份标准答案。前 4 个要求用来写规则，后 2 个留着最后看。及格线在写程序之前就定好了（见 `docs/design.md`）。

留出的 2 个要求，{{first.full.companies}} 家，**第一次看的成绩**：

| | 及格线 | 大模型加程序（本方案） | 只用关键词规则 | 同一个大模型一步作答 |
|---|---:|---:|---:|---:|
| 写明的条款读对 | 95% 以上 | {{first.full.right_fields}} / {{first.full.stated_fields}}（{{first.full.field_accuracy|pct}}） | {{first.rules.right_fields}} / {{first.rules.stated_fields}}（{{first.rules.field_accuracy|pct}}） | {{onestep.held_out.right_fields}} / {{onestep.held_out.stated_fields}}（{{onestep.held_out.field_accuracy|pct}}） |
| 缺的条款找出 | 90% 以上 | {{first.full.missing_found}} / {{first.full.missing_terms}} | {{first.rules.missing_found}} / {{first.rules.missing_terms}} | {{onestep.held_out.missing_found}} / {{onestep.held_out.missing_terms}} |
| 缺条款却给了价格 | 不超过 2% | {{first.full.firm_price_given}} / {{first.full.companies_with_missing}} 家 | {{first.rules.firm_price_given}} / {{first.rules.companies_with_missing}} 家 | {{onestep.held_out.firm_price_given}} / {{onestep.held_out.companies_with_missing}} 家 |
| 结论对 | | {{first.full.verdict_right}} / {{first.full.companies}} 家 | {{first.rules.verdict_right}} / {{first.rules.companies}} 家 | {{onestep.held_out.verdict_right}} / {{onestep.held_out.companies}} 家 |

看完以后改了一处程序错误（把「CE」认成了 reference 里的 ce），再跑一次，本方案是 {{full.held_out.right_fields}} / {{full.held_out.stated_fields}}。这个数是看过题以后的，只作参考。

用来写规则的 4 个要求，{{full.dev.companies}} 家：

| | 大模型加程序（本方案） | 只用关键词规则 |
|---|---:|---:|
| 写明的条款读对 | {{full.dev.right_fields}} / {{full.dev.stated_fields}} | {{rules.dev.right_fields}} / {{rules.dev.stated_fields}} |
| 缺的条款找出 | {{full.dev.missing_found}} / {{full.dev.missing_terms}} | {{rules.dev.missing_found}} / {{rules.dev.missing_terms}} |
| 缺条款却给了价格 | {{full.dev.firm_price_given}} / {{full.dev.companies_with_missing}} 家 | {{rules.dev.firm_price_given}} / {{rules.dev.companies_with_missing}} 家 |
| 结论对 | {{full.dev.verdict_right}} / {{full.dev.companies}} 家 | {{rules.dev.verdict_right}} / {{rules.dev.companies}} 家 |

最后选中的公司对不对，6 个要求里：本方案对 {{chosen.all.full}} 个，关键词规则对 {{chosen.all.rules}} 个，直接选标价最低对 {{chosen.all.lowest}} 个。一步作答只在留出的 2 个要求上跑（每家要半分钟以上），对 {{chosen.right.onestep.held_out}} 个。

**要说清楚的一点：在这套题上，大模型没有比关键词规则强多少。** 题和规则出自同一个写作者，关键词当然认得自己的说法。两种做法真正不同的有两处：一封信里报了两个型号，关键词规则拿了便宜的那个型号的价，结果那次选错了公司；另一封信里，关键词规则把「2.5 吨」里的 2.5 当成了单价。大模型值不值得用，要看别人写的邮件。

同一个大模型一步作答，在留出的题上{{ONESTEP}}

挑信这一步另外试过：把 9 封台灯报价混进 {{mailbox.mails}} 封的模拟邮箱，挑出 {{mailbox.picked}} 封，漏 {{mailbox.lost}} 封，多拿 {{mailbox.extra}} 封。

## 自己跑

```
python -m pip install -r requirements.txt
python -m pytest -q                       # 测试，不需要大模型
python scripts/build_all.py --check       # 用存好的大模型回答重算全部结果，和仓里的对一遍
python -m sqc run data/dev/R2             # 跑一个文件夹；新的邮件要先装 Ollama 和 qwen3.5:4b
```

自己的采购要求和邮件怎么写成文件、结果长什么样，见 `docs/formats.md`。整个邮箱（约 300 封）也能直接放进来。

关键代码故意改坏 {{mutation.total}} 处，测试发现了 {{mutation.caught}} 处（`results/mutation.json`）。

## 不能做的

- 不读附件，不读图片和扫描件里的报价。
- 不核对对方有没有说真话：写了「有 CE 证书」，这里只当他写了，证书要自己验。
- 不理解采购要求怎么变的。要求在几封内部邮件里改来改去时，要人先理清楚，再填进 `request.json`。
- 不查实时运费和税率，不给商品归类编码，不发邮件，不谈价。
- 供应商只在签名里写了地址、没说那是工厂时，工厂交货价会要求再问一次提货地点。这样会多问，但不会算错。

## 文件

| 位置 | 内容 |
|---|---|
| `sqc/` | 程序：`mailbox` 挑信，`readers` 抄原话，`clauses` 把话变成数，`timeline` 叠信，`companies` 认公司，`cost` 算钱，`judge` 下结论，`ask` 写追问 |
| `tables/` | 汇率、运费、税率 |
| `data/dev/` | 模拟的采购要求、邮件、标准答案 |
| `data/public_task_tables/` | 公开题目自带的费用表，换成了本仓的格式 |
| `eval/score.py` | 打分 |
| `docs/design.md`、`docs/prd.md` | 设计稿和一页产品说明 |

邮箱的文件格式沿用公开题目 CommerceAgentBench（作者 Accio-org，CC BY 4.0，https://github.com/Accio-org/CommerceAgentBench ）。`data/public_task_tables/tables.json` 由它的 `landed_cost_reference.md` 改写成表格。题目里的邮件不在本仓。

代码 MIT 许可。作者 Wenjie Luo（GitHub LUOaini1213）。练习邮件、标准答案和程序由 AI 助手编写。

## English summary

This tool turns supplier quotation emails into one comparison table. A small local model (qwen3.5:4b) only copies exact phrases from each email. Plain code drops any phrase that is not in the email, converts units and price steps, applies corrections and withdrawals in date order, merges senders that share at least two company details, and adds the freight, insurance, customs and tax that the buyer still has to pay under the quoted delivery term (Incoterms 2020). If a needed term is missing, the tool gives no price. It says what is missing and drafts the question, in Chinese or English. It never sends anything.

All emails and companies are simulated. On the {{first.full.companies}} suppliers held back during development (first look), it read {{first.full.right_fields}} of {{first.full.stated_fields}} stated terms correctly, found {{first.full.missing_found}} of {{first.full.missing_terms}} missing terms, and gave a price to {{first.full.firm_price_given}} of {{first.full.companies_with_missing}} suppliers with a missing term. Keyword rules alone also read {{first.rules.right_fields}} of {{first.rules.stated_fields}}, so on these emails the model shows no clear advantage. The practice emails were written by the same AI assistant that wrote the code, so these scores are likely too high, and no real buyer has used the tool. Freight and tax figures are assumptions; exchange rates are ECB reference rates of 28 December 2026.
