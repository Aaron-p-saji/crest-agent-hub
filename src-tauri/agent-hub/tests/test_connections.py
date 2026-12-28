import tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import connections, main, transport as ipc, antigravity_watch as ui, acp_bridge

class StatusTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch.object(ipc,"ROOT",Path(self.temp.name)); self.patch.start()
        ipc.setup()
    def tearDown(self):
        self.patch.stop(); self.temp.cleanup()
    def test_manual_does_not_connect(self):
        now=time.time(); c=connections.Connections()
        c.observe(dict(agent="Codex",session="manual",kind="approval",created=now,origin="manual"),now)
        self.assertFalse(c.last)
    def test_config_only_not_verified(self):
        c=connections.Connections()
        with patch.object(connections,"configured",return_value=True):
            s=c.snapshot(now=time.time())
        self.assertEqual(s["Codex"]["label"],"Configured • not verified")
    def test_hook_recent_and_stale(self):
        c=connections.Connections(); now=time.time()
        c.observe(dict(agent="Codex in VS Code",session="a",kind="working",created=now,origin="hook"),now)
        self.assertEqual(c.snapshot(now=now)["Codex"]["label"],"Working")
        self.assertEqual(c.snapshot(now=now+121)["Codex"]["label"],"Last seen • idle / unknown")
    def test_all_three_statuses_render(self):
        o=[]; h=main.Hub(o.append)
        for agent in ("Codex","Claude Code","Antigravity"):
            h.ingest(ipc.publish(agent,"session-"+agent,"working",origin="hook"))
        h.render()
        import json
        s=json.dumps(o)
        self.assertIn("Codex",s); self.assertIn("Claude Code",s); self.assertIn("Antigravity",s)
        self.assertIn("3/0",s)
        self.assertEqual(len(h.connections.last),3)
    def test_uia_needs_controls_and_context(self):
        self.assertFalse(ui.classify([],"Permission required"))
        self.assertFalse(ui.classify(["Allow"],"Permission required"))
        self.assertFalse(ui.classify(["Accept","Reject"],"Unrelated message"))
        self.assertTrue(ui.classify(["Allow","Deny"],""))
        self.assertTrue(ui.classify(["Allow once","Deny"],"Permission to run command"))
    def test_ui_event_never_inline(self):
        h=main.Hub(lambda m:None)
        req=ipc.publish("Antigravity in VS Code","ui","observed_approval","Permission",origin="uia",inline=True)
        self.assertTrue(h.ingest(req))
        self.assertFalse(h.pending[req["id"]]["inline"])
        h.event({"type":"event","kind":"click","id":"approve:"+req["id"]})
        self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
    def test_acp_only_explicit_request_and_resolution(self):
        o=acp_bridge.Observer()
        o.message("agent",{"method":"session/update","params":{"sessionId":"s"}})
        self.assertFalse(list((ipc.ROOT/"inbox").glob("*.json")))
        o.message("agent",{"jsonrpc":"2.0","id":4,"method":"session/request_permission","params":{"sessionId":"s","toolCall":{"title":"Run test"}}})
        e=ipc.read(next((ipc.ROOT/"inbox").glob("*.json")))
        self.assertEqual(e["kind"],"approval"); self.assertEqual(e["origin"],"acp"); self.assertFalse(e["inline"])
        o.message("client",{"jsonrpc":"2.0","id":4,"result":{"outcome":{"outcome":"cancelled"}}})
        self.assertEqual(len(o.pending),0)
        events=[ipc.read(p) for p in (ipc.ROOT/"inbox").glob("*.json")]
        self.assertEqual({x["kind"] for x in events},{"approval","resolved"})

if __name__=="__main__": unittest.main()
