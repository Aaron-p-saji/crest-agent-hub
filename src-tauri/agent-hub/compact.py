"""Compact presentation and safe selection rules for Crest Agent Hub."""
import json, ntpath, re
MAX_OPTION=22
MAX_QUEST=130
MAX_OPTIONS=5
MAX_COMBINED=88
MAX_APPROVAL=200
def one_line(text):
    return " ".join(str(text or "").split())
def project_from_cwd(cwd):
    return ntpath.basename(str(cwd or "").rstrip("/\\"))
def project_from_title(title):
    # VS Code commonly uses: filename - workspace - Visual Studio Code.
    # A custom title may omit workspace; never substitute arbitrary chat title.
    parts=re.split(r"\s+[-–—]\s+",str(title or ""))
    if len(parts)<2 or not re.search(r"Visual Studio Code|VS Code|Code - Insiders",parts[-1],re.I): return ""
    candidate=parts[-2].strip()
    if not candidate or re.search(r"\.(?:py|cpp|c|h|js|ts|tsx|json|md|xml|vcxproj|toml|yaml|yml)$",candidate,re.I): return ""
    return candidate[:100]
def project(e):
    return one_line(e.get("project") or project_from_cwd(e.get("cwd")) or "Unknown project")
def surface(e):
    agent=str(e.get("agent",""))
    if "VS Code" in agent: return "VS Code"
    if "IDE" in agent: return "IDE"
    if "ACP" in agent: return "ACP"
    if e.get("surface"): return one_line(e["surface"])
    return "Agent"
def agent_name(e):
    a=str(e.get("agent",""))
    return a.replace(" in VS Code","").replace(" IDE","").replace(" ACP","")

def clean_labels(raw):
    # Chromium accessibility can expose the same option as a numbered group,
    # a digit child, and an unnumbered text child.
    output=[]; seen=set()
    for item in raw:
        line=one_line(item)
        if not line or line.isdigit(): continue
        line=re.sub(r"^\d+[.)]?\s+","",line).strip()
        if not line or line.casefold() in ("submit your answer in antigravity.","skip","submit","submit ↵"): continue
        if line.casefold() not in seen:
            seen.add(line.casefold()); output.append(line)
    return output
def observed_question(raw):
    labels=clean_labels(str(raw or "").splitlines())
    question=next((v for v in labels if v.endswith("?") or re.match(r"^(?:which|what|how)\b",v,re.I)), "")
    options=[]
    for v in labels:
        if v==question or re.match(r"^(?:asking \d+ questions?|waiting for user input)",v,re.I): continue
        if v.startswith("Antigravity is asking"): continue
        if re.match(r"^other\s*\(",v,re.I): v="Other (type in agent)"
        if v not in options: options.append(v)
    return {"question":question or "Choose an answer", "options":[{"label":o} for o in options]}
def questions(e):
    raw=e.get("questions")
    if isinstance(raw,list) and raw and all(isinstance(q,dict) and isinstance(q.get("question"),str) for q in raw):
        return raw
    if e.get("kind")=="observed_input":
        if e.get("event")=="visible asking/waiting status": return []
        return [observed_question(e.get("text",""))]
    return []
def approval_question(e):
    """A permission-shaped native question is advisory, never a tool approval."""
    if e.get("kind")!="observed_input": return False
    qs=questions(e)
    if len(qs)!=1: return False
    prompt=one_line(qs[0].get("question"))
    return bool(re.match(r"^(?:allow\b|approve\b|authorize\b|grant (?:access|permission)\b|(?:may|can|should) (?:i|the agent) (?:run|execute|proceed|access)\b|(?:do you|would you like to) (?:allow|approve|authorize)\b)",prompt,re.I))

def option_labels(q):
    labels=[]
    for o in q.get("options",[]) if isinstance(q.get("options"),list) else []:
        label=one_line(o.get("label") if isinstance(o,dict) else o)
        if label and label not in labels: labels.append(label)
    return labels
def compact_choices(e):
    qs=questions(e)
    if len(qs)!=1: return None
    q=qs[0]; prompt=one_line(q.get("question"))
    labels=option_labels(q)
    if not prompt or len(prompt)>MAX_QUEST or not 1<=len(labels)<=MAX_OPTIONS: return None
    if any(len(x)>MAX_OPTION for x in labels) or sum(map(len,labels))>MAX_COMBINED: return None
    # Detailed descriptions must remain visible in the native agent; hiding
    # them would remove material context for an inline answer.
    if any(isinstance(o,dict) and one_line(o.get("description")) and one_line(o.get("description"))!=one_line(o.get("label")) for o in q.get("options",[])): return None
    return q,labels
def approval_text(e):
    raw=str(e.get("text","")).strip()
    tool,sep,payload=raw.partition("\n")
    if sep:
        try: data=json.loads(payload)
        except (TypeError,ValueError): data=None
        if isinstance(data,dict):
            # Preserve all fields, including working directory and qualifiers.
            command=data.get("command")
            if isinstance(command,str):
                extra={k:v for k,v in data.items() if k!="command"}
                return tool+" · "+command+("\n"+json.dumps(extra,ensure_ascii=False,separators=(",",":")) if extra else "")
    return raw
def small_approval(e):
    s=approval_text(e)
    return bool(s) and len(s)<=MAX_APPROVAL and s.count("\n")<=3 and all(len(line)<=150 for line in s.splitlines())
