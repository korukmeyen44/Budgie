/* Pure SVG renderers; geometry and data semantics are tested independently. */
(function(scope){
'use strict';
function create({h,money,day}) {
function chartDataTable(label, headers, rows) {
  return `<details class="chart-data"><summary>${h(label)}</summary><table><thead><tr>${headers.map(v=>`<th scope="col">${h(v)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(v=>`<td>${h(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></details>`;
}
function svgCoverageGauge(score) {
  const valid=Number.isFinite(score),clamped=valid?Math.max(0,Math.min(100,score)):0;
  const circumference=2*Math.PI*36;
  return `<svg class="health-gauge" viewBox="0 0 92 92" role="img" aria-label="${valid?`Sınıflandırılmış kayıt oranı yüzde ${clamped}`:'Henüz kayıt yok'}"><circle cx="46" cy="46" r="36" fill="none" stroke="#e5ebe3" stroke-width="8"></circle><circle cx="46" cy="46" r="36" fill="none" stroke="#254e43" stroke-width="8" stroke-dasharray="${clamped*circumference/100} ${circumference}" transform="rotate(-90 46 46)"></circle><text x="46" y="49" text-anchor="middle" font-size="18" font-weight="700" fill="#202d2a">${valid?'%'+clamped:'—'}</text><text x="46" y="63" text-anchor="middle" font-size="8" fill="#6c7a70">SINIFLANDIRMA</text></svg>`;
}

function svgCategoryDonut(categoryDetails, totalExpenseCents) {
  const positive = (categoryDetails || []).filter(c => c.gross_cents > 0);
  if (!positive.length) {
    return `<div class="empty-chart"><p class="muted">Sınıflandırılmış gider eklendiğinde kategori dağılım halkası burada oluşturulur.</p></div>`;
  }
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const sum = positive.reduce((acc, c) => acc + c.gross_cents, 0);
  let offset = 0;
  const arcs = positive.map(c => {
    const ratio = sum > 0 ? c.gross_cents / sum : 0;
    const length = ratio * circumference;
    const dashArray = `${length.toFixed(2)} ${(circumference - length).toFixed(2)}`;
    const dashOffset = (-offset).toFixed(2);
    offset += ratio * circumference;
    return `<circle cx="105" cy="105" r="${radius}" fill="none" stroke="${h(c.color || '#254e43')}" stroke-width="24" stroke-dasharray="${dashArray}" stroke-dashoffset="${dashOffset}" transform="rotate(-90 105 105)"><title>${h(c.category)}: ${h(money(c.gross_cents))} brüt (%${h(c.share_pct)})</title></circle>`;
  }).join('');
  return `<div class="donut-wrap"><svg class="donut-svg" viewBox="0 0 210 210" role="img" aria-label="Kategori harcama dağılımı grafiği"><circle cx="105" cy="105" r="${radius}" fill="none" stroke="#edf1eb" stroke-width="24"></circle>${arcs}<text x="105" y="98" text-anchor="middle" font-size="11" fill="#6c7a70">Brüt Gider</text><text x="105" y="116" text-anchor="middle" font-size="14" font-weight="700" fill="#202d2a">${h(money(totalExpenseCents))}</text><text x="105" y="133" text-anchor="middle" font-size="10" fill="#6c7a70">${positive.length} kategori</text></svg></div>`;
}

function svgBudgetAllocation(budgetGroups, kpis, incomeCents) {
  const active = (budgetGroups || []).filter(g => g.amount_cents > 0);
  const total = active.reduce((s, g) => s + g.amount_cents, 0);
  if (!total) {
    return '<p class="muted caption">Bütçe niteliği grafiği için en az bir sınıflandırılmış gider gereklidir.</p>';
  }
  let x = 0;
  const width = 560;
  const rects = active.map(g => {
    const w = (g.amount_cents / total) * width;
    const currentX = x;
    x += w;
    return `<rect x="${currentX}" y="6" width="${Math.max(0, w)}" height="28" rx="4" fill="${h(g.color)}"><title>${h(g.label)}: ${h(money(g.amount_cents))} (%${h(g.share_of_expense_pct)})</title></rect>`;
  }).join('');
  return `<div class="allocation-chart"><svg class="alloc-svg" viewBox="0 0 ${width} 40" preserveAspectRatio="none" role="img" aria-label="Zorunlu ve isteğe bağlı bütçe dağılım çubuğu">${rects}</svg><div class="alloc-legend">${(budgetGroups || []).map(g => `<div class="alloc-item"><div class="row"><span><span class="swatch" data-color="${h(g.color)}"></span><strong>${h(g.label)}</strong></span><span class="num">${money(g.amount_cents)} · <strong>%${h(g.share_of_expense_pct)}</strong></span></div><p class="caption muted">${g.count} işlem${incomeCents > 0 && g.share_of_income_pct !== null ? ` · Gelirin %${h(g.share_of_income_pct)} kadarı` : ''}</p></div>`).join('')}</div></div>`;
}

function svgWeekdayChart(weekdays, weekendSharePct) {
  const list = weekdays || [];
  const maxVal = Math.max(1, ...list.map(w => w.amount_cents));
  if (!list.some(w => w.amount_cents > 0)) {
    return '<p class="muted caption">Haftanın günleri grafiği için gider kaydı bekleniyor.</p>';
  }
  const chartW = 380, chartH = 155, baseY = 122, maxBarH = 92;
  const bars = list.map((w, idx) => {
    const x = 18 + idx * 51;
    const hVal = w.amount_cents > 0 ? Math.max(5, Math.round((w.amount_cents / maxVal) * maxBarH)) : 0;
    const y = baseY - hVal;
    const fill = w.is_weekend ? '#c87d55' : '#254e43';
    return `<g><rect x="${x}" y="${y}" width="32" height="${hVal}" rx="5" fill="${fill}"><title>${h(w.full_label)}: ${h(money(w.amount_cents))} (${w.count} işlem, %${h(w.share_pct)})</title></rect><text x="${x + 16}" y="${ Math.max(14, y - 5) }" text-anchor="middle" font-size="9" fill="#596b5d">${w.amount_cents > 0 ? '%' + Math.round(w.share_pct) : ''}</text><text x="${x + 16}" y="140" text-anchor="middle" font-size="11" font-weight="600" fill="#202d2a">${h(w.label)}</text><text x="${x + 16}" y="152" text-anchor="middle" font-size="9" fill="#758071">${w.count} işl.</text></g>`;
  }).join('');
  return `<div class="weekday-chart"><svg class="chart-svg" viewBox="0 0 ${chartW} ${chartH}" role="img" aria-label="Haftanın günlerine göre harcama yoğunluğu">${bars}</svg><p class="caption muted">Hafta içi payı: <strong>%${(100 - weekendSharePct).toFixed(1)}</strong> · Hafta sonu (Cmt–Paz) payı: <strong>%${h(weekendSharePct)}</strong></p>${chartDataTable('Günlere göre tutarları göster',['Gün','Brüt gider','İşlem'],list.map(w=>[w.full_label,money(w.amount_cents),w.count]))}</div>`;
}

function svgDailyTimeline(dailySeries, dailyBurnCents, peakDay) {
  const list = (dailySeries || []).slice(-20);
  if (!list.length) {
    return '<p class="muted caption">Günlük harcama zaman çizelgesi için gider hareketi bekleniyor.</p>';
  }
  const maxVal = Math.max(1, dailyBurnCents, ...list.map(d => d.amount_cents));
  const chartW = 500, chartH = 155, baseY = 122, maxBarH = 92;
  const first=Date.parse(list[0].date+'T00:00:00Z'),last=Date.parse(list.at(-1).date+'T00:00:00Z');
  const span=Math.max(1,(last-first)/86400000);
  const barW=Math.max(1,Math.min(18,(chartW-45)/(span+1)));
  const avgY = baseY - Math.min(maxBarH, Math.round((dailyBurnCents / maxVal) * maxBarH));
  const bars = list.map((d, idx) => {
    const x = 14 + (Date.parse(d.date+'T00:00:00Z')-first)/86400000/span*(chartW-45);
    const hVal = d.amount_cents / maxVal * maxBarH;
    const y = baseY - hVal;
    const isPeak = peakDay && d.date === peakDay.date;
    const fill = isPeak ? '#b56576' : '#3a6b5c';
    const shortDate = d.date.slice(8, 10) + '/' + d.date.slice(5, 7);
    return `<g><rect x="${x}" y="${y}" width="${barW}" height="${hVal}" rx="3" fill="${fill}"><title>${day(d.date)}: ${h(money(d.amount_cents))} (${d.count} işlem · ${h(d.top_category)})</title></rect>${(list.length <= 10 || idx % 2 === 0 || isPeak) ? `<text x="${x + Math.round(barW / 2)}" y="140" text-anchor="middle" font-size="9" fill="#596b5d">${h(shortDate)}</text>` : ''}</g>`;
  }).join('');
  return `<div class="daily-chart"><svg class="chart-svg" viewBox="0 0 ${chartW} ${chartH}" role="img" aria-label="Kayıtlı giderlerin takvim aralığına göre dağılımı">${bars}<line x1="10" y1="${avgY}" x2="${chartW - 10}" y2="${avgY}" stroke="#c87d55" stroke-width="1.5" stroke-dasharray="4 4"></line><text x="${chartW - 12}" y="${Math.max(12, avgY - 4)}" text-anchor="end" font-size="9" font-weight="600" fill="#9c5533">Günlük ort: ${h(money(dailyBurnCents))}</text></svg>${chartDataTable('Günlük tutarları göster',['Tarih','Brüt gider','İşlem'],list.map(d=>[day(d.date),money(d.amount_cents),d.count]))}${peakDay ? `<p class="caption muted">Zirve gün: <strong>${day(peakDay.date)}</strong> (${money(peakDay.amount_cents)} · ${h(peakDay.top_category)})</p>` : ''}</div>`;
}

return {svgCoverageGauge,svgCategoryDonut,svgBudgetAllocation,svgWeekdayChart,svgDailyTimeline};
}
scope.BudgieCharts={create};
if(typeof module!=="undefined"&&module.exports)module.exports={create};
})(globalThis);
