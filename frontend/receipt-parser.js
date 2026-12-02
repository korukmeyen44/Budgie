/* OCR fields remain suggestions until confirmed. Scores are not probabilities. */
(function(scope){
 'use strict';
 const norm=s=>String(s||'').replace(/ı/g,'i').replace(/İ/g,'I').replace(/ş/g,'s').replace(/Ş/g,'S').replace(/ğ/g,'g').replace(/Ğ/g,'G').replace(/ü/g,'u').replace(/Ü/g,'U').replace(/ö/g,'o').replace(/Ö/g,'O').replace(/ç/g,'c').replace(/Ç/g,'C').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toUpperCase();
 const digits=s=>String(s).replace(/[Oo]/g,'0').replace(/[Il|]/g,'1');
 const CATEGORIES=['Market','Yeme içme','Ulaşım','Faturalar','Konut & Kira','Sağlık & Bakım','Alışveriş & Giyim','Teknoloji & Ev','Online Alışveriş','Abonelikler','Eğitim & Kültür','Tatil & Konaklama','Vergi & Harç','Banka & Masraf'];
 const TITLE_RULES=[
  ['Market',/YEMEKSEPETI\s*MARKET|BANABI|GETIR\s*(BUYUK|CARSI|SU)|MIGROS\s*SANAL|ISTEGELSIN|TARIM\s*KREDI|MACRO\s*CENTER|FILE\s*MARKET|METRO\s*GROSS|\bMIGROS\b|\bBIM\b|\bA\s*101\b|\bSOK\b|CARREFOUR|SUPERMARKET|HIPERMARKET|\bMARKET\b|BAKKAL|MANAV|KASAP|SARKUTERI|KURUYEMIS|\bFIRIN\b|DAMACANA/],
  ['Yeme içme',/TRENDYOL\s*YEMEK|MIGROS\s*YEMEK|GETIR\s*YEMEK|YEMEK\s*SEPETI|YEMEKSEPETI|STARBUCKS|KAHVE\s*DUNYASI|ESPRESSO\s*LAB|ESPRESSOLAB|CAFFE\s*NERO|TCHIBO|MCDONALD|BURGER\s*KING|\bKFC\b|POPEYES|DOMINO|RESTORAN|RESTAURANT|LOKANTA|\bKAFE\b|\bCAFE\b|KAHVE|KEBAP|PIDE|LAHMACUN|BURGER|PIZZA|DONER|KOFTE|SUSHI|MEYHANE|BISTRO|BUFE|PASTANE|BAKLAVA|TATLI|DONDURMA|SIMIT|KANTIN|YEMEKHANE|ADISYON/],
  ['Konut & Kira',/EV\s*KIRA|KONUT\s*KIRA|ISYERI\s*KIRA|\bKIRA\b|DEPOZITO|\bDASK\b|KONUT\s*SIGORTA|EMLAK|TAPU|TADILAT|TAMIRAT|TESISAT|CILINGIR|NAKLIYAT/],
  ['Faturalar',/DOGALGAZ|ELEKTRIK|SU\s*FATURA|INTERNET\s*FATURA|TELEFON\s*FATURA|IGDAS|\bISKI\b|\bASKI\b|\bIZSU\b|\bBUSKI\b|ENERJISA|CK\s*BOGAZICI|GEDIZ|AYDEM|SEPAS|BASKENTGAZ|TURK\s*TELEKOM|TURKCELL|VODAFONE|SUPERONLINE|KABLONET|TURKNET|MILLENICOM|DIGITURK|D-SMART|FATURA|SITE\s*YONETIM|\bAIDAT\b/],
  ['Abonelikler',/NETFLIX|SPOTIFY|YOUTUBE|ICLOUD|APPLE\.COM\/BILL|APP\s*STORE|GOOGLE\s*PLAY|GOOGLE\s*ONE|AMAZON\s*PRIME|DISNEY|BLUTV|EXXEN|\bTOD\b|\bGAIN\b|\bMUBI\b|CHATGPT|OPENAI|CLAUDE|ANTHROPIC|GITHUB|ADOBE|MICROSOFT\s*365|OFFICE\s*365|PLAYSTATION|XBOX|STEAM|EPIC\s*GAMES|DISCORD|CANVA|NOTION|DROPBOX|ABONELIK/],
  ['Ulaşım',/AKARYAKIT|PETROL\s*OFISI|TURKIYE\s*PETROLLERI|\bOPET\b|\bSHELL\b|\bBP\b|AYTEMIZ|TOTAL\s*ENERGIES|LUKOIL|PETROL|BENZIN|MOTORIN|KURSUNSUZ|OTOGAZ|\bLPG\b|ISTANBULKART|KENTKART|BASKENTKART|IZMIRIM|\bIETT\b|MARMARAY|METROBUS|TRAMVAY|AVRASYA\s*TUNEL|\bHGS\b|\bOGS\b|OTOYOL|KOPRU|OTOPARK|ISPARK|BITAKSI|\bTAKSI\b|\bUBER\b|\bMARTI\b|BINBIN|KAMIL\s*KOC|PAMUKKALE|METRO\s*TURIZM|OBILET|ENUYGUN|TURK\s*HAVA\s*YOLLARI|\bTHY\b|PEGASUS|\bAJET\b|ANADOLUJET|SUNEXPRESS|HAVAYOLU|UCAK|\bTCDD\b|\bYHT\b|TREN\s*BILET|\bIDO\b|\bBUDO\b|VAPUR|ARAC\s*KIRALAMA|TIKTAK|MOOV|ULASIM|OTO\s*YIKAMA|OTO\s*SERVIS/],
  ['Sağlık & Bakım',/ECZANE|ECZACI|\bILAC\b|RECETE|HASTANE|KLINIK|POLIKLINIK|MUAYENE|DOKTOR|DIS\s*HEKIM|DENTAL|OPTIK|GOZLUK|\bLENS\b|LABORATUVAR|TAHLIL|RONTGEN|MEDIKAL|SAGLIK|PSIKOLOG|TERAPI|DIYETISYEN|VETERINER|GRATIS|WATSONS|ROSSMANN|EVE\s*SHOP|SEPHORA|FLORMAR|KOZMETIK|PARFUM|KUAFOR|BERBER|GUZELLIK|MACFIT|SPOR\s*SALON|FITNESS|PILATES/],
  ['Eğitim & Kültür',/UNIVERSITE|OKUL|KOLEJ|KRES|ANAOKULU|DERSHANE|\bKURS\b|EGITIM|AKADEMI|OSYM|SINAV|KITAPYURDU|BKM\s*KITAP|IDEFIX|D&R|KITABEVI|\bKITAP\b|KIRTASIYE|FOTOKOPI|CINEVERSE|SINEMA|BILETIX|PASSO|BILETINIAL|BUBILET|TIYATRO|KONSER|FESTIVAL|MUZE|SERGI/],
  ['Teknoloji & Ev',/TEKNOSA|MEDIAMARKT|MEDIA\s*MARKT|VATAN\s*BILGISAYAR|ITOPYA|SINERJI|APPLE\s*STORE|DYSON|ARCELIK|\bBEKO\b|VESTEL|BOSCH|SIEMENS|PHILIPS|\bIKEA\b|KOCTAS|BAUHAUS|TEKZEN|VIVENSE|DOGTAS|YATAS|ISTIKBAL|BELLONA|ENGLISH\s*HOME|MADAME\s*COCO|KARACA|BERNARDO|TEFAL|PASABAHCE|ZUCCACIYE|MOBILYA|BEYAZ\s*ESYA|ELEKTRONIK|BILGISAYAR|HIRDAVAT/],
  ['Alışveriş & Giyim',/LC\s*WAIKIKI|\bLCW\b|DEFACTO|KOTON|\bMAVI\b|\bZARA\b|BERSHKA|PULL\s*&\s*BEAR|STRADIVARIUS|MASSIMO\s*DUTTI|H&M|\bMANGO\b|BOYNER|BEYMEN|NETWORK|VAKKO|IPEKYOL|US\s*POLO|PIERRE\s*CARDIN|KIGILI|ALTINYILDIZ|COLINS|DECATHLON|\bNIKE\b|ADIDAS|\bPUMA\b|SKECHERS|\bFLO\b|DEICHMANN|KEMAL\s*TANCA|ATASAY|ALTINBAS|PANDORA|KUYUM|EBEBEK|TOYZZ|OYUNCAK|PETSHOP|GIYIM|TEKSTIL|AYAKKABI|CANTA|TERZI|KURU\s*TEMIZLEME|MAGAZA|BUTIK/],
  ['Tatil & Konaklama',/BOOKING|AIRBNB|ETSTUR|ETS\s*TUR|JOLLY|SETUR|TATILBUDUR|TATILSEPETI|GEZINOMI|KONAKLAMA|PANSIYON|RESORT|\bOTEL\b|\bHOTEL\b|\bTATIL\b|SEYAHAT|VIZE/],
  ['Online Alışveriş',/TRENDYOL|HEPSIBURADA|AMAZON|\bN11\b|CICEKSEPETI|PAZARAMA|PTTAVM|DOLAP|GARDROPS|SAHIBINDEN|ALIEXPRESS|\bTEMU\b|E-TICARET|IYZICO|PAYTR/],
  ['Vergi & Harç',/KAMBIYO|BSMV|KKDF|DAMGA\s*VERGISI|STOPAJ|\bMTV\b|TRAFIK\s*CEZA|VERGI|NOTER|\bHARC\b|\bSGK\b|BAGKUR/],
  ['Banka & Masraf',/EFT\s*UCRET|FAST\s*UCRET|HAVALE\s*UCRET|ISLETIM\s*UCRET|KART\s*AIDAT|KOMISYON|MASRAF|GECIKME\s*FAIZ/]
 ];
 const BODY_CLUES=[
  ['Ulaşım',/\b(KURSUNSUZ\s*95|MOTORIN|OTOGAZ|POMPA\s*NO|PLAKA\s*NO|OTOPARK\s*UCRETI)\b/],
  ['Sağlık & Bakım',/\b(ECZANE|ECZACI|RECETE\s*NO|ILAC\s*KATILIM|MUAYENE\s*UCRETI)\b/],
  ['Yeme içme',/\b(ADISYON|MASA\s*NO|GARSON|SERVIS\s*UCRETI|ESPRESSO|LATTE|CAPPUCCINO|AMERICANO|LAHMACUN|ISKENDER)\b/],
  ['Market',/\b(ALISVERIS\s*POSETI|PLASTIK\s*POSET|MANAV\s*REyon|SUT\s*URUNLERI|TAM\s*BUGDAY\s*EKMEK)\b/],
  ['Faturalar',/\b(SON\s*ODEME\s*TARIHI|ABONE\s*NO|SAYAC\s*NO|TUKETIM\s*BEDELI)\b/],
  ['Tatil & Konaklama',/\b(ODA\s*NO|CHECK-IN|CHECK-OUT|KONAKLAMA\s*BEDELI)\b/]
 ];
 function categorize(merchant,bodyText=''){
  const title=norm(merchant);
  for(const [cat,re] of TITLE_RULES)if(re.test(title))return cat;
  const body=norm(bodyText);
  if(body){
   for(const [cat,re] of BODY_CLUES)if(re.test(body))return cat;
   for(const [cat,re] of TITLE_RULES)if(re.test(body))return cat;
  }
  if(/\bGIDA\b/.test(title)||/\bGIDA\b/.test(body))return 'Market';
  return '';
 }
 function amount(s){s=digits(s).replace(/[₺*\s]/g,'').replace(/(?:TL|TRY)$/i,'');if(!/^\d[\d.,]*[.,]\d{2}$/.test(s))return null;const p=Math.max(s.lastIndexOf(','),s.lastIndexOf('.')),v=Number(s.slice(0,p).replace(/[.,]/g,''))*100+Number(s.slice(p+1));return Number.isSafeInteger(v)&&v>0&&v<=1e12?v:null;}
 const tokens=s=>String(s).match(/[\dOoIl][\dOoIl.,]*[.,][\dOoIl]{2}(?![\dOoIl])/g)||[];
 function linesFrom(data){const ls=(data?.blocks||[]).flatMap(b=>(b.paragraphs||[]).flatMap(p=>p.lines||[]));return ls.length?ls.map(l=>({...l,text:l.text||l.words?.map(w=>w.text).join(' ')||''})).filter(l=>l.text.trim()):String(data?.text||data||'').split(/\r?\n/).map(text=>({text:text.trim()})).filter(l=>l.text);}
 function tokenConfidence(line,token){const w=line.words?.find(w=>digits(w.text).replace(/[^\d.,]/g,'').includes(digits(token)));return Number.isFinite(w?.confidence)?w.confidence:Number.isFinite(line.confidence)?line.confidence:null;}
 function parse(input){
  const lines=linesFrom(input),text=lines.map(l=>l.text).join('\n'),warnings=[],candidates=[];
  const field_confidence={merchant:null,date:null,total:null};
  for(let i=0;i<lines.length;i++){
   const line=lines[i],label=norm(line.text);
   if(/KDV|ARA\s*TOPLAM|TOPLAM\s*(INDIRIM|ISKONTO)|VERGI|PARA\s*UST/.test(label))continue;
   const priority=/GENEL\s*T[O0]PLAM|ODENECEK|T[O0]PLAM\s*TUTAR|GRAND\s*TOTAL/.test(label)?3:/\bT[O0]PLAM\b|\bTOTAL\b/.test(label)?2:0;
   if(!priority)continue;
   let source=line,token=tokens(line.text).at(-1);
   if(!token&&line.bbox){
    const aligned=lines.filter(l=>l!==line&&l.bbox&&l.bbox.x0>=line.bbox.x1&&Math.abs((l.bbox.y0+l.bbox.y1-line.bbox.y0-line.bbox.y1)/2)<Math.max(10,(line.bbox.y1-line.bbox.y0)*.6)&&/^\s*[*₺\dOoIl.,\s]+(?:TL|TRY)?\s*$/.test(l.text));
    if(aligned.length===1){source=aligned[0];token=tokens(source.text).at(-1);}
   }
   if(!token&&lines[i+1]){const next=lines[i+1],close=!line.bbox||!next.bbox||next.bbox.y0-line.bbox.y1<Math.max(15,(line.bbox.y1-line.bbox.y0)*2);if(close&&/^\s*[*₺\dOoIl.,\s]+(?:TL|TRY)?\s*$/.test(next.text)){source=next;token=tokens(next.text).at(-1);}}
   const value=token?amount(token):null;if(value!==null)candidates.push({value,priority,confidence:tokenConfidence(source,token),corrected:/[OoIl]/.test(token)});
  }
  const strength=candidates.length?Math.max(...candidates.map(c=>c.priority)):0,strongest=candidates.filter(c=>c.priority===strength),totals=[...new Set(strongest.map(c=>c.value))];
  let total=totals.length===1?totals[0]:null;
  if(total!==null){const c=strongest.find(c=>c.value===total);field_confidence.total=c.confidence;if(c.corrected)warnings.push('Tutar içinde O/0 veya I/1 düzeltmesi önerildi; fişle karşılaştırın.');if(c.confidence!==null&&c.confidence<60){total=null;warnings.push('Toplamın okuma güveni düşük; tutar doldurulmadı.');}}
  if(total===null)warnings.push(totals.length>1?'Birden fazla toplam bulundu; tutarı elle kontrol edin.':'Toplam bulunamadı; tutarı girin.');
  const dates=[];
  for(const line of lines)for(const m of line.text.matchAll(/\b(\d{1,2})[.\/-](\d{1,2})[.\/-](\d{4}|\d{2})\b/g)){
   const [,d,month,y]=m;let year=Number(y);if(y.length===2)year+=year>new Date().getFullYear()%100+1?1900:2000;
   const dt=new Date(Date.UTC(year,Number(month)-1,Number(d)));if(dt.getUTCFullYear()===year&&dt.getUTCMonth()===Number(month)-1&&dt.getUTCDate()===Number(d))dates.push({date:`${year}-${month.padStart(2,'0')}-${d.padStart(2,'0')}`,priority:/TARIH|DATE/.test(norm(line.text))?2:1,confidence:line.confidence,short:y.length===2});
  }
  const ds=dates.length?Math.max(...dates.map(d=>d.priority)):0,dv=[...new Set(dates.filter(d=>d.priority===ds).map(d=>d.date))];let date=dv.length===1?dv[0]:'';
  if(date){const d=dates.find(d=>d.date===date);field_confidence.date=d.confidence??null;if(d.short)warnings.push('Yıl iki haneli okundu; önerilen yılı kontrol edin.');if(Number.isFinite(d.confidence)&&d.confidence<60)date='';}
  if(!date)warnings.push(dv.length>1?'Birden fazla tarih bulundu; tarihi seçin.':'Tarih belirsiz; fişteki tarihi seçin.');
  const header=lines.slice(0,10);
  const timeRow=header.findIndex(l=>/\bSAAT\s*:?\s*\d{1,2}:\d{2}\b/.test(norm(l.text)));
  const merchantLines=timeRow===-1?header:header.slice(0,timeRow);
  const merchants=merchantLines.map((l,i)=>{
   const s=norm(l.text);
   const skip=/\b(FIS|TARIH|TEL|VERGI|VKN|TCKN|ADRES|E-ARSIV|BILGI|MUSTERI|HOSGELDINIZ|SENTETIK)\b|\bFI[S$]\s*NO\b|\b(MAH|CAD|SOKAK|NO)\s*[.:]/.test(s)||tokens(l.text).length||!/[A-Z]{3}/.test(s);
   const known=/MARKET|RESTORAN|KAFE|CAFE|ECZANE|PETROL|MIGROS|CARREFOUR|\bBIM\b|A101|\bSOK\b|STARBUCKS|OPET|SHELL|GRATIS|WATSONS|TEKNOSA|IKEA|KOCTAS|LCW|DEFACTO|ZARA|BOYNER/.test(s);
   return {l,score:skip?-Infinity:10-i+(known?6:0)};
  }).sort((a,b)=>b.score-a.score);
  const chosen=merchants.find(c=>c.score>-Infinity);let merchant=chosen?.l.text||'';field_confidence.merchant=chosen?.l.confidence??null;
  if(field_confidence.merchant!==null&&field_confidence.merchant<60)merchant='';if(!merchant)warnings.push('İşletme adı belirsiz; fişten kontrol edin.');
  const foreign=lines.some(l=>/\b(USD|EUR|GBP)\b|[$€£]\s*\d|\d\s*[$€£]|^\s*[$€£]\s*$/.test(norm(l.text)));
  if(foreign){total=null;warnings.push('TL dışı para birimi olabilir; tutar aktarılmadı.');}
  const category=categorize(merchant,text);
  const payments=lines.filter(l=>/\bNAKIT\b|\bKREDI\b|\bBANKA\b/.test(norm(l.text))).map(l=>amount(tokens(l.text).at(-1)||'')).filter(v=>v!==null);
  if(total!==null&&payments.length&&payments.every(v=>v<total))warnings.push('Ödeme satırları toplamla uyuşmayabilir; bölünmüş ödeme veya okuma hatası için kontrol edin.');
  return {merchant,date,total_cents:total,category,warnings,foreign_currency:foreign,field_confidence,total_strength:strength};
 }
 function needsRetry(f,c){return f.total_cents===null||!f.date||!f.merchant||c<75||(f.field_confidence.total!==null&&f.field_confidence.total<75);}
 function select(a,b){const score=r=>(r.fields.total_cents!==null?6:0)+(r.fields.date?3:0)+(r.fields.merchant?1:0)-r.fields.warnings.length*.2;const winner=score(b)>score(a)?b:a,fields={...winner.fields,warnings:[...winner.fields.warnings]};if(a.fields.total_cents!==null&&b.fields.total_cents!==null&&a.fields.total_cents!==b.fields.total_cents){fields.total_cents=null;fields.warnings.push('İki okuma farklı toplam buldu; tutarı elle doğrulayın.');}if(a.fields.date&&b.fields.date&&a.fields.date!==b.fields.date){fields.date='';fields.warnings.push('İki okuma farklı tarih buldu; tarihi elle doğrulayın.');}return {...winner,fields,attempts:2};}
 const api={parse,amount,linesFrom,needsRetry,select,categorize,CATEGORIES};scope.BudgieReceipt=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
