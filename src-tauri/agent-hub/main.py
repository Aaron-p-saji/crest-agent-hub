"""Fenn protocol v1 host. All state and user decisions stay on this PC."""
import json, os, queue, re, subprocess, sys, threading, time
from pathlib import Path
import transport as ipc
from focus import focus, focus_notice
from connections import Connections, NAMES, SHORT, family
from compact import project, surface, agent_name, one_line, questions, compact_choices, approval_text, small_approval, approval_question

ID=re.compile(r"^[a-f0-9]{32}$")
ATTENTION={"observed_input","observed_approval","approval","input","possible_approval","possible_input"}
LABELS={"observed_input":"INPUT REQUIRED — answer in Antigravity","observed_approval":"APPROVAL UI DETECTED — verify in Antigravity","approval":"APPROVAL REQUIRED","input":"INPUT REQUIRED","possible_approval":"POSSIBLE APPROVAL — check agent","possible_input":"POSSIBLE INPUT — check agent","working":"Working","done":"Completed"}
def text(s, **kw): return dict(type="text",text=str(s),**({"wrap":True}|kw))
def col(children, **kw): return dict(type="column",children=children,**kw)
def row(children): return dict(type="row",children=children,align="center")
def btn(id,label,**kw): return dict(type="button",id=id,label=label,**kw)
def send(msg): print(json.dumps(msg,ensure_ascii=True),flush=True)
def write_status(path,obj):
    try: ipc.atomic(path,obj); return True
    except OSError as e:
        print("Agent Hub mailbox write deferred: "+path.name+" ("+str(getattr(e,"winerror",e.errno))+")",file=sys.stderr,flush=True)
        return False
def safe_unlink(path):
    try: ipc.unlink(path); return True
    except OSError: return False
def ordered_inbox():
    found=[]
    for path in (ipc.ROOT/"inbox").glob("*.json"):
        try: found.append((path.stat().st_mtime_ns,path))
        except OSError: continue
    return [p for _,p in sorted(found)]


