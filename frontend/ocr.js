(function(scope){
  'use strict';
  let worker=null,loading=null,busy=false,generation=0,cancelReject=null;
  function loadLibrary() {
    if(scope.Tesseract)return Promise.resolve();
    if(!loading)loading=new Promise((resolve,reject)=>{
      const script=document.createElement('script');script.src=new URL('./vendor/ocr/tesseract.min.js',document.baseURI).href;
      script.onload=resolve;script.onerror=()=>{loading=null;script.remove();reject(new Error('OCR dosyaları yüklenemedi. npm ci ve npm run prepare:ocr komutlarını çalıştırın.'));};
      document.head.append(script);
    });
    return loading;
  }
  async function cancel() {generation++;if(cancelReject)cancelReject(new Error('Fiş okuma iptal edildi.'));const current=worker;worker=null;if(current)await current.terminate();}
  async function recognize(file,onProgress=()=>{},options={}) {
    if(busy)throw new Error('Bir fiş zaten okunuyor. Bitmesini bekleyin.');
    if(!file||!['image/jpeg','image/png','image/webp'].includes(file.type))throw new Error('JPEG, PNG veya WebP fotoğraf seçin.');
    if(file.size>8*1024*1024)throw new Error('Fiş en fazla 8 MB olabilir.');
    busy=true;const run=generation;let bitmap;let timeout;let activeWorker=null;
    try {
      onProgress('Fotoğraf hazırlanıyor…');
      const prepared=await BudgieImage.prepare(file,options);
      const canvas=prepared.canvas;
      onProgress('OCR motoru yükleniyor… İlk kullanımda dil dosyaları indirilir.');
      await loadLibrary();
      if(run!==generation)throw new Error('Fiş okuma iptal edildi.');
      const base=new URL('./vendor/ocr/',document.baseURI).href;
      let rejectTimeout;
      const deadline=new Promise((_,reject)=>{rejectTimeout=reject;});
      const cancelled=new Promise((_,reject)=>{cancelReject=reject;});
      timeout=setTimeout(()=>{cancel().catch(()=>{});rejectTimeout(new Error('Fiş okuma zaman aşımına uğradı. Daha net/küçük bir fotoğrafla tekrar deneyin.'));},90000);
      const work=(async()=>{
        activeWorker=await Tesseract.createWorker(['tur','eng'],1,{workerPath:base+'worker.min.js',corePath:base+'core',langPath:base+'lang',workerBlobURL:false,
          logger:m=>{if(run===generation)onProgress(m.status==='recognizing text'?`Fiş okunuyor… %${Math.round((m.progress||0)*100)}`:'OCR hazırlanıyor…');}});
        if(run!==generation){await activeWorker.terminate();throw new Error('Fiş okuma iptal edildi.');}
        worker=activeWorker;
        await activeWorker.setParameters({tessedit_pageseg_mode:'6',preserve_interword_spaces:'1'});
        const result=await activeWorker.recognize(canvas,{}, {text:true,blocks:true});
        if(run!==generation)throw new Error('Fiş okuma iptal edildi.');
        const first={text:result.data.text,confidence:result.data.confidence,fields:BudgieReceipt.parse(result.data),attempts:1,angle:prepared.angle};
        if(!options.forceRetry&&!BudgieReceipt.needsRetry(first.fields,first.confidence))return first;
        onProgress('Belirsiz alanlar için ikinci okuma: kontrast ve farklı sayfa düzeni…');
        await activeWorker.setParameters({tessedit_pageseg_mode:'3'});
        const retry=await activeWorker.recognize(BudgieImage.enhanced(canvas),{}, {text:true,blocks:true});
        if(run!==generation)throw new Error('Fiş okuma iptal edildi.');
        const second={text:retry.data.text,confidence:retry.data.confidence,fields:BudgieReceipt.parse(retry.data),angle:prepared.angle};
        return BudgieReceipt.select(first,second);
      })();
      return await Promise.race([work,deadline,cancelled]);
    } finally {
      clearTimeout(timeout);if(bitmap)bitmap.close();
      cancelReject=null;if(worker===activeWorker)worker=null;if(activeWorker)await activeWorker.terminate().catch(()=>{});
      busy=false;
    }
  }
  scope.BudgieOCR={recognize,cancel};
})(window);
