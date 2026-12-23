const puppeteer=require('D:/shorts-maker/Test/docu_tools/revideo_examples/github-stars-celebration/node_modules/puppeteer');
(async()=>{
 const b=await puppeteer.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:'new',args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
 const p=await b.newPage(); await p.setViewport({width:1500,height:950});
 const c=await p.createCDPSession(); await c.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:'D:\\shorts-maker\\Test\\docu_tools\\reelkit\\dl',eventsEnabled:true});
 let done=false; c.on('Browser.downloadProgress',e=>{if(e.state!=='inProgress'){console.log('dl',e.state);done=true}});
 p.on('pageerror',e=>console.log('pageerr',e.message));
 await p.goto('https://reelkitapp.com/templates/paper-cutout-bar-chart',{waitUntil:'networkidle2'});
 await new Promise(r=>setTimeout(r,4000));
 const t0=Date.now();
 await p.evaluate(()=>[...document.querySelectorAll('button')].find(b=>b.innerText.includes('Download MP4')).click());
 await new Promise(r=>setTimeout(r,1500));
 await p.evaluate(()=>{const e=[...document.querySelectorAll('[role=dialog] *')].filter(x=>x.innerText&&x.innerText.trim().startsWith('720p')).pop();e.click();});
 await new Promise(r=>setTimeout(r,500));
 await p.evaluate(()=>{const bs=[...document.querySelectorAll('button')].filter(b=>b.innerText.includes('Download MP4'));bs[bs.length-1].click();});
 while(!done&&Date.now()-t0<420000){await new Promise(r=>setTimeout(r,2000));}
 console.log('sec',(Date.now()-t0)/1000);
 await p.screenshot({path:'after2.png'}); await b.close();
})();
