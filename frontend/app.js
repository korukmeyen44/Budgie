'use strict';
const API = (window.BUDGIE_CONFIG?.apiUrl || '').replace(/\/$/, '');
const root = document.querySelector('#app');
const modal = document.querySelector('#detail');
const state = {
  token: '', email: '', page: 'overview', account: '', month: '', kind: '', offset: 0,
  accounts: [], report: null, transactions: {items:[],total:0}, batches: [], preview: null,
  authMode: 'login', receiptUrls: [], assistantTopic: 'all', recurringIncome: null
};
const names = {income:'Gelir',expense:'Gider',refund:'İade',transfer:'Hesaplar arası transfer',investment:'Yatırım hareketi',card_payment:'Kart borcu ödemesi',cash:'Nakit hareketi',fee:'Masraf',tax:'Vergi',unclassified:'Sınıflandırılmamış'};
const pages = {overview:'Genel bakış',income:'Gelirler',transactions:'İşlemler',receipts:'Fişten gider',imports:'Dosya aktarımı',accounts:'Hesaplar',settings:'Verilerim'};
const assistantTopics = {
  all: 'Tüm Asistan Özeti',
  categories: 'Kategori Analizi',
  budget: 'İhtiyaç / İstek & Bütçe',
  rhythm: 'Harcama Ritmi & Zaman',
  merchants: 'İşyeri & Davranış',
  savings: 'Dönem Senaryoları'
};
const DEFAULT_CATEGORIES = ['Market','Yeme içme','Ulaşım','Faturalar','Konut & Kira','Sağlık & Bakım','Alışveriş & Giyim','Teknoloji & Ev','Online Alışveriş','Abonelikler','Eğitim & Kültür','Tatil & Konaklama','Vergi & Harç','Banka & Masraf'];
const UNCATEGORIZED = 'Kategorisiz';
const money = value => new Intl.NumberFormat('tr-TR',{style:'currency',currency:'TRY'}).format(Number(value||0)/100);
const h = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const day = value => value ? String(value).slice(0,10).split('-').reverse().join('.') : '—';
const {svgCoverageGauge,svgCategoryDonut,svgBudgetAllocation,svgWeekdayChart,svgDailyTimeline}=BudgieCharts.create({h,money,day});
const localToday = () => new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Istanbul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
function cents(value) {
  const text = String(value).trim().replace(/\s/g,'');
  const usesThousands = /^-?\d{1,3}(\.\d{3})+$/.test(text);
  const normalized = text.includes(',') || usesThousands ? text.replace(/\./g,'').replace(',','.') : text;
  if (!/^-?\d+(\.\d{1,2})?$/.test(normalized)) throw new Error('Tutarı en fazla iki ondalıkla yazın. Örnek: 1250,50');
  const number = Math.round(Number(normalized)*100);
  if (!Number.isSafeInteger(number)) throw new Error('Tutar geçersiz.');
  return number;
}
let toastTimer;
function toast(message,error=false) {
  const element = document.querySelector('#toast');
  element.textContent=message;element.className=error?'error':'';element.hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>element.hidden=true,error?9000:5000);
}
async function api(path,options={}) {
  if (!API) throw new Error('Sunucu adresi yapılandırılmamış. Kurulum için README dosyasına bakın.');
  const headers = { ...(state.token ? {Authorization:`Bearer ${state.token}`} : {}),...options.headers };
  if (options.body && !(options.body instanceof FormData)) {headers['Content-Type']='application/json';options.body=JSON.stringify(options.body);}
  let response;
  try { response=await fetch(API+path,{...options,headers,cache:'no-store'}); }
  catch { throw new Error(navigator.onLine?'Sunucuya ulaşılamadı. Ücretsiz sunucunun uyanması biraz sürebilir; tekrar deneyin.':'İnternet bağlantısı gerekli. Finansal veriler cihazda önbelleğe alınmıyor.'); }
  if (!response.ok) {
    let message='İşlem tamamlanamadı.';
    try {const body=await response.json();message=typeof body.detail==='string'?body.detail:'Bilgileri kontrol edin.';} catch { /* Non-JSON upstream error. */ }
    if (response.status===401 && state.token) {clearSession();render();}
    throw new Error(message);
  }
  return options.blob ? response.blob() : response.json();
}
function clearSession() {
  discardReceipt();clearReceiptSource();
  state.token='';state.email='';state.accounts=[];state.report=null;state.transactions={items:[],total:0};state.preview=null;state.batches=[];
  state.account='';state.month='';state.kind='';state.offset=0;state.assistantTopic='all';
  state.recurringIncome=null;
  closeModal();
}
function closeModal() {modal.close();state.receiptUrls.forEach(URL.revokeObjectURL);state.receiptUrls=[];document.querySelector('#detail-content').replaceChildren();}
function options(selected='',all=false) {return (all?'<option value="">Tüm hesaplar</option>':'<option value="">Hesap seçin</option>')+state.accounts.map(a=>`<option value="${h(a.id)}" ${a.id===selected?'selected':''}>${h(a.name)}</option>`).join('');}
function kinds(selected='unclassified') {return Object.entries(names).map(([key,label])=>`<option value="${key}" ${key===selected?'selected':''}>${label}</option>`).join('');}
function categoryDatalist(id='tx-categories') {
  const list = [...(window.BudgieReceipt?.CATEGORIES || DEFAULT_CATEGORIES), 'Bireysel Borç Ödemesi', UNCATEGORIZED];
  return `<datalist id="${h(id)}">${list.map(c=>`<option value="${h(c)}"></option>`).join('')}</datalist>`;
}
function filters(withKind=false) {return `<form id="filters" class="filters"><label>Hesap<select name="account">${options(state.account,true)}</select></label><label>Dönem<input type="month" name="month" value="${h(state.month)}"></label>${withKind?`<label>İşlem türü<select name="kind"><option value="">Tümü</option>${kinds(state.kind)}</select></label>`:''}<button type="submit">Uygula</button><button type="button" data-action="reset-filters" class="quiet">Temizle</button></form>`;}
function transactionTable(items) {
  if (!items.length) return '<div class="empty"><h2>Henüz işlem yok</h2><p>Hesap oluşturup banka dosyanı aktarabilir veya elle işlem ekleyebilirsin.</p><button data-page="imports">Dosya aktar</button></div>';
  return `<div class="table-wrap"><table><thead><tr><th>Tarih</th><th>İşlem / açıklama</th><th>Tür & Kategori</th><th class="num">Tutar</th><th></th></tr></thead><tbody>${items.map(t=>{
    const catLabel = t.category || t.effective_category || '';
    const isSuggested = !t.category && catLabel && catLabel !== UNCATEGORIZED;
    const needsReview = t.kind === 'unclassified' && catLabel === UNCATEGORIZED;
    return `<tr><td>${day(t.booked_at)}<p class="caption muted">${h(t.account_name)}</p></td><td class="description">${h(t.bank_type || t.category || names[t.kind])}<p>${h(t.description.length>90?t.description.slice(0,90)+'…':t.description)}</p>${t.receipt_count?`<span class="caption">${t.receipt_count} fiş</span>`:''}</td><td><span class="kind ${h(t.kind)}">${h(names[t.kind])}</span>${catLabel?`<span class="cat-badge ${isSuggested?'suggested':''}">${isSuggested?'Öneri: ':''}${h(catLabel)}</span>`:''}</td><td class="num ${t.amount_cents>=0?'positive':'negative'}">${t.amount_cents>0?'+':''}${money(t.amount_cents)}</td><td><button class="small" data-detail="${h(t.id)}">${needsReview?'İncele':'Detay'}</button></td></tr>`;
  }).join('')}</tbody></table></div>`;
}
function authView() {
  const register=state.authMode==='register';
  return `<section class="auth"><div class="auth-intro"><div class="brand"><img src="./icon.svg" alt=""><span>budgie</span></div><div><p class="eyebrow">Kişisel finans alanın</p><h1>Paranın hareketini birlikte görelim.</h1><p>Hesapların, banka dökümlerin ve fişlerin.<br>Hepsi tek bir yerde.</p></div><p class="caption auth-foot">Yalnızca sana ait kayıtlar.<br>Davetle katılım · İlk pilot sürüm</p></div><div class="auth-form"><div class="auth-tabs"><button data-auth="login" class="${register?'':'active'}">Giriş yap</button><button data-auth="register" class="${register?'active':''}">Davetle katıl</button></div><h2>${register?'Budgie’ye hoş geldin':'Kaldığın yerden devam et'}</h2><p class="muted caption">${register?'Davet kodunla kendi finans alanını oluştur.':'Hesaplarına erişmek için giriş yap.'}</p><form id="auth" class="stack"><label>E-posta<input name="email" type="email" autocomplete="username" required maxlength="254"></label><label>Parola<input name="password" type="password" autocomplete="${register?'new-password':'current-password'}" required minlength="${register?12:1}" maxlength="128"></label>${register?'<label>Davet kodu<input name="invite" required autocomplete="off" minlength="20"></label><p class="caption muted">Parolan en az 12 karakter olmalı.</p>':''}<button class="primary" type="submit">${register?'Hesabımı oluştur':'Giriş yap'}</button></form><p class="auth-note">Oturum yalnızca bu sayfanın belleğinde tutulur. Sayfayı yenilediğinde tekrar giriş yaparsın.</p><p class="auth-note">Veriler banka ve fiş dosyalarından alınır. Ayrıntılı alışveriş dökümü bulunmayan hareketler otomatik olarak harcama sayılmaz.</p>${!API?'<p class="notice error">Sunucu yapılandırması bekleniyor.</p>':''}</div></section>`;
}