class Hub:
    def __init__(self, output=send):
        self.output=output; self.pending={}; self.sessions={}; self.drafts={}; self.notice=""; self.connections=Connections(); self.diagnostics=False; self.completed={}; self.tasks={}
    def ingest(self,e):
        if not isinstance(e,dict) or not ID.fullmatch(str(e.get("id",""))) or not isinstance(e.get("agent"),str) or not isinstance(e.get("session"),str): return False
        if not isinstance(e.get("expires"),(float,int)) or e["expires"]<=time.time(): return False
        if e.get("kind") not in ATTENTION|{"working","done","resolved","clear","session_end"}: return False
        self.connections.observe(e)
        key=(e["agent"],e["session"])
        kind=e["kind"]
        previous=self.sessions.get(key)
        if kind=="working" and e.get("event") in ("UserPromptSubmit","PreInvocation","SessionStart") and e.get("text"):
            self.tasks[key]=one_line(e["text"])[:160]
        if kind=="working": self.completed.pop(key,None)
        if kind=="resolved":
            for k,v in list(self.pending.items()):
                if (v["agent"],v["session"])==key and v["request"]==e.get("request"): self.remove(k)
        elif kind in ("working","clear","done","session_end"):
            for k,v in list(self.pending.items()):
                if (v["agent"],v["session"])==key and not v["inline"] and v.get("origin") not in ("acp","uia"): self.remove(k)
            self.sessions[key]=e
            if kind=="done" and e.get("origin") in ("hook","acp") and previous and previous["kind"] not in ("done","session_end"):
                self.completed[key]=e
                return True
        else:
            if not isinstance(e.get("text"),str) or not isinstance(e.get("request"),str): return False
            e["inline"]= e.get("inline") is True and kind in ("approval","input") and e.get("origin")!="uia"
            if e["inline"] and kind=="input" and not (isinstance(e.get("questions"),list) and 1<=len(e["questions"])<=4 and all(isinstance(q,dict) and isinstance(q.get("question"),str) for q in e["questions"])): return False
            self.pending[e["id"]]=e
            self.sessions[key]=e
            return True
        return False
    def remove(self,id):
        old=self.pending.pop(id,None); self.drafts.pop(id,None)
        if old:
            key=(old["agent"],old["session"])
            if self.sessions.get(key,{}).get("id")==id:
                self.sessions[key]=dict(old,kind="clear",expires=time.time()+120)
    def prune(self):
        now=time.time()
        expired=[k for k,v in self.pending.items() if v["expires"]<=now]
        for k in expired: self.remove(k)
        for k,v in list(self.sessions.items()):
            if v["expires"]<=now: self.sessions.pop(k)
        for k,e in list(self.completed.items()):
            if e.get("expires",0)<=now: self.completed.pop(k,None)
        for k in list(self.tasks):
            if k not in self.sessions and k not in self.completed: self.tasks.pop(k,None)
        return bool(expired)
    def tally(self):
        waiting=list(self.pending.values())
        active=[]
        for e in self.sessions.values():
            if e.get("kind")!="working" or e.get("origin") not in ("hook","acp"): continue
            if time.time()-e.get("created",0)>120: continue
            if any((family(p["agent"])==family(e["agent"]) and
                    (p["session"]==e["session"] or (project(p)!="Unknown project" and project(p).casefold()==project(e).casefold() and p.get("origin")=="uia"))) for p in waiting): continue
            active.append(e)
        return active,waiting

    def heading(self,e,label,color):
        return [row([text("●",color=color,size="body"),text(project(e),bold=True,wrap=False),
                     {"type":"spacer"},text(agent_name(e)+" · "+surface(e),size="small",color="dim",wrap=False)]),
                text(label,color=color,size="small",bold=True)]

    def request_card(self,id,e):
        is_input="input" in e["kind"]
        label=("Possible input" if e["kind"]=="possible_input" else "Input required") if is_input else ("Possible approval" if e["kind"]=="possible_approval" else "Approval UI detected" if e["kind"]=="observed_approval" else "Approval required")
        if approval_question(e):
            label="Approval requested · question"
        color="#69A9FF" if is_input and not approval_question(e) else "yellow"
        ch=self.heading(e,label,color)
        go=btn("go:"+id,"Go to agent",primary=True,icon="arrow-square-out")
        if is_input:
            choices=compact_choices(e)
            if choices:
                q,labels=choices
                ch.append(text(one_line(q["question"]),bold=True))
                if e["inline"]:
                    # Offer only finite short choices. Multiple selection requires explicit Send.
                    for i in range(0,len(labels),3):
                        buttons=[]
                        for j,v in enumerate(labels[i:i+3],i):
                            selected=v in self.drafts.get(id,{}).get("selected",[])
                            buttons.append(btn(f"choice:{id}:{j}",("✓ " if selected else "")+v,primary=selected or not q.get("multiSelect")))
                        ch.append(row(buttons))
                    if q.get("multiSelect"):
                        ch.append(row([btn("choices-send:"+id,"Send answers",primary=True),btn("go:"+id,"Go to agent")]))
                    else: ch.append(btn("go:"+id,"Go to agent"))
                else:
                    # Read-only observed Antigravity choices are labels, not pretend response buttons.
                    for i in range(0,len(labels),3):
                        ch.append(row([text("• "+v,color="#69A9FF",size="small",wrap=False) for v in labels[i:i+3]]))
                    ch.append(go)
            else:
                qs=questions(e)
                prompt=one_line(qs[0].get("question")) if len(qs)==1 else ""
                if prompt and len(prompt)<=130: ch.append(text(prompt,bold=True))
                else: ch.append(text("Open the agent to review the question." if not qs else "Detailed question • open the agent",color="dim"))
                ch.append(go)
        else:
            if small_approval(e):
                ch.append(text(approval_text(e),mono=True))
                if e["inline"]: ch.append(row([btn("deny:"+id,"Deny"),btn("approve:"+id,"Allow once",primary=True),btn("go:"+id,"Go to agent")]))
                else: ch.append(go)
            else:
                # Never permit an approval when the complete details do not fit.
                ch.append(text("Review the full request in the agent.",color="dim"))
                ch.append(go)
        return {"type":"card","children":ch,"gap":5,"padding":8}

    def render(self, show=False):
        active,waiting=self.tally()
        count=len(waiting); working=len(active)
        observer=None; scan_hint=""; windows=0
        if (ipc.ROOT/"watch-antigravity.enabled").exists():
            observer="Waiting for observer"
            try:
                state=ipc.read(ipc.ROOT/"antigravity-ui.json")
                if time.time()-state["time"]<20 or state.get("state")=="Optional pywinauto not installed":
                    observer=state["state"]; windows=state.get("observed_agent_windows",0)
                    scan_hint=f"UI scan: {state.get('matched_approval_cards',0)} approvals, {state.get('matched_input_cards',0)} inputs"
            except (OSError,ValueError,TypeError,KeyError): pass
        states=self.connections.snapshot(waiting,observer=observer)
        counters=row([text("●",color="green"),text(str(working),bold=True),text("●",color="yellow"),text(str(count),bold=True)])
        self.output({"type":"tile","view":col([counters,text("Working · Waiting",size="small",color="dim",wrap=False)],gap=0,align="center")})
        # First screen: requests before session status. Technical details are opt-in.
        children=[row([text("●",color="green"),text(f"{working} working",size="small"),text("●",color="yellow"),text(f"{count} waiting",size="small"),{"type":"spacer"},btn("diagnostics","Status" if not self.diagnostics else "Back",icon="info")])]
        if self.notice: children.append(text(self.notice,color="yellow",size="small"))
        if self.diagnostics:
            for n in NAMES:
                st=states[n]
                children.append(col([row([text(n,bold=True),{"type":"spacer"},text(st["label"],color=st["color"],size="small")]),text(st["detail"],size="small",color="dim")],gap=1))
            if scan_hint: children.append(text(scan_hint,size="small",color="dim"))
            if windows: children.append(text(f"{windows} observed Antigravity VS Code windows",size="small",color="dim"))
        else:
            for id,e in sorted(self.pending.items(),key=lambda item:item[1].get("created",0),reverse=True):
                children.append(self.request_card(id,e))
            for e in active:
                key=(e["agent"],e["session"])
                ch=self.heading(e,"Working","green")
                task=self.tasks.get(key) or one_line(e.get("text",""))
                if task: ch.append(text(task[:110],size="small",color="dim",wrap=False))
                ch.append(btn("session-go:"+e["id"],"Open",icon="arrow-square-out"))
                children.append({"type":"card","children":ch,"gap":4,"padding":7})
            for key,e in sorted(self.completed.items(),key=lambda item:item[1].get("created",0),reverse=True):
                ch=self.heading(e,"Finished","green")
                task=self.tasks.get(key) or one_line(e.get("text",""))
                if task: ch.append(text(task[:110],size="small",color="dim",wrap=False))
                ch.append(row([btn("session-go:"+e["id"],"Open agent",primary=True),btn("completed-ok:"+e["id"],"OK")]))
                children.append({"type":"card","children":ch,"gap":4,"padding":7})
            if len(children)==1: children.append(text("No active sessions or requests.",color="dim"))
        self.output({"type":"page","view":col(children,scroll=True,gap=5)})
        # Fenn's public protocol exposes a single collapsed badge, not two
        # independently colored labels. Use a compact work/wait numeric label.
        total=working+count
        self.output({"type":"badge","badge":{"kind":"ring","progress":working/total,"label":f"{working}/{count}"} if total else None})
        self.output({"type":"active","active":bool(count)})
        if show: self.output({"type":"show"})
        write_status(ipc.ROOT/"status.json",{"count":count,"working":working,"text":f"Agent Hub — {working} working, {count} waiting","time":time.time()})
    def event(self,m):
        if m.get("type")=="hotkey": self.output({"type":"show"}); return
        if m.get("type")!="event": return
        parts=str(m.get("id","")).split(":")
        if parts==["diagnostics"] and m.get("kind")=="click":
            self.diagnostics=not self.diagnostics; self.render(); return
        if len(parts)<2: return
        action,id=parts[:2]
        if action in ("session-go","completed-ok") and m.get("kind")=="click":
            for key,e in list(self.completed.items()):
                if e["id"]==id:
                    if action=="completed-ok": self.completed.pop(key,None)
                    else: self.notice=focus_notice(e,focus)
                    self.render(); return
            for e in self.sessions.values():
                if e["id"]==id and action=="session-go": self.notice=focus_notice(e,focus); self.render(); return
            return
        e=self.pending.get(id)
        if not e or e["expires"]<=time.time(): return
        if action=="answer" and m.get("kind") in ("change","submit") and len(parts)==3:
            try: i=int(parts[2])
            except ValueError: return
            if e["inline"] and e["kind"]=="input" and 0<=i<len(e["questions"]) and isinstance(m.get("value"),str): self.drafts.setdefault(id,{})[i]=m["value"]
            return
        if m.get("kind")!="click": return
        if action=="go":
            if e["inline"]:
                # Release the synchronous hook before focusing the originating UI.
                if not write_status(ipc.ROOT/"replies"/(id+".json"),{"id":id,"action":"native"}):
                    self.notice="Could not release the hook; wait for the native prompt."; self.render(); return
                self.remove(id)
            self.notice=focus_notice(e,focus)
        elif action=="copy": self.output({"type":"copy","text":e["text"]})
        elif action=="dismiss" and not e["inline"]: self.remove(id)
        elif e["inline"]:
            reply={"id":id,"action":action}
            if action in ("choice","choices-send") and e["kind"]=="input":
                choices=compact_choices(e)
                if not choices: return
                q,labels=choices
                selected=self.drafts.setdefault(id,{}).setdefault("selected",[])
                if action=="choice":
                    try: value=labels[int(parts[2])]
                    except (ValueError,IndexError): return
                    if q.get("multiSelect"):
                        if value in selected: selected.remove(value)
                        else: selected.append(value)
                        self.render(); return
                    selected[:]=[value]
                if not selected: return
                reply.update(action="answer",answers={q["question"]:", ".join(selected)})
            elif action=="submit" and e["kind"]=="input":
                answers={q["question"]:self.drafts.get(id,{}).get(i,"").strip() for i,q in enumerate(e["questions"])}
                if not all(answers.values()): self.notice="Answer every question first."; self.render(); return
                reply.update(action="answer",answers=answers)
            elif action in ("approve","deny") and e["kind"]=="approval":
                if not small_approval(e): return
            elif action!="native": return
            if not write_status(ipc.ROOT/"replies"/(id+".json"),reply):
                self.notice="Response could not be written. Retry or use the native agent prompt."; self.render(); return
            self.remove(id); self.notice=""
        self.render()

