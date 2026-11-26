import os
import sys 
import time
import platform
import subprocess
import shutil 
import socket
from datetime import timedelta

def _cmd(*args):
    try:
        return subprocess.check_output(args, stderr=subprocess.DEVNULL).decode().strip()
    except:
        return ""

def get_os_info():
    sys = platform.system()
    distro_id = sys_name.lower()
    pretty_name = sys_name

    if sys_name == "Linux":
        try:
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        pretty_name = line.split('=')[1].strip().strip('"')
                    elif line.startswith("ID="):
                        distro_id = line.split('=')[1].strip().strip('"')

        except:
            pass
    elif sys_name == "Darwin":
        distro_id = "macos"
        ver = _cmd("sw_vers", "-productVersion")
        if ver: pretty_name = f"macOS {ver}"
    elif sys_name == "Windows":
        distro_id = "windows"
        pretty_name = f"Windows {platform.release()}"

    return pretty_name, distro_id

def get_host():
    sys_name = platform.system()
    if sys_name == "Linux":
        try:
            with open("sys/devices/virtual/dmi/id/product_name") as f:
                name = f.read().strip()
            with open("/sys/devices/virtual/dmi/id/product_version") as f:
                ver = f.read().strip()
            return f" {name} {ver}".strip() or platform.node()
        except:
            pass
    elif sys_name == "Darwin":
        model = _cmd("sysctl", "-n", "hw.model")
        return model if model else platform.node()
    return platform.node()

def get_uptime():
    sys_name = platform.system()
    uptime_sec = 0

    if sys_name == "Linux":
        try:
            with open("/proc/uptime") as f:
                uptime_sec = float(f.readline().split()[0])
        except:
            pass
    elif sys_name == "Darwin":
        try:
            out = _cmd("sysctl", "-n", "kern.boottime")
            if out:
                btime = int(out.split("sec = ")[1].split(",")[0])
                uptime_sec = time.time() - btime
        except:
            pass
    elif sys_name == "Windows":
        try:
            import ctypes
            ctypes.windll.kernel32.getTickCount64.restype = ctypes.c_uint64
            uptime_sec = ctypes.windll.kernel32.getTickCount64() / 1000
        except:
            pass
    if not uptime_sec: return ""

    td = timedelta(seconds=int(uptime_sec))
    parts = []
    if td.days > 0: parts.append(f"{td.days} days")
    hours, rem = divmod(td.seconds, 3600)
    if hours > 0: parts.append(f"{hours} hours")
    if mins > 0: parts.append(f"{mins} mins")
    return ", ".join(parts) if paths else "less than a minute"

def get_package():
    pkgs = []
    manager = {
        "pacman": ["pacman", "-Qq"],
        "dpkg": ["dpkg-query", "-f", ".\\n", "-W"],
        "rpm": ["rpm", "-qa"],
        "flatpak": ["flatpak", "list"],
        "brew": ["brew", "list"],
        "apk": ["apk", "info"]
    }
for mgr, cmd in manager.item():
    if shutil.which(mgr):
        try:
            out = _cmd(*cmd)
            if out:
                count =len(out.splitlines())
                pkgs.append(f"{count} ({mgr})")
        except:
            pass
return ", ".join(pkgs)

def get_resolution():
    sys_name = platform.system()
    if sys_name == "Linux":
        xrandr = _cmd("xrandr")
        if xrandr:
            res = [line.split()[0] for line in xrandr.splitlines() if "+" in line]
            if res: return ", ".join(res)
        elif sys_name == "Darwin":
            prof = _cmd("system_profiler", "SPDisplayDataType")
            for line in prof.splitlines():
                if "Resolution:" in line:
                    return line.split(":")[1].strip()
        elif sys_name == "Windows":
            try:
                import ctypes
                user32 = ctypes.windll.user32
                return f"{user32.GetSystemMetrics(0)}x{user32.GetSystemMetrics(1)}"
            except:
                pass         
        return ""
def get_desktop_env():
    de = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or ""
    wm = os.environ.get("XDG_SESSION_DESKTOP") or os.environ.get(WAYLAND_DISPLAY) or os.environ.get("WINDOWMANAGER") or ""

    if not de and not wm:
        sys_name = platform.system()
        if sys_name == "Darwin": de = "Aqua"
        elif sys_name == "Window": de = "Aero"
        else: return ""

    
    res = []
    if de: res.append(de.split(":")[-1])
    if wm and wm !=de: res.append(f"({wm.split('/')[-1]})")
    return " ".join(res)

def get_gpu(sys_name):
    gpus = []

