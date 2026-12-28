"""Transparent, observer-only stdio proxy for a custom Antigravity ACP client.
Forward all protocol messages unchanged; mirror only explicit permission requests.
The IDE retains all permissions and is the sole responder.
"""
import argparse, json, os, queue, subprocess, sys, threading, time, uuid
import transport as ipc
AGENT="Antigravity ACP"

class Observer:
    def __init__(self, emit=ipc.publish):
        self.emit=emit; self.pending={}; self.turns={}; self.sessions=set(); self.bridge=uuid.uuid4().hex[:12]
    def session(self,raw):
        return self.bridge+":"+str(raw or "connection")
    def post(self,s,kind,text="",**kw):
        return self.emit(AGENT,s,kind,text,origin="acp",pid=os.getppid(),**kw)
    def message(self,direction,m):
        if not isinstance(m,dict): return
        method=m.get("method"); params=m.get("params") or {}
        if not isinstance(params,dict): params={}
        rid=json.dumps(m.get("id"),sort_keys=True) if "id" in m else None
        s=self.session(params.get("sessionId"))
        if direction=="agent" and method=="session/request_permission" and rid is not None:
            self.sessions.add(s)
            if rid in self.pending: return
            request=self.post(s,"approval",json.dumps(params,ensure_ascii=False,indent=2),event=method,seconds=900)
            self.pending[rid]=(s,request["request"])
        elif direction=="client" and not method and rid in self.pending:
            s,request=self.pending.pop(rid)
            self.post(s,"resolved",request=request,event="permission response",seconds=60)
        elif direction=="client" and method=="session/prompt" and rid is not None:
            self.sessions.add(s); self.turns[rid]=s
            self.post(s,"working",event=method)
        elif direction=="agent" and not method and rid in self.turns:
            s=self.turns.pop(rid)
            self.post(s,"done",event="prompt completed")
            self.resolve_session(s)
        elif direction=="client" and method in ("session/cancel","session/close"):
            self.resolve_session(s)
            self.post(s,"session_end" if method=="session/close" else "clear",event=method)
    def resolve_session(self,s):
        for rid,(session,request) in list(self.pending.items()):
            if s==session:
                self.post(s,"resolved",request=request,event="session ended",seconds=60); del self.pending[rid]
    def close(self):
        for s in self.sessions:
            self.resolve_session(s); self.post(s,"session_end",event="ACP transport closed",seconds=60)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agy",default="agy",help="Path to trusted Antigravity executable")
    p.add_argument("agy_args",nargs=argparse.REMAINDER)
    args=p.parse_args()
    extra=args.agy_args
    if extra and extra[0]=="--": extra=extra[1:]
    child=subprocess.Popen([args.agy,"acp",*extra],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None)
    events=queue.Queue(maxsize=256); observer=Observer()
    def enqueue(direction,line):
        if len(line)>ipc.MAX_BYTES: return
        try: events.put_nowait((direction,json.loads(line)))
        except (ValueError,queue.Full): pass
    # No log, no rewrite, no synthesized permission response; keep protocol traffic transparent.
    def upstream():
        try:
            for line in sys.stdin.buffer:
                enqueue("client",line); child.stdin.write(line); child.stdin.flush()
        except (OSError,BrokenPipeError): pass
        finally:
            try: child.stdin.close()
            except OSError: pass
    def worker():
        while True:
            entry=events.get()
            if entry is None: break
            try: observer.message(*entry)
            except Exception: pass
        try: observer.close()
        except Exception: pass
    t=threading.Thread(target=worker,daemon=True); t.start()
    threading.Thread(target=upstream,daemon=True).start()
    try:
        for line in child.stdout:
            enqueue("agent",line); sys.stdout.buffer.write(line); sys.stdout.buffer.flush()
    finally:
        try: events.put(None,timeout=1); t.join(3)
        except queue.Full: pass
        if child.poll() is None: child.terminate()
        child.wait()
if __name__=="__main__": main()
