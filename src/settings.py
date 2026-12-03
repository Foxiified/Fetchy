#!/usr/bin/env python3
import json
import os
import re
import sys
from pathlib import Path

try:
    import curses
except ImportError:
    curses = None

from fetchy import color_code

CONFIG_FILE = Path.home() / ".config" / "fetchy" / "config.json"
VARIABLES = [
    "OS", "Host", "Kernel", "Uptime", "Packages", "Shell", "Terminal", "CPU", "Memory", "Disk", "Local IP",
    "Arch", "GPU", "Resolution", "DE", "WM", "Theme", "Icons", "Font", "Battery", "Swap", "Processes",
    "Users", "Load", "CPU Temp", "Init", "Board", "BIOS", "Boot Mode", "Locale", "Date", "Time", "Wifi",
    "DNS", "Public IP", "Python", "Shell Version", "Terminal Size",
]
TAGS = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "reset"]
DEFAULT_LAYOUT = [f"{name}: {{{name}}}" for name in VARIABLES[:11]]
COLOR_PARTS = [
    ("COLOR", "Main color"),
    ("TITLE_COLOR", "Title"),
    ("AT_COLOR", "The @ sign"),
    ("LINE_COLOR", "Underline"),
    ("KEY_COLOR", "Labels"),
    ("COLON_COLOR", "Colon"),
    ("VALUE_COLOR", "Values"),
]
COLOR_HELP = """Names: black red green yellow blue magenta cyan white (add bright_ for bright ones)
Numbers 0-255, hex like #ff8800, c1 to c9 for logo colors, or default.
Leave empty to clear."""


def clear():
    os.system("cls" if os.name == "nt" else "clear")


def load_config():
    config = {
        "ART_SIDE": "LEFT",
        "CUSTOM_ART": "",
        "COLOR": "blue",
        "LOGO_OVERRIDE": "",
        "layout": list(DEFAULT_LAYOUT),
    }
    try:
        saved = json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return config
    if isinstance(saved, dict):
        config.update(saved)
    if not isinstance(config["layout"], list) or not config["layout"]:
        config["layout"] = list(DEFAULT_LAYOUT)
    return config


def save_config(config):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, indent=4))


def unknown_names(line):
    return [name for name in re.findall(r"\{([^{}]*)\}", line) if name not in VARIABLES + TAGS]


def variable_list():
    return " ".join("{" + name + "}" for name in VARIABLES)


def put(screen, y, x, text, style=0):
    try:
        screen.addstr(y, x, text[:screen.getmaxyx()[1] - x - 1], style)
    except curses.error:
        pass


def editor(screen, original):
    curses.raw()
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        screen.bkgd(" ", curses.color_pair(0))
    lines = list(original) or [""]
    clean = list(lines)
    result = None
    row = col = top = left = 0
    message = ""
    warned = False

    while True:
        height, width = screen.getmaxyx()
        visible = max(1, height - 4)
        gutter = len(str(len(lines))) + 3
        top = max(min(top, row), row - visible + 1)
        left = max(min(left, col), col - (width - gutter - 1) + 1)

        screen.erase()
        put(screen, 0, 0, "Fetchy layout   " + variable_list(), curses.A_BOLD)
        for i, line in enumerate(lines[top:top + visible]):
            put(screen, i + 2, 0, f"{top + i + 1:>{gutter - 3}} | {line[left:]}")
        put(screen, height - 2, 0, "^O save  ^X exit  ^K delete line  ^R reset".ljust(width - 1), curses.A_REVERSE)
        put(screen, height - 1, 0, message)
        try:
            screen.move(row - top + 2, gutter + col - left)
        except curses.error:
            pass

        key = screen.get_wch()
        message = ""
        was_warned, warned = warned, False
        text = lines[row]

        if key in ("\x18", "\x03"):
            if lines == clean or was_warned:
                return result
            message = "Unsaved changes. Press ^X again to throw them away."
            warned = True
        elif key == "\x0f":
            lines = [line.strip() for line in lines if line.strip()] or [""]
            bad = [i for i, line in enumerate(lines) if unknown_names(line)]
            if lines == [""]:
                message = "The layout needs at least one line."
            elif bad:
                row, col = bad[0], len(lines[bad[0]])
                message = f"Line {bad[0] + 1} has an unknown variable: {{{unknown_names(lines[bad[0]])[0]}}}"
            else:
                result, clean = list(lines), list(lines)
                row = min(row, len(lines) - 1)
                message = "Saved."
        elif key == curses.KEY_UP:
            row = max(row - 1, 0)
        elif key == curses.KEY_DOWN:
            row = min(row + 1, len(lines) - 1)
        elif key == curses.KEY_LEFT:
            if col > 0:
                col -= 1
            elif row > 0:
                row -= 1
                col = len(lines[row])
        elif key == curses.KEY_RIGHT:
            if col < len(text):
                col += 1
            elif row < len(lines) - 1:
                row += 1
                col = 0
        elif key == curses.KEY_HOME:
            col = 0
        elif key == curses.KEY_END:
            col = len(text)
        elif key in ("\n", "\r", curses.KEY_ENTER):
            lines[row] = text[:col]
            lines.insert(row + 1, text[col:])
            row += 1
            col = 0
        elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
            if col > 0:
                lines[row] = text[:col - 1] + text[col:]
                col -= 1
            elif row > 0:
                col = len(lines[row - 1])
                lines[row - 1] += lines.pop(row)
                row -= 1
        elif key == curses.KEY_DC:
            if col < len(text):
                lines[row] = text[:col] + text[col + 1:]
            elif row < len(lines) - 1:
                lines[row] += lines.pop(row + 1)
        elif key == "\x0b":
            del lines[row]
            lines = lines or [""]
            row = min(row, len(lines) - 1)
        elif key == "\x12":
            lines = list(DEFAULT_LAYOUT)
            row = col = 0
        elif isinstance(key, str) and key.isprintable():
            lines[row] = text[:col] + key + text[col:]
            col += 1

        col = min(col, len(lines[row]))


