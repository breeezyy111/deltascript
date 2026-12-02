"""Operating-system actions used by prompt commands (sleep, term, clear).

Kept separate so tests can swap in a fake that doesn't actually put the
computer to sleep or close the terminal.
"""

import os
import signal
import subprocess
import sys

SHELL_NAMES = {
    "powershell.exe", "pwsh.exe", "cmd.exe", "bash.exe", "wsl.exe",
    "bash", "zsh", "fish", "sh", "dash", "ksh", "tcsh", "csh", "pwsh", "nu",
}


class SystemActionError(Exception):
    pass


class SystemActions:
    def clear_screen(self, out):
        if sys.platform == "win32":
            os.system("cls")
        else:
            # Clear the screen and the scrollback, then move to the top.
            out.write("\033[H\033[2J\033[3J")
            out.flush()

    def sleep_computer(self):
        if sys.platform == "win32":
            import ctypes
            # SetSuspendState(hibernate=False, force=False, disable_wake_events=False)
            if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
                raise SystemActionError("Windows refused to go to sleep")
        elif sys.platform == "darwin":
            _run(["pmset", "sleepnow"])
        else:
            _run(["systemctl", "suspend"])

    def close_terminal(self):
        """Close the shell this prompt was started from, which closes its tab.

        Returns True if a shell was found and closed. Either way, the caller
        should then exit the prompt.
        """
        if sys.platform == "win32":
            return _close_windows_shell()
        return _close_unix_shell()


def _run(cmd):
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except FileNotFoundError:
        raise SystemActionError(f"'{cmd[0]}' isn't available on this computer")
    except subprocess.CalledProcessError as err:
        detail = (err.stderr or b"").decode(errors="replace").strip()
        raise SystemActionError(f"'{' '.join(cmd)}' failed{': ' + detail if detail else ''}")


# -- Windows -------------------------------------------------------------

def _windows_processes():
    """Map pid -> (parent pid, exe name) using the Toolhelp snapshot API."""
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]

    snapshot = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return {}
    procs = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            procs[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile.lower())
            ok = k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snapshot)
    return procs


def _close_windows_shell():
    import ctypes
    from ctypes import wintypes

    procs = _windows_processes()
    pid, seen = os.getpid(), set()
    shell = None
    while pid in procs and pid not in seen:
        seen.add(pid)
        parent, _ = procs[pid]
        if parent in procs and procs[parent][1] in SHELL_NAMES:
            shell = parent
            break
        pid = parent
    if shell is None:
        return False  # started without a shell (e.g. double-clicked): exiting closes the window

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.OpenProcess(0x0001, False, shell)  # PROCESS_TERMINATE
    if not handle:
        raise SystemActionError("couldn't close the terminal (permission denied)")
    try:
        # Exit code 0 so Windows Terminal treats it as a normal exit and closes the tab.
        k32.TerminateProcess(handle, 0)
    finally:
        k32.CloseHandle(handle)
    return True


# -- macOS / Linux -------------------------------------------------------

def _process_name(pid):
    try:
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip()
    except OSError:
        pass
    try:
        out = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True)
        return os.path.basename(out.stdout.strip()).lstrip("-")
    except OSError:
        return ""


def _close_unix_shell():
    parent = os.getppid()
    if _process_name(parent) not in SHELL_NAMES:
        return False
    os.kill(parent, signal.SIGHUP)
    return True
