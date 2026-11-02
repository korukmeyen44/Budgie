const {test}=require('node:test');const assert=require('node:assert/strict');
const {parse,select}=require('../frontend/receipt-parser.js');
const {cropRect,estimateSkew,adaptive}=require('../frontend/receipt-image.js');
test('Short years and number-only OCR corrections',()=>{
 const r=parse('ORNEK MARKET\nTARIH 2/11/26\nGENEL TOPLAM 1.25O,5O');assert.equal(r.date,'2026-11-02');assert.equal(r.total_cents,125050);assert.ok(r.warnings.some(w=>w.includes('O/0')));
});
test('Two equally plausible dates stay missing',()=>{assert.equal(parse('MARKET\nTARIH 02.11.2026\nTARIH 03.11.2026\nTOPLAM 30,00').date,'');});
test('Header filters skip welcome, phone, address and tax rows',()=>{
 const r=parse('HOSGELDINIZ\nTEL: 0123\nVERGI DAIRESI\nCAD. NO: 3\nORNEK MARKET\nTOPLAM 40,00');assert.equal(r.merchant,'ORNEK MARKET');
});
test('Coordinates associate a detached total only on the same row',()=>{
 const line=(text,x,y,confidence=95)=>({text,bbox:{x0:x,y0:y,x1:x+100,y1:y+20},confidence});
 const r=parse({blocks:[{paragraphs:[{lines:[line('ORNEK MARKET',0,0),line('GENEL TOPLAM',0,100),line('KDV 9,00',0,150),line('250,50',250,100)]}]}]});assert.equal(r.total_cents,25050);
});
test('Low-confidence total is not filled; low-confidence merchant stays empty',()=>{
 const r=parse({blocks:[{paragraphs:[{lines:[{text:'MARKET',confidence:30},{text:'TOPLAM 25,00',confidence:40}]}]}]});assert.equal(r.total_cents,null);assert.equal(r.merchant,'');
});
test('High general confidence cannot resolve disagreement between passes',()=>{
 const a={fields:parse('MARKET\n02.11.2026\nTOPLAM 10,00'),confidence:70},b={fields:parse('MARKET\n03.11.2026\nTOPLAM 100,00'),confidence:99};const r=select(a,b);assert.equal(r.fields.total_cents,null);assert.equal(r.fields.date,'');
});
test('The complete result is preferred over an incomplete retry',()=>{
 const a={fields:parse('MARKET\n02.11.2026\nTOPLAM 10,00')},b={fields:parse('MARKET')};assert.equal(select(a,b).fields.total_cents,1000);
});
test('Crop coordinates and invalid crops',()=>{assert.deepEqual(cropRect(1000,2000,{left:10,top:5,right:10,bottom:5}),{x:100,y:100,width:800,height:1800});assert.throws(()=>cropRect(100,100,{left:80,right:20}));});
test('Projection detects a small skew and leaves a blank image unchanged',()=>{
 const w=240,h=180,gray=new Uint8Array(w*h).fill(255);for(let x=20;x<220;x++)for(const base of [30,60,90,120])for(let thick=0;thick<4;thick++){const y=Math.round(base+(x-120)*Math.tan(3*Math.PI/180))+thick;gray[y*w+x]=0;}assert.ok(Math.abs(estimateSkew(gray,w,h)+3)<=1);assert.equal(estimateSkew(new Uint8Array(w*h).fill(255),w,h),0);
});
test('Adaptive threshold preserves dark ink across a light background',()=>{const w=40,h=40,pixels=new Uint8ClampedArray(w*h*4).fill(255);for(let y=10;y<30;y++){const i=(y*w+20)*4;pixels[i]=pixels[i+1]=pixels[i+2]=70;}adaptive(pixels,w,h);assert.equal(pixels[(20*w+20)*4],0);assert.equal(pixels[0],255);});
