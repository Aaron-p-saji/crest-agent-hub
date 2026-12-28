import { useState } from "react";
import { hub, hubAction, setupHub, type HubRow } from "./hub";
import { AgentsView as LegacyAgents } from "./AgentsView";
const blue="rounded-md bg-[#246bdc] px-3 py-1.5 font-medium text-white hover:bg-[#367df1] disabled:opacity-40";
const secondary="rounded-md bg-fill-2 px-3 py-1.5 text-label hover:bg-fill-3 disabled:opacity-40";
export function HubCounts({working,waiting}:{working:number;waiting:number}) {
  return <span className="flex items-center justify-center gap-2 text-[11px] tabular-nums whitespace-nowrap" title={`${working} working · ${waiting} waiting`}><span className="flex items-center gap-1"><i className="size-2 rounded-full bg-[#37c5a0]"/>{Math.min(working,99)}{working>99?"+":""}</span><span className="flex items-center gap-1"><i className="size-2 rounded-full bg-[#f5b74c]"/>{Math.min(waiting,99)}{waiting>99?"+":""}</span></span>;
}
function Card({r,report}:{r:HubRow;report:(s:string)=>void}) {
  const [selected,setSelected]=useState<number[]>([]);
  const [answer,setAnswer]=useState("");
  const [busy,setBusy]=useState(false);
  const [expanded,setExpanded]=useState(false);
  const act=async(action:string,index?:number,value?:string)=>{
    setBusy(true); try{await hubAction(r,action,index,value); report("");}catch(e){report(String(e));}finally{window.setTimeout(()=>setBusy(false),550);}
  };
  const completed=r.kind==="done", working=r.kind==="working";
  const wait=!completed&&!working;
  const input=r.kind.includes("input");
  const label=completed?"Finished":working?"Working":r.advisory?"Permission-shaped question":r.kind==="observed_approval"?"Approval UI detected":r.kind==="possible_approval"?"Possible approval":r.kind==="possible_input"?"Possible input":input?"Input required":"Approval required";
  const prompt=input?(r.question||"Open agent to review question"):r.approval?r.approvalText:r.text;
  const reviewOnly=wait&&!r.approval&&!r.inline&&!r.freeText&&!r.options.length;
  const long=prompt.length>220||prompt.split("\n").length>3;
  return <section className="rounded-xl border border-white/10 bg-fill-1 px-3 py-2.5">
    <div className="flex items-center gap-2">
      <span className="size-2 shrink-0 rounded-full" style={{background:wait?"#f5b74c":"#37c5a0"}}/>
      <span className="min-w-0 flex-1 truncate text-[13px] font-semibold">{r.project}</span>
      <span className="text-[10px] text-label-3">{r.agent} · {r.surface}</span>
    </div>
    <div className="mt-1 text-[11px] font-medium" style={{color:wait?"#f5b74c":"#37c5a0"}}>{label}</div>
    {(wait?prompt:r.task||r.text)&&<div className={`mt-1 whitespace-pre-wrap break-words text-[12px] leading-relaxed ${r.approval?"font-mono":""}`}>{wait?(long&&!expanded?prompt.slice(0,180)+"…":prompt):(r.task||r.text).slice(0,130)}</div>}
    {wait&&long&&<button className="text-[11px] text-[#7bb0ff]" onClick={()=>setExpanded(x=>!x)}>{expanded?"Collapse details":"Full details"}</button>}
    {wait&&r.options.length>0&&<div className="mt-2 flex flex-wrap gap-1.5">{r.options.map((o,i)=>r.inline?<button key={i} disabled={busy} className={selected.includes(i)?blue:secondary} onClick={()=>{if(r.multi){setSelected(s=>s.includes(i)?s.filter(j=>j!==i):[...s,i]);void act("choice",i);}else void act("choice",i);}}>{o}</button>:<span key={i} className="rounded-md bg-fill-2 px-2 py-1 text-[11px] text-label-2">{o}</span>)}</div>}
    {wait&&r.freeText&&<input className="mt-2 w-full rounded-md bg-fill-2 px-2 py-1.5" value={answer} onChange={e=>setAnswer(e.target.value)} placeholder="Type your response"/>}
    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
      {r.approval&&<><button disabled={busy} className={secondary} onClick={()=>void act("deny")}>Deny</button><button disabled={busy} className={blue} onClick={()=>void act("approve")}>Allow once</button></>}
      {r.inline&&r.multi&&<button disabled={busy||!selected.length} className={blue} onClick={()=>void act("choices-send")}>Send answers</button>}
      {r.freeText&&<button disabled={busy||!answer.trim()} className={blue} onClick={()=>void act("answer",undefined,answer)}>Send answer</button>}
      <button disabled={busy} className={reviewOnly||completed||(!r.inline&&!r.approval&&!r.freeText)?blue:secondary} onClick={()=>void act(wait?"go":"session-go")}>{completed?"Open agent":"Go to agent"} ↗</button>
      {completed&&<button disabled={busy} className={secondary} onClick={()=>void act("completed-ok")}>OK</button>}
    </div>
  </section>;
}
export function AgentHubView() {
  const s=hub.use();
  const [status,setStatus]=useState(false);
  const [legacy,setLegacy]=useState(false);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  if(legacy) return <div className="flex h-full flex-col"><button className={secondary} onClick={()=>setLegacy(false)}>Back to Agent Hub</button><LegacyAgents/></div>;
  const setup=async(mode:"notify"|"inline"|"remove")=>{setBusy(true); try{await setupHub(mode);setError("Setup started. See result below.");}catch(e){setError(String(e));}finally{window.setTimeout(()=>setBusy(false),1600);}};
  const rows=[...s.pending,...s.active,...s.completed];
  return <div className="flex h-full min-h-0 flex-col gap-2 px-3 pb-3 pt-1 text-label">
    <div className="flex shrink-0 items-center justify-between"><HubCounts working={s.working} waiting={s.waiting}/><span className="text-[11px] text-label-3">{s.online?"Local bridge online":"Bridge offline"}</span><button className={secondary+" text-[11px]"} onClick={()=>setStatus(x=>!x)}>{status?"Back":"Connections"}</button></div>
    {(error||s.notice)&&<div role="status" className="text-[11px] text-orange">{error||s.notice}</div>}
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto [scrollbar-width:thin]">
      {status||!s.online||!rows.length?<>{(status||!s.online)&&<><div className="text-[12px] text-label-2">Connect your agents using local hooks. Enable inline responses only if you want explicit decisions from Crest.</div><div className="flex flex-wrap gap-1.5 text-[11px]"><button disabled={busy} className={blue} onClick={()=>void setup("notify")}>Connect agents</button><button disabled={busy} className={secondary} onClick={()=>void setup("inline")}>Enable inline responses</button><button disabled={busy} className={secondary} onClick={()=>void setup("remove")}>Remove hooks</button></div>{s.setup&&<div role="status" className="text-[11px] text-label-2">{s.setup.message}</div>}{["Codex","Claude","Antigravity","Hermes"].map(n=><div key={n} className="rounded-lg bg-fill-1 px-3 py-2"><div className="flex justify-between gap-2 text-[12px]"><b>{n}</b><span className="text-label-2">{s.connections[n]?.label||"Not verified"}</span></div><div className="text-[10px] text-label-3">{s.connections[n]?.detail||"No recent evidence"}</div></div>)}<button className={secondary+" text-[11px]"} onClick={()=>setLegacy(true)}>Built-in Claude sessions</button></>}{!status&&s.online&&!rows.length&&<div className="py-6 text-center text-[12px] text-label-3">No active requests. Open Connections to configure agents.</div>}</>:rows.map(r=><Card key={r.id} r={r} report={setError}/>)}
    </div>
  </div>;
}
