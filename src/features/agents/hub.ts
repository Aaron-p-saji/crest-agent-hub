import { invoke } from "@tauri-apps/api/core";
import { createStore } from "../../lib/store";
import { isNative, noWinApis } from "../../platform/native";
export type HubRow = { id:string; kind:string; project:string; agent:string; surface:string; origin:string; text:string; task:string; created:number; question:string; options:string[]; multi:boolean; inline:boolean; approval:boolean; approvalText:string; advisory:boolean; freeText:boolean };
export type HubSnapshot = { online:boolean; attention:string; working:number; waiting:number; pending:HubRow[]; active:HubRow[]; completed:HubRow[]; connections:Record<string,{label:string;color:string;detail:string;active_sessions:number}>; notice:string; setup?:{message:string;time:number} };
export const hub = createStore<HubSnapshot>({online:false,attention:"",working:0,waiting:0,pending:[],active:[],completed:[],connections:{},notice:""});
let started=false;
export function startHub(primary=false) {
  if(started || !isNative || noWinApis) return;
  started=true;
  let attention="";
  if(primary) void invoke("agent_hub_start").catch(e=>hub.set({...hub.get(),notice:String(e)}));
  const tick=async()=>{
    try {
      const s=await invoke<HubSnapshot>("agent_hub_snapshot");
      hub.set(s);
      if(primary && s.online && s.attention && s.attention!==attention) {
        attention=s.attention;
        await invoke("notch_open",{tab:"agents"});
      }
    } catch { /* retry on next read */ }
    finally { window.setTimeout(tick,850); }
  };
  void tick();
}
export function hubAction(row:HubRow,action:string,index?:number,value?:string) {
  return invoke("agent_hub_action",{id:row.id,action,index:index??null,value:value??null});
}
export function setupHub(mode:"inline"|"notify"|"remove") { return invoke("agent_hub_setup",{mode}); }
