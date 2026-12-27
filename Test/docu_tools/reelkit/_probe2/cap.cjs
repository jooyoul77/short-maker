const puppeteer=require('D:/shorts-maker/Test/docu_tools/revideo_examples/github-stars-celebration/node_modules/puppeteer');
(async()=>{
 const b=await puppeteer.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:'new'});
 const p=await b.newPage(); await p.setViewport({width:1080,height:1920});
 p.on('pageerror',e=>console.log('pageerr',e.message)); p.on('console',m=>{if(m.type()==='error')console.log('cerr',m.text())});
 await p.goto('file:///D:/shorts_preview/sian_20261227_reelkit_cnn_live/index.html?cap',{waitUntil:'load'});
 const ts=[2.5,7,14,22,30,38.5,46,54];
 for(let i=0;i<ts.length;i++){await p.evaluate(t=>window.seek(t),ts[i]);await new Promise(r=>setTimeout(r,150));await p.screenshot({path:`f${i}.png`});}
 await b.close();console.log('ok');
})();
