import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
class ProcessTest(unittest.TestCase):
    def test_real_hook_to_fenn_and_deny(self):
        with tempfile.TemporaryDirectory() as d:
            env=dict(os.environ,CREST_AGENT_HUB_MAILBOX=d)
            host=subprocess.Popen([sys.executable,str(BASE/"main.py")],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not (Path(d)/"heartbeat.json").exists():
                    self.assertLess(time.monotonic(),end); time.sleep(.05)
                hook=subprocess.Popen([sys.executable,str(BASE/"adapters.py"),"Codex","PermissionRequest"],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                try:
                    hook.stdin.write(json.dumps({"session_id":"integration-test","tool_name":"Bash","tool_input":{"command":"echo test"}})); hook.stdin.close()
                    # Drain Fenn output asynchronously to avoid platform-specific pipe polling.
                    import queue, threading
                    q=queue.Queue()
                    def read():
                        for line in host.stdout: q.put(json.loads(line))
                    threading.Thread(target=read,daemon=True).start()
                    request=None; shown=False
                    while not (request and shown):
                        msg=q.get(timeout=5)
                        if msg["type"]=="show": shown=True
                        if msg["type"]=="page":
                            def walk(x):
                                if isinstance(x,dict):
                                    if str(x.get("id","")).startswith("deny:"): return x["id"]
                                    for value in x.values():
                                        result=walk(value)
                                        if result: return result
                                if isinstance(x,list):
                                    for value in x:
                                        result=walk(value)
                                        if result: return result
                            request=walk(msg) or request
                    self.assertIsNone(hook.poll())
                    host.stdin.write(json.dumps({"type":"event","kind":"click","id":request})+"\n"); host.stdin.flush()
                    hook.wait(timeout=5)
                    self.assertEqual(json.loads(hook.stdout.read())["hookSpecificOutput"]["decision"]["behavior"],"deny")
                finally:
                    if hook.poll() is None: hook.kill(); hook.wait()
                    hook.stdout.close(); hook.stderr.close()
            finally:
                host.stdin.write('{"type":"shutdown"}\n'); host.stdin.flush()
                host.wait(timeout=5)
                host.stdin.close(); host.stdout.close(); host.stderr.close()
if __name__=="__main__": unittest.main()
