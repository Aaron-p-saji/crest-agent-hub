import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import compact, main, transport as ipc
class CompactTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=patch.object(ipc,"ROOT",Path(self.tmp.name)); self.p.start(); ipc.setup()
        self.out=[];self.h=main.Hub(self.out.append)
    def tearDown(self):
        self.p.stop();self.tmp.cleanup()
    def emit(self,kind,**kwargs):
        e=ipc.publish("Claude in VS Code","sess",kind,kwargs.pop("body",""),cwd=r"D:\Projects\example_project",origin="hook",**kwargs)
        self.h.ingest(e); return e
    def test_dedupe_accessibility_options(self):
        q=compact.observed_question("Which framework?\n1 React\n1\nReact\n2 Vue\nVue\n5 Other (write your answer)\n5")
        self.assertEqual(q["question"],"Which framework?")
        self.assertEqual(compact.option_labels(q),["React","Vue","Other (type in agent)"])
    def test_project_from_title(self):
        self.assertEqual(compact.project_from_title("main.py - example_project - Visual Studio Code"),"example_project")
        self.assertEqual(compact.project_from_title("main.py - Visual Studio Code"),"")
    def test_small_question_choice_button(self):
        q={"question":"Which framework?","options":[{"label":"React"},{"label":"Vue"}]}
        e=self.emit("input",questions=[q],inline=True)
        card=self.h.request_card(e["id"],e)
        self.assertIn("React",str(card)); self.assertIn("example_project",str(card))
        self.h.event({"type":"event","kind":"click","id":f"choice:{e['id']}:0"})
        self.assertEqual(ipc.read(ipc.ROOT/"replies"/(e["id"]+".json"))["answers"],{"Which framework?":"React"})
    def test_multiselect_requires_explicit_send(self):
        q={"question":"Which?","multiSelect":True,"options":[{"label":"React"},{"label":"Vue"}]}
        e=self.emit("input",questions=[q],inline=True)
        for i in range(2): self.h.event({"type":"event","kind":"click","id":f"choice:{e['id']}:{i}"})
        file=ipc.ROOT/"replies"/(e["id"]+".json")
        self.assertFalse(file.exists())
        self.h.event({"type":"event","kind":"click","id":f"choices-send:{e['id']}"})
        self.assertEqual(ipc.read(file)["answers"],{"Which?":"React, Vue"})
    def test_large_question_only_go_and_release(self):
        q={"question":"Which?","options":[{"label":"A very long answer option that needs the complete native UI"}]}
        e=self.emit("input",questions=[q],inline=True)
        card=self.h.request_card(e["id"],e)
        self.assertNotIn("A very long",str(card))
        self.assertNotIn("choice:",str(card));self.assertIn("Go to agent",str(card))
        with patch.object(main,"focus",return_value=True):
            self.h.event({"type":"event","kind":"click","id":"go:"+e["id"]})
        self.assertEqual(ipc.read(ipc.ROOT/"replies"/(e["id"]+".json"))["action"],"native")
    def test_large_approval_cannot_approve_truncated_text(self):
        e=self.emit("approval",body="Bash\n"+'{"command":"'+("x"*300)+'"}',inline=True)
        self.assertNotIn("Allow once",str(self.h.request_card(e["id"],e)))
        self.h.event({"type":"event","kind":"click","id":"approve:"+e["id"]})
        self.assertFalse((ipc.ROOT/"replies"/(e["id"]+".json")).exists())
    def test_completion_and_counts(self):
        self.emit("working",event="UserPromptSubmit",body="Review the project")
        self.assertEqual(len(self.h.tally()[0]),1)
        e=self.emit("done",event="Stop")
        self.assertEqual(len(self.h.tally()[0]),0)
        self.h.render()
        self.assertIn("Finished",str(self.out));self.assertIn("Review the project",str(self.out))
        self.h.event({"type":"event","kind":"click","id":"completed-ok:"+e["id"]})
        self.assertFalse(self.h.completed)
    def test_read_only_options_never_reply(self):
        e=ipc.publish("Antigravity in VS Code","w","observed_input","Which?\n1 React\nReact\n2 Vue\nVue",origin="uia",project="example_project")
        self.h.ingest(e); v=str(self.h.request_card(e["id"],e))
        self.assertIn("React",v);self.assertNotIn("choice:",v)
        self.h.event({"type":"event","kind":"click","id":f"choice:{e['id']}:0"})
        self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
if __name__=="__main__": unittest.main()
