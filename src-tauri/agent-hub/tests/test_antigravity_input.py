import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import antigravity_watch as ui, main, transport as ipc
from test_reliability import Node

class InputTests(unittest.TestCase):
    def test_question_form_from_reported_ui(self):
        submit=Node("Button","Submit ↵")
        submit.is_enabled=lambda: False
        card=Node("Group","",[Node("Text","Which framework do you prefer?"),
              Node("RadioButton","React"),Node("RadioButton","Vue"),Node("RadioButton","Angular"),
              Node("RadioButton","Svelte"),Node("Button","Skip"),submit])
        scope=Node("Pane","Antigravity",[card])
        d=ui.blank_diag()
        cards=list(ui.input_cards(scope,d))
        self.assertEqual(len(cards),1)
        self.assertIn("Which framework do you prefer?",cards[0][1])
        self.assertIn("React",cards[0][1])
        self.assertEqual(d["question_control_pairs"],1)
        self.assertEqual(list(ui.cards(scope)),[])
    def test_exact_status_fallback(self):
        scope=Node("Pane","Antigravity",[Node("Text","Asking 1 question"),Node("Text","Waiting for user input..")])
        d=ui.blank_diag()
        self.assertEqual(ui.input_signals(scope,d),(True,True))
        self.assertIn("Waiting for user input",d["input_status_labels"])
    def test_chat_sentence_not_status(self):
        scope=Node("Pane","Antigravity",[Node("Text","I'm waiting for user input from another agent.")])
        self.assertEqual(ui.input_signals(scope,ui.blank_diag()),(False,False))
    def test_generic_submit_not_question(self):
        scope=Node("Pane","Antigravity",[Node("Group","",[Node("Text","Settings"),Node("Button","Submit"),Node("Button","Skip")])])
        self.assertEqual(list(ui.input_cards(scope,ui.blank_diag())),[])
    def test_input_observation_opens_notch_read_only(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(ipc,"ROOT",Path(folder)):
            ipc.setup(); out=[]; hub=main.Hub(out.append)
            event=ipc.publish("Antigravity in VS Code","test","observed_input","What framework?",origin="uia",inline=True)
            self.assertTrue(hub.ingest(event))
            hub.render(show=True)
            self.assertIn({"type":"show"},out)
            self.assertIn("Input required",str(out))
            self.assertFalse(hub.pending[event["id"]]["inline"])
            self.assertEqual(hub.connections.snapshot(hub.pending.values())["Antigravity"]["label"],"Approval / input pending")
            hub.event({"type":"event","kind":"click","id":"submit:"+event["id"]})
            self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
if __name__=="__main__": unittest.main()
