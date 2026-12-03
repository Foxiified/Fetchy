import glob
import locale
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta


def run(*command):
    try:
        return subprocess.check_output(command, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return ""


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except (OSError, ValueError):
        return ""


def powershell(command):
    return run("powershell", "-NoProfile", "-Command", command)


def gsetting(schema, key):
    return run("gsettings", "get", schema, key).strip("'")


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


def get_arch():
    return platform.machine()


def get_gpu():
    system = platform.system()
    names = []
    if system == "Linux":
        for line in run("lspci").splitlines():
            if re.search(r"VGA compatible|3D controller|Display controller", line):
                name = line.split(": ", 1)[-1]
                name = re.sub(r"\s*\(rev [0-9a-f]+\)", "", name)
                brackets = re.findall(r"\[([^\]]+)\]", name)
                names.append(brackets[-1] if brackets else name)
        if not names:
            for card in sorted(glob.glob("/sys/class/drm/card[0-9]/device/uevent")):
                driver = re.search(r"DRIVER=(\S+)", read(card))
                if driver:
                    names.append(driver.group(1))
    elif system == "Darwin":
        names = re.findall(r"Chipset Model: (.+)", run("system_profiler", "SPDisplaysDataType"))
    elif system == "Windows":
        names = powershell("(Get-CimInstance Win32_VideoController).Name").splitlines()
    return ", ".join(name.strip() for name in names if name.strip())


def get_resolution():
    system = platform.system()
    found = []
    if system == "Linux":
        found = re.findall(r"(\d+x\d+)\S*\s+[\d.]+\*", run("xrandr"))
        if not found:
            for mode in sorted(glob.glob("/sys/class/drm/card*-*/modes")):
                first = read(mode).splitlines()[:1]
                if first:
                    found.append(first[0])
    elif system == "Darwin":
        found = re.findall(r"Resolution: (\d+ x \d+)", run("system_profiler", "SPDisplaysDataType"))
        found = [item.replace(" ", "") for item in found]
    elif system == "Windows":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            user32.SetProcessDPIAware()
            found = [f"{user32.GetSystemMetrics(0)}x{user32.GetSystemMetrics(1)}"]
        except Exception:
            pass
    return ", ".join(found)


def get_de():
    if platform.system() == "Darwin":
        return "Aqua"
    if platform.system() == "Windows":
        return "Fluent"
    name = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or ""
    return name.split(":")[-1] if name else ""


def get_wm():
    system = platform.system()
    if system == "Darwin":
        return "Quartz Compositor"
    if system == "Windows":
        return "Desktop Window Manager"
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "Hyprland"
    if os.environ.get("SWAYSOCK"):
        return "sway"
    if os.environ.get("NIRI_SOCKET"):
        return "niri"
    known = ["kwin_wayland", "kwin_x11", "mutter", "gnome-shell", "xfwm4", "openbox", "i3", "bspwm", "awesome", "dwm", "qtile", "river", "labwc", "wayfire", "marco", "muffin", "cinnamon", "fluxbox", "icewm"]
    running = run("ps", "-e", "-o", "comm=").split()
    for name in known:
        if name in running:
            return name
    return ""


def get_theme():
    if platform.system() == "Linux":
        theme = gsetting("org.gnome.desktop.interface", "gtk-theme")
        if theme:
            return theme
        for path in ("~/.config/gtk-3.0/settings.ini", "~/.config/gtk-4.0/settings.ini"):
            match = re.search(r"gtk-theme-name\s*=\s*(.+)", read(os.path.expanduser(path)))
            if match:
                return match.group(1).strip()
    elif platform.system() == "Darwin":
        return "Dark" if run("defaults", "read", "-g", "AppleInterfaceStyle") == "Dark" else "Light"
    return ""


def get_icons():
    if platform.system() == "Linux":
        icons = gsetting("org.gnome.desktop.interface", "icon-theme")
        if icons:
            return icons
        match = re.search(r"gtk-icon-theme-name\s*=\s*(.+)", read(os.path.expanduser("~/.config/gtk-3.0/settings.ini")))
        return match.group(1).strip() if match else ""
    return ""


def get_font():
    if platform.system() == "Linux":
        font = gsetting("org.gnome.desktop.interface", "font-name")
        if font:
            return font
        match = re.search(r"gtk-font-name\s*=\s*(.+)", read(os.path.expanduser("~/.config/gtk-3.0/settings.ini")))
        return match.group(1).strip() if match else ""
    return ""


def get_battery():
    system = platform.system()
    if system == "Linux":
        for folder in sorted(glob.glob("/sys/class/power_supply/BAT*")):
            level = read(folder + "/capacity")
            if level:
                status = read(folder + "/status")
                return f"{level}% [{status}]" if status else f"{level}%"
    elif system == "Darwin":
        match = re.search(r"(\d+)%;\s*([\w ]+)", run("pmset", "-g", "batt"))
        if match:
            return f"{match.group(1)}% [{match.group(2).strip().capitalize()}]"
    elif system == "Windows":
        level = powershell("(Get-CimInstance Win32_Battery).EstimatedChargeRemaining")
        if level.isdigit():
            return f"{level}%"
    return ""


def get_swap():
    total = used = 0
    if platform.system() == "Linux":
        info = {}
        for line in read("/proc/meminfo").splitlines():
            parts = line.split()
            if len(parts) > 1 and parts[1].isdigit():
                info[parts[0].rstrip(":")] = int(parts[1])
        total = info.get("SwapTotal", 0) // 1024
        used = total - info.get("SwapFree", 0) // 1024
    elif platform.system() == "Darwin":
        match = re.search(r"total = ([\d.]+)M\s+used = ([\d.]+)M", run("sysctl", "vm.swapusage"))
        if match:
            total, used = int(float(match.group(1))), int(float(match.group(2)))
    if total > 0:
        return f"{used} MiB / {total} MiB ({int(used / total * 100)}%)"
    return ""


def get_processes():
    if platform.system() == "Linux":
        count = len([name for name in os.listdir("/proc") if name.isdigit()])
        return str(count) if count else ""
    if platform.system() == "Windows":
        return run("powershell", "-NoProfile", "-Command", "(Get-Process).Count")
    lines = run("ps", "-A", "-o", "pid=").splitlines()
    return str(len(lines)) if lines else ""


def get_users():
    names = run("users").split()
    return ", ".join(sorted(set(names)))


def get_load():
    try:
        one, five, fifteen = os.getloadavg()
        return f"{one:.2f}, {five:.2f}, {fifteen:.2f}"
    except (OSError, AttributeError):
        return ""


def get_cpu_temp():
    if platform.system() == "Linux":
        best = ""
        for zone in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
            kind = read(zone + "/type").lower()
            value = read(zone + "/temp")
            if value.lstrip("-").isdigit() and any(word in kind for word in ("x86_pkg", "cpu", "soc", "k10", "core")):
                return f"{int(value) / 1000:.1f} °C"
            if value.lstrip("-").isdigit() and not best:
                best = f"{int(value) / 1000:.1f} °C"
        for chip in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            if read(chip + "/name") in ("coretemp", "k10temp", "zenpower", "cpu_thermal"):
                value = read(chip + "/temp1_input")
                if value.isdigit():
                    return f"{int(value) / 1000:.1f} °C"
        return best
    return ""


def get_init():
    if platform.system() == "Linux":
        return read("/proc/1/comm")
    if platform.system() == "Darwin":
        return "launchd"
    return ""


def get_board():
    if platform.system() == "Linux":
        parts = [read(f"/sys/devices/virtual/dmi/id/board_{key}") for key in ("vendor", "name")]
        return " ".join(part for part in parts if part)
    if platform.system() == "Windows":
        return powershell("(Get-CimInstance Win32_BaseBoard).Product")
    return ""


def get_bios():
    if platform.system() == "Linux":
        parts = [read(f"/sys/devices/virtual/dmi/id/bios_{key}") for key in ("vendor", "version")]
        return " ".join(part for part in parts if part)
    if platform.system() == "Windows":
        return powershell("(Get-CimInstance Win32_BIOS).SMBIOSBIOSVersion")
    return ""


def get_boot_mode():
    if platform.system() == "Linux":
        return "UEFI" if os.path.isdir("/sys/firmware/efi") else "BIOS"
    return ""


def get_locale():
    value = os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    if not value:
        try:
            value = ".".join(part for part in locale.getlocale() if part)
        except (ValueError, TypeError):
            value = ""
    return value


def get_date():
    return datetime.now().strftime("%Y-%m-%d")


def get_time():
    return datetime.now().strftime("%H:%M")


def get_wifi():
    system = platform.system()
    if system == "Linux":
        name = run("iwgetid", "-r")
        if name:
            return name
        for line in run("nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi").splitlines():
            if line.startswith("yes:"):
                return line[4:]
    elif system == "Darwin":
        match = re.search(r"Network: (.+)", run("networksetup", "-getairportnetwork", "en0"))
        return match.group(1).strip() if match else ""
    elif system == "Windows":
        match = re.search(r"^\s*SSID\s*:\s*(.+)$", run("netsh", "wlan", "show", "interfaces"), re.M)
        return match.group(1).strip() if match else ""
    return ""


def get_dns():
    servers = re.findall(r"^nameserver\s+(\S+)", read("/etc/resolv.conf"), re.M)
    return ", ".join(servers)


def get_public_ip():
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=3) as response:
            return response.read().decode().strip()
    except Exception:
        return ""


def get_python():
    return f"{platform.python_implementation()} {platform.python_version()}"


def get_shell_version():
    shell = os.path.basename(os.environ.get("SHELL") or "")
    if not shell:
        return ""
    match = re.search(r"\d+(?:\.\d+)+", run(shell, "--version"))
    return f"{shell} {match.group(0)}" if match else shell


def get_terminal_size():
    size = shutil.get_terminal_size((0, 0))
    return f"{size.columns}x{size.lines}" if size.columns else ""


def get_kernel():
    return platform.release()


def get_shell():
    shell = os.environ.get("SHELL") or os.environ.get("COMSPEC") or ""
    return os.path.basename(shell)


def get_terminal():
    return os.environ.get("TERM") or os.environ.get("TERM_PROGRAM") or ""


def get_packages():
    return get_pkgs()


def get_memory():
    return get_mem()


def get_local_ip():
    return get_ip()
