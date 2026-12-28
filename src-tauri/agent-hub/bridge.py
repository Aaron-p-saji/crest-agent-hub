"""Crest native UI bridge; no network listener and no automatic decisions."""
import ctypes, json, os, shutil, subprocess, sys, time, uuid
from pathlib import Path
import transport as ipc
from main import Hub, ordered_inbox, safe_unlink, write_status
from compact import project, surface, agent_name, questions, compact_choices, approval_text, small_approval, approval_question
from windows_security import private_directory
from configure import configure, HOME, MARKER

def row(e, hub):
    choices=compact_choices(e)
    qs=questions(e)
    key=(e["agent"],e["session"])
    safe_inline=e.get("inline") is True
    approval=e["kind"]=="approval" and small_approval(e) and safe_inline
    return dict(id=e["id"],kind=e["kind"],project=project(e),agent=agent_name(e),surface=surface(e),origin=e.get("origin",""),text=e.get("text",""),task=hub.tasks.get(key,""),created=e.get("created",0),question=qs[0]["question"] if len(qs)==1 else "",options=choices[1] if choices else [],multi=bool(choices and choices[0].get("multiSelect")),inline=bool(choices and safe_inline),approval=approval,approvalText=approval_text(e) if approval else "",advisory=approval_question(e),freeText=bool(safe_inline and e["kind"]=="input" and len(qs)==1 and not qs[0].get("options") and len(qs[0]["question"])<=130))

def snapshot(hub,attention):
    active,waiting=hub.tally()
    observer=None
    try:
        ui=ipc.read(ipc.ROOT/"antigravity-ui.json")
        if time.time()-ui["time"]<30: observer=ui["state"]
    except (OSError,ValueError,KeyError,TypeError): pass
    return dict(time=time.time(),attention=attention,working=len(active),waiting=len(waiting),pending=[row(e,hub) for e in sorted(waiting,key=lambda e:e["created"],reverse=True)[:50]],active=[row(e,hub) for e in active[:50]],completed=[row(e,hub) for e in sorted(hub.completed.values(),key=lambda e:e["created"],reverse=True)[:30]],connections=hub.connections.snapshot(waiting,observer=observer),notice=hub.notice)

def handle_action(hub, m):
    # Only explicit, current UI click actions; never execute command text.
    if not isinstance(m,dict): return
    id=m.get("id","")
    action=m.get("action","")
    if not isinstance(id,str) or len(id)!=32 or any(c not in "0123456789abcdef" for c in id): return
    if action in ("go","session-go","completed-ok","approve","deny","choices-send"):
        hub.event(dict(type="event",kind="click",id=action+":"+id))
    elif action=="choice" and type(m.get("index")) is int and 0<=m["index"]<5:
        hub.event(dict(type="event",kind="click",id=f"choice:{id}:{m['index']}"))
    elif action=="answer":
        e=hub.pending.get(id)
        if not e or not row(e,hub)["freeText"]: return
        value=m.get("value","")
        if isinstance(value,str) and 0<len(value.strip())<=4000:
            hub.event(dict(type="event",kind="change",id=f"answer:{id}:0",value=value))
            hub.event(dict(type="event",kind="click",id=f"submit:{id}"))

