"""Opt-in Windows accessibility observer for visible Antigravity VS Code panels.
No clicks, keystrokes, screen capture, network, or reading text from other apps.
The UI is an observation, not an official permission event.
"""
import ctypes as c
from ctypes import wintypes as w
import hashlib, os, re, sys, time
import transport as ipc
from compact import clean_labels, observed_question, project_from_title

SCOPE=re.compile(r"^(?:google )?antigravity(?:\s*[:–-]?\s*(?:chat|agent|panel|view|conversation))?$",re.I)
ALLOW=re.compile(r"^(?:allow|allow once|allow this time|allow for (?:this )?session|allow always|always allow|allow command|approve|approve once|run|run command|run anyway|run once|execute|execute command|proceed|continue|accept|accept once)$",re.I)
DENY=re.compile(r"^(?:deny|deny once|reject|reject command|do not allow|don't allow|block|decline|cancel|skip)$",re.I)
STRONG_ALLOW=re.compile(r"^(?:allow(?: once| this time| for (?:this )?session| always| command)?|always allow|approve(?: once)?)$",re.I)
STRONG_DENY=re.compile(r"^(?:deny(?: once)?|reject command|do not allow|don't allow|block|decline)$",re.I)
CUE=re.compile(r"\b(?:approval|permission|confirmation|authorize|authorisation|requires review|review required|run (?:the |this )?command|execute (?:the |this )?command|terminal command|allow (?:the |this )?(?:agent|command|tool)|wants to (?:run|execute|access)|confirm (?:execution|command))\b",re.I)
CONTAINERS={"Pane","Group","Custom","Document","Window","ListItem","DataItem","TreeItem","ToolBar"}
TEXT_TYPES={"Text","Header","HeaderItem","Group","Custom"}
CONTROL_TYPES={"Button","SplitButton","MenuItem","Hyperlink"}
def normalize(s):
    # An accessible name may include an accelerator or trailing ellipsis.
    s=re.sub(r"\s*\((?:alt|ctrl|shift|cmd|enter|esc)[^)]*\)\s*$","",s.strip(),flags=re.I)
    return re.sub(r"\s*(?:…|\.\.\.)$","",s).strip()

def classify(buttons,text):
    """Observed approval needs actual opposing controls and permission evidence."""
    b=[normalize(v) for v in buttons]
    if not any(ALLOW.fullmatch(v) for v in b) or not any(DENY.fullmatch(v) for v in b): return False
    # Unambiguous Allow/Deny controls in a small card are evidence even if
    # the command's accessible text does not contain an English permission word.
    return bool(CUE.search(text) or (any(STRONG_ALLOW.fullmatch(v) for v in b) and any(STRONG_DENY.fullmatch(v) for v in b)))

def exe_name(pid):
    k=c.WinDLL("kernel32",use_last_error=True)
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]; k.OpenProcess.restype=w.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
    k.CloseHandle.argtypes=[w.HANDLE]
    h=k.OpenProcess(0x1000,False,pid)
    if not h: return ""
    try:
        buf=c.create_unicode_buffer(32768); size=w.DWORD(len(buf))
        return os.path.basename(buf.value).lower() if k.QueryFullProcessImageNameW(h,0,buf,c.byref(size)) else ""
    finally: k.CloseHandle(h)

def kind(node): return node.element_info.control_type or ""
def name(node): return (node.element_info.name or "").strip()
def action_name(node): return normalize(name(node))
def key(node):
    try: return tuple(node.element_info.element.GetRuntimeId())
    except Exception: return None
def shown(node):
    try: return node.is_visible()
    except Exception: return False

def walk(root,budget=400,depth=14):
    stack=[(root,0)]; seen=0
    while stack and seen<budget:
        node,d=stack.pop(); seen+=1
        yield node,d
        if d<depth:
            try:
                children=node.children()
                stack.extend((x,d+1) for x in reversed(children[:budget-seen]))
            except Exception: pass

