const path=require('node:path');
const assert=require('node:assert/strict');
const {createWorker}=require('tesseract.js');
const {parse}=require('../frontend/receipt-parser.js');
async function main(){
 const worker=await createWorker(['tur','eng'],1,{langPath:path.resolve(__dirname,'../frontend/vendor/ocr/lang'),cacheMethod:'none'});
 try {
  const result=await worker.recognize(path.resolve(__dirname,'../tests/fixtures/receipt.png'));
  const fields=parse(result.data.text);
  assert.equal(fields.total_cents,25050);assert.equal(fields.date,'2026-11-02');assert.equal(fields.merchant,'ORNEK MARKET');
  console.log('PASS: real Tesseract tur+eng -> merchant, date, total from synthetic receipt.');
 } finally {await worker.terminate();}
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
