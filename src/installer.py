#!/usr/bin/env python3
import argparse
import itertools
import os
import shlex
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path

BASE_URL = "https://raw.githubusercontent.com/Foxiified/Fetchy/main/src"
FILES = ["fetchy.py", "sysinfo.py", "logos.py", "settings.py", "importer.py", "installer.py"]
COMMANDS = {"fetchy": "fetchy.py", "fetchy-settings": "settings.py"}
FRAMES = "|/-\\"
if (sys.stdout.encoding or "").lower().startswith("utf"):
    FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class Spinner:
    def __init__(self, text):
        self.text = text
        self.running = False

    def __enter__(self):
        if sys.stdout.isatty():
            self.running = True
            self.thread = threading.Thread(target=self.spin, daemon=True)
            self.thread.start()
        else:
            print(self.text + "...")
        return self

    def spin(self):
        for frame in itertools.cycle(FRAMES):
            if not self.running:
                return
            print(f"\r{frame} {self.text}", end="", flush=True)
            time.sleep(0.08)

    def __exit__(self, error_type, error, trace):
        if self.running:
            self.running = False
            self.thread.join()
            print(f"\r{'x' if error_type else '+'} {self.text}")
        return False


def folders():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "fetchy"
        return base, base / "bin"
    if os.geteuid() == 0:
        return Path("/usr/local/share/fetchy"), Path("/usr/local/bin")
    return Path.home() / ".local" / "share" / "fetchy", Path.home() / ".local" / "bin"


def download(name):
    request = urllib.request.Request(f"{BASE_URL}/{name}", headers={"User-Agent": "fetchy-installer"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read()
    except OSError as error:
        raise SystemExit(f"\nCould not download {name}: {error}")
    try:
        compile(data, name, "exec")
    except (SyntaxError, ValueError):
        raise SystemExit(f"\n{name} is not a valid Python file")
    return data


def make_command(path, target):
    if path.is_symlink():
        path.unlink()
    if os.name == "nt":
        path.with_suffix(".cmd").write_text(f'@echo off\r\n"{sys.executable}" "{target}" %*\r\n')
    else:
        path.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(target))} "$@"\n')
        path.chmod(0o755)


def add_to_path(folder):
    import winreg

    changed = False
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        paths = [p for p in current.split(";") if p]
        if str(folder) not in paths:
            winreg.SetValueEx(key, "Path", 0, kind, ";".join(paths + [str(folder)]))
            changed = True

    try:
        import ctypes
        ctypes.windll.user32.SendMessageTimeoutW(
            0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, ctypes.byref(ctypes.c_ulong())
        )
    except Exception:
        pass
    return changed


def ask(question, automatic):
    if automatic or not sys.stdin.isatty():
        return True
    while True:
        answer = input(f"{question} [y/n] ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def install(automatic):
    if not ask("Do you want to install Fetchy?", automatic):
        print("Okay, nothing was installed.")
        return

    install_dir, bin_dir = folders()

    with Spinner("Downloading files"):
        files = {name: download(name) for name in FILES}

    with Spinner("Installing global commands"):
        install_dir.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (install_dir / name).write_bytes(data)
        bin_dir.mkdir(parents=True, exist_ok=True)
        for command, script in COMMANDS.items():
            make_command(bin_dir / command, install_dir / script)
        path_changed = os.name == "nt" and add_to_path(bin_dir)

    sys.path.insert(0, str(install_dir))
    import importer

    for tool in importer.READERS:
        path = importer.find_config(tool)
        if path and ask(f"Found a {tool} config. Import it?", automatic):
            importer.import_config(tool, path)

    print("\nDone. Run fetchy to try it, or fetchy-settings to change things.")
    if path_changed:
        print("Restart your terminal so the new PATH works.")
    elif os.name != "nt" and str(bin_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f'{bin_dir} is not on your PATH. Add this to your shell config:\n  export PATH="{bin_dir}:$PATH"')


def sudo_user():
    name = os.environ.get("SUDO_USER")
    if name and os.name != "nt" and os.geteuid() == 0:
        import pwd
        try:
            return pwd.getpwnam(name)
        except KeyError:
            pass
    return None


def config_folder():
    user = sudo_user()
    home = Path(user.pw_dir) if user else Path.home()
    return home / ".config" / "fetchy"


def uninstall():
    install_dir, bin_dir = folders()
    with Spinner("Removing Fetchy"):
        for command in COMMANDS:
            for path in (bin_dir / command, bin_dir / (command + ".cmd")):
                if path.exists():
                    path.unlink()
        shutil.rmtree(install_dir, ignore_errors=True)
        shutil.rmtree(config_folder(), ignore_errors=True)
    print("Fetchy is gone, including your settings and custom art.")


def main():
    parser = argparse.ArgumentParser(description="Install Fetchy")
    parser.add_argument("--uninstall", action="store_true", help="remove Fetchy")
    parser.add_argument("-y", "--yes", action="store_true", help="answer yes to every question")
    args = parser.parse_args()

    try:
        if args.uninstall:
            uninstall()
        else:
            install(args.yes)
    except PermissionError as error:
        sys.exit(f"Permission denied: {error.filename}. Try again with sudo.")
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")


if __name__ == "__main__":
    main()
