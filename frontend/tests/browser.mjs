import assert from "node:assert/strict";
import {mkdirSync,readFileSync,writeFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {chromium} from "playwright";

const root=fileURLToPath(new URL("../../",import.meta.url));
const chapter=JSON.parse(readFileSync(join(root,"chapter.json"),"utf8"));
const base=process.env.BASE_URL??`http://127.0.0.1:${chapter.port}`;
const out=join(root,"docs/evidence"),images=join(root,"screenshots"),checks=[];
mkdirSync(out,{recursive:true});mkdirSync(images,{recursive:true});
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined});
async function waitPack(id){
  for(let i=0;i<150;i++){
    const response=await fetch(`${base}/api/packs/${id}`);
    assert.ok(response.ok);const value=await response.json();
    if(value.status!=="running")return value;
    await new Promise(resolve=>setTimeout(resolve,200));
  }
  throw Error("Temporal workflow did not finish within the browser acceptance allowance");
}
try{
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:"reduce"});
  const page=await context.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.goto(base);await page.getByRole("heading",{name:chapter.title,exact:true}).waitFor();
  await page.screenshot({path:join(images,"overview-desktop.png"),fullPage:true});
  checks.push("chapter-specific overview");
  await page.getByRole("button",{name:"Chapter lab",exact:true}).click();
  await page.getByRole("checkbox",{name:/Explicitly preview original author-draft/}).check();
  if(chapter.number===13){
    await page.getByRole("button",{name:"Route the question",exact:true}).click();
    await page.getByRole("heading",{name:"Routing: completed",exact:true}).waitFor();
    checks.push("real specialist dispatch and verified retained fact");
    await page.getByLabel("Routing question",{exact:true}).fill("Compare VLAN and DHCP");
    await page.getByRole("button",{name:"Route the question",exact:true}).click();
    await page.getByText("AMBIGUOUS_TOPIC",{exact:true}).waitFor();
    await page.getByLabel("Routing question",{exact:true}).fill("What is a VLAN?");
    await page.getByLabel("Routing fixture",{exact:true}).selectOption("wrong-specialist");
    await page.getByRole("button",{name:"Route the question",exact:true}).click();
    await page.getByText("SPECIALIST_SCOPE_DENIED",{exact:true}).waitFor();
    checks.push("ambiguity and actual specialist scope failures visible");
    await page.getByLabel("Routing fixture",{exact:true}).selectOption("base");
    await page.getByRole("button",{name:"Route the question",exact:true}).click();
    await page.getByRole("heading",{name:"Routing: completed",exact:true}).waitFor();
  }else if(chapter.number===14){
    let last;
    for(const [mode,fixture,status] of [["sequential","base","completed"],
      ["parallel","practice-fails","partial"],["parallel","base","completed"]]){
      await page.getByLabel("Execution mode",{exact:true}).selectOption(mode);
      await page.getByLabel("Workflow fixture",{exact:true}).selectOption(fixture);
      const response=page.waitForResponse(r=>r.url()===`${base}/api/packs`&&r.request().method()==="POST");
      await page.getByRole("button",{name:"Start study pack",exact:true}).click();
      const accepted=await (await response).json();
      last=await waitPack(accepted.workflow_id.replace("study-pack-",""));
      assert.equal(last.status,status);
      await page.getByRole("button",{name:"Refresh actual workflow",exact:true}).click();
      await page.getByRole("heading",{name:`Study pack: ${status}`,exact:true}).waitFor();
    }
    checks.push("actual sequential/parallel workflow results and visible partial activity failure");
    const temporal=await context.newPage();
    await temporal.goto(`http://127.0.0.1:8393/namespaces/default/workflows/${last.workflow_id}/${last.run_id}/history`);
    await temporal.getByText(last.workflow_id,{exact:false}).first().waitFor({timeout:30000});
    await temporal.screenshot({path:join(images,"temporal-history-desktop.png"),fullPage:true});
    await temporal.close();
    checks.push("actual Temporal UI history for the just-executed workflow");
  }else{
    await page.getByLabel("Plan fixture",{exact:true}).selectOption("wrong-order");
    await page.getByRole("button",{name:"Execute bounded plan",exact:true}).click();
    await page.getByText("READ_BEFORE_PRACTICE_REQUIRED",{exact:true}).waitFor();
    await page.getByRole("checkbox",{name:"Allow one deterministic order repair",exact:true}).check();
    await page.getByRole("button",{name:"Execute bounded plan",exact:true}).click();
    await page.getByRole("heading",{name:"Plan: completed",exact:true}).waitFor();
    await page.getByText("Tool calls: 2 · Order repairs: 1",{exact:true}).waitFor();
    checks.push("actual LangGraph wrong-order comparison with one bounded repair");
    await page.getByLabel("Plan fixture",{exact:true}).selectOption("unknown-tool");
    await page.getByRole("button",{name:"Execute bounded plan",exact:true}).click();
    await page.getByText("UNKNOWN_PLAN_TOOL",{exact:true}).waitFor();
    checks.push("repair does not authorize an unknown tool");
    await page.getByLabel("Plan fixture",{exact:true}).selectOption("base");
    await page.getByRole("button",{name:"Execute bounded plan",exact:true}).click();
    await page.getByRole("heading",{name:"Plan: completed",exact:true}).waitFor();
  }
  await page.screenshot({path:join(images,"chapter-lab-desktop.png"),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.evaluate(async()=>{
    await document.fonts.ready;
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  });
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  await page.screenshot({path:join(images,"chapter-lab-mobile.png"),fullPage:true,animations:"disabled"});
  checks.push("390px layout has no document-level horizontal overflow");
  await page.setViewportSize({width:1440,height:1000});
  await page.getByRole("button",{name:"Compare policies",exact:true}).click();
  await page.getByRole("button",{name:"Compare all three",exact:true}).click();
  await page.locator(".status.completed").first().waitFor();
  assert.equal(await page.locator(".status.completed").count(),3);
  checks.push("shared three-policy native MCP baseline preserved");
  await page.getByRole("button",{name:"APIs",exact:true}).click();
  const schema=await (await fetch(`${base}/api/openapi.json`)).json();
  const count=Object.values(schema.paths).reduce((n,path)=>n+Object.keys(path).filter(
    method=>["get","post","put","patch","delete"].includes(method)).length,0);
  await page.locator(".api-list article").first().waitFor();
  assert.equal(await page.locator(".api-list article").count(),count);
  const swagger=await context.newPage();await swagger.goto(`${base}/api/docs`);
  await swagger.locator(".swagger-ui .opblock").first().waitFor();await swagger.close();
  checks.push("actual API inventory and self-hosted Swagger");
  await page.getByRole("button",{name:"Knowledge Base",exact:true}).click();
  await page.getByRole("button",{name:"Concept Preview",exact:true}).click();
  await page.locator(".flashcard").first().click();
  assert.equal(await page.locator(".flashcard").first().getAttribute("aria-pressed"),"true");
  await page.screenshot({path:join(images,"concept-preview-desktop.png"),fullPage:true});
  await page.getByRole("button",{name:"Code Explained",exact:true}).click();
  await page.getByText("chapter_features.py",{exact:true}).waitFor();
  checks.push("specific flashcards and actual relevant source inspection");
  await page.getByRole("button",{name:"Check My Understanding",exact:true}).click();
  for(const [i,q] of chapter.questions.entries())
    await page.locator("fieldset").nth(i).getByRole("radio").nth(q.correct).check();
  await page.getByRole("button",{name:"Check my answers",exact:true}).click();
  await page.getByText(/7\s*\/\s*7.*formative practice/).waitFor();
  checks.push("seven original formative questions graded");
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,"browser.json"),JSON.stringify({status:"passed",chapter:chapter.number,
    checks,page_errors:errors,scope:"Actual author-machine browser, not independent learner proof"},null,2)+"\n");
  console.log(JSON.stringify({status:"passed",chapter:chapter.number,checks:checks.length}));
}finally{await browser.close();}
