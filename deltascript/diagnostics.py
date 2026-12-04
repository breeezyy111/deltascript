"""Diagnostic prompt commands: system, storage, network, terminal and self checks.

Standard library only. Windows details come from the Win32 API via ctypes and
the registry, Linux from /proc and /sys, macOS from sysctl/pmset/vm_stat.
Anything a computer can't report shows as "not available".
"""

import datetime
import getpass
import io
import locale
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
NA = "not available"


class DiagError(Exception):
    """A usage problem (bad or missing argument)."""


# -- formatting helpers --------------------------------------------------

def fmt_bytes(n):
    if n is None:
        return NA
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def fmt_duration(seconds):
    seconds = int(seconds)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}h")
    if days or hours or minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def bar(fraction, width=20):
    fraction = max(0.0, min(1.0, fraction))
    filled = round(width * fraction)
    return "[" + "#" * filled + "-" * (width - filled) + f"] {fraction * 100:.0f}%"


def report(title, rows):
    lines = [f"== {title} =="]
    rows = [r for r in rows if r is not None]
    width = max((len(label) for label, _ in rows), default=0)
    for label, value in rows:
        lines.append(f"  {label.ljust(width)}  {value}")
    return "\n".join(lines)


def run_cmd(cmd, timeout=10):
    """Run a program and return its output, or None if it isn't available."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                                errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


# -- Windows helpers -----------------------------------------------------

def _kernel32():
    import ctypes
    return ctypes.WinDLL("kernel32", use_last_error=True)


def _win_registry(path, name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


# -- data gathering (each returns plain values) ---------------------------

def os_details():
    if WINDOWS:
        build = _win_registry(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuild")
        edition = _win_registry(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "EditionID") or ""
        display = _win_registry(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "DisplayVersion") or ""
        number = "11" if build and build.isdigit() and int(build) >= 22000 else platform.release()
        name = f"Windows {number} {edition}".strip()
        version = f"{display} (build {build})".strip() if build else platform.version()
        return name, version
    if MAC:
        return "macOS", platform.mac_ver()[0] or platform.release()
    pretty = None
    text = read_text("/etc/os-release")
    if text:
        m = re.search(r'^PRETTY_NAME="?([^"\n]+)"?', text, re.M)
        pretty = m.group(1) if m else None
    return pretty or platform.system(), platform.release()


def cpu_name():
    if WINDOWS:
        name = _win_registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        if name:
            return name.strip()
    elif MAC:
        out = run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
        if out and out.strip():
            return out.strip()
    else:
        text = read_text("/proc/cpuinfo") or ""
        m = re.search(r"^(?:model name|Model|Hardware)\s*:\s*(.+)$", text, re.M)
        if m:
            return m.group(1).strip()
    return platform.processor() or NA


def physical_cores():
    if LINUX:
        text = read_text("/proc/cpuinfo") or ""
        pairs = set(re.findall(r"physical id\s*:\s*(\d+)[\s\S]*?core id\s*:\s*(\d+)", text))
        return len(pairs) or None
    if MAC:
        out = run_cmd(["sysctl", "-n", "hw.physicalcpu"])
        return int(out) if out and out.strip().isdigit() else None
    return None


def memory_info():
    """(total, available) in bytes, or (None, None)."""
    if WINDOWS:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if _kernel32().GlobalMemoryStatusEx(ctypes.byref(stat)):
            return stat.ullTotalPhys, stat.ullAvailPhys
        return None, None
    if MAC:
        total = run_cmd(["sysctl", "-n", "hw.memsize"])
        vm = run_cmd(["vm_stat"])
        if not total or not vm:
            return None, None
        return int(total), parse_vm_stat(vm)
    text = read_text("/proc/meminfo")
    if not text:
        return None, None
    return parse_meminfo(text)


def parse_meminfo(text):
    values = {}
    for line in text.splitlines():
        m = re.match(r"(\w+):\s+(\d+)\s*kB", line)
        if m:
            values[m.group(1)] = int(m.group(2)) * 1024
    available = values.get("MemAvailable", values.get("MemFree"))
    return values.get("MemTotal"), available


def parse_vm_stat(text):
    m = re.search(r"page size of (\d+) bytes", text)
    page = int(m.group(1)) if m else 4096
    pages = 0
    for key in ("Pages free", "Pages inactive", "Pages speculative"):
        m = re.search(re.escape(key) + r":\s+(\d+)", text)
        if m:
            pages += int(m.group(1))
    return pages * page


def uptime_seconds():
    if WINDOWS:
        import ctypes
        k32 = _kernel32()
        k32.GetTickCount64.restype = ctypes.c_ulonglong
        return k32.GetTickCount64() / 1000
    if MAC:
        out = run_cmd(["sysctl", "-n", "kern.boottime"])
        boot = parse_boottime(out or "")
        return time.time() - boot if boot else None
    text = read_text("/proc/uptime")
    return float(text.split()[0]) if text else None


def parse_boottime(text):
    m = re.search(r"sec\s*=\s*(\d+)", text)
    return int(m.group(1)) if m else None


def battery_info():
    """dict with percent, plugged, seconds_left (any may be None), or None if no battery."""
    if WINDOWS:
        import ctypes

        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

        status = SYSTEM_POWER_STATUS()
        if not _kernel32().GetSystemPowerStatus(ctypes.byref(status)) or status.BatteryFlag & 128:
            return None
        return {
            "percent": None if status.BatteryLifePercent == 255 else status.BatteryLifePercent,
            "plugged": {0: False, 1: True}.get(status.ACLineStatus),
            "seconds_left": None if status.BatteryLifeTime == 0xFFFFFFFF else status.BatteryLifeTime,
        }
    if MAC:
        return parse_pmset(run_cmd(["pmset", "-g", "batt"]) or "")
    base = "/sys/class/power_supply"
    try:
        names = sorted(n for n in os.listdir(base) if n.startswith("BAT"))
    except OSError:
        return None
    if not names:
        return None
    capacity = read_text(os.path.join(base, names[0], "capacity"))
    status = (read_text(os.path.join(base, names[0], "status")) or "").strip()
    return {"percent": int(capacity) if capacity and capacity.strip().isdigit() else None,
            "plugged": status in ("Charging", "Full", "Not charging") if status else None,
            "seconds_left": None}


def parse_pmset(text):
    m = re.search(r"(\d+)%;\s*([\w ]+?);\s*(\d+:\d+|\(no estimate\)|[^;\n]*)", text)
    if not m:
        return None
    left = None
    if re.fullmatch(r"\d+:\d+", m.group(3).strip()):
        h, mins = m.group(3).strip().split(":")
        left = int(h) * 3600 + int(mins) * 60
    plugged = "AC Power" in text or m.group(2).strip() in ("charging", "charged", "finishing charge")
    return {"percent": int(m.group(1)), "plugged": plugged, "seconds_left": left}


def cpu_usage(interval=0.5):
    """Percent of CPU in use over `interval` seconds, or None."""
    def sample():
        if WINDOWS:
            import ctypes
            idle, kernel, user = (ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong())
            if not _kernel32().GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return None
            return idle.value, kernel.value + user.value   # kernel time includes idle time
        text = read_text("/proc/stat")
        if not text:
            return None
        fields = [int(x) for x in text.splitlines()[0].split()[1:]]
        idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
        return idle, sum(fields)

    first = sample()
    if first is None:
        return None
    time.sleep(interval)
    second = sample()
    idle, total = second[0] - first[0], second[1] - first[1]
    return None if total <= 0 else max(0.0, min(100.0, 100.0 * (1 - idle / total)))


def drive_list():
    """[(mount point, label)] for the computer's drives."""
    if WINDOWS:
        k32 = _kernel32()
        mask = k32.GetLogicalDrives()
        kinds = {2: "removable", 3: "local disk", 4: "network", 5: "CD/DVD", 6: "RAM disk"}
        drives = []
        for i in range(26):
            if mask & (1 << i):
                root = f"{chr(65 + i)}:\\"
                drives.append((root, kinds.get(k32.GetDriveTypeW(root), "unknown")))
        return drives
    if MAC:
        drives = [("/", "system")]
        try:
            drives += [(os.path.join("/Volumes", v), "volume") for v in sorted(os.listdir("/Volumes"))
                       if not os.path.realpath(os.path.join("/Volumes", v)) == "/"]
        except OSError:
            pass
        return drives
    real = {"ext2", "ext3", "ext4", "xfs", "btrfs", "vfat", "exfat", "ntfs", "ntfs3", "zfs",
            "f2fs", "fuseblk", "overlay", "9p", "virtiofs"}
    drives, seen = [], set()
    for line in (read_text("/proc/mounts") or "").splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] in real and parts[1] not in seen:
            seen.add(parts[1])
            drives.append((parts[1].replace("\\040", " "), parts[2]))
    return drives or [("/", "root")]


