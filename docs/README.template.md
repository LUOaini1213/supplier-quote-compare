# 供应商报价对比：缺了条款，先问清楚再比价

把几家供应商的报价邮件变成一张能比的表：本机的小模型（qwen3.5:4b）从邮件里抄原话，程序核对、换算、按到手成本排序；条款没写全的，不给价格，直接起草要问的话。
做完冻结，再用别人出的 {{b.frozen.full.verdict.of}} 家模拟报价考了一次，**三条及格线只过了一条**：写明的条款读对 {{b.frozen.full.read.n}} / {{b.frozen.full.read.of}}（{{b.frozen.full.read.pct}}，要求 95%）；缺的条款找出 {{b.frozen.full.found.n}} / {{b.frozen.full.found.of}}（{{b.frozen.full.found.pct}}，要求 90%）；{{b.frozen.full.priced.of}} 家缺条款的里面，有 {{b.frozen.full.priced.n}} 家还是给了价格（要求一家都不能有）。看完考题，错处都改了，但改完再跑的成绩不能算数。
最大的局限：邮件全是编的，出题的、写程序的、改卷的都是 AI 助手，还没有真实的采购员用过。邮件里的公司名、人名和电话也是编的，和真实企业同名是巧合。

![网页截图：能比的按到手成本排好，还不能比的写明缺什么](docs/img/page.png)

## 先看效果

**在线打开：<https://luoaini1213.github.io/supplier-quote-compare/>**，手机上也能看。下载后双击 `docs/index.html`，不用安装，不用联网。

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

FCA、FAS、CPT、CIP、DPU 也按同样的办法拆。依据是国际商会 Incoterms 2020 的公开说明（https://iccwbo.org/business-solutions/incoterms-rules/incoterms-2020/ ）。CIF 后面写的是装货港、FOB 后面没写港，都算没写清楚，要问。

汇率是欧洲央行 2026-12-28 的参考汇率。**运费、报关费、保险、税率是为演示假设的整数**，不是任何公司的报价；放一份自己的 `tables.json` 就能换掉。

## 考了多少分

及格线在写程序之前就定好了（见 `docs/design.md`）。程序做完，打上标签 `frozen-before-exam`，规则和提示词都不再动，然后由另一个 AI 助手会话来考，每道题只跑一次。

### 考题乙：40 家供应商，51 封信

5 个采购要求，中英文都有，有聊天口气、阶梯价、改价、撤回、换邮箱再报一次的。{{b.frozen.full.priced.of}} 家缺条款。题是第三个 AI 助手会话出的，全是编的，放在 `data/exam_b/`。

| 看什么 | 及格线 | 大模型加程序（本方案） | 只用关键词规则 | 同一个大模型一步作答 |
|---|---|---:|---:|---:|
| 写明的条款读对 | 95% 以上 | {{b.frozen.full.read.n}} / {{b.frozen.full.read.of}}（{{b.frozen.full.read.pct}}） | {{b.frozen.rules.read.n}} / {{b.frozen.rules.read.of}}（{{b.frozen.rules.read.pct}}） | {{b.frozen.onestep.read.n}} / {{b.frozen.onestep.read.of}}（{{b.frozen.onestep.read.pct}}），没到 |
| 缺的条款找出 | 90% 以上 | {{b.frozen.full.found.n}} / {{b.frozen.full.found.of}}（{{b.frozen.full.found.pct}}），**没到** | {{b.frozen.rules.found.n}} / {{b.frozen.rules.found.of}}（{{b.frozen.rules.found.pct}}），没到 | {{b.frozen.onestep.found.n}} / {{b.frozen.onestep.found.of}}（{{b.frozen.onestep.found.pct}}），没到 |
| 缺条款却给了价格 | 不超过 2% | {{b.frozen.full.priced.n}} / {{b.frozen.full.priced.of}} 家，**没到** | {{b.frozen.rules.priced.n}} / {{b.frozen.rules.priced.of}} 家，没到 | {{b.frozen.onestep.priced.n}} / {{b.frozen.onestep.priced.of}} 家，没到 |
| 结论判对 | 没定 | {{b.frozen.full.verdict.n}} / {{b.frozen.full.verdict.of}} 家 | {{b.frozen.rules.verdict.n}} / {{b.frozen.rules.verdict.of}} 家 | {{b.frozen.onestep.verdict.n}} / {{b.frozen.onestep.verdict.of}} 家 |
| 到手成本对（差 1% 以内） | 没定 | {{b.frozen.full.cost.n}} / {{b.frozen.full.cost.of}} 家 | {{b.frozen.rules.cost.n}} / {{b.frozen.rules.cost.of}} 家 | {{b.frozen.onestep.cost.n}} / {{b.frozen.onestep.cost.of}} 家 |
| 选对最便宜的那家 | 没定 | {{b.frozen.full.chosen.n}} / {{b.frozen.full.chosen.of}} | {{b.frozen.rules.chosen.n}} / {{b.frozen.rules.chosen.of}} | {{b.frozen.onestep.chosen.n}} / {{b.frozen.onestep.chosen.of}} |

