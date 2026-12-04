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
    "TITLE_COLOR": "",
    "AT_COLOR": "",
    "LINE_COLOR": "",
    "KEY_COLOR": "",
    "COLON_COLOR": "",
    "VALUE_COLOR": "",
    "LOGO_COLORS": [],
    "BOLD": True,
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

COLORS = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
PARTS = ["TITLE_COLOR", "AT_COLOR", "LINE_COLOR", "KEY_COLOR", "COLON_COLOR", "VALUE_COLOR"]
OLD_MODULES = ["OS", "Host", "Kernel", "Uptime", "Packages", "Shell", "Terminal", "CPU", "Memory", "Disk", "Local IP"]
BOLD = "\033[1m"
RESET = "\033[0m"


def load_config():
    config = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return config
    if isinstance(saved, dict):
        config.update(saved)
    return config


def strip_ansi(text):
    return re.sub(r"\033\[[0-9;]*m", "", text)


def color_code(spec, palette=()):
    spec = str(spec).lower().strip()
    if spec == "default":
        return "\033[39m"
    if re.fullmatch(r"c[1-9]", spec):
        i = int(spec[1]) - 1
        return palette[i] if i < len(palette) else ""
    if re.fullmatch(r"#[0-9a-f]{6}", spec):
        r, g, b = int(spec[1:3], 16), int(spec[3:5], 16), int(spec[5:], 16)
        return f"\033[38;2;{r};{g};{b}m"
    if spec.startswith("bright_") and spec[7:] in COLORS:
        return f"\033[{90 + COLORS.index(spec[7:])}m"
    if spec in COLORS:
        return f"\033[{30 + COLORS.index(spec)}m"
    if spec.isdigit() and int(spec) < 8:
        return f"\033[{30 + int(spec)}m"
    if spec.isdigit() and int(spec) < 16:
        return f"\033[{82 + int(spec)}m"
    if spec.isdigit() and int(spec) < 256:
        return f"\033[38;5;{spec}m"
    return ""


def recolor_logo(art, wanted):
    found = []
    for line in art:
        for code in re.findall(r"\033\[(?:3[0-7]|9[0-7]|38;5;\d+)m", line):
            if code not in found:
                found.append(code)
    new = {}
    for i, code in enumerate(found):
        new[code] = (color_code(wanted[i]) if i < len(wanted) else "") or code
    art = [re.sub(r"\033\[(?:3[0-7]|9[0-7]|38;5;\d+)m", lambda m: new[m.group(0)], line) for line in art]
    return art, list(new.values())


def put_colors(text, palette):
    def swap(m):
        if m.group(1) == "reset":
            return RESET
        i = int(m.group(1)[1]) - 1
        return palette[i] if i < len(palette) else ""
    return re.sub(r"\$?\{(c[1-9]|reset)\}", swap, text)


def get_value(name, cache):
    if name not in cache:
        getter = getattr(sysinfo, "get_" + name.lower().replace(" ", "_"), None)
        cache[name] = str(getter()) if getter else ""
    return cache[name]


def fill(text, cache, keep_unknown=False):
    for name in re.findall(r"\{([^}]+)\}", text):
        if keep_unknown and not hasattr(sysinfo, "get_" + name.lower().replace(" ", "_")):
            continue
        text = text.replace("{" + name + "}", get_value(name, cache))
    return text


def get_logo(config, os_name, cache):
    wanted = config["LOGO_COLORS"]
    main = color_code(config["COLOR"]) or color_code("blue")
    art = None
    if config["CUSTOM_ART"]:
        try:
            with open(config["CUSTOM_ART"], encoding="utf-8") as f:
                art = f.read().splitlines()
        except OSError:
            pass

    if art is None:
        logo = logos.get_logo(config["LOGO_OVERRIDE"] or os_name)
        art, palette = recolor_logo(logo["art"], wanted)
        if config["COLOR"].lower() == "distro" and palette:
            main = palette[0]
        return art, logo["width"], logo["offset"], palette, main

    palette = [main] + [color_code(c) for c in ["cyan", "white", "red", "green", "yellow", "magenta", "blue", "black"]]
    for i, spec in enumerate(wanted[:9]):
        palette[i] = color_code(spec) or palette[i]
    art = [fill(put_colors(line, palette), cache, True) for line in art]
    width = max([len(strip_ansi(line)) for line in art] or [0])
    for i, line in enumerate(art):
        art[i] = line + " " * (width - len(strip_ansi(line)))
        if "\033" in line:
            art[i] += RESET
    return art, width, 0, palette, main


def get_text_colors(config, palette, main):
    distro = config["COLOR"].lower() == "distro"
    second = palette[1] if len(palette) > 1 else ""
    colors = {}
    for part in PARTS:
        if config[part]:
            colors[part] = color_code(config[part], palette) or main
        elif distro and part == "TITLE_COLOR":
            colors[part] = palette[0] if palette else ""
        elif distro and part == "KEY_COLOR":
            colors[part] = palette[0] if second in ("", "\033[37m") else second
        elif distro:
            colors[part] = "\033[39m"
        else:
            colors[part] = main
    return colors


def get_info(config, palette, main, user, host, cache):
    colors = get_text_colors(config, palette, main)
    fancy = config["COLOR"].lower() == "distro" or any(config[p] for p in PARTS)
    bold_parts = ["TITLE_COLOR", "AT_COLOR", "KEY_COLOR"] if fancy else PARTS
    if not config["BOLD"]:
        bold_parts = []

    def paint(part, text):
        if text == "":
            return ""
        bold = BOLD if part in bold_parts else ""
        return colors[part] + bold + text + RESET

    line = "-" * (len(user) + len(host) + 1)
    if config["LINE_COLOR"]:
        line = paint("LINE_COLOR", line)
    info = [paint("TITLE_COLOR", user) + paint("AT_COLOR", "@") + paint("TITLE_COLOR", host), line]

    for template in config["layout"]:
        names = re.findall(r"\{([^}]+)\}", template)
        names = [n for n in names if n != "reset" and not re.fullmatch(r"c[1-9]", n)]
        if names and names[0] not in OLD_MODULES and not any(get_value(n, cache) for n in names):
            continue
        template = put_colors(template, palette)
        match = re.match(r"^([^{:]*):( ?)(.*)$", template)
        if match:
            key, space, value = match.groups()
            info.append(paint("KEY_COLOR", key) + paint("COLON_COLOR", ":") + space + paint("VALUE_COLOR", fill(value, cache)))
        else:
            info.append(paint("VALUE_COLOR", fill(template, cache)))

    info.append("")
    info.append("".join(f"\033[{n}m   " for n in range(40, 48)) + RESET)
    info.append("".join(f"\033[{n}m   " for n in range(100, 108)) + RESET)
    return info


def main():
    if os.name == "nt":
        os.system("")

    config = load_config()
    cache = {}
    user = os.environ.get("USER") or os.environ.get("USERNAME") or "user"
    host = platform.node()

    art, width, offset, palette, main_color = get_logo(config, sysinfo.get_os(), cache)
    info = get_info(config, palette, main_color, user, host, cache)

    rows = max(len(art), len(info) + offset)
    pad = max(40, max(len(strip_ansi(line)) for line in info) + 5)

    for i in range(rows):
        art_line = art[i] if i < len(art) else " " * width
        info_line = info[i - offset] if 0 <= i - offset < len(info) else ""
        if config["ART_SIDE"].upper() == "RIGHT":
            print(" " + info_line + " " * (pad - len(strip_ansi(info_line))) + art_line)
        else:
            print(" " + art_line + " " + info_line)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
