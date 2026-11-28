import os
import platform
import shutil
import socket
import subprocess
import time
from datetime import timedelta


def run(*command):
    try:
        return subprocess.check_output(command, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return ""


def get_os():
    system = platform.system()
    if system == "Linux":
        try:
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        return line.split("=", 1)[1].strip().strip('"')
        except (OSError, ValueError):
            pass
    elif system == "Darwin":
        version = run("sw_vers", "-productVersion")
        return f"macOS {version}" if version else "macOS"
    elif system == "Windows":
        return f"Windows {platform.release()}"
    return system


def get_host():
    system = platform.system()
    if system == "Linux":
        try:
            with open("/sys/devices/virtual/dmi/id/product_name") as f:
                name = f.read().strip()
            with open("/sys/devices/virtual/dmi/id/product_version") as f:
                version = f.read().strip()
            return f"{name} {version}".strip() or platform.node()
        except (OSError, ValueError):
            pass
    elif system == "Darwin":
        return run("sysctl", "-n", "hw.model") or platform.node()
    return platform.node()


def get_uptime():
    system = platform.system()
    seconds = 0

    if system == "Linux":
        try:
            with open("/proc/uptime") as f:
                seconds = float(f.readline().split()[0])
        except (OSError, ValueError, IndexError):
            pass
    elif system == "Darwin":
        try:
            boot = run("sysctl", "-n", "kern.boottime")
            seconds = time.time() - int(boot.split("sec = ")[1].split(",")[0])
        except (IndexError, ValueError):
            pass
    elif system == "Windows":
        try:
            import ctypes
            ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_uint64
            seconds = ctypes.windll.kernel32.GetTickCount64() / 1000
        except Exception:
            pass

    if not seconds:
        return ""

    delta = timedelta(seconds=int(seconds))
    hours, rest = divmod(delta.seconds, 3600)
    minutes = rest // 60

    parts = []
    if delta.days:
        parts.append(f"{delta.days} days")
    if hours:
        parts.append(f"{hours} hours")
    if minutes:
        parts.append(f"{minutes} mins")
    return ", ".join(parts) or "less than a minute"


def get_pkgs():
    managers = {
        "pacman": ["pacman", "-Qq"],
        "dpkg": ["dpkg-query", "-f", ".\\n", "-W"],
        "rpm": ["rpm", "-qa"],
        "flatpak": ["flatpak", "list"],
        "brew": ["brew", "list"],
        "apk": ["apk", "info"],
    }
    counts = []
    for name, command in managers.items():
        if shutil.which(name):
            output = run(*command)
            if output:
                counts.append(f"{len(output.splitlines())} ({name})")
    return ", ".join(counts)


def get_cpu():
    system = platform.system()

    if system == "Linux":
        try:
            name, cores = "", 0
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.startswith("model name"):
                        name = line.split(":")[1].strip()
                    elif line.startswith("processor"):
                        cores += 1
            if name:
                return f"{name} ({cores})"
        except (OSError, ValueError, IndexError):
            pass
    elif system == "Darwin":
        name = run("sysctl", "-n", "machdep.cpu.brand_string")
        cores = run("sysctl", "-n", "hw.logicalcpu")
        if name:
            return f"{name} ({cores})" if cores else name
    elif system == "Windows":
        try:
            import winreg
            path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
            cores = os.environ.get("NUMBER_OF_PROCESSORS", "")
            return f"{name} ({cores})" if cores else name
        except (ImportError, OSError):
            pass

    return platform.processor()


def get_mem():
    system = platform.system()
    total = used = 0

    if system == "Linux":
        try:
            info = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    parts = line.split()
                    info[parts[0].replace(":", "")] = int(parts[1])
            total = info.get("MemTotal", 0) // 1024
            fallback = info.get("MemFree", 0) + info.get("Cached", 0)
            used = total - info.get("MemAvailable", fallback) // 1024
        except (OSError, ValueError, IndexError):
            pass
    elif system == "Darwin":
        try:
            total = int(run("sysctl", "-n", "hw.memsize")) // 1048576
            free_pages = 0
            for line in run("vm_stat").splitlines():
                if any(label in line for label in ("Pages free:", "Pages inactive:", "Pages speculative:")):
                    free_pages += int(line.split(":")[1].strip().replace(".", ""))
            used = total - (free_pages * 4096 // 1048576)
        except (ValueError, IndexError):
            pass
    elif system == "Windows":
        try:
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            total = status.ullTotalPhys // 1048576
            used = (status.ullTotalPhys - status.ullAvailPhys) // 1048576
        except Exception:
            pass

    if total > 0:
        return f"{used} MiB / {total} MiB ({int(used / total * 100)}%)"
    return ""


def get_disk():
    try:
        total, used, _ = shutil.disk_usage("/")
        gib = 1024 ** 3
        return f"{used // gib} GiB / {total // gib} GiB ({int(used / total * 100)}%)"
    except (OSError, ZeroDivisionError):
        return ""


def get_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return ""
