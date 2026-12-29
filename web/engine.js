// 网页里改了数量、天数、汇率、运费以后，重新算到手成本和结论。
// 只做加减乘除和比大小，和 sqc/cost.py、sqc/judge.py 是同一套算法；tests/test_page.py 用两边对着算。
// 读邮件的结果是存好的，网页里没有大模型。
const BEFORE = {
  CIF: ["origin_inland", "export_clearance", "origin_loading", "main_freight", "insurance"],
  FOB: ["origin_inland", "export_clearance", "origin_loading"],
  unit_price: [],
};

function amount(rate, req, goods, base) {
  if (rate.tiers) {
    const t = rate.tiers.find(x => x.up_to == null || req.quantity <= x.up_to);
    return amount({ ...t, tiers: undefined, up_to: undefined }, req, goods, base);
  }
  const m3 = (req.volume_m3_per_unit || 0) * req.quantity;
  const pct = rate.percent_of_customs_value ?? rate.percent_of_customs_value_and_duty ?? 0;
  return (rate.per_shipment || 0) + (rate.per_m3 || 0) * m3 + (rate.per_unit || 0) * req.quantity
    + (rate.percent_of_goods || 0) / 100 * goods + pct / 100 * base;
}

function priceAt(c, qty) {
  const steps = c.fields.price_steps && c.fields.price_steps.value;
  if (!steps || steps.some(s => !s.from)) return c.fields.unit_price && c.fields.unit_price.value;
  const sorted = [...steps].sort((a, b) => a.from - b.from);
  const fit = sorted.filter(s => s.from <= qty);
  const hit = fit.length ? fit[fit.length - 1] : sorted[0];
  if (!fit.length && c.fields.moq && c.fields.moq.value <= qty) return null;     // 起订量够了，最低一档却从更多件起：这个数量没报价
  return fit.length === sorted.length && hit.to && qty > hit.to ? null : hit.each;       // 超过最高一档的上限：这个数量没报价
}

// 质保要求可以在页面上打开或关掉：打开以后，没写质保的就变成“缺质保”，价格也要收回去。
function lacking(c, req) {
  const out = c.missing.filter(k => k !== "warranty");
  if (req.rules.min_warranty_months && !c.fields.warranty_months && !c.reasons.some(r => r.rule === "withdrawn")) out.push("warranty");
  if (c.fields.unit_price && priceAt(c, req.quantity) == null && !out.includes("unit_price")) out.push("unit_price");
  return out;
}

function recost(c, req, fx, rates) {
  if (!c.basis || lacking(c, req).length) return null;   // 缺需要的条款，就没有价格
  const qty = req.quantity, cur = req.report_currency || "USD";
  const unit = priceAt(c, qty), quoted = c.fields.currency.value;
  const goods = unit * fx[quoted] * qty;
  const before = BEFORE[c.basis.customs_value_basis];
  let customs = goods, duty = 0, total = 0, n = 0;
  const extras = (c.fields.extras && c.fields.extras.value) || [];
  const lines = c.basis.lines.map(old => {
    let usd, rate = old.rate;
    if (old.leg === "goods") usd = goods;
    else if (old.leg === "extra") {
      const e = extras[n++];
      usd = e.amount * fx[e.currency] * (e.per_unit ? qty : 1);
    } else {
      rate = old.rate_key === "duty|request" ? { percent_of_customs_value: req.duty_percent } : (rates[old.rate_key] || old.rate);
      usd = amount(rate, req, goods, old.leg === "import_tax" ? customs + duty : old.leg === "local_tax" ? goods : customs);
      if (before.includes(old.leg)) customs += usd;
      if (old.leg === "duty") duty = usd;
    }
    const t = usd / fx[cur];
    total += t;
    return { ...old, rate, total: t, per_unit: t / qty };
  });
  return { ...c.basis, lines, total, per_unit: total / qty, quantity: qty };
}

function rejudge(c, req) {
  const r = req.rules, f = c.fields, out = c.reasons.filter(x => ["withdrawn", "quote_valid", "spec", "certificates", "trade_term"].includes(x.rule));
  if (out.some(x => x.rule === "withdrawn")) return out;
  const add = (rule, text, key) => out.push({ rule, text, mail_id: f[key].mail_id, quote: f[key].quote });
  if (f.payment && r.max_deposit_percent != null && f.payment.value.deposit_percent > r.max_deposit_percent)
    add("payment", `要先付 ${f.payment.value.deposit_percent}%，超过上限 ${r.max_deposit_percent}%`, "payment");
  if (f.lead_time_days && r.max_lead_days != null && f.lead_time_days.value > r.max_lead_days)
    add("lead_time", `交期 ${f.lead_time_days.value} 天，超过上限 ${r.max_lead_days} 天`, "lead_time_days");
  if (f.moq && f.moq.value > req.quantity)
    add("moq", `起订量 ${f.moq.value.toLocaleString("en-US")} 件，大于要买的 ${req.quantity.toLocaleString("en-US")} 件`, "moq");
  if (f.warranty_months && r.min_warranty_months && f.warranty_months.value < r.min_warranty_months)
    add("warranty", `质保 ${f.warranty_months.value} 个月，少于要求的 ${r.min_warranty_months} 个月`, "warranty_months");
  return out;
}

function recompute(result, req, fx, rates) {
  const rows = result.companies.map(c => {
    const reasons = rejudge(c, req), landed_cost = recost(c, req, fx, rates);
    const missing = lacking(c, req), open = missing.length > 0 || c.table_gaps.length > 0;
    return { ...c, missing, reasons, landed_cost, verdict: reasons.length ? "does_not_meet" : open ? "cannot_compare_yet" : "comparable" };
  });
  const order = { comparable: 0, cannot_compare_yet: 1, does_not_meet: 2 };
  rows.sort((a, b) => order[a.verdict] - order[b.verdict] || (a.landed_cost ? a.landed_cost.per_unit : 9e9) - (b.landed_cost ? b.landed_cost.per_unit : 9e9));
  return rows;
}
if (typeof module !== "undefined") module.exports = { recompute, priceAt, amount };
