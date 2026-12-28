"""Hermes observer. Ignores password and secret prompts."""
import os, sys, threading, queue
from pathlib import Path
def register(ctx):
    appdata=os.environ.get("LOCALAPPDATA")
    code=os.environ.get("CREST_AGENT_HUB_PLUGIN_DIR") or (str(Path(appdata)/"CrestAgentHub"/"crest-agent-hub") if appdata else "")
    if not code: return
    sys.path.insert(0,code)
    import transport as ipc
    q=queue.Queue()
    def worker():
        while True:
            args=q.get()
            try: ipc.publish(*args[0],**args[1])
            except Exception: pass
    threading.Thread(target=worker,daemon=True).start()
    def on_request(kind,request_id,session_id="",session_key="",prompt="",**kw):
        if kind not in ("approval","clarify"): return
        q.put((("Hermes",session_id or session_key, "approval" if kind=="approval" else "input",prompt),{"request":str(request_id),"pid":os.getpid(),"seconds":900,"origin":"hermes"}))
    def on_done(kind,request_id,session_id="",session_key="",**kw):
        if kind in ("approval","clarify"):
            q.put((("Hermes",session_id or session_key,"resolved"),{"request":str(request_id),"origin":"hermes"}))
    ctx.register_hook("on_human_input_request",on_request)
    ctx.register_hook("on_human_input_resolved",on_done)