function categoryBreakdownPanel(a, r) {
  const details = a?.category_details || [];
  return `<section class="panel"><div class="panel-head"><div><h2>Kategori bazlı harcama dağılımı</h2><p class="caption muted">Halka ve yüzdeler brüt gideri gösterir. İadeler ayrı düşülerek satırlarda net tutar verilir.</p></div>${state.kind || state.month ? `<span class="tag">${h(state.month || 'Tüm dönemler')}</span>` : ''}</div><div class="category-visual-grid">${svgCategoryDonut(details, a.kpis?.gross_expense_cents || 0)}<div class="category-bars">${details.length ? details.map(c => `<div class="cat-row"><div class="row"><div><span class="swatch" data-color="${h(c.color)}"></span><strong>${h(c.category)}</strong> <span class="group-pill ${h(c.budget_group)}">${h(c.budget_group_label)}</span></div><div class="num"><strong>Net ${money(c.amount_cents)}</strong> <span class="muted caption">(%${h(c.share_pct)})</span></div></div><div class="bar-track"><div class="bar-fill" data-width="${c.share_pct}" data-color="${h(c.color)}"></div></div><div class="row caption muted"><span>${c.count} işlem · Brüt ort. ${money(c.avg_cents)} · ${h(c.continuity_label)}</span>${c.refund_cents > 0 ? `<span class="positive">−${money(c.refund_cents)} iade düşüldü</span>` : ''}</div></div>`).join('') : '<p class="empty">Gider işlemi eklendiğinde veya belirsiz kayıtlar sınıflandırıldığında kategori grafikleri burada listelenir.</p>'}</div></div></section>`;
}

function budgetStructurePanel(a, r) {
  const groups = a?.budget_groups || [];
  const continuity = a?.continuity_groups || [];
  const kpis = a?.kpis || {};
  return `<div class="grid-two"><section class="panel"><h2>İhtiyaç / İstek & bütçe niteliği</h2><p class="caption muted">Brüt giderler için kategoriye dayalı grup varsayımıdır. Kişisel ihtiyaçlar doğrulanmış değildir.</p>${svgBudgetAllocation(groups, kpis, r.classified_income_cents)}</section><section class="panel"><h2>Harcama sürekliliği ve esneklik yapısı</h2><p class="caption muted">Brüt giderler kategorilerine göre gruplanır. Düzenli gider adayları, doğrulanmış abonelik veya ödeme takvimi değildir.</p><div class="stack">${continuity.map(c => `<div class="cat-row"><div class="row"><span><span class="swatch" data-color="${h(c.color)}"></span><strong>${h(c.label)}</strong></span><span class="num">${money(c.amount_cents)} · <strong>%${h(c.share_pct)}</strong></span></div><div class="bar-track"><div class="bar-fill" data-width="${c.share_pct}" data-color="${h(c.color)}"></div></div><p class="caption muted">${c.count} işlem</p></div>`).join('')}</div><div class="assistant-callout section-gap"><strong>Finans Asistanı Notu:</strong> Bu sınıflar açıklayıcıdır; aynı işyerinde tekrar alışveriş yapmak sabit bir yükümlülük sayılmaz.</div></section></div>`;
}

function rhythmAndTimePanel(a, r) {
  const kpis = a?.kpis || {};
  const max = Math.max(1, ...r.monthly.flatMap(m => [m.inflow_cents, m.outflow_cents]));
  return `<div class="grid-two"><section class="panel"><h2>Günlük harcama ritmi ve tempo</h2><p class="caption muted">Son 20 harcama gününün brüt tutarları takvim uzaklığına göre gösterilir. Boş günlerde kayıt eksik olabilir.</p>${svgDailyTimeline(a?.daily, kpis.daily_burn_cents || 0, a?.peak_day)}<div class="row section-gap"><span class="caption muted">Aktif harcama günü: <strong>${kpis.active_spend_days || 0} gün</strong></span><span class="caption muted">Kayıt aralığı: <strong>${kpis.span_days || 0} gün</strong></span></div></section><section class="panel"><h2>Haftanın günlerine göre yoğunluk</h2><p class="caption muted">Harcamaların hangi günlerde yoğunlaştığını gösteren dağılım grafiği</p>${svgWeekdayChart(a?.weekdays, kpis.weekend_share_pct || 0)}</section></div><div class="grid-two"><section class="panel"><h2>Aylık nakit akışı</h2><div class="legend"><span>Giriş</span><span>Çıkış</span></div><div class="monthly">${r.monthly.length ? r.monthly.map(m => `<div class="month-row"><span>${h(m.month.split('-').reverse().join('/'))}</span><div class="bars"><div class="bar in" data-width="${100 * m.inflow_cents / max}"></div><div class="bar out" data-width="${100 * m.outflow_cents / max}"></div></div><span class="num ${m.net_cents >= 0 ? 'positive' : 'negative'}">${money(m.net_cents)}</span></div>`).join('') : '<p class="empty">Dosyanı aktardığında aylık hareketlerin burada görünür.</p>'}</div></section><section class="panel"><div class="panel-head"><h2>Hesapların</h2><button class="small" data-page="accounts">Yönet</button></div>${state.accounts.length ? state.accounts.map(acc => `<div class="row account-row"><div><strong>${h(acc.name)}</strong><p>${acc.count} kayıt · TL</p></div><strong>${money(acc.balance_cents)}</strong></div>`).join('') : '<p class="empty">İlk hesabını oluştur.</p>'}<p class="caption muted section-gap">Bakiyeler tüm kayıt geçmişini içerir; dönem filtresinden etkilenmez.</p></section></div>`;
}

