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

CONFIG_FILE = Path.home() / ".config" / "fetchy" / "config.json"
COLORS = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
VARIABLES = ["OS", "Host", "Kernel", "Uptime", "Packages", "Shell", "Terminal", "CPU", "Memory", "Disk", "Local IP"]
DEFAULT_LAYOUT = [f"{v}: {{{v}}}" for v in VARIABLES]


def clear():
    os.system("cls" if os.name == "nt" else "clear")


def default_config():
    return {
        "ART_SIDE": "LEFT",
        "CUSTOM_ART": "",
        "COLOR": "blue",
        "LOGO_OVERRIDE": "",
        "layout": list(DEFAULT_LAYOUT),
    }


def save_config(config):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=4)


def load_config():
    config = default_config()
    if not CONFIG_FILE.exists():
        try:
            save_config(config)
        except OSError:
            pass
        return config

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

    if not isinstance(config["layout"], list) or not config["layout"]:
        config["layout"] = list(DEFAULT_LAYOUT)
    config["layout"] = [str(line) for line in config["layout"]]
    return config


def bad_variables(line):
    return [name for name in re.findall(r"\{([^{}]*)\}", line) if name not in VARIABLES]


def variable_list():
    return " ".join("{" + name + "}" for name in VARIABLES)


def put(screen, y, x, text, style=0):
    try:
        screen.addstr(y, x, text[:screen.getmaxyx()[1] - x - 1], style)
    except curses.error:
        pass


def edit_screen(screen, original):
    curses.raw()
    lines = list(original) or [""]
    unsaved_from = list(lines)
    saved = None
    row = col = top = left = 0
    message = ""
    exit_warned = False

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
        already_warned, exit_warned = exit_warned, False
        text = lines[row]

        if key in ("\x18", "\x03"):
            if lines == unsaved_from or already_warned:
                return saved
            message = "Unsaved changes. Press ^X again to discard, or ^O to save."
            exit_warned = True

        elif key == "\x0f":
            bad_row = next((i for i, line in enumerate(lines) if bad_variables(line)), None)
            cleaned = [line.strip() for line in lines if line.strip()]
            if bad_row is not None:
                row, col = bad_row, len(lines[bad_row])
                message = "Line %d has an unknown variable: {%s}" % (bad_row + 1, bad_variables(lines[bad_row])[0])
            elif not cleaned:
                message = "The layout needs at least one line."
            else:
                saved = cleaned
                lines = list(cleaned)
                unsaved_from = list(cleaned)
                row = min(row, len(lines) - 1)
                message = "Saved."

        elif key == curses.KEY_UP and row > 0:
            row -= 1
        elif key == curses.KEY_DOWN and row < len(lines) - 1:
            row += 1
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


def edit_plain(config):
    layout = list(config["layout"])
    message = ""

    while True:
        clear()
        print("Variables: " + variable_list() + "\n")
        for number, line in enumerate(layout, 1):
            print(f"{number:>2} | {line}")
        print("\nNumber + new text replaces a line, just a number deletes it,")
        print("+ text adds a line. Press Enter when you're done.")
        if message:
            print("\n" + message)
            message = ""

        command = input("> ").strip()
        if not command:
            break

        if command.startswith("+"):
            number, text = len(layout) + 1, command[1:].strip()
        else:
            first, _, text = command.partition(" ")
            if not (first.isdigit() and 1 <= int(first) <= len(layout)):
                message = "Start with a line number or +"
                continue
            number, text = int(first), text.strip()

        bad = bad_variables(text)
        if bad:
            message = "Unknown variable: " + ", ".join("{" + name + "}" for name in bad)
        elif number > len(layout):
            if text:
                layout.append(text)
        elif text:
            layout[number - 1] = text
        elif len(layout) > 1:
            del layout[number - 1]
        else:
            message = "The layout needs at least one line."

    config["layout"] = layout


def edit_layout(config):
    if curses and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            layout = curses.wrapper(edit_screen, config["layout"])
        except curses.error:
            pass
        else:
            if layout:
                config["layout"] = layout
            return
    edit_plain(config)


def main():
    config = load_config()
    message = ""

    while True:
        clear()
        print("\n=== Fetchy Settings ===")
        print(f"1. Change Art Side (Current: {str(config['ART_SIDE']).upper()})")
        print(f"2. Set Custom Art File (Current: {config['CUSTOM_ART'] or 'empty'})")
        print(f"3. Change Text Color (Current: {config['COLOR']})")
        print("4. Edit Layout Display")
        print("5. Save and Exit")
        print("6. Quit without Saving")
        if message:
            print("\n" + message)
            message = ""

        choice = input("\nSelect (1-6): ").strip()

        if choice == "1":
            current = str(config["ART_SIDE"]).upper()
            config["ART_SIDE"] = "RIGHT" if current == "LEFT" else "LEFT"
        elif choice == "2":
            clear()
            path = os.path.expanduser(input("Enter .txt path (or press Enter to clear): ").strip())
            if not path or os.path.isfile(path):
                config["CUSTOM_ART"] = path
            else:
                message = f"File not found: {path}"
        elif choice == "3":
            clear()
            print("Colors: " + ", ".join(COLORS))
            color = input("Enter color: ").strip().lower()
            if color in COLORS:
                config["COLOR"] = color
            elif color:
                message = f"Unknown color: {color}"
        elif choice == "4":
            edit_layout(config)
        elif choice == "5":
            try:
                save_config(config)
            except OSError as error:
                message = f"Could not save settings: {error}"
                continue
            clear()
            print("Settings saved successfully!")
            break
        elif choice == "6":
            clear()
            break
        else:
            message = "Pick a number from 1 to 6."


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        clear()
        sys.exit(0)
