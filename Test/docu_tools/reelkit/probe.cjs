const puppeteer=require('D:/shorts-maker/Test/docu_tools/revideo_examples/github-stars-celebration/node_modules/puppeteer');
(async()=>{
 const b=await puppeteer.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:'new',args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
 const p=await b.newPage(); await p.setViewport({width:1400,height:900});
 await p.goto('https://reelkitapp.com/charts',{waitUntil:'networkidle2',timeout:60000});
 await new Promise(r=>setTimeout(r,4000));
 await p.screenshot({path:'D:/shorts-maker/Test/docu_tools/reelkit/charts.png'});
 const info=await p.evaluate(()=>({t:document.title,links:[...document.querySelectorAll('a')].map(a=>a.href).filter(h=>/chart|template/.test(h)).slice(0,30),btns:[...document.querySelectorAll('button')].map(b=>b.innerText.trim()).filter(Boolean).slice(0,30),gl:!!document.createElement('canvas').getContext('webgl2'),wc:typeof VideoEncoder}));
 console.log(JSON.stringify(info,null,1)); await b.close();
})();
