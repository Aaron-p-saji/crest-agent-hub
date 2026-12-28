"""Explicit window-switch helper; never sends keys, clicks or agent responses."""
import ctypes as c
from ctypes import wintypes as w
import sys, time

def api():
    u=c.WinDLL("user32",use_last_error=True)
    for n,args,result in [
        ("IsWindow",[w.HWND],w.BOOL),("IsWindowVisible",[w.HWND],w.BOOL),
        ("GetWindowThreadProcessId",[w.HWND,c.POINTER(w.DWORD)],w.DWORD),
        ("GetForegroundWindow",[],w.HWND),("IsIconic",[w.HWND],w.BOOL),
        ("ShowWindowAsync",[w.HWND,c.c_int],w.BOOL),
        ("SetForegroundWindow",[w.HWND],w.BOOL)]:
        f=getattr(u,n);f.argtypes=args;f.restype=result
    return u

def valid(u,hwnd,pid):
    proc=w.DWORD()
    return bool(u.IsWindow(hwnd) and u.IsWindowVisible(hwnd) and
                u.GetWindowThreadProcessId(hwnd,c.byref(proc)) and proc.value==pid)

def activate(u,hwnd,pid):
    if not valid(u,hwnd,pid): return False
    if u.IsIconic(hwnd): u.ShowWindowAsync(hwnd,9)
    u.SetForegroundWindow(hwnd)
    for _ in range(8):
        if u.GetForegroundWindow()==hwnd: return True
        time.sleep(.04)
    return False

def uia_focus(u,hwnd,pid):
    if not valid(u,hwnd,pid): return False
    try:
        from pywinauto import Desktop
        window=Desktop(backend="uia").window(handle=hwnd).wrapper_object()
        # Direct UI Automation focus, not pywinauto's keyboard/mouse helpers.
        if int(window.element_info.process_id)!=pid or not valid(u,hwnd,pid): return False
        window.element_info.element.SetFocus()
        return activate(u,hwnd,pid)
    except Exception:
        return False

def confirm(u,hwnd,pid,project):
    import tkinter as tk
    if not valid(u,hwnd,pid): return False
    root=tk.Tk()
    root.title("Agent Hub • Switch window")
    root.configure(bg="#171b23")
    root.resizable(False,False)
    root.attributes("-topmost",True)
    root.geometry("370x178")
    root.update_idletasks()
    root.geometry("+%d+%d"%(max(0,(root.winfo_screenwidth()-370)//2),max(0,(root.winfo_screenheight()-178)//2)))
    frame=tk.Frame(root,bg="#171b23",padx=22,pady=16);frame.pack(fill="both",expand=True)
    tk.Label(frame,text="Switch to agent",font=("Segoe UI",15,"bold"),fg="#f2f5fa",bg="#171b23",anchor="w").pack(fill="x")
    tk.Label(frame,text=project[:75],font=("Segoe UI",11),fg="#91bbff",bg="#171b23",anchor="w").pack(fill="x",pady=(2,8))
    label=tk.Label(frame,text="Select Open to focus this existing window.",font=("Segoe UI",9),fg="#b5bdca",bg="#171b23",anchor="w",wraplength=320,justify="left")
    label.pack(fill="x",pady=(0,8))
    buttons=tk.Frame(frame,bg="#171b23");buttons.pack(fill="x")
    success=False
    def open_window():
        nonlocal success
        # This callback follows a real user click in this process. Windows may
        # now permit foreground activation; we do not alter its focus policy.
        root.attributes("-topmost",False)
        success=activate(u,hwnd,pid)
        if success: root.destroy()
        else: label.configure(text="Windows still blocked focus. Select the agent on the taskbar.")
    tk.Button(buttons,text="Open agent",command=open_window,bg="#2368da",fg="white",activebackground="#397bea",activeforeground="white",relief="flat",padx=15,pady=5,font=("Segoe UI",10,"bold")).pack(side="right")
    tk.Button(buttons,text="Cancel",command=root.destroy,bg="#2b313c",fg="#e8ebf0",relief="flat",padx=13,pady=5,font=("Segoe UI",10)).pack(side="right",padx=(0,8))
    root.after(45000,root.destroy)
    root.mainloop()
    return success

def main():
    if sys.platform!="win32" or len(sys.argv)<4: return 1
    mode,hwnd,pid=sys.argv[1:4]
    try:
        u=api(); hwnd=int(hwnd); pid=int(pid)
        if mode=="--uia": return 0 if uia_focus(u,hwnd,pid) else 1
        if mode=="--confirm": return 0 if confirm(u,hwnd,pid,sys.argv[4] if len(sys.argv)>4 else "Agent window") else 1
    except Exception: return 1
    return 1
if __name__=="__main__": sys.exit(main())
