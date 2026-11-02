const fs=require('node:fs/promises');
const path=require('node:path');
const crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
const output=path.join(root,'frontend/vendor/ocr');
async function main(){
 const entries=[];
 async function copy(source,destination){
  const content=await fs.readFile(path.join(root,'node_modules',source));
  const target=path.join(output,destination);await fs.mkdir(path.dirname(target),{recursive:true});await fs.writeFile(target,content);
  entries.push({path:'vendor/ocr/'+destination,sha256:crypto.createHash('sha256').update(content).digest('hex')});
 }
 for(const name of ['tesseract.min.js','worker.min.js','tesseract.min.js.LICENSE.txt','worker.min.js.LICENSE.txt'])await copy('tesseract.js/dist/'+name,name);
 for(const name of await fs.readdir(path.join(root,'node_modules/tesseract.js-core')))if(/\.wasm(?:\.js)?$/.test(name))await copy('tesseract.js-core/'+name,'core/'+name);
 for(const lang of ['tur','eng'])await copy(`@tesseract.js-data/${lang}/4.0.0_best_int/${lang}.traineddata.gz`,`lang/${lang}.traineddata.gz`);
 await copy('tesseract.js/LICENSE.md','LICENSE-tesseract.txt');await copy('tesseract.js-core/LICENSE','LICENSE-core.txt');
 await fs.writeFile(path.join(output,'assets.json'),JSON.stringify({tesseract:'7.0.0',languages:['tur','eng'],files:entries},null,2));
 console.log(`OCR assets prepared: ${entries.length} files; images are processed locally.`);
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
