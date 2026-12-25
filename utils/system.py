import os
import subprocess
import sys

import psutil
from utils.logger import log_info, log_warning

def system_check():
    try:
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        cpu_percent = psutil.cpu_percent(interval=1)

        log_info(f"CPU Usage: {cpu_percent}%")
        log_info(f"RAM Available: {ram.available // (1024*1024)} MB")
        log_info(f"Disk Free: {disk.free // (1024*1024*1024)} GB")

        if ram.available < 200*1024*1024:
            log_warning("Low RAM available. Downloads might fail.")
        if disk.free < 1*1024*1024*1024:
            log_warning("Low disk space available.")
    except Exception as e:
        log_warning(f"System check failed: {e}")


def hidden_subprocess_kwargs(background: bool = False) -> dict:
    """Return subprocess keyword arguments that stop a console window from opening on Windows.

    @param background: Also let other programs go first. Programs started by the new one inherit this.
    """
    if sys.platform == "win32":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        if background:
            flags |= getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0x00004000)
        return {"creationflags": flags}
    return {}


def show_in_folder(path: str):
    """Open the file manager with a file selected, or on Linux just its folder.

    @param path: The file to show.
    """
    path = os.path.abspath(path)
    if sys.platform == "win32":
        # Explorer reads the rest of the line itself, so the quotes have to go around the path only
        command = f'explorer /select,"{path}"'
    elif sys.platform == "darwin":
        command = ["open", "-R", path]
    else:
        command = ["xdg-open", os.path.dirname(path)]
    subprocess.Popen(command, **hidden_subprocess_kwargs())
