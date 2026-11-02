(function(scope){
 'use strict';
 function cropRect(w,h,o={}){const c=['left','top','right','bottom'].map(k=>Number(o[k]||0));if(c.some(v=>!Number.isFinite(v)||v<0||v>90)||c[0]+c[2]>=95||c[1]+c[3]>=95)throw new Error('Kırpma sonrası fiş alanı çok küçük.');return {x:Math.round(w*c[0]/100),y:Math.round(h*c[1]/100),width:Math.max(1,Math.round(w*(100-c[0]-c[2])/100)),height:Math.max(1,Math.round(h*(100-c[1]-c[3])/100))};}
 function estimateSkew(gray,w,h){
  const points=[];for(let y=0;y<h;y+=2)for(let x=0;x<w;x+=2)if(gray[y*w+x]<100)points.push([x-w/2,y-h/2]);if(points.length<100)return 0;
  function score(degrees){const t=Math.tan(degrees*Math.PI/180),bins=new Uint32Array(h+w+10);for(const [x,y] of points){const r=Math.round(y-x*t+(h+w)/2);if(r>=0&&r<bins.length)bins[r]++;}return bins.reduce((s,v)=>s+v*v,0);}
  const initial=score(0);let best=initial,angle=0;for(let d=-6;d<=6;d+=.5){const s=score(d);if(s>best){best=s;angle=d;}}return best>initial*1.12?-angle:0;
 }
 function adaptive(data,w,h){
  const sum=new Uint32Array((w+1)*(h+1)),gray=new Uint8Array(w*h);
  for(let y=0;y<h;y++){let row=0;for(let x=0;x<w;x++){const i=(y*w+x)*4,v=Math.round(.299*data[i]+.587*data[i+1]+.114*data[i+2]);gray[y*w+x]=v;row+=v;sum[(y+1)*(w+1)+x+1]=sum[y*(w+1)+x+1]+row;}}
  const radius=Math.max(8,Math.round(w/50));for(let y=0;y<h;y++)for(let x=0;x<w;x++){const a=Math.max(0,x-radius),b=Math.min(w,x+radius+1),c=Math.max(0,y-radius),d=Math.min(h,y+radius+1),mean=(sum[d*(w+1)+b]-sum[c*(w+1)+b]-sum[d*(w+1)+a]+sum[c*(w+1)+a])/((b-a)*(d-c)),v=gray[y*w+x]<mean*.9?0:255,i=(y*w+x)*4;data[i]=data[i+1]=data[i+2]=v;data[i+3]=255;}return data;
 }
 function canvas(w,h){const c=document.createElement('canvas');c.width=w;c.height=h;const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,w,h);return c;}
 function rotate(source,degrees){const r=degrees*Math.PI/180,c=canvas(Math.ceil(Math.abs(source.width*Math.cos(r))+Math.abs(source.height*Math.sin(r))),Math.ceil(Math.abs(source.width*Math.sin(r))+Math.abs(source.height*Math.cos(r)))),ctx=c.getContext('2d');ctx.translate(c.width/2,c.height/2);ctx.rotate(r);ctx.drawImage(source,-source.width/2,-source.height/2);return c;}
 async function prepare(file,o={},preview=false){
  if(![0,90,180,270].includes(Number(o.rotation||0))||!Number.isFinite(Number(o.angle||0))||Math.abs(Number(o.angle||0))>20)throw new Error('Yön veya ince açı geçersiz.');
  const image=await createImageBitmap(file);let source;
  try{if(image.width*image.height>20_000_000)throw new Error('Fotoğraf çok büyük.');source=rotate(image,Number(o.rotation||0));}finally{image.close();}
  const crop=cropRect(source.width,source.height,o),limit=preview?650000:6000000,scale=Math.min(preview?1:Math.max(1,Math.min(2,1200/crop.width)),Math.sqrt(limit/(crop.width*crop.height)));
  let c=canvas(Math.max(1,Math.round(crop.width*scale)),Math.max(1,Math.round(crop.height*scale)));c.getContext('2d').drawImage(source,crop.x,crop.y,crop.width,crop.height,0,0,c.width,c.height);source.width=source.height=1;
  let angle=Number(o.angle||0);if(!preview&&o.deskew!==false){const ratio=Math.min(1,500/c.width,1200/c.height),sample=canvas(Math.max(1,Math.round(c.width*ratio)),Math.max(1,Math.round(c.height*ratio)));sample.getContext('2d').drawImage(c,0,0,sample.width,sample.height);const pixels=sample.getContext('2d').getImageData(0,0,sample.width,sample.height).data,gray=new Uint8Array(sample.width*sample.height);for(let i=0;i<gray.length;i++)gray[i]=(pixels[i*4]+pixels[i*4+1]+pixels[i*4+2])/3;angle+=estimateSkew(gray,sample.width,sample.height);}
  if(angle)c=rotate(c,angle);
  // Rotation and the border can grow the image beyond the initial pixel budget.
  const finalScale=Math.min(1,Math.sqrt(limit/((c.width+24)*(c.height+24))));
  const result=canvas(Math.max(1,Math.floor((c.width+24)*finalScale)),Math.max(1,Math.floor((c.height+24)*finalScale)));
  const ctx=result.getContext('2d');ctx.scale(finalScale,finalScale);ctx.drawImage(c,12,12);return {canvas:result,angle};
 }
 function enhanced(source){const c=canvas(source.width,source.height),ctx=c.getContext('2d');ctx.drawImage(source,0,0);const data=ctx.getImageData(0,0,c.width,c.height);adaptive(data.data,c.width,c.height);ctx.putImageData(data,0,0);return c;}
 const api={cropRect,estimateSkew,adaptive,prepare,enhanced};scope.BudgieImage=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
