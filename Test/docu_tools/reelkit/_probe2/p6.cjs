const puppeteer=require('D:/shorts-maker/Test/docu_tools/revideo_examples/github-stars-celebration/node_modules/puppeteer');
(async()=>{
 const b=await puppeteer.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:'new'});
 const p=await b.newPage(); await p.setViewport({width:1400,height:900});
 const out={};
 for(const u of ['https://reelkitapp.com/tools','https://reelkitapp.com/instagram-edits','https://reelkitapp.com/charts/statistics','https://reelkitapp.com/templates/number-counter-animation']){
  try{await p.goto(u,{waitUntil:'networkidle2',timeout:45000}); await new Promise(r=>setTimeout(r,2000));
  out[u]=(await p.evaluate(()=>document.body.innerText)).replace(/\n+/g,' | ').slice(0,1500);}catch(e){out[u]='ERR '+e.message}
 }
 await p.goto('https://reelkitapp.com/templates/paper-cutout-bar-chart',{waitUntil:'networkidle2'}); await new Promise(r=>setTimeout(r,2500));
 await p.evaluate(()=>[...document.querySelectorAll('button')].find(x=>x.innerText.includes('16:9')).click()); await new Promise(r=>setTimeout(r,600));
 out.aspect=(await p.evaluate(()=>[...document.querySelectorAll('[role=listbox] *,[role=menu] *,[role=option]')].map(x=>x.innerText).filter(Boolean))).slice(0,30);
 console.log(JSON.stringify(out,null,1)); await b.close();
})();
