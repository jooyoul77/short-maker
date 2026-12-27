import { createRequire } from "node:module";
const require = createRequire("D:/shorts-maker/Test/design_engines/explainer-video/package.json");
const { chromium } = require("playwright-core");
const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
p.on("pageerror", e=>console.log("ERR",e.message)); p.on("console",m=>{if(m.type()==="error")console.log("CON",m.text())});
await p.goto("http://localhost:8765/styles/cnn-news-econ/demo/index.html?aspect=9:16&hud=0&capture=1");
await p.waitForTimeout(2500);
const times=JSON.parse(process.argv[3]);
for (const [name,t] of times){ await p.evaluate(t=>window.seekTo(t),t); await p.waitForTimeout(120); await p.screenshot({path:`${process.argv[2]}/${name}.png`}); }
await b.close();
