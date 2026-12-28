"""Atomic local mailbox. Parent directory is restricted by install.py."""
import json, os, time, uuid
from pathlib import Path

MAX_BYTES = 1024 * 1024
ROOT = Path(os.environ.get("CREST_AGENT_HUB_MAILBOX") or
            str(Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CrestAgentHub" / "mailbox"))

def setup():
    for sub in ("inbox", "replies"):
        (ROOT / sub).mkdir(parents=True, exist_ok=True)

def retry_io(action, attempts=8):
    """Windows replacement can briefly collide with another process's read handle."""
    for i in range(attempts):
        try: return action()
        except OSError as e:
            if not isinstance(e,PermissionError) and getattr(e,"winerror",None) not in (5,32,33): raise
            if i+1==attempts: raise
            time.sleep(min(.025 * 2**i,.2))

def unlink(path):
    return retry_io(lambda: path.unlink(missing_ok=True))

def atomic(path, obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("Message too large")
    tmp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        with tmp.open("xb") as f:
            f.write(data)
        retry_io(lambda: os.replace(tmp, path))
    finally:
        try: unlink(tmp)
        except OSError: pass

def shared_open(path):
    """Share DELETE on Windows so another process can atomically replace the file."""
    if os.name!="nt": return path.open("rb")
    import ctypes as c, msvcrt
    from ctypes import wintypes as w
    k=c.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
    k.CreateFileW.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateFileW(str(path),0x80000000,1|2|4,None,3,0x80,None)
    if h==c.c_void_p(-1).value: raise c.WinError(c.get_last_error())
    try: fd=msvcrt.open_osfhandle(h,os.O_RDONLY|os.O_BINARY)
    except Exception:
        k.CloseHandle(h); raise
    try: return os.fdopen(fd,"rb")
    except Exception:
        os.close(fd); raise

def read(path):
    with retry_io(lambda: shared_open(path)) as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Message too large")
    return json.loads(data)

def publish(agent, session, kind, text="", *, request=None, inline=False,
            questions=None, cwd="", pid=0, seconds=300, origin="manual", event="", hwnd=0, project="", surface=""):
    setup()
    event_id = uuid.uuid4().hex
    item = dict(id=event_id, agent=str(agent), session=str(session), kind=kind,
                text=str(text), request=request or event_id, inline=bool(inline),
                questions=questions or [], cwd=str(cwd), pid=int(pid),
                created=time.time(), expires=time.time()+seconds, origin=origin, event=event, hwnd=int(hwnd), project=str(project), surface=str(surface))
    atomic(ROOT / "inbox" / (event_id+".json"), item)
    return item

def online():
    try:
        return 0 <= time.time() - float(read(ROOT / "heartbeat.json")["time"]) < 4
    except (OSError, ValueError, KeyError, TypeError):
        return False

def wait_reply(item):
    path = ROOT / "replies" / (item["id"]+".json")
    try:
        while time.time() < item["expires"] and online():
            try:
                reply = read(path)
                if reply.get("id") == item["id"] and time.time() < item["expires"]:
                    return reply
            except (OSError, ValueError, AttributeError):
                pass
            time.sleep(.2)
    finally:
        try: unlink(path)
        except OSError: pass
        publish(item["agent"], item["session"], "resolved", request=item["request"], seconds=60)
    return {}