function merchantsAndBehaviorPanel(a) {
  const merchants = a?.merchants || [];
  const tiers = a?.size_tiers || [];
  const maxEx = a?.kpis?.max_expense;
  return `<div class="grid-two"><section class="panel"><h2>En çok harcama yapılan işyerleri</h2><p class="caption muted">Fişteki işletme adı varsa kullanılır; diğerlerinde işlem açıklaması gruplama anahtarıdır. Tutarlar brüttür.</p>${merchants.length ? `<div class="stack">${merchants.map(m => `<div class="cat-row"><div class="row"><div><strong>${h(m.name)}</strong> <span class="cat-badge">${h(m.category)}</span> ${m.is_recurring ? '<span class="group-pill">Tekrarlayan kayıt</span>' : ''}</div><span class="num"><strong>${money(m.amount_cents)}</strong> <span class="caption muted">(%${h(m.share_pct)})</span></span></div><div class="bar-track"><div class="bar-fill" data-width="${m.share_pct}" data-color="#254e43"></div></div><p class="caption muted">${m.count} işlem · İşlem ortalaması ${money(m.avg_cents)}</p></div>`).join('')}</div>` : '<p class="empty">Gider kayıtları eklendiğinde işyeri yoğunluk grafiği burada görünür.</p>'}</section><section class="panel"><h2>Tutar büyüklüğü dağılımı</h2><p class="caption muted">Küçük günlük harcamaların (mikro), standart alışverişlerin ve büyük çıkışların payı</p><div class="stack">${tiers.map(t => `<div class="cat-row"><div class="row"><span><span class="swatch" data-color="${h(t.color)}"></span><strong>${h(t.label)}</strong></span><span class="num">${money(t.amount_cents)} · <strong>%${h(t.share_pct)}</strong></span></div><div class="bar-track"><div class="bar-fill" data-width="${t.share_pct}" data-color="${h(t.color)}"></div></div><p class="caption muted">${t.count} işlem</p></div>`).join('')}</div>${maxEx ? `<div class="assistant-callout section-gap"><strong>En Yüksek Tekil Gider:</strong> ${h(maxEx.description)} · <strong>${money(maxEx.amount_cents)}</strong> (${h(maxEx.category)} · ${day(maxEx.booked_at)})</div>` : ''}</section></div>`;
}

function savingsAndInsightsPanel(a) {
  const scenarios=a?.scenarios||[],insights=a?.insights||[],k=a?.kpis||{};
  return `<div class="grid-two"><section class="panel"><h2>Seçili dönem için azaltım senaryoları</h2><p class="caption muted">Varsayımsal oranlar seçili kayıtların brüt giderlerine uygulanır; iadeler bu senaryolardan düşülmez. Senaryolar birbiriyle örtüşebilir; toplanmaz. Aylık veya yıllık kazanç tahmini değildir.</p>${scenarios.length?`<div class="stack">${scenarios.map(s=>`<div class="scenario-card"><strong>${h(s.title)}</strong><p class="caption muted">${h(s.description)}</p><div class="scenario-metrics"><span class="caption muted">Seçili kayıtlarda varsayımsal fark</span><div class="value small-val">${money(s.period_saving_cents)}</div></div></div>`).join('')}</div>`:'<p class="empty">Senaryo için gider kaydı bekleniyor.</p>'}</section><section class="panel"><h2>Brüt gider ve iade mutabakatı</h2><div class="row"><span>Brüt gider</span><strong>${money(k.gross_expense_cents)}</strong></div><div class="row section-gap"><span>İadeler</span><strong>−${money(k.refund_cents)}</strong></div><div class="row section-gap"><span>Net gider</span><strong>${money(k.net_expense_cents)}</strong></div><p class="caption muted section-gap">Net gider = brüt gider − iadeler. İade başka bir dönemin harcamasına ait olabilir. Kişisel bütçe hedefleri tanımlanmadığı için kategori tavanı değerlendirilmez.</p></section></div>${insights.length?`<section class="panel"><h2>Finans asistanı bulguları</h2><div class="insights-grid">${insights.map(ins=>`<article class="insight-card ${h(ins.type)}"><h3>${h(ins.title)}</h3><p class="caption">${h(ins.detail)}</p></article>`).join('')}</div></section>`:''}`;
}

function classificationNotice(report) {
  if (!report?.unclassified_count) return '';
  const preview = report.assistant?.unclassified_preview;
  const actionable = preview?.actionable_count || 0;
  const fastCount = preview?.fast_without_category_count || 0;
  const categories = (preview?.categories || []).filter(c=>c.category !== UNCATEGORIZED).slice(0,3);
  return `<div class="notice assistant-notice"><div class="row wrap-row"><div>
    <strong>${report.unclassified_count} hareket sınıflandırılmayı bekliyor.</strong>
    ${fastCount ? `Açıklaması yetersiz ${fastCount} giden FAST işlemi otomatik doldurulduğunda Kategorisiz gider olarak kaydedilir.` : ''}
    ${categories.length ? `<p class="caption">Kategori önerileri · ${categories.map(c=>`${h(c.category)} ${money(c.amount_cents)}`).join(' · ')}</p>` : ''}
    ${actionable ? '' : '<p class="caption">Otomatik öneri kalmadı. Kalan hareketleri tek tek inceleyebilirsin.</p>'}
  </div><div class="toolbar">
    <button class="small" data-action="unclassified">İncele</button>
    ${actionable ? `<button class="primary small" data-action="auto-classify">Otomatik doldur (${actionable})</button>` : ''}
  </div></div></div>`;
}