def scoped_panes(window):
    # Inspect container names only while locating the specifically named webview.
    # Never read arbitrary editor or terminal content during discovery.
    found=[]
    for node,d in walk(window,budget=1400,depth=24):
        try:
            if d and kind(node) in CONTAINERS and SCOPE.fullmatch(name(node)) and shown(node):
                found.append((d,node))
        except Exception: continue
    if not found: return []
    # A named sidebar shell can be empty while a nested named document owns the
    # actual accessible controls. Inspect both, then deduplicate requests.
    result=[]; identities=set()
    for _,n in sorted(found,key=lambda x:x[0],reverse=True):
        ident=key(n)
        if ident is not None and ident not in identities:
            identities.add(ident); result.append(n)
    return result[:8]

def controls_in(scope,budget=1600):
    for node,_ in walk(scope,budget=budget,depth=30):
        try:
            if kind(node) in CONTROL_TYPES and shown(node) and node.is_enabled():
                yield node,action_name(node)
        except Exception: continue

def cards(scope,diag=None):
    rootkey=key(scope)
    if rootkey is None:
        if diag is not None: diag["missing_scope_identity"]+=1
        return
    emitted=set(); examined=set()
    visible_controls=list(controls_in(scope))
    if diag is not None:
        diag["visible_controls"]+=len(visible_controls)
        for _,label in visible_controls:
            if ALLOW.fullmatch(label) or DENY.fullmatch(label):
                diag["permission_labels"].add(label)
    for button,label in visible_controls:
        if not ALLOW.fullmatch(label): continue
        if diag is not None: diag["positive_controls"]+=1
        try:
            candidate=button
            for _ in range(10):
                candidate=candidate.parent()
                if candidate is None or key(candidate) in (None,rootkey): break
                if kind(candidate) not in CONTAINERS: continue
                ident=key(candidate)
                if ident in examined: continue
                examined.add(ident)
                # Bounded card-local subtree, never use the entire panel as a card.
                descendants=list(walk(candidate,budget=160,depth=12))
                if len(descendants)>=160: break
                controls=[action_name(n) for n,_ in descendants if kind(n) in CONTROL_TYPES and shown(n) and n.is_enabled()]
                if len(controls)>12 or not any(DENY.fullmatch(b) for b in controls): continue
                if diag is not None: diag["opposing_control_pairs"]+=1
                texts=[]
                for node,_ in descendants:
                    if kind(node) not in TEXT_TYPES or not shown(node): continue
                    # Accessible label only; never read editable text, values or passwords.
                    v=name(node)
                    if v and len(v)<=8000 and v not in texts: texts.append(v)
                if len(texts)>50: continue
                body="\n".join(texts)
                if not classify(controls,body): continue
                shown_body=body or "Permission controls exposed; request text is unavailable. Review in VS Code."
                sig=hashlib.sha256((shown_body+"\n"+"|".join(controls)).encode("utf-8")).hexdigest()
                if sig not in emitted:
                    emitted.add(sig)
                    yield sig,shown_body+"\n\nControls: "+", ".join(controls)
                break
        except Exception:
            if diag is not None: diag["scan_errors"]+=1
            continue

# Input requests have a different UI from approval requests. In particular
# Submit may be disabled until the user has chosen an option.
WAITING_INPUT=re.compile(r"^waiting for user input[.\s…]*$",re.I)
ASKING_QUESTIONS=re.compile(r"^asking [1-9]\d* questions?[.\s…]*$",re.I)
SUBMIT_INPUT=re.compile(r"^(?:submit|submit answer(?:s)?|send answer(?:s)?)[\s↵⏎]*$",re.I)
SKIP_INPUT=re.compile(r"^(?:skip|skip question(?:s)?)[\s↵⏎]*$",re.I)
QUESTION_TEXT=re.compile(r"(?:\?|^which\b|^what\b|^how\b|^please (?:choose|select|enter|provide)\b)",re.I)
OPTION_TYPES={"RadioButton","CheckBox","ListItem","DataItem"}
INPUT_LABEL_TYPES={"Text","Header","HeaderItem","Group","Custom"}|OPTION_TYPES

