import tempfile, unittest
from pathlib import Path
import transport as ipc
from main import Hub
from bridge import snapshot, handle_action

class CrestBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=ipc.ROOT
        ipc.ROOT=Path(self.tmp.name)
        ipc.setup()
        self.hub=Hub(output=lambda _:None)
    def tearDown(self):
        ipc.ROOT=self.old
        self.tmp.cleanup()
    def emit(self, kind, **kw):
        event=ipc.publish("Claude in VS Code","s1",kind,kw.pop("text","echo safe"),origin=kw.pop("origin","hook"),event=kw.pop("event","PermissionRequest"),cwd=r"D:\Projects\Example",**kw)
        self.hub.ingest(event)
        return event
    def reply(self,event):
        return ipc.ROOT/"replies"/(event["id"]+".json")
    def test_explicit_deny(self):
        r=self.emit("approval",inline=True)
        s=snapshot(self.hub,"test")
        self.assertEqual(s["waiting"],1)
        self.assertEqual(s["pending"][0]["project"],"Example")
        self.assertTrue(s["pending"][0]["approval"])
        self.assertFalse(self.reply(r).exists())
        handle_action(self.hub,{"action":"deny","id":r["id"]})
        self.assertEqual(ipc.read(self.reply(r))["action"],"deny")
    def test_choices(self):
        r=self.emit("input",inline=True,questions=[{"question":"Which framework?","options":[{"label":"React"},{"label":"Vue"}]}])
        self.assertEqual(snapshot(self.hub,"test")["pending"][0]["options"],["React","Vue"])
        handle_action(self.hub,{"action":"choice","id":r["id"],"index":1})
        self.assertEqual(ipc.read(self.reply(r))["answers"],{"Which framework?":"Vue"})
    def test_observer_cannot_approve(self):
        r=self.emit("observed_input",origin="uia",text="Which framework?\n1 React\n1\nReact\n2 Vue\n2\nVue")
        self.assertFalse(snapshot(self.hub,"test")["pending"][0]["inline"])
        handle_action(self.hub,{"action":"approve","id":r["id"]})
        self.assertFalse(self.reply(r).exists())
    def test_long_approval_cannot_be_clicked(self):
        r=self.emit("approval",inline=True,text="x"*300)
        self.assertFalse(snapshot(self.hub,"test")["pending"][0]["approval"])
        handle_action(self.hub,{"action":"approve","id":r["id"]})
        self.assertFalse(self.reply(r).exists())
    def test_stale_click(self):
        r=self.emit("approval",inline=True)
        self.hub.remove(r["id"])
        handle_action(self.hub,{"action":"approve","id":r["id"]})
        self.assertFalse(self.reply(r).exists())
