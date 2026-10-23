import {useState} from "react";
import type {ReactNode} from "react";
import {api,message,post} from "./http";

export interface Chapter {number:number;title:string;goal:string;port:number}
interface Outcome {status:string;reason_code:string}
interface Route extends Outcome {role:string|null;calls:number;trace:string[];
  matches:string[];evidence:{quote:string;document_id:string;source_sha256:string}|null;qualification:string}
interface Pack extends Outcome {workflow_id:string|null;run_id:string|null;elapsed_ms:number|null;
  activity_attempts:number|null;parts:{kind:string;status:string;reason_code:string;result:unknown}[];
  qualification:string;replayed:boolean}
interface Plan extends Outcome {proposed:{name:string;arguments:unknown}[];events:string[];
  calls:number;repairs:number;results:unknown[];qualification:string}

function useAction<T>(){
  const [result,setResult]=useState<T|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  async function run(path:string,body:unknown){
    setError("");setResult(null);setBusy(true);
    try{const value=await api<T>(path,post(body));setResult(value);return value;}
    catch(e){setError(message(e));}
    finally{setBusy(false);}
  }
  return {result,error,busy,run,setResult,setError};
}

export function ChapterFlow({number}:{number:number}){
  const stages:Record<number,string[]>={
    13:["Understand Maya's task","Choose one scoped specialist","Read actual MCP evidence","Verify the retained fact"],
    14:["Admit three parts","Record a durable workflow","Run sequentially or fan out","Keep verified and failed rows"],
    15:["Propose a bounded plan","Validate before dispatch","Repair once, only if allowed","Execute and verify each step"],
  };
  return <div className="learning-flow" aria-label="Maya's architectural learning path">
    <div className="learner-portrait"><svg viewBox="0 0 80 90" role="img" aria-label="Maya, our learner">
      <circle cx="40" cy="26" r="18" fill="#edc097"/><path d="M12 85V65Q15 47 40 47Q65 47 68 65V85Z" fill="#176b61"/>
    </svg><strong>Maya's next step</strong></div>
    <ol>{stages[number].map((x,i)=><li key={x}><span>{i+1}</span>{x}</li>)}</ol></div>;
}

function Result({title,value,children}:{title:string;value:Outcome;children:ReactNode}){
  return <section className="panel source" aria-live="polite"><h2>{title}: {value.status}</h2>
    <p className="reason">{value.reason_code}</p>{children}</section>;
}
function Approval({value,onChange}:{value:boolean;onChange:(x:boolean)=>void}){
  return <label className="approval"><input type="checkbox" checked={value} onChange={e=>onChange(e.target.checked)}/>
    Explicitly preview original author-draft lessons; independent review is pending.</label>;
}
function ErrorBox({value}:{value:string}){return value?<p role="alert" className="error">{value}</p>:null;}

function RoutingLab(){
  const [question,setQuestion]=useState("What is a VLAN?"),[preview,setPreview]=useState(false);
  const [fixture,setFixture]=useState("base"),[calls,setCalls]=useState(1),action=useAction<Route>();
  return <>
    <section className="panel"><h2>Two specialists, independent scope</h2>
      <div className="server-cards"><article><h3>Network specialist</h3><p>IPv4, VLANs and routing.</p></article>
        <article><h3>Services specialist</h3><p>DHCP, ACLs and JSON.</p></article></div>
      <p>These are deterministic reference specialists, not autonomous LLM reasoning.
        A topic match alone never approves an answer.</p>
      <div className="sample-buttons">{["What is a VLAN?","What can DHCP supply?","Compare VLAN and DHCP","How do BGP communities work?"].map(x=>
        <button key={x} onClick={()=>setQuestion(x)}>{x}</button>)}</div>
      <label>Question<input aria-label="Routing question" value={question} maxLength={240} onChange={e=>setQuestion(e.target.value)}/></label>
      <div className="controls"><label>Specialist call allowance<select aria-label="Specialist call allowance"
        value={calls} onChange={e=>setCalls(Number(e.target.value))}><option value={1}>1 call</option><option value={0}>0 calls</option></select></label>
        <label>Routing fixture<select aria-label="Routing fixture" value={fixture} onChange={e=>setFixture(e.target.value)}>
          <option value="base">Correct specialist</option><option value="wrong-specialist">Wrong specialist scope</option></select></label></div>
      <Approval value={preview} onChange={setPreview}/>
      <button disabled={action.busy} onClick={()=>void action.run("/routing/answer",
        {question,allow_draft_preview:preview,max_calls:calls,fixture})}>Route the question</button></section>
    <ErrorBox value={action.error}/>
    {action.result&&<Result title="Routing" value={action.result}>
      <p>Specialist: {action.result.role||"none"} · Calls: {action.result.calls}</p>
      <p>Matched topics: {action.result.matches.join(", ")||"none"}</p>
      <ol className="stage-flow">{action.result.trace.map(x=><li key={x}>{x}</li>)}</ol>
      {action.result.evidence&&<><blockquote>{action.result.evidence.quote}</blockquote>
        <p>{action.result.evidence.document_id}</p><code>{action.result.evidence.source_sha256}</code></>}
      <p>{action.result.qualification}</p></Result>}
  </>;
}