def local_ips():
    ips = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))     # picks the main network card; sends nothing
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ips, key=lambda ip: (ip.startswith("127."), ip))


def tcp_ping(host, port, timeout=2.0):
    """Milliseconds to open a TCP connection, or None if it failed."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError:
        return None
    return (time.perf_counter() - start) * 1000


def listening_ports():
    """[(protocol, address, port)] of TCP ports that programs are listening on."""
    found = set()
    if LINUX:
        for name, fam in (("/proc/net/tcp", "v4"), ("/proc/net/tcp6", "v6")):
            for line in (read_text(name) or "").splitlines()[1:]:
                parts = line.split()
                if len(parts) > 3 and parts[3] == "0A":          # 0A = LISTEN
                    addr_hex, port_hex = parts[1].split(":")
                    found.add(("TCP", _proc_addr(addr_hex, fam), int(port_hex, 16)))
        return sorted(found, key=lambda x: x[2])
    out = run_cmd(["netstat", "-an", "-p", "TCP"] if WINDOWS else ["netstat", "-an", "-p", "tcp"])
    return parse_netstat(out or "")


def _proc_addr(hex_addr, fam):
    if fam == "v4":
        return ".".join(str(int(hex_addr[i:i + 2], 16)) for i in (6, 4, 2, 0))
    return "::" if set(hex_addr) == {"0"} else "IPv6"


def parse_netstat(text):
    found = set()
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4 or not parts[0].upper().startswith("TCP"):
            continue
        local, remote = parts[-3], parts[-2]
        listening = "LISTEN" in line.upper() or remote in ("0.0.0.0:0", "[::]:0", "*.*", "*:*")
        if not listening:
            continue
        sep = "." if (MAC and local.count(".") > 3) or local.startswith("*.") else ":"
        addr, _, port = local.rpartition(sep)
        if port.isdigit():
            found.add(("TCP", addr or "*", int(port)))
    return sorted(found, key=lambda x: x[2])


def process_list():
    """[(pid, memory bytes, name)], biggest first."""
    procs = []
    if WINDOWS:
        out = run_cmd(["tasklist", "/fo", "csv", "/nh"])
        procs = parse_tasklist(out or "")
    else:
        out = run_cmd(["ps", "-Ao", "pid=,rss=,comm="])
        for line in (out or "").splitlines():
            parts = line.split(None, 2)
            if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                procs.append((int(parts[0]), int(parts[1]) * 1024, os.path.basename(parts[2])))
    return sorted(procs, key=lambda p: -p[1])


def parse_tasklist(text):
    import csv
    procs = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 5 and row[1].isdigit():
            mem = re.sub(r"\D", "", row[4])
            procs.append((int(row[1]), int(mem or 0) * 1024, row[0]))
    return procs


def own_memory():
    if WINDOWS:
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                    "PagefileUsage", "PeakPagefileUsage")]

        k32 = _kernel32()
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return counters.WorkingSetSize, counters.PeakWorkingSetSize
        return None, None
    text = read_text("/proc/self/status")
    if text:
        now = re.search(r"VmRSS:\s+(\d+)", text)
        peak = re.search(r"VmHWM:\s+(\d+)", text)
        return (int(now.group(1)) * 1024 if now else None, int(peak.group(1)) * 1024 if peak else None)
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return None, peak if MAC else peak * 1024


def is_admin():
    if WINDOWS:
        import ctypes
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return None
    return os.geteuid() == 0


def screen_resolution():
    if WINDOWS:
        import ctypes
        user32 = ctypes.windll.user32
        try:
            user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
        return f"{user32.GetSystemMetrics(0)} x {user32.GetSystemMetrics(1)}"
    if MAC:
        out = run_cmd(["system_profiler", "SPDisplaysDataType"], timeout=15) or ""
        found = re.findall(r"Resolution:\s*(\d+ x \d+)", out)
        return ", ".join(found) or None
    if os.environ.get("DISPLAY") and shutil.which("xrandr"):
        out = run_cmd(["xrandr", "--current"]) or ""
        m = re.search(r"current (\d+) x (\d+)", out)
        if m:
            return f"{m.group(1)} x {m.group(2)}"
    return None


def tool_version(name):
    path = shutil.which(name)
    if not path:
        return None, None
    out = run_cmd([path, "--version"], timeout=8)
    first = (out or "").strip().splitlines()[0] if out and out.strip() else "installed"
    return path, first[:60]


# -- the commands --------------------------------------------------------

def d_os(args):
    name, version = os_details()
    return report("Operating system", [
        ("Name", name), ("Version", version), ("Kernel", f"{platform.system()} {platform.release()}"),
        ("Architecture", platform.machine() or NA), ("64-bit", "yes" if sys.maxsize > 2**32 else "no"),
    ])


def d_cpu(args):
    phys = physical_cores()
    return report("Processor", [
        ("Model", cpu_name()),
        ("Cores", f"{phys} physical, {os.cpu_count()} logical" if phys else f"{os.cpu_count()} logical"),
        ("Architecture", platform.machine() or NA),
    ])


def d_cpuload(args):
    usage = cpu_usage()
    rows = [("Usage now", bar(usage / 100) if usage is not None else NA)]
    if hasattr(os, "getloadavg"):
        one, five, fifteen = os.getloadavg()
        rows.append(("Load average", f"{one:.2f} (1 min)  {five:.2f} (5 min)  {fifteen:.2f} (15 min)"))
    return report("CPU load", rows)


def d_mem(args):
    total, available = memory_info()
    if not total:
        return report("Memory", [("Memory", NA)])
    used = total - (available or 0)
    return report("Memory", [
        ("Total", fmt_bytes(total)), ("Used", f"{fmt_bytes(used)}  {bar(used / total)}"),
        ("Available", fmt_bytes(available)),
    ])


def d_disk(args):
    path = args[0] if args else os.getcwd()
    if not os.path.exists(path):
        raise DiagError(f"there's no file or folder called '{path}'")
    usage = shutil.disk_usage(path)
    return report(f"Disk holding {os.path.abspath(path)}", [
        ("Total", fmt_bytes(usage.total)),
        ("Used", f"{fmt_bytes(usage.used)}  {bar(usage.used / usage.total if usage.total else 0)}"),
        ("Free", fmt_bytes(usage.free)),
    ])


def d_drives(args):
    rows = []
    for root, kind in drive_list():
        try:
            u = shutil.disk_usage(root)
            detail = f"{fmt_bytes(u.free)} free of {fmt_bytes(u.total)}  {bar(u.used / u.total if u.total else 0, 12)}"
        except OSError:
            detail = "not ready (empty drive?)"
        rows.append((root, f"{kind:<11} {detail}"))
    return report("Drives", rows)


def d_uptime(args):
    seconds = uptime_seconds()
    if seconds is None:
        return report("Uptime", [("Uptime", NA)])
    boot = datetime.datetime.now() - datetime.timedelta(seconds=seconds)
    return report("Uptime", [("Running for", fmt_duration(seconds)),
                             ("Started", boot.strftime("%Y-%m-%d %H:%M"))])


def d_battery(args):
    info = battery_info()
    if info is None:
        return report("Battery", [("Battery", "none found (desktop computer?)")])
    pct = info["percent"]
    plugged = {True: "plugged in", False: "on battery", None: NA}[info["plugged"]]
    rows = [("Charge", bar(pct / 100) if pct is not None else NA), ("Power", plugged)]
    if info["seconds_left"]:
        rows.append(("Time left", fmt_duration(info["seconds_left"])))
    return report("Battery", rows)


def d_hostname(args):
    return report("Computer name", [("Hostname", socket.gethostname()),
                                    ("Full name", socket.getfqdn())])


def d_whoami(args):
    admin = is_admin()
    return report("User", [
        ("Username", getpass.getuser()), ("Home folder", os.path.expanduser("~")),
        ("Administrator", {True: "yes", False: "no", None: NA}[admin]),
    ])


def d_ip(args):
    ips = local_ips()
    rows = [("Main address" if i == 0 else "Also", ip) for i, ip in enumerate(ips)]
    return report("Local IP addresses", rows or [("Addresses", NA)])


def d_net(args):
    checks = [("Cloudflare (1.1.1.1)", "1.1.1.1", 443), ("Google DNS (8.8.8.8)", "8.8.8.8", 53)]
    rows, ok = [], 0
    for label, host, port in checks:
        ms = tcp_ping(host, port)
        ok += ms is not None
        rows.append((label, f"reachable, {ms:.0f} ms" if ms is not None else "unreachable"))
    start = time.perf_counter()
    try:
        socket.getaddrinfo("example.com", 443)
        rows.append(("Name lookup (DNS)", f"working, {(time.perf_counter() - start) * 1000:.0f} ms"))
        dns_ok = True
    except OSError:
        rows.append(("Name lookup (DNS)", "failing"))
        dns_ok = False
    status = "ONLINE" if ok and dns_ok else ("PARTIAL (DNS problem?)" if ok else "OFFLINE")
    return report("Internet connection", [("Status", status)] + rows)


def d_ping(args):
    if not args:
        raise DiagError("usage: ping <host> [port]   e.g. ping google.com")
    host = args[0]
    port = int(args[1]) if len(args) > 1 and args[1].isdigit() else 443
    times = []
    rows = []
    for i in range(4):
        ms = tcp_ping(host, port)
        times.append(ms)
        rows.append((f"Try {i + 1}", f"{ms:.1f} ms" if ms is not None else "no answer"))
    good = [t for t in times if t is not None]
    if good:
        rows.append(("Summary", f"min {min(good):.1f} / avg {sum(good) / len(good):.1f} / max {max(good):.1f} ms, "
                                f"{4 - len(good)} lost"))
    rows.append(("Method", f"TCP connect to port {port} (normal ping needs admin rights)"))
    return report(f"Ping {host}", rows)


def d_dns(args):
    if not args:
        raise DiagError("usage: dns <name>   e.g. dns github.com")
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(args[0], None)
    except OSError as err:
        return report(f"DNS lookup: {args[0]}", [("Result", f"failed ({err.strerror or err})")])
    ms = (time.perf_counter() - start) * 1000
    addrs = sorted({info[4][0] for info in infos})
    return report(f"DNS lookup: {args[0]}", [("Time", f"{ms:.0f} ms")] +
                  [("Address", a) for a in addrs])


def d_ports(args):
    ports = listening_ports()
    if not ports:
        return report("Listening ports", [("Ports", "none found (or not available)")])
    rows = [(f"{proto} {port}", addr) for proto, addr, port in ports[:40]]
    if len(ports) > 40:
        rows.append(("...", f"and {len(ports) - 40} more"))
    return report(f"Listening ports ({len(ports)})", rows)


def d_procs(args):
    procs = process_list()
    if not procs:
        return report("Processes", [("Processes", NA)])
    rows = [("Running", str(len(procs))), ("", "Top 10 by memory:")]
    for pid, mem, name in procs[:10]:
        rows.append((f"  pid {pid}", f"{fmt_bytes(mem):>9}  {name}"))
    return report("Processes", rows)


def d_selfmem(args):
    now, peak = own_memory()
    return report("DeltaScript process", [
        ("Process id", str(os.getpid())), ("Memory now", fmt_bytes(now)), ("Peak memory", fmt_bytes(peak)),
    ])


def d_pyinfo(args):
    return report("Python", [
        ("Version", platform.python_version()), ("Implementation", platform.python_implementation()),
        ("Program", sys.executable or NA), ("Recursion limit", str(sys.getrecursionlimit())),
    ])


def d_dsinfo(args, shell=None):
    from . import __version__
    from .stdlib import GLOBALS, LIST_METHODS, MAP_METHODS, STRING_METHODS
    rows = [
        ("Version", __version__),
        ("Installed at", os.path.dirname(os.path.abspath(__file__))),
        ("Built-in functions", str(len(GLOBALS))),
        ("Methods", f"{len(LIST_METHODS)} list, {len(STRING_METHODS)} string, {len(MAP_METHODS)} map"),
        ("Diagnostic commands", str(len(DIAGNOSTICS))),
    ]
    if shell is not None:
        rows.append(("Your commands", str(len(shell.user_commands))))
        rows.append(("Saved in", shell.store_path or "(not saved)"))
    return report("DeltaScript", rows)


SELF_TESTS = [
    ("arithmetic", "print(1 + 2 * 3, 7 / 2, 2 ** 10)", "7 3.5 1024"),
    ("strings", 'print("ab" + "cd", "ha" * 2)', "abcd haha"),
    ("interpolation", 'let n = 4\nprint("n={n * 2}")', "n=8"),
    ("variables", "let x = 1\nx += 4\nprint(x)", "5"),
    ("constants", "const c = 1\ntry { c = 2 } catch e { print(\"blocked\") }", "blocked"),
    ("if/else", 'if 2 > 1 { print("yes") } else { print("no") }', "yes"),
    ("while", "let i = 0\nwhile i < 5 { i += 1 }\nprint(i)", "5"),
    ("for", "let t = 0\nfor n in 1..=4 { t += n }\nprint(t)", "10"),
    ("break/continue", "for n in 0..9 { if n == 1 { continue }\n if n == 3 { break }\n print(n) }", "0\n2"),
    ("functions", "fn add(a, b) => a + b\nprint(add(2, 3))", "5"),
    ("recursion", "fn f(n) { if n < 2 { return n }\n return f(n - 1) + f(n - 2) }\nprint(f(15))", "610"),
    ("closures", "fn mk() { let c = 0\n return fn() { c += 1\n return c } }\nlet g = mk()\ng()\nprint(g())", "2"),
    ("lists", "let xs = [3, 1, 2]\nxs.push(0)\nprint(xs.sort(), xs.len())", "[0, 1, 2, 3] 4"),
    ("list methods", "print([1, 2, 3].map(fn(x) => x * 2).filter(fn(x) => x > 2).sum())", "10"),
    ("maps", 'let m = {a: 1}\nm.b = 2\nprint(m.keys(), m.get("z", 0))', '["a", "b"] 0'),
    ("string methods", 'print("a,b".split(","), " x ".trim().upper())', '["a", "b"] X'),
    ("ranges", "print(list(0..3), 3 in 0..=3)", "[0, 1, 2] true"),
    ("ternary", 'print(1 > 2 ? "a" : "b")', "b"),
    ("logic", 'print(nil or "d", 0 and "ok", not false)', "d ok true"),
    ("errors", 'try { throw {code: 7} } catch e { print(e.code) }', "7"),
    ("runtime errors", "try { [1][9] } catch e { print(e.len() > 0) }", "true"),
    ("equality", "print([1, {a: 2}] == [1, {a: 2}], 1 == true)", "true false"),
    ("conversions", 'print(num("2.5") + 1, int(3.9), str(5) + "!")', "3.5 3 5!"),
    ("math", "print(round(2.5), floor(math.pi), sqrt(49))", "3 3 7"),
    ("default params", 'fn hi(n, g = "Hi") => "{g} {n}"\nprint(hi("A"), hi("B", "Yo"))', "Hi A Yo B"),
    ("rest params", "fn t(...n) => n.sum()\nprint(t(1, 2, 3))", "6"),
    ("match", 'print(match 95 { 100 => "top", 90..100 => "high", _ => "low" })', "high"),
    ("structs", "struct P { x, y = 2\n fn sum() => self.x + self.y }\nprint(P(1).sum())", "3"),
    ("enums", "enum D { up, down }\nprint(D.down, D.down.index)", "D.down 1"),
    ("sets", "print(set([1, 1, 2]).len(), 2 in set([2]))", "2 true"),
    ("json", 'print(json.parse(json.stringify({a: [1, true]})).a)', "[1, true]"),
    ("defer", 'fn f() { defer print("b")\n print("a") }\nf()', "a\nb"),
    ("deep recursion", "fn d(n) { if n == 0 { return 0 }\n return 1 + d(n - 1) }\nprint(d(300))", "300"),
]


def run_self_tests():
    from .errors import DeltaError
    from .interpreter import Interpreter
    results = []
    for name, code, expected in SELF_TESTS:
        out = io.StringIO()
        try:
            Interpreter(out=out).run(code)
            got = out.getvalue().strip()
        except DeltaError as err:
            got = f"error: {err.message}"
        results.append((name, got == expected, got, expected))
    return results


def d_selftest(args):
    results = run_self_tests()
    passed = sum(ok for _, ok, _, _ in results)
    rows = []
    for name, ok, got, expected in results:
        rows.append((name, "ok" if ok else f"FAILED: expected {expected!r}, got {got!r}"))
    rows.append(("Result", f"{passed}/{len(results)} passed" + ("  -- all good!" if passed == len(results) else "")))
    return report("DeltaScript self-test", rows)


def d_env(args):
    if args:
        value = os.environ.get(args[0])
        return report(f"Environment variable {args[0]}", [("Value", value if value is not None else "(not set)")])
    secret = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL|AUTH", re.I)
    rows = []
    for name in sorted(os.environ, key=str.lower):
        value = os.environ[name]
        if secret.search(name):
            value = "(hidden: looks secret; use 'env NAME' to show it)"
        elif len(value) > 70:
            value = value[:67] + "..."
        rows.append((name, value))
    return report(f"Environment variables ({len(rows)})", rows)


def d_path(args):
    rows = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry:
            rows.append(("ok" if os.path.isdir(entry) else "MISSING", entry))
    return report("Program search folders (PATH)", rows or [("PATH", "empty")])


TOOLS = ["git", "py", "python", "python3", "pip", "node", "npm", "code", "winget", "curl", "ssh",
         "docker", "java", "gcc", "make"]


def d_tools(args):
    rows = []
    for name in TOOLS:
        path, version = tool_version(name)
        if path or name not in ("py", "winget") or WINDOWS:
            rows.append((name, version if path else "not installed"))
    return report("Installed tools", rows)


def d_cwd(args):
    here = os.getcwd()
    files = folders = 0
    try:
        for entry in os.scandir(here):
            if entry.is_dir():
                folders += 1
            else:
                files += 1
    except OSError:
        pass
    return report("Current folder", [("Path", here), ("Contains", f"{files} files, {folders} folders")])


def d_dirsize(args):
    root = args[0] if args else os.getcwd()
    if not os.path.isdir(root):
        raise DiagError(f"'{root}' isn't a folder")
    total = files = folders = 0
    biggest = (0, None)
    skipped = 0
    stack = [root]
    start = time.perf_counter()
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            skipped += 1
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    folders += 1
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    size = entry.stat(follow_symlinks=False).st_size
                    files += 1
                    total += size
                    if size > biggest[0]:
                        biggest = (size, entry.path)
            except OSError:
                skipped += 1
    rows = [("Total size", fmt_bytes(total)), ("Files", str(files)), ("Folders", str(folders))]
    if biggest[1]:
        rows.append(("Biggest file", f"{fmt_bytes(biggest[0])}  {os.path.relpath(biggest[1], root)}"))
    if skipped:
        rows.append(("Skipped", f"{skipped} (no permission)"))
    rows.append(("Scan time", f"{time.perf_counter() - start:.2f} s"))
    return report(f"Folder size: {os.path.abspath(root)}", rows)


def d_fileinfo(args):
    if not args:
        raise DiagError("usage: fileinfo <file>")
    path = args[0]
    if not os.path.exists(path):
        raise DiagError(f"there's no file called '{path}'")
    st = os.stat(path)
    when = lambda t: datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")
    created = getattr(st, "st_birthtime", st.st_ctime if WINDOWS else None)
    rows = [("Full path", os.path.abspath(path)),
            ("Kind", "folder" if os.path.isdir(path) else "file"),
            ("Size", f"{fmt_bytes(st.st_size)} ({st.st_size:,} bytes)"),
            ("Created", when(created)) if created else None,
            ("Modified", when(st.st_mtime))]
    if os.path.isfile(path):
        with open(path, "rb") as f:
            head = f.read(8192)
        from . import crypto
        if crypto.is_encrypted(head):
            rows.append(("Contents", "encrypted by DeltaScript (use 'decrypt')"))
        elif b"\0" in head:
            rows.append(("Contents", "binary (not text)"))
        else:
            rows.append(("Contents", "text"))
            if st.st_size <= 50 * 1024 * 1024:
                with open(path, "rb") as f:
                    rows.append(("Lines", str(sum(1 for _ in f))))
    rows.append(("Read-only", "yes" if not os.access(path, os.W_OK) else "no"))
    return report("File info", rows)


def d_encoding(args):
    enc = getattr(sys.stdout, "encoding", None) or NA
    sample = "δ █ ✓ é"
    try:
        sample.encode(enc)
        support = f"yes: {sample}"
    except (LookupError, UnicodeEncodeError):
        support = "no (some symbols may show as ?)"
    return report("Text encoding", [
        ("Terminal output", enc), ("File names", sys.getfilesystemencoding()),
        ("Default for files", locale.getpreferredencoding(False)), ("Special characters", support),
    ])


def d_termsize(args):
    size = shutil.get_terminal_size((0, 0))
    if not size.columns:
        return report("Terminal size", [("Size", NA)])
    return report("Terminal size", [("Columns", str(size.columns)), ("Rows", str(size.lines))])


def d_colortest(args):
    names = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
    lines = ["== Color test =="]
    lines.append("  normal: " + " ".join(f"\033[{30 + i}m{n}\033[0m" for i, n in enumerate(names)))
    lines.append("  bright: " + " ".join(f"\033[{90 + i}m{n}\033[0m" for i, n in enumerate(names)))
    lines.append("  blocks: " + "".join(f"\033[{40 + i}m  \033[0m" for i in range(8))
                 + "".join(f"\033[{100 + i}m  \033[0m" for i in range(8)))
    lines.append("  256:    " + "".join(f"\033[48;5;{c}m \033[0m" for c in range(16, 232, 6)))
    lines.append("  If you see codes like [31m instead of colors, your terminal doesn't support colors.")
    return "\n".join(lines)


def d_clock(args):
    now = datetime.datetime.now().astimezone()
    utc = datetime.datetime.now(datetime.timezone.utc)
    offset = now.strftime("%z")
    return report("Clock", [
        ("Local time", now.strftime("%A %Y-%m-%d %H:%M:%S")),
        ("Time zone", f"{now.tzname()} (UTC{offset[:3]}:{offset[3:]})"),
        ("UTC time", utc.strftime("%Y-%m-%d %H:%M:%S")),
        ("Week / day", f"week {now.isocalendar()[1]}, day {now.timetuple().tm_yday} of the year"),
        ("Unix time", str(int(time.time()))),
    ])


def d_locale(args):
    lang, enc = locale.getlocale()
    return report("Language and region", [
        ("Locale", lang or NA), ("Encoding", enc or NA),
        ("LANG setting", os.environ.get("LANG", "(not set)")),
        ("Decimal point", locale.localeconv().get("decimal_point", ".")),
    ])


def d_screen(args):
    res = screen_resolution()
    return report("Screen", [("Resolution", res or f"{NA} (no display found)")])


def d_bench(args):
    from .interpreter import Interpreter
    import hashlib
    start = time.perf_counter()
    total = 0
    for i in range(1_000_000):
        total += i
    py_ops = 1_000_000 / (time.perf_counter() - start)

    data = b"x" * (32 * 1024 * 1024)
    start = time.perf_counter()
    hashlib.sha256(data).digest()
    hash_speed = len(data) / (time.perf_counter() - start)

    start = time.perf_counter()
    Interpreter(out=io.StringIO()).run(
        "fn f(n) { if n < 2 { return n }\n return f(n - 1) + f(n - 2) }\nf(18)")
    ds_time = time.perf_counter() - start

    score = int((py_ops / 1e6) * 40 + (hash_speed / 1e9) * 60 + (0.5 / ds_time) * 100)
    return report("Speed test", [
        ("Python loop", f"{py_ops / 1e6:.1f} million steps/s"),
        ("SHA-256 hashing", f"{fmt_bytes(hash_speed)}/s"),
        ("DeltaScript fib(18)", f"{ds_time * 1000:.0f} ms"),
        ("Score", f"{score}  (higher is faster; compare between computers)"),
    ])


def d_sysinfo(args):
    name, version = os_details()
    total, available = memory_info()
    seconds = uptime_seconds()
    disk = shutil.disk_usage(os.path.abspath(os.sep))
    batt = battery_info()
    rows = [
        ("System", f"{name} {version}"),
        ("Computer", socket.gethostname()),
        ("Processor", f"{cpu_name()} ({os.cpu_count()} threads)"),
        ("Memory", f"{fmt_bytes(total - available)} used of {fmt_bytes(total)}" if total else NA),
        ("Main disk", f"{fmt_bytes(disk.free)} free of {fmt_bytes(disk.total)}"),
        ("Uptime", fmt_duration(seconds) if seconds is not None else NA),
        ("Battery", f"{batt['percent']}%" if batt and batt.get("percent") is not None else "none"),
        ("Python", platform.python_version()),
    ]
    return report("System summary", rows)


# name -> (function, usage, description, included in `diag all`)
DIAGNOSTICS = {
    "sysinfo": (d_sysinfo, "sysinfo", "One-screen summary of this computer.", True),
    "os": (d_os, "os", "Operating system name, version and architecture.", True),
    "cpu": (d_cpu, "cpu", "Processor model and number of cores.", True),
    "cpuload": (d_cpuload, "cpuload", "How busy the processor is right now.", True),
    "mem": (d_mem, "mem", "Memory (RAM): total, used and available.", True),
    "disk": (d_disk, "disk [path]", "Space on the drive holding a folder (default: this one).", True),
    "drives": (d_drives, "drives", "Every drive with its free space.", True),
    "uptime": (d_uptime, "uptime", "How long since the computer was turned on.", True),
    "battery": (d_battery, "battery", "Battery charge, and whether it's plugged in.", True),
    "hostname": (d_hostname, "hostname", "This computer's network name.", True),
    "whoami": (d_whoami, "whoami", "Your username, home folder and whether you're an administrator.", True),
    "ip": (d_ip, "ip", "This computer's local IP addresses.", True),
    "net": (d_net, "net", "Is the internet working? Checks two servers and name lookups.", True),
    "ping": (d_ping, "ping <host> [port]", "How fast a website or server answers (4 tries).", False),
    "dns": (d_dns, "dns <name>", "Look up the IP addresses for a website name.", False),
    "ports": (d_ports, "ports", "Network ports that programs on this computer are listening on.", True),
    "procs": (d_procs, "procs", "How many programs are running, and the 10 using most memory.", True),
    "selfmem": (d_selfmem, "selfmem", "How much memory DeltaScript itself is using.", True),
    "pyinfo": (d_pyinfo, "pyinfo", "The Python that runs DeltaScript.", True),
    "dsinfo": (d_dsinfo, "dsinfo", "DeltaScript version, location and counts.", True),
    "selftest": (d_selftest, "selftest", "Run quick checks that every part of DeltaScript works correctly.", True),
    "env": (d_env, "env [name]", "Environment variables (secret-looking ones are hidden).", False),
    "path": (d_path, "path", "Folders searched for programs, flagging missing ones.", True),
    "tools": (d_tools, "tools", "Which common tools (git, python, node...) are installed.", True),
    "cwd": (d_cwd, "cwd", "The folder you're in and what it contains.", True),
    "dirsize": (d_dirsize, "dirsize [folder]", "Total size of a folder and everything in it.", False),
    "fileinfo": (d_fileinfo, "fileinfo <file>", "Size, dates, type and line count of a file.", False),
    "encoding": (d_encoding, "encoding", "Text encodings, and whether special characters display.", True),
    "termsize": (d_termsize, "termsize", "Width and height of this terminal window.", True),
    "colortest": (d_colortest, "colortest", "Show every color to check your terminal supports them.", False),
    "clock": (d_clock, "clock", "Local time, time zone and UTC time.", True),
    "locale": (d_locale, "locale", "Language and region settings.", True),
    "screen": (d_screen, "screen", "Screen resolution.", True),
    "bench": (d_bench, "bench", "Quick speed test of this computer.", False),
    "diag": (None, "diag [all]", "List the diagnostic commands. 'diag all' runs every quick check as one report.", False),
}


# Commands that can't work where DeltaScript is running (e.g. in a browser): name -> reason.
UNAVAILABLE = {}


def diag_list():
    lines = ["Diagnostic commands (type at δ>):", ""]
    width = max(len(usage) for _, usage, _, _ in DIAGNOSTICS.values())
    for name, (_, usage, text, _) in DIAGNOSTICS.items():
        note = "  (not available here)" if name in UNAVAILABLE else ""
        lines.append(f"  {usage.ljust(width)}  {text}{note}")
    lines.append("")
    lines.append("Type 'diag all' for a full report.")
    return "\n".join(lines)


def run_diagnostic(name, args, shell=None):
    if name in UNAVAILABLE:
        raise DiagError(f"'{name}' isn't available here: {UNAVAILABLE[name]}")
    if name == "diag":
        if args and args[0] == "all":
            parts = []
            for key, (func, _, _, in_all) in DIAGNOSTICS.items():
                if in_all and key not in UNAVAILABLE:
                    parts.append(_safe(key, func, [], shell))
            return "\n\n".join(parts)
        if args:
            raise DiagError("usage: diag  or  diag all")
        return diag_list()
    func = DIAGNOSTICS[name][0]
    if func is d_dsinfo:
        return d_dsinfo(args, shell)
    return func(args)


def _safe(name, func, args, shell):
    try:
        return d_dsinfo(args, shell) if func is d_dsinfo else func(args)
    except (DiagError, OSError, ValueError, subprocess.SubprocessError) as err:
        return f"== {name} ==\n  couldn't check: {err}"
