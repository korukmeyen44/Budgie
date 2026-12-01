/* Integrates server OCR with the existing authenticated expense API. */
let receiptDraft=null;
let receiptRun=0;
let receiptSource=null;
let previewRun=0;
function clearReceiptSource(){previewRun++;if(receiptSource?.url)URL.revokeObjectURL(receiptSource.url);receiptSource=null;}
function imageOptions(form){const d=new FormData(form);return {rotation:Number(d.get('rotation')||0),angle:Number(d.get('angle')||0),left:Number(d.get('left')||0),top:Number(d.get('top')||0),right:Number(d.get('right')||0),bottom:Number(d.get('bottom')||0),deskew:d.get('deskew')==='on',forceRetry:d.get('retry')==='on'};}
function imageControls(){const s=receiptSource?.options||{};return `<details id="image-controls"><summary>Görüntüyü düzelt: kırpma ve döndürme</summary><p class="caption muted">Kenarları yüzde olarak kırp. Önizlemeyi kontrol et; küçük otomatik eğiklik düzeltmesi okuma sırasında uygulanır.</p><div class="form-grid"><label>Yön<select name="rotation">${[0,90,180,270].map(v=>`<option value="${v}" ${Number(s.rotation||0)===v?'selected':''}>${v}°</option>`).join('')}</select></label><label>İnce açı (−10 … +10°)<input name="angle" type="number" min="-10" max="10" step="0.5" value="${s.angle||0}"></label>${[['left','Sol'],['top','Üst'],['right','Sağ'],['bottom','Alt']].map(([k,label])=>`<label>${label} kırpma (%)<input name="${k}" type="number" min="0" max="90" step="1" value="${s[k]||0}"></label>`).join('')}</div><label class="checkbox"><input name="deskew" type="checkbox" ${s.deskew===false?'':'checked'}>Küçük eğikliği otomatik düzelt (±6°)</label><label class="checkbox"><input name="retry" type="checkbox" ${s.forceRetry?'checked':''}>Zor fiş: ikinci okumayı her zaman dene</label><button type="button" data-action="receipt-preview">Önizlemeyi güncelle</button></details><img id="receipt-source-preview" class="source-preview" ${receiptSource?.url?`src="${h(receiptSource.url)}"`:'hidden'} alt="Kırpma ve döndürme önizlemesi">`;}
async function updateReceiptPreview(){const form=document.querySelector('#scan-receipt'),file=form.elements.file.files[0]||receiptSource?.file;if(!file)return;const run=++previewRun,settings=imageOptions(form);const result=await BudgieImage.prepare(file,settings,true);const blob=await new Promise(resolve=>result.canvas.toBlob(resolve,'image/jpeg',.8));if(run!==previewRun||!blob)return;if(receiptSource?.url)URL.revokeObjectURL(receiptSource.url);receiptSource={file,options:settings,url:URL.createObjectURL(blob)};const img=document.querySelector('#receipt-source-preview');if(img){img.src=receiptSource.url;img.hidden=false;}}
function discardReceipt() {
  receiptRun++;BudgieOCR.cancel().catch(()=>{});
  if(receiptDraft?.url)URL.revokeObjectURL(receiptDraft.url);
  receiptDraft=null;
}
function receiptView() {
  const d=receiptDraft;
  return `<section class="panel"><h2>Fişten gider ekle</h2><p class="muted">Fotoğraf okunmak üzere Budgie sunucusuna gönderilir. PaddleOCR alanları önerir; gider ve fiş yalnızca onayından sonra kaydedilir.</p><form id="scan-receipt" class="stack"><label>Fiş fotoğrafı<input name="file" type="file" accept="image/jpeg,image/png,image/webp" ${receiptSource?'':'required'}></label>${imageControls()}<div class="toolbar"><button class="primary" type="submit">Fişi oku</button><button type="button" data-action="discard-receipt">Temizle / iptal et</button></div><p id="ocr-progress" class="caption muted" role="status" aria-live="polite">${d?'Okuma tamamlandı. Alanları kontrol et.':'İlk okumada sunucudaki OCR modelleri hazırlanır; biraz sürebilir.'}</p></form></section>${d?`<section class="panel"><h2>Gideri kontrol et</h2><p class="caption muted">${d.attempts} okuma · Eğiklik düzeltmesi: ${(d.angle||0).toFixed(1)}°. Okuma puanları doğruluk yüzdesi değildir.</p><p class="caption muted">Alan puanları: işletme ${d.fields.field_confidence.merchant===null?'yok':Math.round(d.fields.field_confidence.merchant)}, tarih ${d.fields.field_confidence.date===null?'yok':Math.round(d.fields.field_confidence.date)}, toplam ${d.fields.field_confidence.total===null?'yok':Math.round(d.fields.field_confidence.total)}. Tüm alanları fişle karşılaştır.</p><div class="notice">OCR sonucu bir öneridir. Özellikle toplam tutarı ve tarihi fişle karşılaştır. Kayıt, onayına kadar rapora eklenmez.</div>${d.fields.warnings.length?`<div class="notice">${d.fields.warnings.map(h).join('<br>')}</div>`:''}<div class="receipt-review"><img class="receipt-preview" src="${h(d.url)}" alt="Okunan fiş"><form id="receipt-expense" class="stack"><label>Ödeme hesabı<select name="account" required>${options(state.account|| (state.accounts.length===1?state.accounts[0].id:''))}</select></label><label>İşletme<input name="merchant" value="${h(d.fields.merchant)}" maxlength="200" required></label><div class="form-grid"><label>Fiş tarihi<input name="date" type="date" value="${h(d.fields.date)}" required></label><label>Toplam gider (TL)<input name="total" inputmode="decimal" value="${d.fields.total_cents===null?'':(d.fields.total_cents/100).toFixed(2).replace('.',',')}" required></label></div><label>Kategori<input name="category" maxlength="80" value="${h(d.fields.category)}" placeholder="Boş bırakılırsa otomatik belirlenir" list="expense-categories"></label><datalist id="expense-categories">${(window.BudgieReceipt?.CATEGORIES||['Market','Yeme içme','Ulaşım','Faturalar','Konut & Kira','Sağlık & Bakım','Alışveriş & Giyim','Teknoloji & Ev','Online Alışveriş','Abonelikler','Eğitim & Kültür','Tatil & Konaklama','Vergi & Harç','Banka & Masraf']).map(c=>`<option value="${h(c)}"></option>`).join('')}</datalist><button type="button" data-action="find-receipt-match">Mevcut giderlerle eşleştir</button><p class="caption muted" id="receipt-match-status">Aynı harcama banka dökümünde varsa mevcut kaydı seç. Kart borcu ödemeleri eşleştirilmez.</p><label>Kayıt seçimi<select name="existing" required><option value="">Önce mevcut giderleri kontrol et</option></select></label><details><summary>Okunan metni incele / düzelt</summary><label>Fiş metni<textarea name="ocr_text" rows="9" maxlength="20000">${h(d.text)}</textarea></label></details><label class="checkbox"><input type="checkbox" required>İşletme, tarih, tutar ve kayıt seçimini kontrol ettim.</label><button class="primary" type="submit">Onayla ve gideri kaydet</button></form></div></section>`:''}`;
}
async function scanReceipt(form) {
  const selected=new FormData(form).get('file');const file=selected?.size?selected:receiptSource?.file;
  const settings=imageOptions(form);
  discardReceipt();const run=receiptRun;
  const button=form.querySelector('button[type="submit"]');button.disabled=true;
  const locked=[...form.querySelectorAll('input,select,button[data-action="receipt-preview"]')];locked.forEach(control=>control.disabled=true);
  const status=document.querySelector('#ocr-progress');
  try {
    const result=await BudgieOCR.recognize(file,message=>{if(run===receiptRun&&status.isConnected)status.textContent=message;},settings);
    if(run!==receiptRun||!state.token)return;
    if(!result.text.trim())throw new Error('Fişte metin bulunamadı. Daha net bir fotoğraf çek.');
    const fields=result.fields;
    if(result.confidence<65)fields.warnings.push('Okuma kalitesi düşük olabilir; tüm alanları dikkatle kontrol et.');
    if(!receiptSource)receiptSource={file,options:settings};else receiptSource.options=settings;
    const corrected=await BudgieImage.prepare(file,{...settings,angle:result.angle,deskew:false},true);
    const reviewBlob=await new Promise(resolve=>corrected.canvas.toBlob(resolve,'image/jpeg',.9));
    if(run!==receiptRun||!state.token)return;
    if(receiptSource.url)URL.revokeObjectURL(receiptSource.url);
    receiptSource.url=URL.createObjectURL(reviewBlob||file);
    receiptDraft={file,url:URL.createObjectURL(reviewBlob||file),text:result.text.slice(0,20000),fields,key:crypto.randomUUID(),attempts:result.attempts,angle:result.angle};
    render();
  } catch(error) {if(run===receiptRun){if(status.isConnected)status.textContent='Fiş okunamadı. '+error.message;throw error;}} finally {button.disabled=false;locked.forEach(control=>control.disabled=false);}
}
function reviewValues(form) {
  const data=new FormData(form);const total=cents(data.get('total'));
  if(total<=0)throw new Error('Toplam gider sıfırdan büyük olmalı.');
  if(!data.get('account')||!data.get('date'))throw new Error('Ödeme hesabını ve fiş tarihini seç.');
  return {account_id:data.get('account'),booked_at:data.get('date'),total_cents:total};
}
async function findReceiptMatch() {
  const form=document.querySelector('#receipt-expense');const fields=reviewValues(form);
  const query=new URLSearchParams(fields);
  const matches=await api('/receipt-matches?'+query);
  const select=form.elements.existing;
  select.innerHTML='<option value="">Kayıt seçimini yapın</option><option value="new">Yeni gider oluştur</option>'+matches.map(m=>`<option value="${h(m.id)}">${day(m.booked_at)} · ${h(m.description.slice(0,80))}</option>`).join('');
  if(!matches.length)select.value='new';
  receiptDraft.matchFields=JSON.stringify(fields);
  document.querySelector('#receipt-match-status').textContent=matches.length?`${matches.length} olası kayıt bulundu. Var olan gideri seç veya ayrı bir alışverişse yeni gider oluştur.`:'Aynı hesapta, tutarda ve yakın tarihte kayıt bulunamadı. Yeni gider oluşturulacak.';
}
async function saveReceiptExpense(form) {
  if(!receiptDraft)throw new Error('Önce fişi oku.');
  const fields=reviewValues(form);const data=new FormData(form);
  if(receiptDraft.matchFields!==JSON.stringify(fields))throw new Error('Hesap, tarih veya tutar değişti. Mevcut giderleri tekrar kontrol et.');
  if(!data.get('existing'))throw new Error('Yeni gider veya mevcut kayıt seç.');
  const details={...fields,request_key:receiptDraft.key,merchant:data.get('merchant'),category:data.get('category'),ocr_text:data.get('ocr_text'),existing_transaction_id:data.get('existing')==='new'?null:data.get('existing')};
  const body=new FormData();body.append('file',receiptDraft.file);body.append('details',JSON.stringify(details));
  await api('/receipt-expenses',{method:'POST',body});
  discardReceipt();clearReceiptSource();state.page='transactions';state.account=fields.account_id;state.month=fields.booked_at.slice(0,7);state.kind='';state.offset=0;
  await refresh();toast('Fiş ve gider kaydedildi. Harcama özeti güncellendi.');
}
