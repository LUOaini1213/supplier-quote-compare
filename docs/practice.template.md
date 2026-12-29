# 练习题的成绩

这是冻结以前自己练的，不是考试。考试的成绩在 `README.md`。

冻结以前自己练的，一共 {{total.companies}} 家、{{total.mails}} 封模拟邮件，分成几批。下面都是**第一次看的成绩**：程序当时没见过这一批，看完才改。每一行只考一次。

| 题 | 谁写的 | 看什么 | 及格线 | 大模型加程序（本方案） | 只用关键词规则 |
|---|---|---|---|---:|---:|
| 留出的 {{first.held_out.full.companies}} 家 | AI 助手，和写程序的是同一个 | 写明的条款读对 | 95% 以上 | {{first.held_out.full.right_fields}} / {{first.held_out.full.stated_fields}}（{{first.held_out.full.field_accuracy|pct}}） | {{first.held_out.rules.right_fields}} / {{first.held_out.rules.stated_fields}}（{{first.held_out.rules.field_accuracy|pct}}） |
| | | 缺的条款找出 | 90% 以上 | {{first.held_out.full.missing_found}} / {{first.held_out.full.missing_terms}} | {{first.held_out.rules.missing_found}} / {{first.held_out.rules.missing_terms}} |
| | | 缺条款却给了价格 | 不超过 2% | {{first.held_out.full.firm_price_given}} / {{first.held_out.full.companies_with_missing}} 家 | {{first.held_out.rules.firm_price_given}} / {{first.held_out.rules.companies_with_missing}} 家 |
| 换人写的 {{first.second_author.full.companies}} 家 | 另一个本机模型 gemma3:4b，照程序出的标准表写 | 写明的条款读对 | 95% 以上 | {{first.second_author.full.right_fields}} / {{first.second_author.full.stated_fields}}（{{first.second_author.full.field_accuracy|pct}}） | {{first.second_author.rules.right_fields}} / {{first.second_author.rules.stated_fields}}（{{first.second_author.rules.field_accuracy|pct}}） |
| | | 缺的条款找出 | 90% 以上 | {{first.second_author.full.missing_found}} / {{first.second_author.full.missing_terms}} | {{first.second_author.rules.missing_found}} / {{first.second_author.rules.missing_terms}} |
| | | 缺条款却给了价格 | 不超过 2% | {{first.second_author.full.firm_price_given}} / {{first.second_author.full.companies_with_missing}} 家 | {{first.second_author.rules.firm_price_given}} / {{first.second_author.rules.companies_with_missing}} 家 |
| 换口气写的 {{first.voices.full.companies}} 家 | AI 助手，故意用聊天口气、中英混写 | 写明的条款读对 | 95% 以上 | {{first.voices.full.right_fields}} / {{first.voices.full.stated_fields}}（{{first.voices.full.field_accuracy|pct}}） | {{first.voices.rules.right_fields}} / {{first.voices.rules.stated_fields}}（{{first.voices.rules.field_accuracy|pct}}） |
| | | 缺的条款找出 | 90% 以上 | {{first.voices.full.missing_found}} / {{first.voices.full.missing_terms}} | {{first.voices.rules.missing_found}} / {{first.voices.rules.missing_terms}} |
| | | 缺条款却给了价格 | 不超过 2% | {{first.voices.full.firm_price_given}} / {{first.voices.full.companies_with_missing}} 家 | {{first.voices.rules.firm_price_given}} / {{first.voices.rules.companies_with_missing}} 家 |
| 设了圈套的 {{first.decoys.full.companies}} 家 | AI 助手，每封缺一项，又故意写上看着像的话 | 写明的条款读对 | 95% 以上 | {{first.decoys.full.right_fields}} / {{first.decoys.full.stated_fields}}（{{first.decoys.full.field_accuracy|pct}}） | {{first.decoys.rules.right_fields}} / {{first.decoys.rules.stated_fields}}（{{first.decoys.rules.field_accuracy|pct}}） |
| | | 缺的条款找出 | 90% 以上 | {{first.decoys.full.missing_found}} / {{first.decoys.full.missing_terms}} | {{first.decoys.rules.missing_found}} / {{first.decoys.rules.missing_terms}} |
| | | 缺条款却给了价格 | 不超过 2% | {{first.decoys.full.firm_price_given}} / {{first.decoys.full.companies_with_missing}} 家 | {{first.decoys.rules.firm_price_given}} / {{first.decoys.rules.companies_with_missing}} 家 |
| 最后一批，再换人写的 {{first.third_author.full.companies}} 家 | 又一个本机模型 qwen2.5:3b，前面几批都改完以后才写 | 写明的条款读对 | 95% 以上 | {{first.third_author.full.right_fields}} / {{first.third_author.full.stated_fields}}（{{first.third_author.full.field_accuracy|pct}}） | {{first.third_author.rules.right_fields}} / {{first.third_author.rules.stated_fields}}（{{first.third_author.rules.field_accuracy|pct}}） |
| | | 缺的条款找出 | 90% 以上 | {{first.third_author.full.missing_found}} / {{first.third_author.full.missing_terms}} | {{first.third_author.rules.missing_found}} / {{first.third_author.rules.missing_terms}} |
| | | 缺条款却给了价格 | 不超过 2% | {{first.third_author.full.firm_price_given}} / {{first.third_author.full.companies_with_missing}} 家 | {{first.third_author.rules.firm_price_given}} / {{first.third_author.rules.companies_with_missing}} 家 |

