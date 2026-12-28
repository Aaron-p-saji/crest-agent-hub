"""Install/remove only Agent Hub hook entries; back up existing JSON first."""
import argparse, json, os, shutil, sys, time
from pathlib import Path
import transport as ipc

MARKER="crest-agent-hub"
HOME=Path.home()
def command(source,event,notify_only):
    # Windows hook shell: use forward slashes and quoted absolute paths.
    p=Path(sys.executable).as_posix()
    script=Path(__file__).with_name("adapters.py").as_posix()
    return f'"{p}" "{script}" "{source}" "{event}"'+(" --notify-only" if notify_only else "")

def owned(handler):
    return isinstance(handler,dict) and MARKER in str(handler.get("command","")).lower() and "adapters.py" in str(handler.get("command",""))

def configure(path,source,remove=False,notify_only=False):
    if path.exists():
        with path.open(encoding="utf-8-sig") as f: data=json.load(f)
    elif remove: return
    else: data={}
    if not isinstance(data,dict): raise ValueError(f"Invalid root: {path}")
    before=json.dumps(data,sort_keys=True)
    if source=="Antigravity":
        if MARKER in data:
            existing=data[MARKER]
            if not isinstance(existing,dict) or not all(isinstance(v,list) and all(owned(h) for h in v) for v in existing.values()): raise ValueError(f"Existing named hook group not owned: {path}")
            del data[MARKER]
        if not remove:
            data[MARKER]={e:[{"type":"command","command":command(source,e,True),"timeout":5}] for e in ("SessionStart","PreInvocation","Stop")}
    else:
        hooks=data.setdefault("hooks",{})
        if not isinstance(hooks,dict): raise ValueError(f"Invalid hooks: {path}")
        for event,groups in list(hooks.items()):
            if not isinstance(groups,list): continue
            kept=[]
            for g in groups:
                if not isinstance(g,dict) or not isinstance(g.get("hooks"),list): kept.append(g); continue
                entries=[h for h in g["hooks"] if not owned(h)]
                if entries or not g["hooks"]: kept.append(dict(g,hooks=entries))
            if kept: hooks[event]=kept
            else: hooks.pop(event,None)
        if not remove:
            events={"SessionStart":"","UserPromptSubmit":"","PermissionRequest":"","PostToolUse":"","Stop":"","SessionEnd":""}
            if source=="Claude Code": events.update({"PreToolUse":"AskUserQuestion","Notification":""})
            for event,matcher in events.items():
                handler={"type":"command","command":command(source,event,notify_only),"timeout":90 if event in ("PermissionRequest","PreToolUse") else 5}
                group={"hooks":[handler]}
                if matcher: group["matcher"]=matcher
                hooks.setdefault(event,[]).append(group)
    if json.dumps(data,sort_keys=True)!=before:
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists(): shutil.copy2(path,path.with_name(path.name+".agent-hub-backup-"+str(time.time_ns())))
        ipc.atomic(path,data)
        print(("Removed from " if remove else "Configured ")+str(path))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--remove",action="store_true"); p.add_argument("--notify-only",action="store_true")
    p.add_argument("--agents",nargs="+",choices=["claude","codex","antigravity","hermes"],default=["claude","codex","antigravity"])
    a=p.parse_args()
    paths={"claude":(HOME/".claude"/"settings.json","Claude Code"),
           "codex":(Path(os.environ.get("CODEX_HOME",str(HOME/".codex")))/"hooks.json","Codex"),
           "antigravity":(HOME/".gemini"/"config"/"hooks.json","Antigravity")}
    for agent in a.agents:
        if agent=="hermes":
            dest=Path(os.environ.get("HERMES_HOME",str(HOME/".hermes")))/"plugins"/MARKER
            if a.remove:
                if (dest/"plugin.yaml").exists() and (dest/"plugin.yaml").read_text().startswith("name: crest-agent-hub\n"): shutil.rmtree(dest)
            else:
                if dest.exists(): raise FileExistsError(f"Refusing to overwrite {dest}")
                shutil.copytree(Path(__file__).parent/"hermes"/MARKER,dest)
                print("Run: hermes plugins enable crest-agent-hub")
        else: configure(*paths[agent],remove=a.remove,notify_only=a.notify_only)
if __name__=="__main__": main()
