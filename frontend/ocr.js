(function(scope){
  'use strict';
  let busy=false,generation=0,controller=null;
  async function cancel() {generation++;controller?.abort();}
  function blob(canvas) {
    return new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error('Fotoğraf hazırlanamadı.')),'image/jpeg',0.94));
  }
  async function recognize(file,onProgress=()=>{},options={}) {
    if(busy)throw new Error('Bir fiş zaten okunuyor. Bitmesini bekleyin.');
    if(!file||!['image/jpeg','image/png','image/webp'].includes(file.type))throw new Error('JPEG, PNG veya WebP fotoğraf seçin.');
    if(file.size>8*1024*1024)throw new Error('Fiş en fazla 8 MB olabilir.');
    busy=true;const run=generation;let timedOut=false;
    controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller?.abort();},180000);
    function check() {if(run!==generation)throw new Error('Fiş okuma iptal edildi.');}
    async function read(canvas) {
      check();
      const upload=await blob(canvas);
      if(upload.size>8*1024*1024)throw new Error('Hazırlanan fotoğraf 8 MB sınırını aşıyor. Fiş alanını kırpıp tekrar deneyin.');
      const form=new FormData();form.append('file',upload,'receipt.jpg');
      check();
      const data=await api('/ocr/recognize',{method:'POST',body:form,signal:controller.signal});
      check();
      return {text:data.text,confidence:data.confidence,fields:BudgieReceipt.parse(data)};
    }
    try {
      onProgress('Fotoğraf hazırlanıyor…');
      const prepared=await BudgieImage.prepare(file,options);check();
      onProgress('PaddleOCR fişi sunucuda okuyor… İlk okuma biraz sürebilir.');
      const first={...await read(prepared.canvas),attempts:1,angle:prepared.angle};
      if(!options.forceRetry&&!BudgieReceipt.needsRetry(first.fields,first.confidence))return first;
      onProgress('Belirsiz alanlar için kontrast artırılarak tekrar okunuyor…');
      const second={...await read(BudgieImage.enhanced(prepared.canvas)),angle:prepared.angle};
      return BudgieReceipt.select(first,second);
    } catch(error) {
      if(timedOut)throw new Error('Fiş okuma zaman aşımına uğradı. Daha küçük/net bir fotoğrafla tekrar deneyin.');
      check();throw error;
    } finally {
      clearTimeout(timeout);controller=null;busy=false;
    }
  }
  scope.BudgieOCR={recognize,cancel};
})(window);
