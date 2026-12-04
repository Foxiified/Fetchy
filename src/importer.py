import json
import os
import re
import shutil
from pathlib import Path

from installer import sudo_user

COLORS = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
TEXT_PARTS = ["TITLE_COLOR", "AT_COLOR", "LINE_COLOR", "KEY_COLOR", "COLON_COLOR", "VALUE_COLOR"]

FASTFETCH = {
    "os": "OS", "host": "Host", "kernel": "Kernel", "uptime": "Uptime", "packages": "Packages",
    "shell": "Shell", "terminal": "Terminal", "cpu": "CPU", "memory": "Memory", "disk": "Disk",
    "localip": "Local IP", "gpu": "GPU", "display": "Resolution", "de": "DE", "wm": "WM",
    "theme": "Theme", "icons": "Icons", "font": "Font", "battery": "Battery", "swap": "Swap",
    "processes": "Processes", "users": "Users", "publicip": "Public IP", "locale": "Locale",
    "datetime": "Date", "date": "Date", "time": "Time", "board": "Board", "bios": "BIOS",
    "wifi": "Wifi", "dns": "DNS", "initsystem": "Init", "terminalsize": "Terminal Size",
}
NEOFETCH = {
    "distro": "OS", "model": "Host", "kernel": "Kernel", "uptime": "Uptime", "packages": "Packages",
    "shell": "Shell", "term": "Terminal", "cpu": "CPU", "memory": "Memory", "disk": "Disk",
    "local_ip": "Local IP", "gpu": "GPU", "resolution": "Resolution", "de": "DE", "wm": "WM",
    "theme": "Theme", "icons": "Icons", "font": "Font", "battery": "Battery", "public_ip": "Public IP",
    "users": "Users", "locale": "Locale",
}
WINFETCH = {
    "os": "OS", "computer": "Host", "kernel": "Kernel", "uptime": "Uptime", "pkgs": "Packages",
    "pwsh": "Shell", "terminal": "Terminal", "cpu": "CPU", "memory": "Memory", "disk": "Disk",
    "local_ip": "Local IP", "gpu": "GPU", "resolution": "Resolution", "motherboard": "Board",
    "battery": "Battery", "public_ip": "Public IP",
}
IGNORED = {"title", "separator", "break", "colors", "underline", "line_break", "cols", "dashes", "blank", "colorbar", "prin"}


def home():
    user = sudo_user()
    return Path(user.pw_dir) if user else Path.home()


def give_back(path):
    user = sudo_user()
    if user:
        os.chown(path, user.pw_uid, user.pw_gid)


def fetchy_folder():
    folder = home() / ".config" / "fetchy"
    folder.mkdir(parents=True, exist_ok=True)
    give_back(folder)
    return folder


def find_config(tool):
    config = home() / ".config"
    places = {
        "fastfetch": [config / "fastfetch" / "config.jsonc", config / "fastfetch" / "config.json"],
        "neofetch": [config / "neofetch" / "config.conf", config / "neofetch" / "config"],
        "winfetch": [config / "winfetch" / "config.ps1"],
    }[tool]
    if tool == "winfetch" and os.environ.get("WINFETCH_CONFIG_PATH"):
        places.insert(0, Path(os.environ["WINFETCH_CONFIG_PATH"]))
    for place in places:
        if place.is_file():
            return place
    return None


