"""Manual bridge for clients without a public prompt API; no automatic permission."""
import argparse, sys
import transport as ipc
from adapters import advisory
p=argparse.ArgumentParser()
p.add_argument("agent",choices=["Claude desktop","Codex desktop","Codex in VS Code","Claude in VS Code","Antigravity","Antigravity in VS Code","Hermes","Other"])
p.add_argument("--session",default="manual")
p.add_argument("--kind",choices=["approval","input","detect"],default="detect")
p.add_argument("--cwd",default="")
a=p.parse_args()
msg=sys.stdin.read(ipc.MAX_BYTES)
if not msg.strip(): p.error("Pipe or paste request text through stdin.")
ipc.publish(a.agent,a.session,advisory(msg) if a.kind=="detect" else a.kind,msg,cwd=a.cwd)