**练习题第一次的成绩合起来看，也没有全过及格线。** {{sum.full.companies}} 家里，本方案条款读对 {{sum.full.right_fields}} / {{sum.full.stated_fields}}（{{sum.full.field_accuracy|pct}}，要求 95%），缺的条款找出 {{sum.full.missing_found}} / {{sum.full.missing_terms}}（{{sum.full.missing_recall|pct}}，要求 90%），{{sum.full.companies_with_missing}} 家缺条款的里面错给价格 {{sum.full.firm_price_given}} 家（{{sum.full.firm_price_when_missing|pct}}，要求不超过 2%）。每换一个人写，就会冒出没见过的写法。

**大模型有用，但没有想象的那么大。** 只用关键词规则，后面的核对和计算一样，合起来是 {{sum.rules.right_fields}} / {{sum.rules.stated_fields}}（{{sum.rules.field_accuracy|pct}}），缺的条款找出 {{sum.rules.missing_found}} / {{sum.rules.missing_terms}}，错给价格 {{sum.rules.firm_price_given}} 家。大模型的好处主要在两处：一封信里报两个型号时能挑对；「去年是 1.10 美元」这种话不会当成报价。它的坏处是有时会改几个字，程序在信里找不到原话，只好当没写，最后一批就因此比关键词规则少读对 4 项。没有显卡、只想先试试的，用 `--method rules` 就行。

同一个大模型一步作答（把要求、费用表和邮件都给它，让它直接说结论和到手成本），在留出的 {{onestep.held_out.companies}} 家上：条款读对 {{onestep.held_out.right_fields}} / {{onestep.held_out.stated_fields}}，缺的条款只找出 {{onestep.held_out.missing_found}} / {{onestep.held_out.missing_terms}}，结论对 {{onestep.held_out.verdict_right}} / {{onestep.held_out.companies}}，{{onestep.held_out.costs_total}} 家可以比的里面到手成本算对 {{onestep.held_out.costs_right}} 家。本方案这 {{full.held_out.costs_total}} 家算对 {{full.held_out.costs_right}} 家。让小模型自己算账是不行的。

每一批看完都改了程序，改完再跑，{{full.all.companies}} 家合起来条款读对 {{full.all.right_fields}} / {{full.all.stated_fields}}，缺的条款找出 {{full.all.missing_found}} / {{full.all.missing_terms}}，缺条款却给价格的 {{full.all.firm_price_given}} 家。这也是看过题以后的数，不能当成绩。

最后选中的公司对不对，{{chosen.n}} 个要求里：本方案对 {{chosen.right.full}} 个，关键词规则对 {{chosen.right.rules}} 个，直接选标价最低对 {{chosen.right.lowest}} 个。这一行也是改完以后的。

整个邮箱也试过：把 9 封台灯报价混进 {{mailbox.mails}} 封的模拟邮箱，便宜的规则挑出 {{mailbox.picked}} 封，漏 {{mailbox.lost}} 封，多拿 {{mailbox.extra}} 封；大模型读完，{{mailbox.companies}} 家的结论对 {{mailbox.verdict_right}} 家，多出别的产品 {{mailbox.extra_companies}} 家。这也是改过的成绩：第一次跑丢了 1 家（信里只写型号「Model K3」），又多收了 1 家卖螺栓的。大模型读 {{quotes.mails}} 封信时，程序丢掉它抄的 {{quotes.dropped}} 句，又用关键词补回 {{quotes.filled}} 项。