def read_text(path):
    data = path.read_bytes()
    if data[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        return data.decode("utf-32", errors="replace")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        text = data.decode("utf-8-sig")
        if "\x00" not in text or not data:
            return text
    except UnicodeDecodeError:
        pass
    even = sum(1 for i in range(0, len(data), 2) if data[i] == 0)
    odd = sum(1 for i in range(1, len(data), 2) if data[i] == 0)
    if even or odd:
        return data.decode("utf-16-be" if even > odd else "utf-16-le", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def read_json(text):
    def keep_strings(match):
        if match.group(0).startswith('"'):
            return match.group(0)
        return ""

    text = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', keep_strings, text, flags=re.S)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


def to_color(value):
    if not isinstance(value, str):
        return None
    value = value.strip().lower().replace("light_", "bright_")
    code = re.fullmatch(r"(?:[01];)?(?:([39])([0-7])|38;5;(\d{1,3}))", value)
    if code and code.group(3):
        return code.group(3)
    if code:
        return ("bright_" if code.group(1) == "9" else "") + COLORS[int(code.group(2))]
    if re.fullmatch(r"#[0-9a-f]{6}", value) or re.fullmatch(r"\d{1,3}", value) and int(value) < 256:
        return value
    if value.replace("bright_", "") in COLORS:
        return value
    return None


IMAGE_TYPES = ("sixel", "kitty", "kitty-direct", "kitty-icat", "iterm", "chafa", "raw")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".jpe", ".gif", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".svg", ".avif", ".heic")


def save_art(path, tool):
    text = read_text(path)
    if text.count("\ufffd") * 10 > len(text):
        return ""
    text = re.sub(r"\x1b\[0?m", "{reset}", text)
    if tool == "neofetch":
        text = re.sub(r"\$\{c([1-9])\}", r"{c\1}", text)
    if tool == "fastfetch":
        text = re.sub(r"\$([1-9$])", lambda m: "$" if m.group(1) == "$" else "{c" + m.group(1) + "}", text)
    target = fetchy_folder() / "art.txt"
    target.write_text(text, encoding="utf-8")
    give_back(target)
    return str(target)


def logo_settings(source, tool, kind=None):
    if not isinstance(source, str) or source.lower() in ("", "auto", "none", "ascii", "wallpaper"):
        return {}
    if kind in IMAGE_TYPES or Path(source).suffix.lower() in IMAGE_EXTS:
        return {}
    path = Path(source).expanduser()
    if path.is_file() and kind in (None, "auto", "file", "file-raw"):
        art = save_art(path, tool)
        if art:
            return {"CUSTOM_ART": art}
    if kind in (None, "auto", "builtin") and not re.search(r"[\\/.]", source):
        return {"LOGO_OVERRIDE": re.sub(r"_(small|old)$", "", source, flags=re.I)}
    return {}


def plain_label(label):
    label = re.sub(r"[\ue000-\uf8ff\U000f0000-\U000ffffd]", "", label)
    return label.strip() if re.search(r"\w", label) else ""


def make_layout(entries, table):
    layout, skipped = [], []
    for kind, label in entries:
        kind = kind.lower()
        if kind in table:
            label = plain_label(label or "")
            if not label or "{" in label or "\x1b" in label:
                label = table[kind]
            layout.append(f"{label}: {{{table[kind]}}}")
        elif kind not in IGNORED and kind not in skipped:
            skipped.append(kind)
    return layout, skipped


def read_fastfetch(path):
    data = read_json(read_text(path))
    if not isinstance(data, dict):
        raise ValueError("this is not a fastfetch config")

    entries = []
    for module in data.get("modules") or []:
        if isinstance(module, str):
            entries.append((module, None))
        elif isinstance(module, dict) and isinstance(module.get("type"), str):
            entries.append((module["type"], module.get("key")))
    layout, skipped = make_layout(entries, FASTFETCH)
    settings = {"layout": layout} if layout else {}

    logo = data.get("logo") or {}
    if isinstance(logo, str):
        logo = {"source": logo}
    if logo.get("position") == "right":
        settings["ART_SIDE"] = "RIGHT"
    settings.update(logo_settings(logo.get("source"), "fastfetch", logo.get("type")))

    shown = (data.get("display") or {}).get("color")
    if isinstance(shown, str):
        shown = {"title": shown, "keys": shown}
    shown = shown if isinstance(shown, dict) else {}
    for name, key in (("TITLE_COLOR", "title"), ("KEY_COLOR", "keys"), ("COLON_COLOR", "separator"), ("VALUE_COLOR", "output")):
        if to_color(shown.get(key)):
            settings[name] = to_color(shown[key])
    if "KEY_COLOR" in settings or "TITLE_COLOR" in settings:
        settings["COLOR"] = settings.get("KEY_COLOR") or settings["TITLE_COLOR"]

    given = logo.get("color") if isinstance(logo.get("color"), dict) else {}
    palette = [to_color(given.get(str(n))) for n in range(1, 10)]
    while palette and not palette[-1]:
        palette.pop()
    if palette and all(palette):
        settings["LOGO_COLORS"] = palette
        settings.setdefault("COLOR", palette[0])
    return settings, skipped


def shell_value(text, name):
    found = re.search(rf"""(?m)^\s*{name}=\(?["']?([^"')\n]*)""", text)
    return found.group(1).strip() if found else ""


def read_neofetch(path):
    text = read_text(path)

    entries = []
    inside = False
    for line in text.splitlines():
        line = line.strip()
        if re.match(r"print_info\s*\(\)", line):
            inside = True
        elif inside and line == "}":
            break
        elif inside:
            found = re.match(r"""info\s+(?:(["'])(.*?)\1\s+)?(\w+)""", line)
            if found:
                entries.append((found.group(3), found.group(2)))
    layout, skipped = make_layout(entries, NEOFETCH)
    settings = {"layout": layout} if layout else {}

    colors = shell_value(text, "colors").split()
    if colors[:1] == ["distro"]:
        settings["COLOR"] = "distro"
    elif len(colors) >= 6:
        for name, value in zip(TEXT_PARTS, colors):
            if to_color(value):
                settings[name] = to_color(value)
        settings["COLOR"] = settings.get("KEY_COLOR", "blue")
    elif colors and to_color(colors[0]):
        settings["COLOR"] = to_color(colors[0])

    art_colors = [to_color(item) for item in shell_value(text, "ascii_colors").split()]
    if art_colors and all(art_colors):
        settings["LOGO_COLORS"] = art_colors

    source = shell_value(text, "image_source")
    if shell_value(text, "image_backend") in ("", "ascii") and source not in ("", "auto", "ascii", "wallpaper"):
        settings.update(logo_settings(source, "neofetch"))
    if "CUSTOM_ART" not in settings:
        settings.update(logo_settings(shell_value(text, "ascii_distro"), "neofetch"))
    return settings, skipped


def read_winfetch(path):
    text = re.sub(r"(?m)#.*$", "", read_text(path))
    items = []
    for block in re.findall(r"@\(([^()]*)\)", text):
        found = re.findall(r"""["'](\w+)["']""", block)
        if len(found) > len(items) and any(item.lower() in WINFETCH for item in found):
            items = found
    layout, skipped = make_layout([(item, None) for item in items], WINFETCH)
    return ({"layout": layout} if layout else {}), skipped


READERS = {"fastfetch": read_fastfetch, "neofetch": read_neofetch, "winfetch": read_winfetch}


def save_settings(settings):
    path = fetchy_folder() / "config.json"
    current = {}
    if path.exists():
        shutil.copy2(path, path.with_name("config.json.bak"))
        try:
            current = json.loads(path.read_text())
        except ValueError:
            pass
    if not isinstance(current, dict):
        current = {}
    current.update(settings)
    path.write_text(json.dumps(current, indent=4))
    give_back(path)


def import_config(tool, path=None):
    path = path or find_config(tool)
    if not path or not path.is_file():
        print(f"No {tool} config found.")
        return False
    try:
        settings, skipped = READERS[tool](path)
    except (OSError, ValueError) as error:
        print(f"Could not read {path}: {error}")
        return False
    if not settings:
        print(f"Nothing in that {tool} config could be used.")
        return False

    save_settings(settings)
    print(f"Imported {tool} config from {path}")
    if "layout" in settings:
        print(f"  {len(settings['layout'])} layout lines")
    if "CUSTOM_ART" in settings:
        print(f"  custom art saved to {settings['CUSTOM_ART']}")
    if "LOGO_OVERRIDE" in settings:
        print(f"  logo: {settings['LOGO_OVERRIDE']}")
    if any(key in settings for key in TEXT_PARTS + ["LOGO_COLORS"]):
        print("  colors")
    if skipped:
        print("  skipped: " + ", ".join(skipped))
    return True


def import_menu():
    tools = list(READERS)
    print("\nImport a config from:")
    for number, tool in enumerate(tools, 1):
        print(f"{number}. {tool} ({find_config(tool) or 'no config found'})")
    print("4. Back")
    choice = input("\nSelect (1-4): ").strip()
    if not choice.isdigit() or not 1 <= int(choice) <= 3:
        return
    tool = tools[int(choice) - 1]
    path = find_config(tool)
    if not path:
        answer = input(f"Path to your {tool} config: ").strip()
        path = Path(answer).expanduser() if answer else None
    import_config(tool, path)
    input("\nPress Enter to continue")
