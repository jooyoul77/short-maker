import { createRequire } from "node:module";
const require = createRequire("D:/shorts-maker/Test/design_engines/explainer-video/package.json");
const { chromium } = require("playwright-core");
const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
p.on("pageerror", e=>console.log("ERR",e.message)); p.on("console",m=>{if(m.type()==="error")console.log("CON",m.text())});
await p.goto("http://localhost:8801/index.html?aspect=9:16&hud=0&capture=1");
await p.waitForTimeout(2000);
const ts=[2.5,5.5,9,15,20,26,31,36,41,46,50,53,56,59];
for (const t of ts){ await p.evaluate(t=>window.seekTo(t),t); await p.waitForTimeout(100); await p.screenshot({path:`${process.argv[2]}/f_${String(t).padStart(4,'0')}.png`}); }
await b.close();