function WorkflowLab(){
  const [preview,setPreview]=useState(false),[mode,setMode]=useState("sequential"),[fixture,setFixture]=useState("base");
  const [tasks,setTasks]=useState(3),[key,setKey]=useState(()=>crypto.randomUUID()),[events,setEvents]=useState<string[]>([]);
  const [lastRequest,setLastRequest]=useState<Record<string,unknown>|null>(null),action=useAction<Pack>();
  async function refresh(id:string){
    try{
      action.setResult(await api<Pack>(`/packs/${id}`));
      setEvents((await api<{events:string[]}>(`/packs/${id}/events`)).events);
    }catch(e){action.setError(message(e));}
  }
  async function start(retry=false){
    const id=retry?key:crypto.randomUUID();
    const request=retry?lastRequest:{request_id:id,mode,allow_draft_preview:preview,max_tasks:tasks,
      delay_ms:150,fixture,document_id:"network-access-vlans",cidr:"192.0.2.70/26"};
    if(!request)return;
    setKey(id);setLastRequest(request);setEvents([]);
    const result=await action.run("/packs",request);
    if(result?.workflow_id)await refresh(id);
  }
  const workflow=action.result?.workflow_id;
  return <>
    <section className="panel"><h2>One pack, the same three parts</h2>
      <p>Original lesson + worked practice + IPv4 calculation. Each activity has an explicit
        150 ms teaching delay. Measured durations are not production performance claims.</p>
      <p><a href="http://127.0.0.1:8393" target="_blank" rel="noreferrer">Open actual Temporal UI ↗</a></p>
      <div className="controls"><label>Execution mode<select aria-label="Execution mode" value={mode} onChange={e=>setMode(e.target.value)}>
        <option value="sequential">Sequential</option><option value="parallel">Parallel</option></select></label>
        <label>Task allowance<select aria-label="Task allowance" value={tasks} onChange={e=>setTasks(Number(e.target.value))}>
          <option value={3}>3 tasks</option><option value={2}>2 tasks</option></select></label>
        <label>Workflow fixture<select aria-label="Workflow fixture" value={fixture} onChange={e=>setFixture(e.target.value)}>
          <option value="base">All parts available</option><option value="practice-fails">Practice activity fails</option>
          <option value="pause">Durable timer before work</option></select></label></div>
      <Approval value={preview} onChange={setPreview}/>
      <button disabled={action.busy} onClick={()=>void start()}>Start study pack</button>
      <button disabled={!workflow||action.busy} onClick={()=>void refresh(key)}>Refresh actual workflow</button>
      <button disabled={!workflow||action.busy} onClick={()=>void start(true)}>Retry same request key</button>
      <p>Refresh to inspect completion; the workflow continues independently of this browser tab.
        The retry button reuses the exact accepted payload, not changed controls.</p></section>
    <ErrorBox value={action.error}/>
    {action.result&&<Result title="Study pack" value={action.result}>
      <p>{action.result.workflow_id||"No workflow started"}</p>
      <p>Elapsed: {action.result.elapsed_ms===null?"pending":action.result.elapsed_ms+" ms"} ·
        Activity attempts: {action.result.activity_attempts===null?"pending":action.result.activity_attempts}</p>
      {action.result.parts.map(part=><article className="panel source" key={part.kind}>
        <h3>{part.kind}: {part.status}</h3><p>{part.reason_code}</p>
        {part.result!==null&&<details><summary>Inspect verified part</summary><pre>{JSON.stringify(part.result,null,2)}</pre></details>}
      </article>)}
      {workflow&&<a target="_blank" rel="noreferrer"
        href={`http://127.0.0.1:8393/namespaces/default/workflows/${workflow}/${action.result.run_id}/history`}>Inspect this run in Temporal ↗</a>}
      <details open><summary>Actual native history events</summary><ol>{events.map((x,i)=><li key={i}>{x}</li>)}</ol></details>
      <p>{action.result.qualification}</p></Result>}
  </>;
}

