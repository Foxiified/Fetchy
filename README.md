# Fetchy

![Fetchy](IMG_9805.jpeg)

A lightweight, Python-based system fetch tool. Fetchy comes packed with built-in ASCII logos for Linux distros, Windows, and macOS, plus an interactive settings menu so you don't have to edit config files by hand. 

Already have a setup you love? Fetchy includes a config importer for Fastfetch, Neofetch, and Winfetch to make switching easy.

## How to Run It

### Windows Prebuilt Executables
If you're on Windows, there are two ways to grab Fetchy depending on what you need:
*   **`fetchy-installer.exe` (Full Install):** Adds `fetchy` and `fetchy-settings` to your system PATH so you can use them in any terminal window.
*   **`reviewer-exe-temp.exe` (Test Drive):** Opens a temporary terminal session so you can try Fetchy out without actually installing anything or touching your system's PATH.

### From Source
Want to run the raw Python scripts? Just head into the `src/` directory (requires Python 3). 

You can also install `fetchy` and `fetchy-settings` globally straight from the source code on Windows, Linux, or macOS. To wipe the global commands and your saved config later, just run the provided uninstall script.

## Commands
Once installed (or running in the temporary terminal), you only need to know two commands:
*   `fetchy` — Prints your system info and logo to the terminal.
*   `fetchy-settings` — Opens the interactive UI to tweak your setup.

## Customization
We built `fetchy-settings` so you can customize everything without ever opening a JSON file. Settings are saved automatically to `~/.config/fetchy/config.json`.

*   **Art Placement:** Swap the logo between the left and right sides.
*   **Custom Art:** Point Fetchy to any `.txt` file to load your own custom ASCII art.
*   **Total Color Control:** Change the colors of the title, `@` symbol, labels, values, and the logo itself. We support standard color names (like `blue` or `bright_cyan`), 0-255 ANSI numbers, exact hex codes (`#ff8800`), distro theme colors, and `c1-c9` logo references.
*   **Layout Editor:** Add, remove, or reorder your fetch lines using variables like `{OS}`, `{Host}`, `{Kernel}`, `{Uptime}`, `{Packages}`, `{CPU}`, `{Memory}`, `{Battery}`, `{Local IP}`, and plenty more.
*   **Config Importer:** Bring over your layout, colors, and custom art from your old Fastfetch, Neofetch, or Winfetch setups. (Very buggy and unstable should work on linux tho)

---
*Note on AI usage: I used GitHub Copilot's inline predictions for some line completions while writing this, and leaned on CommandCode to help debug a few issues when I got stuck and used Copilot cuz i was to lazy to commit.*
