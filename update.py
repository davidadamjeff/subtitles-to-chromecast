"""Version number, and updating from the GitHub repository when the user asks for it."""
import os, re, shutil, subprocess
from pathlib import Path

import system

VERSION = "v1.19"
REPO = "github.com/davidadamjeff/subtitles-to-chromecast"
FOLDER = Path(__file__).resolve().parent
LAUNCHER = FOLDER / system.LAUNCHER
EXTENSION = Path.home() / "Library/Application Support/org.videolan.vlc/lua/extensions/cast_with_subtitles.lua"


class Restart(Exception):
    """An update was installed and the program should start again."""


class Failed(Exception):
    """The update couldn't be checked or installed; the message says why."""


def git(*args, error):
    try:
        done = subprocess.run(["git", "-C", str(FOLDER), *args], capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        raise Failed(error)
    if done.returncode:
        raise Failed(error)
    return done.stdout.strip()


def check():
    """Return the version on GitHub if it is newer than this copy, otherwise None."""
    if not (FOLDER / ".git").exists() or not shutil.which("git"):
        raise Failed(f"This copy can't update itself. Get the latest version from {REPO}.")
    if git("branch", "--show-current", error="Couldn't read this folder's git branch.") != "main":
        raise Failed("This copy isn't on the main branch, so it was left alone.")
    git("fetch", "--quiet", "origin", "main", error=f"Couldn't reach {REPO}. Check the network and your access to it.")
    if git("rev-list", "--count", "HEAD..FETCH_HEAD", error="Couldn't compare the versions.") == "0":
        return None
    remote = git("show", "FETCH_HEAD:update.py", error="Couldn't read the new version.")
    found = re.search(r'^VERSION = "([^"]+)"', remote, re.M)
    return found[1] if found else "A new version"


def news():
    """Return what has changed since this copy, from the changelog that check() fetched."""
    text = git("show", "FETCH_HEAD:CHANGELOG.md", error="Couldn't read what's new.")
    return since(text, VERSION)


def since(changelog, version):
    """Return the changes in the versions after this one, as lines for the screen."""
    lines = []
    for line in changelog.split("\n"):
        if line.startswith("## "):
            if line.split()[1] == version:
                break
            lines.append(line[3:])
        elif lines and line.startswith("- "):
            lines.append(f"· {line[2:]}")
    return "\n".join(lines[:14] + [f"… and more, on {REPO}"] if len(lines) > 14 else lines)


def install():
    """Move this copy to what check() fetched, without ever overwriting local changes."""
    git("merge", "--ff-only", "--quiet", "FETCH_HEAD",
        error="Couldn't update, because files in this folder have been changed. Nothing was touched.")
    # Refresh the VLC extension too, but only if the installed one belongs to this folder.
    if EXTENSION.exists() and str(LAUNCHER) in EXTENSION.read_text(encoding="utf-8", errors="replace"):
        subprocess.run([str(FOLDER / "install.sh")], capture_output=True, stdin=subprocess.DEVNULL)


def offer(app):
    """Check for a new version and let the user install it."""
    try:
        new = app.wait("Checking for updates …", check)
        if not new:
            app.notice(f"You have the latest version, {VERSION}.")
            return
        title = f"{new} is available" if new != VERSION else "There are new changes"
        options = [("Update and restart", f"you have {VERSION}"), ("What's new", ""), ("Not now", "")]
        while (picked := app.menu(title, options, 0, update=False)) == 1:
            app.notice(news() or "The changelog says nothing about it.")
        if picked != 0:
            return
        app.wait("Updating …", install)
    except Failed as e:
        app.notice(e, ok=False)
        return
    raise Restart
