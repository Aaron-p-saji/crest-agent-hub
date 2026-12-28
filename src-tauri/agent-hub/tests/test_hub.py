import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import adapters, transport as ipc, main, configure

class HubTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch.object(ipc,"ROOT",Path(self.temp.name)); self.patch.start()
        ipc.setup(); self.out=[]; self.h=main.Hub(self.out.append)
    def tearDown(self):
        self.patch.stop(); self.temp.cleanup()
    def item(self,kind="approval",**kw):
        return ipc.publish("Claude Code","session",kind,"full text",**kw)
    def test_open_and_badge(self):
        self.assertTrue(self.h.ingest(self.item()))
        self.h.render(show=True)
        self.assertIn({"type":"show"},self.out)
        self.assertIn("full text",json.dumps(self.out))
        self.assertEqual(ipc.read(ipc.ROOT/"status.json")["count"],1)
    def test_manual_approval_only(self):
        e=self.item(inline=True); self.h.ingest(e)
        p=ipc.ROOT/"replies"/(e["id"]+".json")
        self.h.render(True); self.assertFalse(p.exists())
        self.h.event({"type":"event","id":"approve:"+e["id"],"kind":"change"})
        self.assertFalse(p.exists())
        self.h.event({"type":"event","id":"approve:"+e["id"],"kind":"click"})
        self.assertEqual(ipc.read(p)["action"],"approve")
        self.assertNotIn(e["id"],self.h.pending)
    def test_observer_cannot_approve(self):
        e=self.item(); self.h.ingest(e)
        self.h.event({"type":"event","id":"approve:"+e["id"],"kind":"click"})
        self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
    def test_multi_session_resolution(self):
        a=self.item(request="one"); b=ipc.publish("Codex","other","approval","second",request="two")
        self.h.ingest(a); self.h.ingest(b)
        self.h.ingest(ipc.publish("Claude Code","session","resolved",request="one"))
        self.assertEqual(set(self.h.pending),{b["id"]})
    def test_input_and_no_approval(self):
        e=self.item("input",inline=True,questions=[{"question":"Which?"},{"question":"Why?"}])
        self.h.ingest(e)
        self.h.event({"type":"event","id":"submit:"+e["id"],"kind":"click"})
        self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
        for i,value in enumerate(("Python","Portable")):
            self.h.event({"type":"event","id":f'answer:{e["id"]}:{i}',"kind":"change","value":value})
        self.h.event({"type":"event","id":"submit:"+e["id"],"kind":"click"})
        self.assertEqual(ipc.read(ipc.ROOT/"replies"/(e["id"]+".json"))["answers"],{"Which?":"Python","Why?":"Portable"})
    def test_expired_not_answered(self):
        e=self.item(inline=True); self.h.ingest(e); e["expires"]=time.time()-1
        self.h.event({"type":"event","id":"approve:"+e["id"],"kind":"click"})
        self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
    def test_offline_native_fallback(self):
        with patch.object(ipc,"online",return_value=False):
            self.assertEqual(adapters.hook("Codex","PermissionRequest",{"tool_name":"Bash","tool_input":{"command":"echo hi"}}),{})
        e=ipc.read(next((ipc.ROOT/"inbox").glob("*.json")))
        self.assertFalse(e["inline"])
    def test_hook_explicit_deny(self):
        with patch.object(ipc,"online",return_value=True),patch.object(ipc,"wait_reply",return_value={"action":"deny"}):
            r=adapters.hook("Claude Code","PermissionRequest",{"tool_name":"Bash","tool_input":{"command":"echo hi"}})
        self.assertEqual(r["hookSpecificOutput"]["decision"]["behavior"],"deny")
    def test_hook_input_contract(self):
        d={"tool_name":"AskUserQuestion","tool_input":{"questions":[{"question":"Which?"}]}}
        with patch.object(ipc,"online",return_value=True),patch.object(ipc,"wait_reply",return_value={"action":"answer","answers":{"Which?":"Python"}}):
            r=adapters.hook("Claude Code","PreToolUse",d)
        self.assertEqual(r["hookSpecificOutput"]["updatedInput"]["answers"],{"Which?":"Python"})
    def test_antigravity_not_false_approval(self):
        self.assertEqual(adapters.hook("Antigravity","PreToolUse",{"tool_name":"run_command"}),{})
        self.assertFalse(list((ipc.ROOT/"inbox").glob("*.json")))
        self.assertEqual(adapters.advisory("Should I proceed?"),"possible_approval")
    def test_install_merge_uninstall(self):
        p=Path(self.temp.name)/"settings.json"; old={"other":True,"hooks":{"Stop":[{"hooks":[{"command":"keep"}]}]}}
        p.write_text(json.dumps(old))
        with patch.object(configure,"command",return_value='"C:/crest-agent-hub/adapters.py"'):
            configure.configure(p,"Claude Code")
            configure.configure(p,"Claude Code")
            self.assertEqual(len(json.loads(p.read_text())["hooks"]["PermissionRequest"]),1)
            configure.configure(p,"Claude Code",remove=True)
        self.assertEqual(json.loads(p.read_text()),old)

if __name__=="__main__": unittest.main()
