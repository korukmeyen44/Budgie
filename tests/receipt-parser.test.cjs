const {test}=require('node:test');
const assert=require('node:assert/strict');
const {parse}=require('../frontend/receipt-parser.js');
test('Turkish receipt: total is not VAT/subtotal/payment change',()=>{
 const r=parse('ORNEK MARKET\nTARIH: 02.11.2026\nARA TOPLAM 300,00\nTOPLAM KDV 40,00\nGENEL TOPLAM *1.250,50\nNAKIT 1.500,00\nPARA USTU 249,50');
 assert.equal(r.total_cents,125050);assert.equal(r.date,'2026-11-02');assert.equal(r.merchant,'ORNEK MARKET');assert.equal(r.category,'Market');
});
test('Conflicting totals stay missing rather than choosing a random amount',()=>{
 assert.equal(parse('TOPLAM 50,00\nTOPLAM 60,00').total_cents,null);
});
test('No guessing from product lines or VAT; invalid date stays empty',()=>{
 const r=parse('ECZANE\n31.02.2026\nURUN 200,00\nKDV 20,00');assert.equal(r.date,'');assert.equal(r.total_cents,null);
});
test('Next-line total and foreign currency warning',()=>{
 assert.equal(parse('STORE\nTOTAL\n15.50\nTRY').total_cents,1550);
 const r=parse('STORE\nTOTAL\n15.50\nUSD');assert.equal(r.total_cents,null);assert.equal(r.foreign_currency,true);
});
test('An OCR dollar sign inside the receipt number is not a currency',()=>{
 const r=parse('30.01.2022\nFI$No: 0004\nSAAT: 12:31:05\nMANGOANA6X200KIZILAY %08\n*9,90\nTOPLAM *82,55\n*82,55 TL');
 assert.equal(r.total_cents,8255);
 assert.equal(r.foreign_currency,false);
 assert.equal(r.merchant,'');
 assert.equal(r.date,'2022-01-30');
 assert.equal(r.category,'');
});
test('Currency symbols next to a price or on a separate line still flag a foreign total',()=>{
 for(const receipt of ['TOTAL $15.50','TOTAL 15.50 €','TOTAL 15.50\n£']){
  const r=parse(receipt);
  assert.equal(r.total_cents,null);
  assert.equal(r.foreign_currency,true);
 }
});
test('Date and cents parsing with dots',()=>{
 const r=parse('KAFE\n02/11/2026\nTOPLAM 125.50');assert.equal(r.total_cents,12550);assert.equal(r.category,'Yeme içme');
});
test('Deterministic categorization covers diverse sectors and body clues',()=>{
 const {categorize}=require('../frontend/receipt-parser.js');
 assert.equal(categorize('SIFA ECZANESI'),'Sağlık & Bakım');
 assert.equal(categorize('OPET AKARYAKIT ISTASYONU'),'Ulaşım');
 assert.equal(categorize('IGDAS DOGALGAZ FATURA'),'Faturalar');
 assert.equal(categorize('TEKNOSA IC VE DIS TICARET'),'Teknoloji & Ev');
 assert.equal(categorize('LC WAIKIKI MAGAZACILIK'),'Alışveriş & Giyim');
 assert.equal(categorize('MANGO'),'Alışveriş & Giyim');
 assert.equal(categorize('NETFLIX.COM'),'Abonelikler');
 assert.equal(categorize('YILDIZ TICARET A.S.','POMPA NO: 3\nKURSUNSUZ 95\nTOPLAM 1200,00'),'Ulaşım');
 assert.equal(categorize('ABC GIDA LTD.','MASA NO: 4\n2 LATTE\nADISYON TOPLAM 240,00'),'Yeme içme');
});
