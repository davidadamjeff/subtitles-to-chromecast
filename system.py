"""What differs between the Mac and Linux."""
import os, shutil, subprocess, sys
from pathlib import Path

MAC = sys.platform == "darwin"
NAME = "subtitles-to-chromecast"


def folder(variable, default):
    """Return a folder from the XDG settings on Linux. Relative paths there are to be ignored."""
    path = os.environ.get(variable, "")
    return (Path(path) if path.startswith("/") else Path.home() / default) / NAME


CACHE = Path.home() / "Library/Caches" / NAME if MAC else folder("XDG_CACHE_HOME", ".cache")
DATA = Path.home() / "Library/Application Support" / NAME if MAC else folder("XDG_DATA_HOME", ".local/share")
LAUNCHER = "Cast with subtitles.command" if MAC else "cast-with-subtitles"
FIREWALL = "" if MAC else " If this computer has a firewall, it may be blocking the TV; see the README."


def open_url(url):
    """Open a page in the browser, without waiting for it. Returns False if there is no way to."""
    command = "/usr/bin/open" if MAC else shutil.which("xdg-open")
    if command:
        subprocess.Popen([command, url], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    return bool(command)


def downloads():
    """Return the Downloads folder, which has a translated name on many Linux systems."""
    if not MAC and shutil.which("xdg-user-dir"):
        path = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True).stdout.strip()
        if path.startswith("/"):
            return Path(path)
    return Path.home() / "Downloads"
