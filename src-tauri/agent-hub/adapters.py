"""Translate documented hook contracts, never infer approval from a tool call."""
import json, os, re, sys
import transport as ipc

# Conservative advisory text only. It cannot authorize anything.
APPROVAL = re.compile(r"\b(?:approval (?:is )?required|(?:need|require|awaiting|waiting for) your (?:approval|permission|confirmation)|(?:may|can|should) I (?:proceed|continue|run|execute)|(?:please )?(?:approve|confirm) (?:the|this|before))\b", re.I)
QUESTION = re.compile(r"\b(?:please (?:choose|select|provide|tell me|enter)|which .{1,160} (?:should I|would you)|what would you like)\b", re.I)

def advisory(text):
    if APPROVAL.search(text): return "possible_approval"
    if QUESTION.search(text): return "possible_input"
    return "done"

def dumps(x): return json.dumps(x, ensure_ascii=False, indent=2)

def decision(event, behavior, updated=None):
    d = {"behavior": behavior}
    if updated is not None: d["updatedInput"] = updated
    return {"hookSpecificOutput":{"hookEventName":event,"decision":d}}

def hook(source, event, data, notify_only=False):
    tool = data.get("tool_name","")
    arguments = data.get("tool_input",{})
    if not isinstance(arguments,dict): arguments = {"input":arguments}
    session = data.get("session_id") or data.get("conversationId") or data.get("conversation_id") or data.get("trajectory_id") or data.get("thread_id") or data.get("cwd") or str(os.getppid())
    agent = source
    if source == "Claude Code" and (os.environ.get("TERM_PROGRAM") == "vscode" or os.environ.get("VSCODE_PID") or os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "vscode"):
        agent = "Claude in VS Code"
    if source == "Codex" and (os.environ.get("TERM_PROGRAM") == "vscode" or os.environ.get("VSCODE_PID")):
        agent = "Codex in VS Code"
    if source == "Antigravity":
        app = str(data.get("transcriptPath",""))
        if "antigravity-ide" in app: agent = "Antigravity IDE"
    def emit(kind, text="", **kwargs):
        return ipc.publish(agent, session, kind, text, cwd=data.get("cwd","") or "", pid=os.getppid(), origin="hook", event=event, **kwargs)
    if event == "PermissionRequest" and source in ("Claude Code","Codex"):
        if tool == "AskUserQuestion": # separately handled by Claude PreToolUse
            return {}
        inline = not notify_only and ipc.online() and tool != "ExitPlanMode"
        item = emit("approval", tool+"\n"+dumps(arguments), inline=inline, seconds=75 if inline else 300)
        if inline:
            answer = ipc.wait_reply(item).get("action")
            if answer in ("approve","deny"):
                return decision(event, "allow" if answer=="approve" else "deny")
        return {}
    if event == "PreToolUse" and source=="Claude Code" and tool=="AskUserQuestion":
        questions = arguments.get("questions",[])
        valid = isinstance(questions,list) and 1 <= len(questions) <= 4 and all(isinstance(q,dict) and isinstance(q.get("question"),str) and q["question"] for q in questions)
        inline = valid and not notify_only and ipc.online()
        item = emit("input", dumps(arguments), inline=inline, questions=questions if valid else [], seconds=75 if inline else 300)
        if inline:
            reply = ipc.wait_reply(item)
            answers = reply.get("answers",{})
            if reply.get("action")=="answer" and isinstance(answers,dict) and all(isinstance(answers.get(q["question"]),str) and answers[q["question"]].strip() for q in questions):
                return {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","updatedInput":dict(arguments, answers=answers)}}
        return {}
    if event=="Notification" and source=="Claude Code":
        typ=data.get("notification_type","")
        msg=str(data.get("message",""))
        if typ=="permission_prompt": emit("approval",msg)
        elif typ=="idle_prompt": emit("possible_input",msg)
        return {}
    if event in ("UserPromptSubmit","PreInvocation","SessionStart"):
        emit("working", str(data.get("prompt") or data.get("user_prompt") or "")[:300])
    elif event=="SessionEnd":
        emit("session_end")
    elif event in ("PostToolUse","PostToolUseFailure"):
        emit("working",str(tool)[:80])
    elif event=="Interrupt":
        emit("clear")
    elif event in ("Stop","PostInvocation"):
        msg=data.get("last_assistant_message") or data.get("response") or data.get("message") or ""
        if isinstance(msg,dict): msg=msg.get("text","")
        if not isinstance(msg,str): msg=""
        emit(advisory(msg),msg)
    return {}

def main():
    try:
        source,event=sys.argv[1:3]
        raw=sys.stdin.buffer.read(ipc.MAX_BYTES+1)
        if len(raw)>ipc.MAX_BYTES: raise ValueError("hook payload too large")
        data=json.loads(raw)
        result=hook(source,event,data,"--notify-only" in sys.argv)
        print(json.dumps(result, ensure_ascii=True))
    except Exception:
        # No decision. Let native agent handle the prompt.
        print("{}")
if __name__=="__main__": main()