def run():
    ipc.setup()
    write_status(ipc.ROOT/"heartbeat.json",{"time":time.time()})
    hub=Hub()
    inbox=queue.Queue()
    def reader():
        for line in sys.stdin:
            try: inbox.put(json.loads(line))
            except ValueError: pass
        inbox.put({"type":"shutdown"})
    threading.Thread(target=reader,daemon=True).start()
    tray=None
    if os.name=="nt":
        try:
            tray=subprocess.Popen([sys.executable,str(Path(__file__).with_name("tray.py"))],creationflags=0x08000000)
        except OSError: pass
    hub.render()
    beat=0
    last_status=0
    watcher=None
    last_launch=0
    try:
        while True:
            now=time.time()
            if now-beat>=1:
                write_status(ipc.ROOT/"heartbeat.json",{"time":now}); beat=now
            changed=hub.prune(); show=False
            enabled=os.name=="nt" and (ipc.ROOT/"watch-antigravity.enabled").exists()
            if enabled and (watcher is None or watcher.poll() is not None) and now-last_launch>=15:
                last_launch=now
                try: watcher=subprocess.Popen([sys.executable,str(Path(__file__).with_name("antigravity_watch.py"))],creationflags=0x08000000)
                except OSError: pass
            if not enabled and watcher is not None:
                watcher.terminate() if watcher.poll() is None else None
                watcher=None
            if now-last_status>=5:
                changed=True; last_status=now
            for path in ordered_inbox():
                try: e=ipc.read(path)
                except OSError: continue # transient file lock, preserve message for next scan
                except (ValueError,TypeError,KeyError,AttributeError):
                    safe_unlink(path); continue
                if safe_unlink(path):
                    try: show=hub.ingest(e) or show; changed=True
                    except (ValueError,TypeError,KeyError,AttributeError): pass
            # Tray clicks can open the page but never issue a decision.
            signal=ipc.ROOT/"open.signal"
            if signal.exists() and safe_unlink(signal): show=True
            if show: hub.diagnostics=False
            if changed or show: hub.render(show)
            try: m=inbox.get(timeout=.2)
            except queue.Empty: continue
            if not isinstance(m,dict): continue
            if m.get("type")=="shutdown": break
            hub.event(m)
    finally:
        safe_unlink(ipc.ROOT/"heartbeat.json")
        if watcher and watcher.poll() is None: watcher.terminate()
        if tray:
            try: tray.wait(timeout=3)
            except subprocess.TimeoutExpired: tray.terminate()
if __name__=="__main__": run()