def edit_layout(config):
    if curses and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            layout = curses.wrapper(editor, config["layout"])
        except curses.error:
            layout = None
        else:
            if layout:
                config["layout"] = layout
            return

    layout = list(config["layout"])
    while True:
        clear()
        print("Variables: " + variable_list() + "\n")
        for number, line in enumerate(layout, 1):
            print(f"{number:>2} | {line}")
        print("\nType a line number and new text to change it, just a number to delete it,")
        print("or + and text to add a line. Press Enter when you are done.")
        command = input("> ").strip()
        if not command:
            break
        if command.startswith("+"):
            number, text = len(layout) + 1, command[1:].strip()
        else:
            first, _, text = command.partition(" ")
            number, text = int(first) if first.isdigit() else 0, text.strip()
        if not 1 <= number <= len(layout) + 1 or unknown_names(text):
            input("That didn't work. Press Enter to try again.")
        elif number > len(layout):
            layout.append(text)
        elif text:
            layout[number - 1] = text
        elif len(layout) > 1:
            del layout[number - 1]
    config["layout"] = layout


def good_color(spec, main=False):
    if spec.lower() == "distro":
        return main
    if re.fullmatch(r"c[1-9]", spec.lower()):
        return not main
    return bool(color_code(spec))


def edit_colors(config):
    message = ""
    while True:
        clear()
        print("\n=== Colors ===")
        for number, (key, label) in enumerate(COLOR_PARTS, 1):
            print(f"{number}. {label} (Current: {config.get(key) or 'not set'})")
        logo = " ".join(config.get("LOGO_COLORS") or []) or "not set"
        print(f"8. Logo colors (Current: {logo})")
        print(f"9. Bold text (Current: {'on' if config.get('BOLD', True) else 'off'})")
        print("0. Back")
        if message:
            print("\n" + message)
            message = ""

        choice = input("\nSelect (0-9): ").strip()
        if choice == "0":
            return
        if choice == "9":
            config["BOLD"] = not config.get("BOLD", True)
        elif choice == "8":
            clear()
            print(COLOR_HELP)
            colors = input("Up to 9 colors, separated by spaces: ").split()[:9]
            if all(good_color(color) and not re.fullmatch(r"c[1-9]", color.lower()) for color in colors):
                config["LOGO_COLORS"] = colors
            else:
                message = "One of those colors is not valid."
        elif choice.isdigit() and 1 <= int(choice) <= len(COLOR_PARTS):
            key, label = COLOR_PARTS[int(choice) - 1]
            clear()
            print(COLOR_HELP)
            color = input(f"{label}: ").strip().lower()
            if not color:
                config[key] = "blue" if key == "COLOR" else ""
            elif good_color(color, key == "COLOR"):
                config[key] = color
            else:
                message = f"Unknown color: {color}"
        else:
            message = "Pick a number from 0 to 9."


def import_settings(config):
    import importer

    save_config(config)
    importer.import_menu()
    config.clear()
    config.update(load_config())


def uninstall():
    try:
        import installer
    except ImportError:
        return "installer.py not found, try python3 installer.py --uninstall"
    print("This removes Fetchy and all your settings.")
    if input("Continue? [y/n] ").strip().lower() not in ("y", "yes"):
        return "Nothing was removed."
    installer.uninstall()
    sys.exit(0)


def main():
    config = load_config()
    message = ""

    while True:
        clear()
        print("\n=== Fetchy Settings ===")
        print(f"1. Change Art Side (Current: {str(config['ART_SIDE']).upper()})")
        print(f"2. Set Custom Art File (Current: {config['CUSTOM_ART'] or 'empty'})")
        print(f"3. Colors (Main: {config['COLOR']})")
        print("4. Edit Layout Display")
        print("5. Import fastfetch, neofetch or winfetch config")
        print("6. Uninstall Fetchy")
        print("7. Save and Exit")
        print("8. Quit without Saving")
        if message:
            print("\n" + message)
            message = ""

        choice = input("\nSelect (1-8): ").strip()

        if choice == "1":
            config["ART_SIDE"] = "RIGHT" if str(config["ART_SIDE"]).upper() == "LEFT" else "LEFT"
        elif choice == "2":
            clear()
            path = os.path.expanduser(input("Enter .txt path (or press Enter to clear): ").strip())
            if not path or os.path.isfile(path):
                config["CUSTOM_ART"] = path
            else:
                message = f"File not found: {path}"
        elif choice == "3":
            edit_colors(config)
        elif choice == "4":
            edit_layout(config)
        elif choice == "5":
            import_settings(config)
        elif choice == "6":
            message = uninstall()
        elif choice == "7":
            try:
                save_config(config)
            except OSError as error:
                message = f"Could not save settings: {error}"
                continue
            clear()
            print("Settings saved.")
            break
        elif choice == "8":
            clear()
            break
        else:
            message = "Pick a number from 1 to 8."


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        clear()
