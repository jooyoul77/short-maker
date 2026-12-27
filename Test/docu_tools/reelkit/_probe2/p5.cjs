const puppeteer=require('D:/shorts-maker/Test/docu_tools/revideo_examples/github-stars-celebration/node_modules/puppeteer');
(async()=>{
 const b=await puppeteer.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:'new'});
 const p=await b.newPage(); await p.setViewport({width:1400,height:900});
 const out={};
 for(const u of ['https://reelkitapp.com/charts','https://reelkitapp.com/templates/paper-cutout-bar-chart']){
  await p.goto(u,{waitUntil:'networkidle2',timeout:60000}); await new Promise(r=>setTimeout(r,3000));
  out[u]={links:[...new Set(await p.evaluate(()=>[...document.querySelectorAll('a')].map(a=>a.innerText.trim().replace(/\s+/g,' ')+' > '+a.getAttribute('href'))))].slice(0,150),
   selects:await p.evaluate(()=>[...document.querySelectorAll('select')].map(s=>[...s.options].map(o=>o.text))),
   text:(await p.evaluate(()=>document.body.innerText)).slice(0,2500)};
 }
 console.log(JSON.stringify(out,null,1)); await b.close();
})();
