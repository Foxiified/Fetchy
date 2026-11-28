import os
import time

import fetchy
import sysinfo


def clear():
    os.system("cls" if os.name == "nt" else "clear")


fake_os = input("Enter simulated OS name: ")
time.sleep(0.1)
print(f"Successfully changed sysinfo.get_os to {fake_os}")
time.sleep(0.1)
print("Launching fetchy")
time.sleep(1)
clear()

sysinfo.get_os = lambda: fake_os
fetchy.main()