function PlanningLab(){
  const [preview,setPreview]=useState(false),[fixture,setFixture]=useState("base"),[repair,setRepair]=useState(false);
  const [goal,setGoal]=useState("practise"),[steps,setSteps]=useState(3),[calls,setCalls]=useState(3);
  const action=useAction<Plan>();
  return <>
    <section className="panel"><h2>A candidate plan is not permission</h2>
      <p>Actual LangGraph nodes propose, validate, optionally repair once, execute and verify.
        The repair is deterministic ordering—not LLM reflection or durable checkpointing.</p>
      <div className="controls"><label>Learning goal<select aria-label="Learning goal" value={goal} onChange={e=>setGoal(e.target.value)}>
        <option value="practise">Read then practise VLANs</option><option value="understand">Read the VLAN lesson</option>
        <option value="subnet">Calculate 192.0.2.70/26</option></select></label>
        <label>Plan fixture<select aria-label="Plan fixture" value={fixture} onChange={e=>setFixture(e.target.value)}>
          <option value="base">Valid candidate</option><option value="wrong-order">Practice before reading</option>
          <option value="unknown-tool">Undeclared tool</option><option value="too-many">Unbounded candidate</option>
          <option value="invalid-argument">Unknown lesson</option></select></label>
        <label>Step allowance<select aria-label="Step allowance" value={steps} onChange={e=>setSteps(Number(e.target.value))}>
          {[1,2,3].map(x=><option key={x}>{x}</option>)}</select></label>
        <label>Tool call allowance<select aria-label="Tool call allowance" value={calls} onChange={e=>setCalls(Number(e.target.value))}>
          {[0,1,2,3].map(x=><option key={x}>{x}</option>)}</select></label></div>
      <label className="approval"><input type="checkbox" checked={repair} onChange={e=>setRepair(e.target.checked)}/>
        Allow one deterministic order repair</label>
      <Approval value={preview} onChange={setPreview}/>
      <button disabled={action.busy} onClick={()=>void action.run("/planning/execute",{
        goal,fixture,repair_once:repair,allow_draft_preview:preview,max_steps:steps,max_calls:calls})}>
        Execute bounded plan</button></section>
    <ErrorBox value={action.error}/>
    {action.result&&<Result title="Plan" value={action.result}>
      <p>Tool calls: {action.result.calls} · Order repairs: {action.result.repairs}</p>
      <h3>Actual candidate operations</h3><ol>{action.result.proposed.map((x,i)=><li key={i}>
        <strong>{x.name}</strong><code>{JSON.stringify(x.arguments)}</code></li>)}</ol>
      <h3>Actual graph events</h3><ol className="stage-flow">{action.result.events.map((x,i)=><li key={i}>{x}</li>)}</ol>
      {action.result.results.map((x,i)=><details key={i}><summary>Verified result {i+1}</summary><pre>{JSON.stringify(x,null,2)}</pre></details>)}
      <p>{action.result.qualification}</p></Result>}
  </>;
}

export function ChapterLab({chapter}:{chapter:Chapter}){
  return <><span className="eyebrow">Chapter {chapter.number} / practical experiment</span>
    <h1>{chapter.title}</h1><p className="lede">{chapter.goal}</p><ChapterFlow number={chapter.number}/>
    {chapter.number===13?<RoutingLab/>:chapter.number===14?<WorkflowLab/>:<PlanningLab/>}</>;
}
