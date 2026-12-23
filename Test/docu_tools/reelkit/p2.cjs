const puppeteer=require('D:/shorts-maker/Test/docu_tools/revideo_examples/github-stars-celebration/node_modules/puppeteer');
(async()=>{
 const b=await puppeteer.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:'new',args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
 const p=await b.newPage(); await p.setViewport({width:1500,height:950});
 await p.goto(process.argv[2],{waitUntil:'networkidle2',timeout:60000});
 await new Promise(r=>setTimeout(r,6000));
 await p.screenshot({path:process.argv[3]});
 console.log(JSON.stringify(await p.evaluate(()=>({t:document.title,a:[...document.querySelectorAll('a')].map(a=>a.innerText.trim()+'>'+a.href).filter(s=>/editor|open|use|create|app/i.test(s)).slice(0,15),btns:[...document.querySelectorAll('button')].map(b=>b.innerText.trim()).filter(Boolean).slice(0,30)})),null,1)); await b.close();
})();