def input_signals(scope,diag):
    """Only exact standalone status labels, never log or retain arbitrary chat."""
    waiting=False; asking=False
    for node,_ in walk(scope,budget=1600,depth=30):
        try:
            if kind(node) not in ("Text","Header","HeaderItem","Group","Custom") or not shown(node): continue
            label=name(node)
            if WAITING_INPUT.fullmatch(label):
                waiting=True; diag["input_status_labels"].add("Waiting for user input")
            if ASKING_QUESTIONS.fullmatch(label):
                asking=True; diag["input_status_labels"].add(label)
        except Exception: continue
    return waiting,asking

def input_cards(scope,diag):
    """Observe a bounded native question form; read labels only, never input values."""
    rootkey=key(scope)
    if rootkey is None: return
    visited=set(); emitted=set()
    for button,_ in walk(scope,budget=1600,depth=30):
        try:
            if kind(button) not in CONTROL_TYPES or not shown(button) or not SUBMIT_INPUT.fullmatch(action_name(button)): continue
            diag["question_submit_controls"]+=1
            candidate=button
            best=None
            for _ in range(10):
                candidate=candidate.parent()
                if candidate is None or key(candidate) in (None,rootkey): break
                if kind(candidate) not in CONTAINERS: continue
                ident=key(candidate)
                if ident in visited: continue
                visited.add(ident)
                descendants=list(walk(candidate,budget=160,depth=12))
                if len(descendants)>=160: break
                # UIA often exposes disabled Submit but still exposes enabled Skip.
                controls=[action_name(n) for n,_ in descendants if kind(n) in CONTROL_TYPES and shown(n)]
                if len(controls)>12 or not any(SKIP_INPUT.fullmatch(v) for v in controls): continue
                diag["question_control_pairs"]+=1
                labels=[]; questions=[]; option_count=0
                for n,_ in descendants:
                    k=kind(n)
                    if k not in INPUT_LABEL_TYPES or not shown(n): continue
                    v=name(n)
                    if not v or len(v)>1500 or v in labels: continue
                    labels.append(v)
                    if QUESTION_TEXT.search(v): questions.append(v)
                    if k in OPTION_TYPES: option_count+=1
                if len(labels)>50 or not (questions or option_count>=2): continue
                # Only labels local to the question form, not other chat messages.
                body="\n".join(clean_labels(labels))
                q=observed_question(body)
                if best is None: best=body
                # The question heading can be a sibling of the choice list.
                # Prefer the bounded parent only if it contains a real question.
                if q["question"]!="Choose an answer":
                    best=body; break
            if best:
                sig=hashlib.sha256(("input\n"+best).encode("utf-8")).hexdigest()
                if sig not in emitted:
                    emitted.add(sig)
                    yield sig,best+"\n\nSubmit your answer in Antigravity."
        except Exception: diag["scan_errors"]+=1

def blank_diag():
    return {"visible_windows":0,"scopes":0,"visible_controls":0,"positive_controls":0,
            "opposing_control_pairs":0,"matched_cards":0,"missing_scope_identity":0,"scan_errors":0,
            "permission_labels":set(),"input_status_labels":set(),
            "question_submit_controls":0,"question_control_pairs":0,"matched_input_cards":0,
            "matched_approval_cards":0,"input_status_only":0}