一步作答是把要求、费用表和这一家的信都给大模型，让它直接说结论和到手成本；它每家只给一份条款，打分时记到这家的每封信上。直接选标价最低（换成美元再比），5 个要求里选对 {{b.frozen.lowest.chosen.n}} 个。

错给价格的 3 家是这样：

- 1 家是真错。对方的阶梯价只写到 9,999 件，还说「10000 件以上要问一下老板」；我们要 20,000 件，程序拿最后一档的价顶替了，还把它选成最低的一家。
- 2 家是规矩不同。对方列了别的证书，没提要的那一张。冻结时的规矩是直接算「不符合」，考题认为没写就该去问。考题的规矩更合本意，现在改成去问。

条款读得不差，最后却只选对 {{b.frozen.full.chosen.n}} 个，因为一处读错就会换掉第一名：把撤回特价当成撤回整个报价，把「1000-4999 个这一档」改到了别的档上，把「比热镀锌便宜」当成热镀锌。

考题自己也有一格标错：一封更正信写了「59.36 元」，标准答案漏标了币种。改正以后是 {{b.frozen_with_corrected_key.full.read.n}} / {{b.frozen_with_corrected_key.full.read.of}}，结论不变。

### 考题甲：一道公开题目，300 封的邮箱

用公开题目 CommerceAgentBench 里的 supplier-rfq-triage（作者 Accio-org，CC BY 4.0，https://github.com/Accio-org/CommerceAgentBench ）。只考了一部分：挑信、读条款、认公司、算成本、下结论。原题还要贴标签、建日程、写草稿、标出诈骗邮件，这些没做；采购要求也是考官按官方答案直接填好的。**所以这不是官方成绩，也没有上过它的榜单。**

{{a.mails}} 封里有 {{a.frozen.full.quotation_mails}} 封本项目的报价，程序挑出 {{a.frozen.full.quotation_mails_found}} 封；{{a.frozen.full.suppliers}} 家里结论和原因都对的 {{a.frozen.full.verdict_and_reason_right}} 家；**该选哪一家，选错了。** 错在三处：退回原报价时退到了刚作废的那一份；阶梯价从 1 件起的那一档被丢掉；信里「收款人不变」这种套话被当成收款户名，把两家并成了一家。只用关键词规则，也是 {{a.frozen.rules.verdict_and_reason_right}} / {{a.frozen.rules.suppliers}}，也选错。一步作答是 {{a.frozen.onestep.verdict_and_reason_right}} / {{a.frozen.onestep.suppliers}}，一家都没选出来。另外还把 {{a.frozen.full.other_projects_listed}} 家别的项目的报价列进了「不符合」，这一条现在也没改。

### 看过考题以后

上面的错都改了，每种错都补了测试（`tests/test_after_the_exam.py`），清单在 `docs/design.md`。改完再跑：考题乙条款读对 {{b.after_seeing_the_exam.full.read.n}} / {{b.after_seeing_the_exam.full.read.of}}，缺的条款找出 {{b.after_seeing_the_exam.full.found.n}} / {{b.after_seeing_the_exam.full.found.of}}，缺条款却给价格的 {{b.after_seeing_the_exam.full.priced.n}} 家，5 个要求选对 {{b.after_seeing_the_exam.full.chosen.n}} 个；考题甲 {{a.after_seeing_the_exam.full.verdict_and_reason_right}} / {{a.after_seeing_the_exam.full.suppliers}}，选对了。**这些数是看过题以后的，只能说明改对了，不能当成绩。** 改过的程序还没有拿没见过的题再考。

### 练习题

冻结以前自己练了 {{total.companies}} 家、{{total.mails}} 封，分成几批。每批第一次看的成绩，{{sum.full.companies}} 家合起来：条款读对 {{sum.full.right_fields}} / {{sum.full.stated_fields}}（{{sum.full.field_accuracy|pct}}），缺的条款找出 {{sum.full.missing_found}} / {{sum.full.missing_terms}}，{{sum.full.companies_with_missing}} 家缺条款的里面错给价格 {{sum.full.firm_price_given}} 家。只用关键词规则是 {{sum.rules.right_fields}} / {{sum.rules.stated_fields}}（{{sum.rules.field_accuracy|pct}}）、{{sum.rules.missing_found}} / {{sum.rules.missing_terms}} 和 {{sum.rules.firm_price_given}} 家。分批的成绩见 `docs/practice.md`。

### 大模型到底有没有用

有一点，不大。考题乙上它比关键词规则多读对几项条款，缺项和错给价格一样多，最后选对的公司还少一个；考题甲上两种做法的成绩一样。它的好处是一封信报两个型号时能挑对，「去年是 1.10 美元」这种话不会当成报价；坏处是有时会改几个字，程序在信里找不到原话，只好当没写。没有显卡的，用 `--method rules` 就行，不用大模型。

