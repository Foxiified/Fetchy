#!/usr/bin/env python3
import json
import os
import platform
import re
import sys
from pathlib import Path

import logos
import sysinfo

CONFIG_FILE = Path.home() / ".config" / "fetchy" / "config.json"

DEFAULTS = {
    "ART_SIDE": "LEFT",
    "CUSTOM_ART": "",
    "COLOR": "blue",
    "LOGO_OVERRIDE": "",
    "layout": [
        "OS: {OS}",
        "Host: {Host}",
        "Kernel: {Kernel}",
        "Uptime: {Uptime}",
        "Packages: {Packages}",
        "Shell: {Shell}",
        "Terminal: {Terminal}",
        "CPU: {CPU}",
        "Memory: {Memory}",
        "Disk: {Disk}",
    ],
}

COLORS = {
    "black": "\033[30m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "white": "\033[37m",
}

BOLD = "\033[1m"
RESET = "\033[0m"


def load_config():
    config = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return config
    if not isinstance(saved, dict):
        return config
    if "layout" not in saved and isinstance(saved.get("modules"), list):
        saved["layout"] = [f"{m}: {{{m}}}" for m in saved["modules"]]
    config.update(saved)
    return config


def load_art(path):
    try:
        with open(path) as f:
            art = [line.rstrip("\n") for line in f]
    except (OSError, ValueError):
        return None
    width = max((len(line) for line in art), default=0)
    return {"art": art, "width": width, "offset": 0}


def strip_ansi(text):
    return re.sub(r"\033\[[0-9;]*m", "", text)


def main():
    if os.name == "nt":
        os.system("")

    config = load_config()
    user = os.environ.get("USER") or os.environ.get("USERNAME") or "user"
    host = platform.node()
    os_name = sysinfo.get_os()

    getters = {
        "OS": lambda: os_name,
        "Host": sysinfo.get_host,
        "Kernel": platform.release,
        "Uptime": sysinfo.get_uptime,
        "Packages": sysinfo.get_pkgs,
        "Shell": lambda: os.path.basename(os.environ.get("SHELL") or os.environ.get("COMSPEC") or ""),
        "Terminal": lambda: os.environ.get("TERM_PROGRAM") or os.environ.get("TERM") or "tty",
        "CPU": sysinfo.get_cpu,
        "Memory": sysinfo.get_mem,
        "Disk": sysinfo.get_disk,
        "Local IP": sysinfo.get_ip,
    }

    color = COLORS.get(config["COLOR"].lower(), COLORS["blue"])

    logo = None
    if config["CUSTOM_ART"]:
        logo = load_art(config["CUSTOM_ART"])
    if not logo:
        logo = logos.get_logo(config["LOGO_OVERRIDE"] or os_name)

    art = logo["art"]
    offset = logo["offset"]

    lines = [
        f"{color}{BOLD}{user}@{host}{RESET}",
        "-" * (len(user) + len(host) + 1),
    ]

    values = {}
    for template in config["layout"]:
        text = template
        for name in re.findall(r"\{([^}]+)\}", template):
            if name not in values:
                values[name] = str(getters[name]()) if name in getters else ""
            text = text.replace("{" + name + "}", values[name])
        lines.append(f"{color}{BOLD}{text}{RESET}")

    lines.append("")
    lines.append("".join(f"\033[{n}m   " for n in range(40, 48)) + RESET)
    lines.append("".join(f"\033[{n}m   " for n in range(100, 108)) + RESET)

    rows = max(len(art), len(lines) + offset)
    pad_width = max(40, max(len(strip_ansi(line)) for line in lines) + 5)
    art_on_right = config["ART_SIDE"].upper() == "RIGHT"

    for i in range(rows):
        art_line = art[i] if i < len(art) else " " * logo["width"]
        info_line = lines[i - offset] if 0 <= i - offset < len(lines) else ""
        if art_on_right:
            padding = " " * (pad_width - len(strip_ansi(info_line)))
            print(f" {info_line}{padding}{art_line}")
        else:
            print(f" {art_line} {info_line}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
