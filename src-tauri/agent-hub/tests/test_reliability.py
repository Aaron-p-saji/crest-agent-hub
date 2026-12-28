import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import main, transport as ipc, antigravity_watch as watch

class FileTests(unittest.TestCase):
    def test_transient_replace_retries(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"heartbeat.json"
            real=ipc.os.replace
            calls=[]
            def flaky(a,b):
                calls.append(a)
                if len(calls)<3: raise PermissionError("sharing violation")
                return real(a,b)
            with patch.object(ipc.os,"replace",side_effect=flaky),patch.object(ipc.time,"sleep"):
                ipc.atomic(target,{"time":1})
            self.assertEqual(ipc.read(target),{"time":1})
            self.assertEqual(len(calls),3)
            self.assertFalse(list(Path(d).glob("*.tmp")))
    def test_persistent_status_failure_not_fatal(self):
        with patch.object(ipc,"atomic",side_effect=PermissionError(5,"locked")),patch("sys.stderr"):
            self.assertFalse(main.write_status(Path("heartbeat.json"),{"time":1}))
    def test_nonsharing_failure_does_not_retry(self):
        with patch.object(ipc.time,"sleep") as sleep:
            with self.assertRaises(FileNotFoundError):
                ipc.retry_io(lambda: (_ for _ in ()).throw(FileNotFoundError()))
            sleep.assert_not_called()

class Node:
    seq=0
    def __init__(self,kind,name="",children=()):
        Node.seq+=1; self.id=Node.seq
        self.element_info=self; self.element=self
        self.control_type=kind; self.name=name; self._children=list(children); self._parent=None
        for child in self._children: child._parent=self
    def GetRuntimeId(self): return [self.id]
    def children(self): return self._children
    def parent(self): return self._parent
    def is_visible(self): return True
    def is_enabled(self): return True

class ObserverTests(unittest.TestCase):
    def test_nested_noncontainer_does_not_block(self):
        allow=Node("Button","Run command (Alt+Enter)")
        deny=Node("Button","Cancel")
        card=Node("Group","",[
            Node("Text","Permission to run command"),Node("Other","",[Node("Other","",[allow])]),deny])
        scope=Node("Document","Antigravity",[card])
        diag=watch.blank_diag()
        results=list(watch.cards(scope,diag))
        self.assertEqual(len(results),1)
        self.assertGreaterEqual(diag["opposing_control_pairs"],1)
        self.assertIn("Run command",diag["permission_labels"])
    def test_generic_review_controls_not_approval(self):
        scope=Node("Pane","Antigravity",[Node("Group","",[Node("Text","Review changes"),Node("Button","Accept"),Node("Button","Reject")])])
        self.assertFalse(list(watch.cards(scope)))
    def test_skip_read_entire_scope(self):
        scope=Node("Pane","Antigravity",[Node("Text","Permission"),Node("Button","Allow"),Node("Button","Deny")])
        self.assertFalse(list(watch.cards(scope)))
    def test_explicit_permission_pair_without_caption(self):
        scope=Node("Pane","Antigravity",[Node("Group","",[Node("Button","Allow once"),Node("Button","Deny")])])
        self.assertEqual(len(list(watch.cards(scope))),1)
if __name__=="__main__": unittest.main()
