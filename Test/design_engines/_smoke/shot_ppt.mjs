import { createRequire } from "node:module";
const require = createRequire("D:/shorts-maker/Test/design_engines/explainer-video/package.json");
const { chromium } = require("playwright-core");
const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
await p.goto("file:///D:/shorts-maker/Test/design_engines/html-ppt-skill/templates/single-page/_real_econ_kpi.html");
await p.waitForTimeout(4000);
await p.screenshot({ path: process.argv[2] });
await b.close();
