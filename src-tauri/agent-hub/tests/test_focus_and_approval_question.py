import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import transport as ipc, main, compact
from focus import choose_window, focus_notice

class FocusTests(unittest.TestCase):
    def test_exact_verified_window_wins_over_same_project(self):
        item={"agent":"Antigravity in VS Code","pid":101,"hwnd":222,"project":"example_project"}
        windows=[(111,101,"Code.exe","example_project - Visual Studio Code"),(222,101,"Code.exe","example_project - Visual Studio Code")]
        self.assertEqual(choose_window(item,windows),222)
    def test_stale_handle_uses_project_title(self):
        item={"agent":"Antigravity in VS Code","pid":101,"hwnd":222,"project":"example_project"}
        windows=[(222,102,"notepad.exe","example_project"),(333,103,"Code.exe","file.py - example_project - Visual Studio Code"),(444,103,"Code.exe","other - Visual Studio Code")]
        self.assertEqual(choose_window(item,windows),333)
    def test_ambiguous_windows_not_selected(self):
        item={"agent":"Antigravity in VS Code","pid":101,"project":"example_project"}
        windows=[(111,101,"Code.exe","example_project - Visual Studio Code"),(222,101,"Code.exe","example_project - Visual Studio Code")]
        self.assertIsNone(choose_window(item,windows))
    def test_unrelated_window_not_selected(self):
        item={"agent":"Antigravity in VS Code","project":"example_project"}
        self.assertIsNone(choose_window(item,[(1,2,"Code.exe","different - Visual Studio Code")]))
    def test_focus_notice_for_windows_restriction(self):
        self.assertEqual(focus_notice({},lambda _:True),"")
        self.assertIn("Windows blocked focus",focus_notice({},lambda _:"Windows blocked focus"))

class ApprovalQuestionTests(unittest.TestCase):
    def test_reported_question_is_advisory_approval(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(ipc,"ROOT",Path(directory)):
            out=[]; h=main.Hub(out.append)
            e=ipc.publish("Antigravity in VS Code","uia-1","observed_input","Allow echo Crest approval test?",origin="uia",project="example_project")
            self.assertTrue(h.ingest(e)); card=h.request_card(e["id"],e)
            self.assertIn("Approval requested · question",str(card))
            self.assertIn("Go to agent",str(card))
            self.assertNotIn("Allow once",str(card))
            h.event({"type":"event","kind":"click","id":"approve:"+e["id"]})
            self.assertFalse(list((ipc.ROOT/"replies").glob("*.json")))
    def test_regular_question_remains_input(self):
        self.assertFalse(compact.approval_question({"kind":"observed_input","text":"Which framework do you prefer?\nReact\nVue"}))
    def test_approval_like_chat_is_not_observed_question(self):
        self.assertFalse(compact.approval_question({"kind":"possible_input","text":"Allow echo Crest approval test?"}))