def setup(mode):
    stable=ipc.ROOT.parent/MARKER
    private_directory(ipc.ROOT.parent)
    stable.mkdir(exist_ok=True)
    if stable.stat(follow_symlinks=False).st_file_attributes & 0x400: raise OSError("Refusing reparse point")
    source=Path(__file__).parent
    for f in source.glob("*.py"): shutil.copy2(f,stable/f.name)
    shutil.copytree(source/"hermes",stable/"hermes",dirs_exist_ok=True)
    # Keep other hooks intact; refuse dual Hub integrations.
    paths=[(HOME/".claude"/"settings.json","Claude Code"),(Path(os.environ.get("CODEX_HOME",str(HOME/".codex")))/"hooks.json","Codex"),(HOME/".gemini"/"config"/"hooks.json","Antigravity")]
    if mode!="remove":
        for p,_ in paths:
            if p.exists() and "fenn-agent-hub" in p.read_text(encoding="utf-8-sig").casefold(): raise ValueError("Remove old Fenn Agent Hub hooks first.")
    args=["--agents","claude","codex","antigravity"]
    if mode=="remove": args+=["--remove"]
    elif mode=="notify": args+=["--notify-only"]
    subprocess.run([sys.executable,str(stable/"configure.py"),*args],check=True,creationflags=0x08000000)
    hermes=Path(os.environ.get("HERMES_HOME",str(HOME/".hermes")))
    dest=hermes/"plugins"/MARKER
    if hermes.exists() and (mode=="remove" or not dest.exists()):
        subprocess.run([sys.executable,str(stable/"configure.py"),"--agents","hermes",*(["--remove"] if mode=="remove" else [])],check=True,creationflags=0x08000000)
    if mode=="remove": safe_unlink(ipc.ROOT/"watch-antigravity.enabled")
    else: (ipc.ROOT/"watch-antigravity.enabled").touch()
    write_status(ipc.ROOT/"setup.json",{"message":"Hooks removed." if mode=="remove" else "Hooks configured. Restart agents; enable Hermes plugin separately if installed. Antigravity observer requires pywinauto.","time":time.time()})

def run(parent):
    private_directory(ipc.ROOT.parent); ipc.setup()
    commands=ipc.ROOT/"commands"; commands.mkdir(exist_ok=True)
    if commands.stat(follow_symlinks=False).st_file_attributes & 0x400: raise OSError("Refusing reparse point")
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.OpenProcess.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong]; k.OpenProcess.restype=ctypes.c_void_p
    k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_ulong]; k.WaitForSingleObject.restype=ctypes.c_ulong
    k.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=k.OpenProcess(0x100000,False,parent)
    if not handle: return
    import msvcrt
    lock=(ipc.ROOT/"bridge.lock").open("a+b")
    lock.seek(0)
    try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError: lock.close(); k.CloseHandle(handle); return
    hub=Hub(output=lambda _:None); attention=""; beat=0; watcher=None; last_launch=0
    try:
        for path in commands.glob("*.json"): safe_unlink(path)
        while k.WaitForSingleObject(handle,0)==258:
            now=time.time()
            if now-beat>=1:
                write_status(ipc.ROOT/"heartbeat.json",{"time":now}); beat=now
            enabled=(ipc.ROOT/"watch-antigravity.enabled").exists()
            if enabled and (watcher is None or watcher.poll() is not None) and now-last_launch>=15:
                last_launch=now
                try: watcher=subprocess.Popen([sys.executable,str(Path(__file__).with_name("antigravity_watch.py"))],creationflags=0x08000000)
                except OSError: pass
            if not enabled and watcher:
                if watcher.poll() is None: watcher.terminate()
                watcher=None
            hub.prune()
            for path in ordered_inbox():
                try: e=ipc.read(path)
                except OSError: continue
                except ValueError: safe_unlink(path); continue
                if safe_unlink(path):
                    try:
                        already=e.get("id") in hub.pending
                        if hub.ingest(e) and not already: attention=uuid.uuid4().hex
                    except (ValueError,TypeError,KeyError,AttributeError): pass
            for path in sorted(commands.glob("*.json")):
                try: m=ipc.read(path)
                except OSError: continue
                except ValueError: safe_unlink(path); continue
                if safe_unlink(path):
                    try: handle_action(hub,m)
                    except (ValueError,TypeError,KeyError,AttributeError,OSError): pass
            try: write_status(ipc.ROOT/"snapshot.json",snapshot(hub,attention))
            except ValueError: pass
            time.sleep(.45)
    finally:
        safe_unlink(ipc.ROOT/"heartbeat.json")
        if watcher and watcher.poll() is None: watcher.terminate()
        lock.close(); k.CloseHandle(handle)

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="run": run(int(sys.argv[2]))
    elif len(sys.argv)==3 and sys.argv[1]=="setup" and sys.argv[2] in ("notify","inline","remove"):
        try: setup(sys.argv[2])
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            write_status(ipc.ROOT/"setup.json",{"message":str(e),"time":time.time()})