function overview() {
  const r = state.report;
  if (!r) return '<div class="empty">Yükleniyor…</div>';
  const a = r.assistant || {};
  const profile = a.profile || {title:'Finansal Durum Özeti',summary:'Harcama ve nakit hareketlerin analiz ediliyor.',severity:'neutral',classification_pct:null};
  const kpis = a.kpis || {};
  const topic = state.assistantTopic || 'all';

  return `${filters()}
  <div class="cards">
    <article class="card"><div class="label">Hesaba giriş</div><div class="value positive">${money(r.inflow_cents)}</div><p>Transfer ve yatırım satışları dahil</p></article>
    <article class="card"><div class="label">Hesaptan çıkış</div><div class="value">${money(r.outflow_cents)}</div><p>Yatırım ve kart ödemeleri dahil</p></article>
    <article class="card"><div class="label">Net nakit hareketi</div><div class="value ${r.net_cents>=0?'positive':'negative'}">${money(r.net_cents)}</div><p>Seçili dönemde giriş − çıkış</p></article>
  </div>
  ${classificationNotice(r)}
  <section class="panel assistant-hero">
    <div class="assistant-hero-main">
      ${svgCoverageGauge(a.coverage?.classification_pct)}
      <div>
        <p class="eyebrow">Finans Asistanı · Harcama Özeti Analizi</p>
        <h2>${h(profile.title)}</h2>
        <p class="muted">${h(profile.summary)}</p>
      </div>
    </div>
    <div class="assistant-kpis">
      <div class="mini-kpi"><span class="caption muted">Net Gider (İadeler Sonrası)</span><strong>${money(r.classified_expense_cents)}</strong><span class="caption muted">${kpis.expense_tx_count || 0} gider · Ort. ${money(kpis.avg_expense_cents || 0)}</span></div>
      <div class="mini-kpi"><span class="caption muted">En Baskın Kategori</span><strong>${h(kpis.top_category?.category || '—')}</strong><span class="caption muted">${kpis.top_category ? `${money(kpis.top_category.gross_cents)} brüt (%${h(kpis.top_category.share_pct)})` : 'Henüz kategori yok'}</span></div>
      <div class="mini-kpi"><span class="caption muted">Günlük Harcama Temposu</span><strong>${money(kpis.daily_burn_cents || 0)}</strong><span class="caption muted">Brüt gider / ${kpis.span_days || 0} takvim günü; eksik kayıt olabilir</span></div>
      <div class="mini-kpi"><span class="caption muted">${r.classified_income_cents > 0 ? 'Kayıtlı Gelir / Gider Farkı (%)' : 'Esnek Harcama Payı'}</span><strong class="${r.classified_income_cents > 0 ? ((kpis.savings_rate_pct||0)>=0?'positive':'negative') : ''}">${r.classified_income_cents > 0 ? `%${h(kpis.savings_rate_pct ?? 0)}` : (kpis.gross_expense_cents>0?`%${h(kpis.discretionary_share_pct ?? 0)}`:'—')}</strong><span class="caption muted">${r.classified_income_cents > 0 ? `Gelir − net gider: ${money(kpis.savings_cents || 0)}` : (kpis.gross_expense_cents>0?`Zorunlu: %${h(kpis.essential_share_pct ?? 0)}`:'Gider kaydı bekleniyor')}</span></div>
    </div>
    <div class="notice coverage-note"><strong>Kayıt kapsamı:</strong> ${day(a.coverage?.period_start)} – ${day(a.coverage?.period_end)} · ${a.coverage?.statement_tx_count||0} banka kaydı · ${a.coverage?.manual_tx_count||0} manuel/fiş kaydı.<br>Fiş bağlı ${a.coverage?.receipt_tx_count||0} gider: <strong>${money(a.coverage?.receipt_expense_cents)}</strong>${a.coverage?.receipt_share_pct==null?'':` (brüt giderin %${h(a.coverage.receipt_share_pct)})`}. Bu tutar toplam giderin içindedir; yeniden eklenmez. Dosyanın veya hesapların eksiksiz olduğu doğrulanmamıştır.</div>
    <div class="topic-tabs" role="group" aria-label="Finans asistanı analiz konuları">
      ${Object.entries(assistantTopics).map(([key, label]) => `<button type="button" data-topic="${key}" class="${topic === key ? 'active' : ''}" aria-pressed="${topic === key}">${h(label)}</button>`).join('')}
    </div>
  </section>
  ${(topic === 'all' || topic === 'categories') ? categoryBreakdownPanel(a, r) : ''}
  ${(topic === 'all' || topic === 'budget') ? budgetStructurePanel(a, r) : ''}
  ${(topic === 'all' || topic === 'rhythm') ? rhythmAndTimePanel(a, r) : ''}
  ${(topic === 'all' || topic === 'merchants') ? merchantsAndBehaviorPanel(a) : ''}
  ${(topic === 'all' || topic === 'savings') ? savingsAndInsightsPanel(a) : ''}
  <div class="grid-two">
    <section class="panel"><h2>Sınıflandırılmış gelir / gider</h2><div class="row"><span>Gelir</span><strong class="positive">${money(r.classified_income_cents)}</strong></div><div class="row section-gap"><span>Gider, masraf ve vergi</span><strong>${money(r.classified_expense_cents)}</strong></div><p class="caption muted section-gap">Yatırım alımı, transfer, nakit çekimi ve kart borcu ödemesi bu gider toplamına dahil edilmez. İadeler giderden düşülür.</p></section>
    <section class="panel"><h2>İşlem türleri</h2><div class="table-wrap"><table><thead><tr><th>Tür</th><th class="num">Adet</th><th class="num">Çıkış</th></tr></thead><tbody>${r.kinds.map(k=>`<tr><td>${h(names[k.kind])}</td><td class="num">${k.count}</td><td class="num">${money(k.outflow_cents)}</td></tr>`).join('')}</tbody></table></div></section>
  </div>
  <section class="panel"><div class="panel-head"><h2>Son hareketler</h2><button class="small" data-page="transactions">Tümünü gör</button></div>${transactionTable(state.transactions.items.slice(0,5))}</section>`;
}
function recurringIncomeFields(item) {
  const sourceOptions=state.recurringIncome.sources.map(({id,label})=>
    `<option value="${h(id)}" ${id===item?.source?'selected':''}>${h(label)}</option>`).join('');
  const amount=item ? (item.monthly_amount_cents/100).toFixed(2).replace('.',',') : '';
  return `<label>Gelir kaynağı<select name="source" required><option value="">Kaynak seçin</option>${sourceOptions}</select></label>
    <label>Aylık tutar (TL)<input name="amount" value="${amount}" placeholder="Örn. 35.000,00" inputmode="decimal" required></label>`;
}
function paymentLabel(tx) {
  return `${day(tx.booked_at)} · ${money(tx.amount_cents)} · ${tx.account_name}${tx.description ? ` · ${tx.description.slice(0,100)}` : ''}`;
}
function incomePayment(item, payments, availableById) {
  const incomeId=h(item.id);
  const linked=payments.linked[item.id];
  if(linked) return `<div class="income-payment"><p><strong class="positive">Alındı</strong> · ${h(paymentLabel(linked))}</p>
    <button class="small quiet" data-unlink-payment="${incomeId}">Bağlantıyı kaldır</button></div>`;
  const suggested=payments.suggestions[item.id] || [];
  const candidate=suggested.length===1 && !payments.ambiguous.includes(suggested[0]) ? availableById.get(suggested[0]) : null;
  return `<div class="income-payment">
    ${candidate ? `<p><strong>Olası ödeme</strong> · ${h(paymentLabel(candidate))}</p>` :
      `<p class="muted">${suggested.length ? 'Olası ödemeyi seç' : 'Ödeme bekleniyor'}</p>`}
    <div class="toolbar">${candidate ? `<button class="primary small" data-match-income="${incomeId}" data-payment-id="${h(candidate.id)}">Eşleştir</button>` : ''}
      ${payments.available.length ? `<button class="small" data-select-payment="${incomeId}">${candidate ? 'Başka hareket seç' : 'Banka hareketi seç'}</button>` : ''}</div>
  </div>`;
}
function incomeView() {
  const income=state.recurringIncome;
  const payments=income.payments;
  const labels=new Map(income.sources.map(({id,label})=>[id,label]));
  const availableById=new Map(payments.available.map(tx=>[tx.id,tx]));
  return `<section class="panel"><h2>Düzenli gelir ekle</h2>
    <p>Aylık eline geçen tutarı gir. Bu tutarlar gerçekleşen banka hareketlerinden ayrı izlenir.</p>
    <form id="recurring-income" class="form-grid">${recurringIncomeFields()}
      <div class="toolbar full"><button class="primary" type="submit">Gelir ekle</button></div>
    </form></section>
    <section class="panel"><div class="panel-head income-row"><h2>Toplam aylık düzenli gelir</h2>
      <strong class="value positive">${money(income.total_monthly_cents)}</strong></div>
      ${income.items.length ? `<form id="income-period" class="filters"><label>Ödeme ayı<input type="month" name="month" value="${h(payments.month)}" required></label>
        <button type="submit">Göster</button></form>` + income.items.map(item=>`<div class="account-row">
        <div class="row income-row"><div><strong>${h(labels.get(item.source) || item.source)}</strong><p>${money(item.monthly_amount_cents)} / ay</p></div>
          <div class="toolbar"><button class="small" data-edit-income="${h(item.id)}" aria-label="${h(labels.get(item.source) || item.source)} kaydını düzenle">Düzenle</button>
            <button class="small danger" data-delete-income="${h(item.id)}" aria-label="${h(labels.get(item.source) || item.source)} kaydını sil">Sil</button></div></div>
        ${incomePayment(item,payments,availableById)}</div>`).join('') : '<p class="muted">Henüz düzenli gelir kaydın yok.</p>'}
    </section>`;
}
function showPaymentSelection(incomeId) {
  const payments=state.recurringIncome.payments;
  const suggested=new Set(payments.suggestions[incomeId] || []);
  const candidateOptions=payments.available.map(tx=>`<option value="${h(tx.id)}">${suggested.has(tx.id) ? 'Öneri · ' : ''}${h(paymentLabel(tx))}</option>`).join('');
  document.querySelector('#detail-content').innerHTML=`<div class="panel-head"><h2>Banka hareketi seç</h2><button data-action="close">Kapat</button></div>
    <p class="caption muted">Seçtiğin hareket gelir olarak rapora girer.</p>
    <form id="match-income-payment" data-id="${h(incomeId)}" class="stack">
      <label>Gelen ödeme<select name="transaction" required><option value="">Hareket seçin</option>${candidateOptions}</select></label>
      <button class="primary" type="submit">Eşleştir</button>
    </form>`;
  modal.showModal();
}
function showIncomeEdit(item) {
  document.querySelector('#detail-content').innerHTML=`<div class="panel-head"><h2>Geliri düzenle</h2><button data-action="close">Kapat</button></div>
    <form id="edit-recurring-income" data-id="${h(item.id)}" class="form-grid">${recurringIncomeFields(item)}
      <button class="primary full" type="submit">Değişiklikleri kaydet</button>
    </form>`;
  modal.showModal();
}
function transactionsView() {
  const r = state.report;
  const topCats = (r?.assistant?.category_details || []).filter(c => c.gross_cents > 0).slice(0, 4);
  return `${filters(true)}
  ${classificationNotice(r)}
  ${r ? `<section class="panel compact-summary"><div class="row wrap-row"><div><strong>Dönem Harcama Özeti: ${money(r.classified_expense_cents)}</strong><p class="caption muted">${topCats.length ? topCats.map(c => `${h(c.category)}: ${money(c.amount_cents)} (%${h(c.share_pct)})`).join(' · ') : 'Henüz sınıflandırılmış gider kategorisi yok.'}</p></div><button class="small primary" data-page="overview">Grafiklerle analiz et</button></div></section>` : ''}
  <section class="panel"><div class="panel-head"><h2>${state.transactions.total} işlem</h2><button class="primary small" data-action="new-transaction">İşlem ekle</button></div>${transactionTable(state.transactions.items)}<div class="row section-gap"><button class="small" data-action="previous" ${state.offset===0?'disabled':''}>Önceki</button><span class="caption muted">${state.transactions.total?state.offset+1:0}–${Math.min(state.offset+50,state.transactions.total)} / ${state.transactions.total}</span><button class="small" data-action="next" ${state.offset+50>=state.transactions.total?'disabled':''}>Sonraki</button></div></section>`;
}
function importsView() {
  const p=state.preview;
  const target=state.accounts.find(a=>a.id===p?.account_id);
  const accountOptions=state.accounts.length
    ? options(p?.account_id || state.account)
    : '<option value="first">Kayıt 1 (yeni hesap)</option>';
  return `<div class="notice">VakıfBank hesap hareketleri XLSX veya ortak CSV şablonu desteklenir. Bu sürümde TL hesaplarını ayrı ayrı yükle. Orijinal dosya saklanmaz.</div><section class="panel"><h2>Banka dosyanı aktar</h2><form id="upload" class="form-grid"><label>Hedef hesap<select name="account" required>${accountOptions}</select></label><label>Dosya (en fazla 8 MB)<input name="file" type="file" accept=".xlsx,.csv" required></label><div class="full toolbar"><button class="primary" type="submit">Önizleme oluştur</button><a href="./sample.csv" download>CSV şablonunu indir</a></div></form><p class="caption muted section-gap">${state.accounts.length?'':'Dosya kontrolden geçerse Kayıt 1 hesabı oluşturulur. '}Hareketler onayından sonra kaydedilir. Eski .xls dosyalarını Excel’den .xlsx olarak kaydet.</p></section>${p?`<section class="panel"><h2>Aktarım önizlemesi</h2><p class="caption muted">Hedef hesap: ${h(target?.name || 'Kayıt 1')}</p><p>${p.records.length} okunabilir hareket · <strong>${p.new_count} yeni</strong> · ${p.duplicate_count} mevcut kayıt</p>${p.errors.length||p.warnings.length?`<div class="notice error">Aktarım durduruldu. ${p.errors.map(e=>`Satır ${e.row}: ${h(e.message)}`).join('<br>')}${p.warnings.map(h).join('<br>')}</div>`:''}<div class="table-wrap"><table><thead><tr><th>Tarih</th><th>İşlem</th><th class="num">Tutar</th><th>Tür & Kategori</th></tr></thead><tbody>${p.records.slice(0,15).map(t=>`<tr><td>${day(t.booked_at)}</td><td>${h(t.bank_type||t.description.slice(0,60))}</td><td class="num">${money(t.amount_cents)}</td><td>${h(names[t.kind])}${t.category?` · <span class="cat-badge">${h(t.category)}</span>`:''}</td></tr>`).join('')}</tbody></table></div><p class="caption muted">İlk 15 kayıt gösteriliyor. Onay, tüm geçerli kayıtları kapsar.</p><form id="confirm-import" class="stack section-gap">${p.opening_cents!==null?`<label class="checkbox"><input type="checkbox" name="opening" ${target?.count===0?'checked':''} ${target?.count>0?'disabled':''}>Boş hesabın başlangıç bakiyesini dökümden al: ${money(p.opening_cents)}</label>`:''}<button class="primary" type="submit" ${p.errors.length||p.warnings.length||!p.new_count?'disabled':''}>${p.new_count} yeni işlemi aktar</button></form></section>`:''}<section class="panel"><h2>Aktarım geçmişi</h2>${state.batches.length?`<div class="table-wrap"><table><thead><tr><th>Hesap</th><th>Aktarım tarihi</th><th>Kayıt</th><th></th></tr></thead><tbody>${state.batches.map(b=>`<tr><td>${h(b.account_name)}</td><td>${day(b.created_at)}</td><td>${b.added}</td><td><button class="small danger" data-undo="${h(b.id)}">Geri al</button></td></tr>`).join('')}</tbody></table></div>`:'<p class="muted">Henüz aktarım yok.</p>'}</section>`;
}
function accountsView() {
  return `<div class="grid-two"><section class="panel"><h2>Hesapların</h2>${state.accounts.length?state.accounts.map(a=>`<div class="row account-row"><div><strong>${h(a.name)}</strong><p>${a.count} kayıt · Başlangıç ${money(a.opening_cents)}</p></div><strong>${money(a.balance_cents)}</strong></div>`).join(''):'<p class="empty">Banka veya nakit hesabını ekleyerek başla.</p>'}</section><section class="panel"><h2>Yeni hesap</h2><form id="account" class="stack"><label>Hesap adı<input name="name" placeholder="Örn. VakıfBank TL" required maxlength="80"></label><label>Başlangıç bakiyesi (TL)<input name="opening" value="0" inputmode="decimal" required></label><p class="caption muted">İlk banka dosyanda bakiye bilgisi varsa başlangıcı aktarım sırasında dökümden alabilirsin. Bu tutarı ayrıca gelir olarak ekleme.</p><button class="primary" type="submit">Hesap oluştur</button></form></section></div>`;
}
function settingsView() {
  return `<section class="panel"><h2>Verilerin senin kontrolünde</h2><p>Hesaplarını, işlemlerini ve bağlı fişlerini ZIP olarak indirebilirsin. Dosya kişisel finans bilgilerini içerir; güvenli bir yerde sakla.</p><button class="primary" data-action="export">Verilerimi indir</button><p class="caption muted section-gap">Bu dışa aktarım arşiv amaçlıdır. ZIP dosyasından otomatik geri yükleme bu sürümde yok.</p></section><section class="panel"><h2>Bu sürümde</h2><p>Hesaplar, manuel kayıt, banka dosyası aktarımı, deterministik kategori analizi, finans asistanı grafikleri ve işleme fiş bağlama kullanılabilir.</p><p class="muted">Sunucuda PaddleOCR ile fişten işletme, tarih, toplam ve kategori önerisi çıkarılır; onayla gider kaydedilir ve harcama özeti grafiklerine yansır.</p><p class="caption muted">Ücretsiz sunucu ilk istekte bekletebilir. Uzun süre kullanılmayan veritabanının yeniden açılması gerekebilir.</p></section><section class="panel"><h2>Gizlilik ve kullanım</h2><p>Veriler yalnızca hesabına giriş yapıldığında sunulur. Orijinal banka dosyası saklanmaz; işlem açıklamaları ve fişler kişisel bilgi içerebilir. Verilerin API, veritabanı ve dosya deposunu barındıran hizmetlerde işlenir.</p><p class="caption muted">Önizleme kayıtları 30 dakika sonra geçersiz olur ve sonraki aktarımda temizlenir. Oturum 8 saat geçerlidir. Tarayıcı finansal verileri çevrimdışı saklamaz. Parolanı unutursan uygulama yöneticisinden parola sıfırlamasını iste.</p><button data-action="logout">Çıkış yap</button></section><section class="panel"><h2>Hesabımı sil</h2><p>Hesabın, işlemlerin ve bağlı fişlerin silinir. Önce dışa aktarım almanı öneririz. İşlem geri alınamaz; daha önce alınmış yönetici yedekleri saklama süresi dolana kadar bulunabilir.</p><button class="danger" data-action="delete-me">Hesabımı ve verilerimi sil</button></section>`;
}
function applyDynamicStyles(container) {
  container.querySelectorAll('[data-width]').forEach(el => { el.style.width = el.dataset.width + '%'; });
  container.querySelectorAll('[data-color]').forEach(el => { el.style.backgroundColor = el.dataset.color; });
}
function render() {
  if (!state.token) {root.innerHTML=authView();return;}
  const contents={overview,income:incomeView,transactions:transactionsView,receipts:receiptView,imports:importsView,accounts:accountsView,settings:settingsView};
  root.innerHTML=`<div class="shell"><aside><div class="brand"><img src="./icon.svg" alt=""><span>budgie</span></div><nav aria-label="Ana menü">${Object.entries(pages).map(([key,label])=>`<button data-page="${key}" class="${state.page===key?'active':''}" ${state.page===key?'aria-current="page"':''}>${label}</button>`).join('')}</nav><div class="aside-bottom"><span class="tag">Kişisel finans</span><p>${h(state.email)}</p><button class="small quiet" data-action="logout">Çıkış yap</button></div></aside><main><header><div><p class="eyebrow">Finansal durumun</p><h1>${pages[state.page]}</h1><p class="muted caption">${state.page==='overview'?'Harcama özetini, kategori dağılımını ve finans asistanı grafiklerini incele.':'Kayıtlarını incele ve güncel tut.'}</p></div><span class="tag">İlk pilot · TL hesaplar</span></header>${contents[state.page]()}<footer class="footer">Budgie · Kayıtlarına dayalı finansal takip</footer></main></div>`;
  applyDynamicStyles(root);
}
async function refresh() {
  const query=new URLSearchParams();if(state.account)query.set('account_id',state.account);if(state.month)query.set('month',state.month);
  const tq=new URLSearchParams(query);tq.set('limit','50');tq.set('offset',String(state.offset));if(state.kind)tq.set('kind',state.kind);
  const [accounts,report,transactions,batches]=await Promise.all([api('/accounts'),api('/reports?'+query),api('/transactions?'+tq),api('/imports')]);
  state.accounts=accounts;state.report=report;state.transactions=transactions;state.batches=batches;render();
}
async function openIncomePage(month=state.recurringIncome?.payments.month || localToday().slice(0,7)) {
  const token=state.token;
  const previousPage=state.page;
  const income=await api('/recurring-income?'+new URLSearchParams({month}));
  if(state.token!==token || state.page!==previousPage)return;
  state.recurringIncome=income;
  state.page='income';
  state.offset=0;
  render();
}
async function refreshIncome(income) {
  if(state.page==='income' && state.recurringIncome===income)await openIncomePage(income.payments.month);
}
async function changeIncomePayment(incomeId, transactionId, form) {
  const income=state.recurringIncome;
  const path=`/recurring-income/${incomeId}/payments/${income.payments.month}`;
  await api(path,transactionId ? {method:'PUT',body:{transaction_id:transactionId}} : {method:'DELETE'});
  if(form?.isConnected)closeModal();
  await refreshIncome(income);
  toast(transactionId ? 'Ödeme eşleştirildi.' : 'Bağlantı kaldırıldı. Banka hareketi gelir olarak kaldı.');
}
function showTransactionForm() {
  document.querySelector('#detail-content').innerHTML=`<div class="panel-head"><h2>İşlem ekle</h2><button data-action="close">Kapat</button></div><form id="transaction" class="form-grid"><label>Hesap<select name="account" required>${options(state.account)}</select></label><label>Tarih<input type="date" name="date" value="${localToday()}" required></label><label>Tutar (TL)<input name="amount" placeholder="Gider için -250,00" inputmode="decimal" required></label><label>İşlem türü<select name="kind">${kinds('expense')}</select></label><label>Kategori<input name="category" maxlength="80" placeholder="Boş bırakılırsa otomatik belirlenir" list="tx-categories"></label><label>Açıklama<input name="description" maxlength="2000" placeholder="Örn. Migros alışverişi, İGDAŞ fatura"></label>${categoryDatalist('tx-categories')}<button class="primary full" type="submit">Kaydet</button></form>`;
  modal.showModal();
}
async function detail(id) {
  const tx=state.transactions.items.find(t=>t.id===id);if(!tx)return;
  const receipts=await api(`/transactions/${id}/receipts`);
  state.receiptUrls.forEach(URL.revokeObjectURL);state.receiptUrls=[];
  const initialKind = tx.kind === 'unclassified' && tx.suggested_kind && tx.suggested_kind !== 'unclassified' ? tx.suggested_kind : tx.kind;
  const initialCat = tx.category || tx.suggested_category || '';
  document.querySelector('#detail-content').innerHTML=`<div class="panel-head"><h2>İşlem detayı</h2><button data-action="close">Kapat</button></div><p class="value ${tx.amount_cents>=0?'positive':'negative'}">${money(tx.amount_cents)}</p><p class="muted">${day(tx.booked_at)} · ${h(tx.account_name)}</p><p class="description">${h(tx.description)}</p>${!tx.category && tx.suggested_category ? `<p class="caption positive">Deterministik kategori önerisi: <strong>${h(tx.suggested_category)}</strong></p>` : ''}<form id="classification" data-id="${h(id)}" class="form-grid section-gap"><label>İşlem türü<select name="kind">${kinds(initialKind)}</select></label><label>Kategori<input name="category" value="${h(initialCat)}" maxlength="80" list="detail-categories" placeholder="Boş bırakılırsa otomatik belirlenir"></label>${categoryDatalist('detail-categories')}<button class="primary full" type="submit">Sınıflandırmayı kaydet</button></form>${receipts.filter(r=>r.ocr_text).map(r=>`<details class="section-gap"><summary>Kaydedilen fiş metni</summary><pre class="ocr-saved-text">${h(r.ocr_text)}</pre></details>`).join('')}<h3 class="section-gap">Bağlı fişler</h3><p class="caption muted">Fiş bu kayda eklenir; ikinci bir harcama oluşturmaz. Yeni fişten gider oluşturmak için Fişten gider bölümünü kullan.</p><div class="receipt-list">${receipts.map(r=>`<div class="receipt-card"><img id="receipt-${h(r.id)}" alt="Bağlı fiş görseli"><button class="danger small" data-remove-receipt="${h(r.id)}" data-tx="${h(id)}">Fişi kaldır</button></div>`).join('')}</div><form id="receipt" data-id="${h(id)}" class="stack section-gap"><label>Fiş fotoğrafı<input type="file" name="file" accept="image/jpeg,image/png,image/webp" required></label><button type="submit">Fişi bu işleme bağla</button></form>${!tx.batch_id?`<button class="danger section-gap" data-delete-tx="${h(id)}">Manuel işlemi sil</button>`:''}`;
  if(!modal.open)modal.showModal();
  for(const receipt of receipts) {
    try {const blob=await api('/receipts/'+receipt.id,{blob:true});const url=URL.createObjectURL(blob);state.receiptUrls.push(url);const image=document.getElementById('receipt-'+receipt.id);if(image)image.src=url;}
    catch(error){toast(error.message,true);}
  }
}
async function handleSubmit(event) {
  event.preventDefault();const form=event.target;const data=new FormData(form);const button=form.querySelector('button[type="submit"]');
  if(button)button.disabled=true;
  try {
    if(form.id==='scan-receipt') {await scanReceipt(form);}
    else if(form.id==='receipt-expense') {await saveReceiptExpense(form);}
    else if(form.id==='auth') {
      const body=Object.fromEntries(data);
      if(state.authMode==='register') {await api('/auth/register',{method:'POST',body});state.authMode='login';render();toast('Hesabın oluşturuldu. Giriş yapabilirsin.');}
      else {const result=await api('/auth/login',{method:'POST',body});state.token=result.access_token;state.email=result.email;state.page='overview';try {await refresh();} catch(error){clearSession();render();throw error;}}
    } else if(form.id==='account') {await api('/accounts',{method:'POST',body:{name:data.get('name'),opening_cents:cents(data.get('opening'))}});await refresh();toast('Hesap oluşturuldu.');}
    else if(form.id==='recurring-income' || form.id==='edit-recurring-income') {
      const income=state.recurringIncome;
      const id=form.dataset.id;
      const source=data.get('source');
      const monthly_amount_cents=cents(data.get('amount'));
      if(monthly_amount_cents<=0 || monthly_amount_cents>10**12)throw new Error('0,01 TL ile 10 milyar TL arasında bir tutar girin.');
      const body={source,monthly_amount_cents};
      await api(id ? `/recurring-income/${id}` : '/recurring-income',{method:id?'PUT':'POST',body});
      if(id && form.isConnected)closeModal();
      if(!id)form.reset();
      await refreshIncome(income);
      toast(id ? 'Gelir güncellendi.' : 'Gelir eklendi.');
    }
    else if(form.id==='income-period') {await openIncomePage(data.get('month'));}
    else if(form.id==='match-income-payment') {await changeIncomePayment(form.dataset.id,data.get('transaction'),form);}
    else if(form.id==='filters') {state.account=data.get('account');state.month=data.get('month');state.kind=data.get('kind')||'';state.offset=0;await refresh();}
    else if(form.id==='upload') {
      const file=data.get('file');
      if(file.size>8*1024*1024)throw new Error('Dosya en fazla 8 MB olabilir.');
      const body=new FormData();body.append('file',file);
      const account=data.get('account');
      const result=await api(`/imports/${account}/preview`,{method:'POST',body});
      state.preview={...result,account_id:result.account_id ?? account};
      if(account==='first' && result.account_id)await refresh();
      else render();
    }
    else if(form.id==='confirm-import') {
      const preview=state.preview;
      const result=await api(`/imports/${preview.id}/confirm`,{method:'POST',body:{use_statement_opening:data.get('opening')==='on'}});
      state.preview=null;
      if (result.fast_review_count) {
        state.page='transactions';state.account=preview.account_id;state.month='';state.kind='unclassified';state.offset=0;
      }
      await refresh();
      toast(`${result.added} işlem aktarıldı, ${result.skipped} mevcut kayıt atlandı.`);
    }
    else if(form.id==='transaction') {await api('/transactions',{method:'POST',body:{account_id:data.get('account'),booked_at:data.get('date'),amount_cents:cents(data.get('amount')),kind:data.get('kind'),category:data.get('category'),description:data.get('description')}});closeModal();await refresh();toast('İşlem eklendi ve harcama özeti güncellendi.');}
    else if(form.id==='classification') {await api('/transactions/'+form.dataset.id,{method:'PATCH',body:{kind:data.get('kind'),category:data.get('category')}});closeModal();await refresh();toast('Sınıflandırma kaydedildi.');}
    else if(form.id==='receipt') {const body=new FormData();body.append('file',data.get('file'));await api(`/transactions/${form.dataset.id}/receipts`,{method:'POST',body});await refresh();await detail(form.dataset.id);toast('Fiş bağlandı.');}
  } catch(error){toast(error.message,true);} finally{if(button)button.disabled=false;}
}
async function handleClick(event) {
  const button=event.target.closest('button');if(!button)return;
  try {
    if(button.dataset.action==='discard-receipt') {discardReceipt();clearReceiptSource();render();}
    else if(button.dataset.action==='receipt-preview') {button.disabled=true;try{await updateReceiptPreview();}finally{button.disabled=false;}}
    else if(button.dataset.action==='find-receipt-match') {button.disabled=true;try{await findReceiptMatch();}finally{button.disabled=false;}}
    else if(button.dataset.topic) {state.assistantTopic=button.dataset.topic;render();}
    else if(button.dataset.action==='auto-classify') {
      const label=button.textContent;
      button.disabled=true;
      button.setAttribute('aria-busy','true');
      button.textContent='Dolduruluyor…';
      try {
        const res=await api('/transactions/auto-classify',{method:'POST',body:{account_id:state.account||null,month:state.month||null,only_unclassified:true}});
        state.offset=0;
        await refresh();
        toast(res.updated_count ? `${res.updated_count} hareket güncellendi.` : 'Otomatik doldurulacak hareket kalmadı.');
      } finally {
        button.textContent=label;
        button.removeAttribute('aria-busy');
        button.disabled=false;
      }
    }
    else if(button.dataset.page==='income') {await openIncomePage();}
    else if(button.dataset.page) {state.page=button.dataset.page;state.offset=0;await refresh();}
    else if(button.dataset.auth) {state.authMode=button.dataset.auth;render();}
    else if(button.dataset.detail) await detail(button.dataset.detail);
    else if(button.dataset.selectPayment) {showPaymentSelection(button.dataset.selectPayment);}
    else if(button.dataset.matchIncome || button.dataset.unlinkPayment) {
      button.disabled=true;
      try {await changeIncomePayment(button.dataset.matchIncome || button.dataset.unlinkPayment,button.dataset.paymentId);}
      finally {button.disabled=false;}
    }
    else if(button.dataset.editIncome) {
      const item=state.recurringIncome.items.find(entry=>entry.id===button.dataset.editIncome);
      if(item)showIncomeEdit(item);
    }
    else if(button.dataset.deleteIncome && confirm('Bu düzenli gelir kaydı silinsin mi?')) {
      const income=state.recurringIncome;
      button.disabled=true;
      try {
        await api(`/recurring-income/${button.dataset.deleteIncome}`,{method:'DELETE'});
        await refreshIncome(income);
        toast('Gelir silindi.');
      } finally {button.disabled=false;}
    }
    else if(button.dataset.undo && confirm('Bu aktarımın tüm işlemleri kaldırılacak. Geri almak istiyor musun?')) {await api('/imports/'+button.dataset.undo,{method:'DELETE'});state.preview=null;await refresh();toast('Aktarım geri alındı.');}
    else if(button.dataset.removeReceipt && confirm('Bu fişi kaldırmak istiyor musun?')) {await api('/receipts/'+button.dataset.removeReceipt,{method:'DELETE'});await refresh();await detail(button.dataset.tx);}
    else if(button.dataset.deleteTx && confirm('Bu manuel işlem silinsin mi?')) {await api('/transactions/'+button.dataset.deleteTx,{method:'DELETE'});closeModal();await refresh();}
    else if(button.dataset.action==='close') closeModal();
    else if(button.dataset.action==='new-transaction') {if(!state.accounts.length)throw new Error('Önce hesap oluştur.');showTransactionForm();}
    else if(button.dataset.action==='logout') {try{await api('/auth/logout',{method:'POST'});}finally{clearSession();render();}}
    else if(button.dataset.action==='reset-filters') {state.account='';state.month='';state.kind='';state.offset=0;await refresh();}
    else if(button.dataset.action==='unclassified') {state.page='transactions';state.kind='unclassified';state.offset=0;await refresh();}
    else if(button.dataset.action==='next') {state.offset+=50;await refresh();}
    else if(button.dataset.action==='previous') {state.offset=Math.max(0,state.offset-50);await refresh();}
    else if(button.dataset.action==='export') {button.disabled=true;try{const blob=await api('/export',{blob:true});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='budgie-export.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}finally{button.disabled=false;}}
    else if(button.dataset.action==='delete-me') {const password=prompt('Hesabını ve tüm verilerini silmek için parolanı gir. Bu işlem geri alınamaz.');if(password){await api('/me',{method:'DELETE',body:{password}});clearSession();render();toast('Hesabın ve verilerin silindi.');}}
  } catch(error){toast(error.message,true);}
}
document.addEventListener('submit',handleSubmit);
document.addEventListener('click',handleClick);
modal.addEventListener('cancel',()=>{state.receiptUrls.forEach(URL.revokeObjectURL);state.receiptUrls=[];});
window.addEventListener('offline',()=>toast('Çevrimdışısın. İşlem yapmak için internet bağlantısı gerekli.',true));
if('serviceWorker' in navigator && location.protocol!=='file:')navigator.serviceWorker.register('./sw.js').catch(()=>{});
render();

document.addEventListener('change',event=>{if(event.target.matches('#scan-receipt input[type=file]'))updateReceiptPreview().catch(error=>toast(error.message,true));});
document.addEventListener('input',event=>{
  if(event.target.matches('#transaction input[name="description"], #receipt-expense input[name="merchant"]') && window.BudgieReceipt?.categorize) {
    const form = event.target.form;
    const catInput = form?.elements?.category;
    if(catInput && (!catInput.value || catInput.dataset.auto === 'true')) {
      const suggested = window.BudgieReceipt.categorize(event.target.value);
      if(suggested) { catInput.value = suggested; catInput.dataset.auto = 'true'; }
    }
  } else if(event.target.matches('input[name="category"]')) {
    event.target.dataset.auto = 'false';
  }
});