def scan(Desktop, user, include_labels=False):
    visible=set(); found={}; d=blank_diag(); labels=set()
    for window in Desktop(backend="uia").windows():
        try:
            pid=int(window.element_info.process_id); hwnd=int(window.handle)
            if exe_name(pid) not in ("code.exe","code - insiders.exe"): continue
            d["visible_windows"]+=1
            if not hwnd or user.IsIconic(hwnd) or not shown(window): continue
            panes=scoped_panes(window)
            if not panes: continue
            visible.add(hwnd)
            workspace=project_from_title(name(window))
            window_has_question=False; window_input_waiting=False
            for pane in panes:
                d["scopes"]+=1
                if include_labels:
                    for _,label in controls_in(pane):
                        if label and len(label)<=100: labels.add(label)
                for sig,body in cards(pane,d):
                    found[(hwnd,sig)]=(pid,body,"observed_approval","visible permission controls",workspace)
                waiting,asking=input_signals(pane,d)
                if waiting and asking: window_input_waiting=True
                for sig,body in input_cards(pane,d):
                    window_has_question=True
                    found[(hwnd,sig)]=(pid,body,"observed_input","visible question form",workspace)
            # Status-only fallback is deliberately conservative: both distinct
            # native status labels must be exposed and visible in the same scope.
            if window_input_waiting and not window_has_question:
                found[(hwnd,"input-status")]=(pid,"Antigravity is asking a question and waiting for your input. The actual question is not accessible to Fenn; open VS Code to answer.","observed_input","visible asking/waiting status",workspace)
                d["input_status_only"]+=1
        except Exception: d["scan_errors"]+=1
    d["observed_agent_windows"]=len(visible)
    d["matched_cards"]=len(found)
    d["matched_input_cards"]=sum(v[2]=="observed_input" for v in found.values())
    d["matched_approval_cards"]=sum(v[2]=="observed_approval" for v in found.values())
    d["input_status_labels"]=sorted(d["input_status_labels"])
    d["permission_labels"]=sorted(d["permission_labels"])
    if include_labels: d["visible_control_labels"]=sorted(labels)[:80]
    d["state"]="Visible pane" if visible else "Panel not visible" if d["visible_windows"] else "VS Code not visible"
    return visible,found,d

def status(state,details=None):
    try: ipc.atomic(ipc.ROOT/"antigravity-ui.json",dict(details or {},state=state,time=time.time()))
    except OSError: pass

def main():
    ipc.setup()
    if os.name!="nt": status("Windows required"); return
    try:
        from pywinauto import Desktop
    except (ImportError,OSError):
        status("Optional pywinauto not installed"); return
    user=c.WinDLL("user32",use_last_error=True)
    user.IsIconic.argtypes=[w.HWND]
    seen={}
    while ipc.online() and (ipc.ROOT/"watch-antigravity.enabled").exists():
        try:
            visible,found,details=scan(Desktop,user)
            status(details["state"],details)
            for (hwnd,sig),(pid,body,request_kind,source,workspace) in found.items():
                item_key=(hwnd,sig)
                if item_key not in seen:
                    req=ipc.publish("Antigravity in VS Code","uia-"+str(hwnd),request_kind,body,inline=False,
                                    pid=pid,hwnd=hwnd,origin="uia",event=source,seconds=900,project=workspace,surface="VS Code",
                                    questions=[observed_question(body)] if request_kind=="observed_input" and source=="visible question form" else [])
                    seen[item_key]=(req["request"],0)
                else: seen[item_key]=(seen[item_key][0],0)
            for item_key,(request,misses) in list(seen.items()):
                hwnd,_=item_key
                # Hidden tabs/failed discovery are unknown, not resolved.
                if item_key not in found and hwnd in visible:
                    misses+=1
                    if misses>=2:
                        ipc.publish("Antigravity in VS Code","uia-"+str(hwnd),"resolved",request=request,origin="uia",seconds=60)
                        del seen[item_key]
                    else: seen[item_key]=(request,misses)
        except Exception as e: status("Accessibility unavailable",{"error_type":type(e).__name__})
        time.sleep(3)
if __name__=="__main__": main()