但不能让它一步答完：同一个大模型，把要求、费用表和邮件都给它，让它直接说结论和到手成本，考题乙上 {{b.frozen.onestep.verdict.of}} 家的结论只对 {{b.frozen.onestep.verdict.n}} 家，{{b.frozen.onestep.cost.of}} 家可以比的，到手成本算对 {{b.frozen.onestep.cost.n}} 家。

## 自己跑

```
python -m pip install -r requirements.txt
python -m pytest -q                       # 测试，不需要大模型
python scripts/build_all.py --check       # 用存好的大模型回答重算全部结果，和仓里的对一遍
python -m eval.exam_b --frozen            # 给冻结版在考题乙上交的卷重新打一遍分
python -m sqc run data/dev/R2             # 跑一个文件夹；新的邮件要先装 Ollama 和 qwen3.5:4b
```

自己的采购要求和邮件怎么写成文件、结果长什么样，见 `docs/formats.md`。整个邮箱（约 300 封）也能直接放进来。

关键代码故意改坏 {{mutation.total}} 处，测试发现了 {{mutation.caught}} 处（`results/mutation.json`）。其中 40 处是考官另外出的，冻结版的测试只抓到 29 处，漏掉的 11 处后来补了测试；还有 14 处针对考完以后改的地方。

## 不能做的

- 不读附件，不读图片和扫描件里的报价。
- 不核对对方有没有说真话：写了「有 CE 证书」，这里只当他写了，证书要自己验。
- 不理解采购要求怎么变的。要求在几封内部邮件里改来改去时，要人先理清楚，再填进 `request.json`。
- 进口环节的税（欧洲叫增值税，新加坡叫消费税）照样算进到手成本。能抵扣这笔税的买家，要在费用表里把它改成 0，不然包税到门的报价会显得更划算。
- 不查实时运费和税率，不给商品归类编码，不发邮件，不谈价。
- 供应商只在签名里写了地址、没说那是工厂时，工厂交货价会要求再问一次提货地点。这样会多问，但不会算错。

## 文件

| 位置 | 内容 |
|---|---|
| `sqc/` | 程序：`mailbox` 挑信，`readers` 抄原话，`clauses` 把话变成数，`timeline` 叠信，`companies` 认公司，`cost` 算钱，`judge` 下结论，`ask` 写追问 |
| `tables/` | 汇率、运费、税率 |
| `data/dev/` | 模拟的采购要求、邮件、标准答案 |
| `data/public_task_tables/` | 公开题目自带的费用表，换成了本仓的格式 |
| `data/exam_b/`、`results/exam/` | 考题乙、标准答案、冻结版交的卷、两道考题的成绩 |
| `eval/` | `score.py` 给练习题打分，`exam_b.py` 给考题乙打分 |
| `docs/design.md`、`docs/prd.md`、`docs/practice.md` | 设计稿、一页产品说明、练习题的成绩 |

邮箱的文件格式沿用公开题目 CommerceAgentBench（作者 Accio-org，CC BY 4.0，https://github.com/Accio-org/CommerceAgentBench ）。`data/public_task_tables/tables.json` 由它的 `landed_cost_reference.md` 改写成表格。题目里的邮件不在本仓。

代码 MIT 许可。作者 Wenjie Luo（GitHub LUOaini1213）。练习邮件、考题乙、标准答案和程序由 AI 助手编写。

## English summary

This tool turns supplier quotation emails into one comparison table. A small local model (qwen3.5:4b) only copies exact phrases from each email. Plain code drops any phrase that is not in the email, converts units and price steps, applies corrections and withdrawals in date order, merges senders that share at least two company details, and adds the freight, insurance, customs and tax that the buyer still has to pay under the quoted delivery term (Incoterms 2020). If a needed term is missing, the tool gives no price. It says what is missing and drafts the question, in Chinese or English. It never sends anything.

All emails and companies are simulated. The code was frozen and then examined once by a separate AI assistant session, on 40 suppliers written by a third session. It read {{b.frozen.full.read.n}} of {{b.frozen.full.read.of}} stated terms correctly ({{b.frozen.full.read.pct}}, pass mark 95%), found {{b.frozen.full.found.n}} of {{b.frozen.full.found.of}} missing terms ({{b.frozen.full.found.pct}}, pass mark 90%), and still gave a price to {{b.frozen.full.priced.n}} of {{b.frozen.full.priced.of}} suppliers with a missing term (pass mark 2%). So it passed one of three marks. Keyword rules without the model did almost as well ({{b.frozen.rules.read.n}} of {{b.frozen.rules.read.of}}, and the same two misses). On part of one public task from CommerceAgentBench (Accio-org, CC BY 4.0) it judged {{a.frozen.full.verdict_and_reason_right}} of {{a.frozen.full.suppliers}} suppliers correctly but chose the wrong one; this is not an official benchmark score. The errors were fixed afterwards, and scores after the fix are marked as such. No real buyer has used the tool. Freight and tax figures are assumptions; exchange rates are ECB reference rates of 28 December 2026.
