import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { mkdtemp, mkdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";

const scratch = await mkdtemp(join(tmpdir(), "researchai-ui-"));
const port = Number(process.env.TEST_PORT || 8765);
const base = "http://127.0.0.1:" + port;
const server = spawn(process.env.PYTHON_BIN || "python3",
  ["-m","uvicorn","researchai.main:app","--host","127.0.0.1","--port",String(port)],
  {env:{...process.env, RESEARCHAI_DB:join(scratch,"test.sqlite3"), TAVILY_API_KEY:"", LLM_MODEL:""},stdio:"ignore"});
let browser;
const capture = process.env.CAPTURE_DIR;
try{
  let ready=false;
  for(let i=0;i<80;i++){
    try{if((await fetch(base+"/api/health")).ok){ready=true;break;}}catch{}
    await new Promise(resolve=>setTimeout(resolve,250));
  }
  assert(ready,"Test server failed to start");
  const custom=process.env.BROWSER_EXECUTABLE_PATH;
  browser=await chromium.launch({headless:true,...(custom?{executablePath:custom,args:["--no-sandbox","--disable-dev-shm-usage","--single-process","--disable-gpu"]}:{})});
  const page=await browser.newPage({viewport:{width:1440,height:1050},acceptDownloads:true});
  const errors=[];page.on("pageerror",e=>errors.push(e.message));
  if(capture)await mkdir(capture,{recursive:true});
  const shot=async(name)=>{if(capture)await page.screenshot({path:join(capture,name+".png"),fullPage:true});};
  await page.goto(base,{waitUntil:"networkidle"});
  await page.getByText("Démo disponible",{exact:true}).waitFor();
  await shot("workspace");
  await page.getByRole("button",{name:"Agents IA & RAG"}).click();
  await page.getByRole("button",{name:"Lancer la recherche"}).click();
  await page.getByText("Éléments documentés",{exact:true}).waitFor({timeout:20000});
  assert((await page.locator(".citation").count())>0);
  await page.getByText("Traçabilité des preuves",{exact:true}).waitFor();
  const detail=page.locator(".quote-details").first();
  await detail.locator("summary").click();
  assert(await detail.locator("blockquote").first().isVisible());
  await detail.locator("summary").click();
  await shot("rapport");
  await page.locator(".citation").first().click();
  await page.locator(".source-card.highlight").waitFor();
  assert((await page.locator(".reviewed-tag").count())>0);
  await shot("sources");
  await page.getByRole("tab",{name:"Journal"}).click();
  assert((await page.locator(".trace-item").count())>=8);
  await page.getByRole("tab",{name:"Rapport",exact:true}).click();
  const dlPromise=page.waitForEvent("download");
  await page.getByRole("button",{name:"MD ↓"}).click();
  assert((await dlPromise).suggestedFilename().endsWith(".md"));
  await page.getByRole("button",{name:"Épingler"}).click();
  await page.getByRole("button",{name:/Historique/}).click();
  await page.locator("#history-body tr").waitFor();
  await shot("historique");
  await page.getByRole("button",{name:"Statistiques"}).click();
  await page.locator("#stats-grid .metric").first().waitFor();
  await shot("statistiques");
  await page.getByRole("button",{name:"Configuration"}).click();
  await page.locator("#settings-cards .setting-card").first().waitFor();
  await shot("configuration");
  await page.getByRole("button",{name:/Nouvelle recherche/}).first().click();
  await page.getByRole("button",{name:"Basculer le thème"}).click();
  await shot("dark");
  assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
  await page.getByRole("button",{name:"Basculer le thème"}).click();
  await page.setViewportSize({width:390,height:844});
  await shot("mobile");
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.getByRole("button",{name:"Ouvrir le menu"}).click();
  await page.getByRole("button",{name:/Historique/}).click();
  await page.locator("#history-body tr").waitFor();
  await page.getByRole("button",{name:"Supprimer",exact:true}).click();
  await page.locator("dialog").getByRole("button",{name:"Supprimer",exact:true}).click();
  await page.locator("#history-empty").waitFor({state:"visible"});
  assert.deepEqual(errors,[]);
  console.log("Browser smoke test passed: report, citations, trace, export, pin, history, stats, settings, themes, mobile, delete.");
}finally{
  if(browser)await browser.close();
  server.kill();
  await new Promise(resolve=>(server.exitCode!==null||server.signalCode!==null)?resolve():server.once("exit",resolve));
  await rm(scratch,{recursive:true,force:true});
}
