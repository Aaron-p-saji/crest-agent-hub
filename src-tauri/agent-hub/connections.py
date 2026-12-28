"""Connection evidence, not process presence or a synthetic notification."""
import json, os, time
from pathlib import Path
from configure import owned

NAMES=("Codex","Claude","Antigravity","Hermes")
SHORT={"Codex":"CX","Claude":"CL","Antigravity":"AG"}
FRESH=120
def family(agent):
    a=str(agent).lower()
    if a.startswith("codex"): return "Codex"
    if a.startswith("claude"): return "Claude"
    if a.startswith("hermes"): return "Hermes"
    if a.startswith("antigravity"): return "Antigravity"
    return None

def config_paths():
    home=Path.home()
    return {"Codex":Path(os.environ.get("CODEX_HOME",str(home/".codex")))/"hooks.json",
            "Claude":home/".claude"/"settings.json",
            "Antigravity":home/".gemini"/"config"/"hooks.json"}

def configured(name,path):
    try:
        with path.open(encoding="utf-8-sig") as f: d=json.load(f)
        if name=="Antigravity":
            groups=d.get("crest-agent-hub",{})
            return any(owned(h) for v in groups.values() if isinstance(v,list) for h in v)
        return any(owned(h) for v in d.get("hooks",{}).values() if isinstance(v,list) for g in v if isinstance(g,dict) for h in g.get("hooks",[]))
    except (OSError,ValueError,TypeError,AttributeError): return False

class Connections:
    def __init__(self):
        self.last={}; self.sessions={}; self.config={n:False for n in NAMES}
        self.last_check=-1
    def observe(self,e,now=None):
        now=time.time() if now is None else now
        agent=family(e.get("agent"))
        if not agent or e.get("origin") not in ("hook","acp","hermes"): return
        created=e.get("created")
        if not isinstance(created,(int,float)) or not 0<=now-created<=FRESH: return
        key=(agent,e["session"])
        prev=self.sessions.get(key)
        if prev and prev["time"]>created: return
        rec={"time":created,"kind":e["kind"],"agent":e["agent"],"event":e.get("event",""),"origin":e["origin"]}
        self.sessions[key]=rec
        if agent not in self.last or self.last[agent]["time"]<=created: self.last[agent]=rec
    def snapshot(self,pending=(),now=None,observer=None):
        now=time.time() if now is None else now
        if now-self.last_check>=5:
            self.config={n:configured(n,p) for n,p in config_paths().items()}
            self.last_check=now
        result={}
        for name in NAMES:
            records=[v for (n,_),v in self.sessions.items() if n==name and now-v["time"]<=FRESH and v["kind"]!="session_end"]
            active=[v for v in records if v["kind"]=="working"]
            last=self.last.get(name)
            approvals=[e for e in pending if family(e["agent"])==name and e.get("origin") in ("hook","acp","uia","hermes") and e["kind"] in ("approval","input","observed_approval","observed_input")]
            if approvals:
                label,color="Approval / input pending","yellow"
            elif active: label,color="Working","green"
            elif records: label,color="Recently active","green"
            elif name=="Antigravity" and observer=="Visible pane": label,color="Panel visible • no recent hook","accent"
            elif last: label,color="Last seen • idle / unknown","dim"
            elif self.config.get(name,False): label,color="Configured • not verified","yellow"
            else: label,color="Not configured","dim"
            age=None if not last else max(0,int(now-last["time"]))
            detail=("No hook/ACP event this run" if last is None else f"Last {last['origin']} event: {age}s ago")
            if name=="Antigravity" and observer: detail+=" · UI: "+observer
            result[name]={"label":label,"color":color,"detail":detail,"active_sessions":len(records)}
        # Limit retained session entries; last evidence remains per agent.
        for k,v in list(self.sessions.items()):
            if now-v["time"]>3600: del self.sessions[k]
        return result
