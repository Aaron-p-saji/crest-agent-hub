"""Apply a private, inheritable Windows DACL with native APIs; no shell."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path

def private_directory(path):
    path=Path(path)
    if os.name != "nt":
        raise OSError("Windows is required for this installer")
    a=c.WinDLL("advapi32",use_last_error=True)
    k=c.WinDLL("kernel32",use_last_error=True)
    def check(ok):
        if not ok: raise c.WinError(c.get_last_error())
    k.GetCurrentProcess.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE]
    k.LocalFree.argtypes=[c.c_void_p]; k.LocalFree.restype=c.c_void_p
    a.OpenProcessToken.argtypes=[w.HANDLE,w.DWORD,c.POINTER(w.HANDLE)]
    a.GetTokenInformation.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)]
    a.ConvertSidToStringSidW.argtypes=[c.c_void_p,c.POINTER(c.c_void_p)]
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[w.LPCWSTR,w.DWORD,c.POINTER(c.c_void_p),c.POINTER(w.DWORD)]
    a.SetFileSecurityW.argtypes=[w.LPCWSTR,w.DWORD,c.c_void_p]
    token=w.HANDLE(); check(a.OpenProcessToken(k.GetCurrentProcess(),8,c.byref(token)))
    try:
        length=w.DWORD()
        a.GetTokenInformation(token,1,None,0,c.byref(length))
        if not length.value: raise c.WinError(c.get_last_error())
        buf=c.create_string_buffer(length.value)
        check(a.GetTokenInformation(token,1,buf,length,c.byref(length)))
        sid=c.cast(buf,c.POINTER(c.c_void_p))[0]
        sid_text=c.c_void_p()
        check(a.ConvertSidToStringSidW(sid,c.byref(sid_text)))
        try: user=c.wstring_at(sid_text)
        finally: k.LocalFree(sid_text)
    finally: k.CloseHandle(token)
    sd=c.c_void_p()
    sddl=f"D:P(A;OICI;FA;;;{user})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
    check(a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl,1,c.byref(sd),None))
    try:
        path.mkdir(parents=True,exist_ok=True)
        # Do not change permissions on links/junctions or preexisting foreign files.
        if path.stat(follow_symlinks=False).st_file_attributes & 0x400:
            raise OSError("Refusing to secure a reparse point: "+str(path))
        check(a.SetFileSecurityW(str(path),0x80000004,sd))
        # Existing mailbox directories receive the same protected DACL.
        for child in (path/"mailbox",path/"mailbox"/"inbox",path/"mailbox"/"replies"):
            child.mkdir(exist_ok=True)
            if child.stat(follow_symlinks=False).st_file_attributes & 0x400:
                raise OSError("Refusing to secure a reparse point: "+str(child))
            check(a.SetFileSecurityW(str(child),0x80000004,sd))
    finally: k.LocalFree(sd)
