const test=require('node:test');
const assert=require('node:assert/strict');
const {create}=require('../frontend/report-charts.js');
const h=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const charts=create({h,money:n=>`${n} kuruş`,day:s=>s});

test('No data is not a fabricated health score; zero coverage stays zero',()=>{
  assert.match(charts.svgCoverageGauge(null),/Henüz kayıt yok/);
  assert.match(charts.svgCoverageGauge(0),/>%0<\/text>/);
});

test('Category ring uses gross spending even if refunds exceed a category expense',()=>{
  const svg=charts.svgCategoryDonut([
    {category:'Market',gross_cents:10000,amount_cents:-5000,share_pct:33.3},
    {category:'Yemek',gross_cents:20000,amount_cents:20000,share_pct:66.7},
  ],30000);
  assert.match(svg,/Brüt Gider/);
  assert.match(svg,/Market: 10000 kuruş brüt/);
  const lengths=[...svg.matchAll(/stroke-dasharray="([\d.]+)/g)].map(m=>Number(m[1]));
  assert.ok(Math.abs(lengths.reduce((a,b)=>a+b,0)-2*Math.PI*70)<.02);
});

test('Tiny allocation groups do not distort percentages or overflow the chart',()=>{
  const svg=charts.svgBudgetAllocation([
    {label:'A',amount_cents:999998,share_of_expense_pct:100},
    {label:'B',amount_cents:1,share_of_expense_pct:0},
    {label:'C',amount_cents:1,share_of_expense_pct:0},
  ],{},0);
  const rects=[...svg.matchAll(/<rect x="([\d.]+)" y="6" width="([\d.]+)"/g)].map(m=>[Number(m[1]),Number(m[2])]);
  assert.equal(rects.length,3);
  assert.ok(rects.every(([x,w])=>x>=0&&w>=0&&x+w<=560.00001));
  assert.ok(Math.abs(rects.reduce((sum,[,w])=>sum+w,0)-560)<.001);
});

test('Daily chart preserves calendar gaps and offers actual amounts without hover',()=>{
  const svg=charts.svgDailyTimeline([
    {date:'2026-10-01',amount_cents:100,count:1,top_category:'<script>'},
    {date:'2026-10-02',amount_cents:100,count:1,top_category:'X'},
    {date:'2026-10-31',amount_cents:100,count:1,top_category:'Y'},
  ],10,null);
  const xs=[...svg.matchAll(/<rect x="([\d.]+)"/g)].map(m=>Number(m[1]));
  assert.ok(xs[2]-xs[1]>(xs[1]-xs[0])*20);
  assert.match(svg,/<summary>Günlük tutarları göster/);
  assert.match(svg,/<td>2026-10-31<\/td><td>100 kuruş<\/td>/);
  assert.ok(!svg.includes('<script>'));
});

test('Weekdays with no expenses have no visible bar and have accessible values',()=>{
  const svg=charts.svgWeekdayChart([
    {label:'Pzt',full_label:'Pazartesi',amount_cents:0,count:0,share_pct:0},
    {label:'Sal',full_label:'Salı',amount_cents:100,count:1,share_pct:100},
  ],0);
  assert.match(svg,/<rect x="18" y="122" width="32" height="0"/);
  assert.match(svg,/<td>Pazartesi<\/td><td>0 kuruş<\/td>/);
});
