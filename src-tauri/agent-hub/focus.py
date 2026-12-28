"""Best-effort, explicit Win32 window focus. No input injection or policy changes."""
import os, ctypes, time, ntpath, subprocess, sys, importlib.util
from pathlib import Path
from ctypes import wintypes
from compact import project, project_from_title

IDE_EXES={"code.exe","code - insiders.exe"}
TERMINALS={"windowsterminal.exe","cmd.exe","powershell.exe","pwsh.exe","conhost.exe"}

def choose_window(item, windows):
    """Choose an unambiguous, validated target. Exact HWND/PID beats a title."""
    agent=str(item.get("agent","")).casefold()
    is_vscode="vs code" in agent or item.get("surface")=="VS Code"
    dedicated={name+".exe" for name in ("claude","codex","antigravity","hermes") if name in agent}
    allowed=IDE_EXES if is_vscode else IDE_EXES|TERMINALS|dedicated
    p=project(item).casefold()
    hwnd=item.get("hwnd",0); pid=item.get("pid",0)
    candidates=[]
    for win in windows:
        h,proc,exe,title=win
        exe=exe.casefold()
        if exe not in allowed: continue
        if hwnd and pid and h==hwnd and proc==pid:
            return h
        score=0
        if pid and proc==pid: score+=100
        if p!="unknown project":
            if project_from_title(title).casefold()==p: score+=60
            elif not is_vscode and p in title.casefold(): score+=30
        # No arbitrary VS Code window fallback; multiple windows can be unrelated.
        if not is_vscode and exe in dedicated: score+=10
        if score: candidates.append((score,h))
    candidates.sort(reverse=True)
    if not candidates or (len(candidates)>1 and candidates[0][0]==candidates[1][0]): return None
    return candidates[0][1]

def focus(item):
    """Return True, or a specific user-visible reason if no activation occurred."""
    if os.name!="nt": return "Window focusing is only available on Windows."
    u=ctypes.WinDLL("user32",use_last_error=True)
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    w=wintypes
    callback=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    signatures=[
        (u,"EnumWindows",[callback,w.LPARAM],w.BOOL),
        (u,"IsWindowVisible",[w.HWND],w.BOOL),
        (u,"IsWindow",[w.HWND],w.BOOL),
        (u,"IsIconic",[w.HWND],w.BOOL),
        (u,"GetWindowTextW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int),
        (u,"GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD),
        (u,"ShowWindowAsync",[w.HWND,ctypes.c_int],w.BOOL),
        (u,"SetForegroundWindow",[w.HWND],w.BOOL),
        (u,"GetForegroundWindow",[],w.HWND),
        (k,"OpenProcess",[w.DWORD,w.BOOL,w.DWORD],w.HANDLE),
        (k,"QueryFullProcessImageNameW",[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)],w.BOOL),
        (k,"CloseHandle",[w.HANDLE],w.BOOL)]
    for dll,n,args,ret in signatures:
        f=getattr(dll,n); f.argtypes=args; f.restype=ret
    windows=[]
    @callback
    def visit(hwnd,_):
        try:
            if not u.IsWindowVisible(hwnd): return True
            title=ctypes.create_unicode_buffer(2048)
            u.GetWindowTextW(hwnd,title,len(title))
            proc=w.DWORD()
            u.GetWindowThreadProcessId(hwnd,ctypes.byref(proc))
            handle=k.OpenProcess(0x1000,False,proc.value)
            if not handle: return True
            try:
                buf=ctypes.create_unicode_buffer(32768); length=w.DWORD(len(buf))
                if not k.QueryFullProcessImageNameW(handle,0,buf,ctypes.byref(length)): return True
                exe=ntpath.basename(buf.value)
            finally: k.CloseHandle(handle)
            windows.append((hwnd,proc.value,exe,title.value))
        except (OSError,ValueError): pass
        return True
    u.EnumWindows(visit,0)
    hwnd=choose_window(item,windows)
    if hwnd is None: return "Could not identify one agent window. Open the project manually."
    if not u.IsWindow(hwnd): return "The agent window closed. Open the project manually."
    # Revalidate the process after enumeration to avoid stale handle reuse.
    proc=w.DWORD()
    u.GetWindowThreadProcessId(hwnd,ctypes.byref(proc))
    if not any(h==hwnd and p==proc.value for h,p,_,_ in windows):
        return "The agent window changed. Open the project manually."
    if u.IsIconic(hwnd): u.ShowWindowAsync(hwnd,9)
    if u.GetForegroundWindow()==hwnd: return True
    u.SetForegroundWindow(hwnd)
    for _ in range(5):
        if u.GetForegroundWindow()==hwnd: return True
        time.sleep(.04)
    # A genuine accessibility focus request is permitted for this validated
    # window only. Bound external UIA work so a stalled provider cannot hang Fenn.
    helper=str(Path(__file__).with_name("focus_prompt.py"))
    try:
        if importlib.util.find_spec("pywinauto") is not None:
            subprocess.run([sys.executable,helper,"--uia",str(hwnd),str(proc.value)],timeout=2,creationflags=0x08000000,check=False)
            if u.GetForegroundWindow()==hwnd: return True
    except (OSError,subprocess.TimeoutExpired,ValueError): pass
    # Windows may refuse activation by a background process. Signal the exact
    # target using the supported attention API instead of bypassing the lock.
    class FLASHWINFO(ctypes.Structure):
        _fields_=[("cbSize",w.UINT),("hwnd",w.HWND),("dwFlags",w.DWORD),("uCount",w.UINT),("dwTimeout",w.DWORD)]
    u.FlashWindowEx.argtypes=[ctypes.POINTER(FLASHWINFO)];u.FlashWindowEx.restype=w.BOOL
    info=FLASHWINFO(ctypes.sizeof(FLASHWINFO),hwnd,3,3,0)
    u.FlashWindowEx(ctypes.byref(info))
    # Offer a second explicit click from a visible desktop window, so the
    # background plugin is not trying to take focus without a user gesture.
    try:
        if importlib.util.find_spec("tkinter") is not None:
            subprocess.Popen([sys.executable,helper,"--confirm",str(hwnd),str(proc.value),project(item)],creationflags=0x08000000)
            return "Select Open agent in the switch dialog, or use the taskbar."
    except (OSError,ValueError): pass
    return "Windows blocked focus. Select the agent on the taskbar."

def focus_notice(item, operation=focus):
    result=operation(item)
    if result is True: return ""
    return result if isinstance(result,str) else "Could not focus the agent. Open its window manually."
