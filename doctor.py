"""--doctor: checks everything the launcher needs, without playing anything.

The result is meant to be pasted into a public issue, so it leaves out names of TVs, addresses and the home folder.
"""
import os, platform, shutil, socket, subprocess, tempfile
import urllib.request
from pathlib import Path

import formats
import settings
import system
import ui
import update

VLC_APPS = Path("/Applications/VLC.app"), Path.home() / "Applications/VLC.app"


def short(path):
    """Return the path as text, with ~ for the home folder."""
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if text == home or text.startswith(home + "/") else text


def first_line(*command):
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        return (out.stdout.strip() or out.stderr.strip()).split("\n")[0]
    except (OSError, subprocess.TimeoutExpired):
        return ""


def run(cast):
    """Print the checks. cast is the main module. Returns how many of them failed."""
    failed = []

    def say(ok, what, detail=""):
        """ok is True, False, or None for something that is only good to know."""
        mark = ui.dim("–") if ok is None else ui.good("✓") if ok else ui.bad("✗")
        print(f"  {mark} {what:<12} {detail}".rstrip(), flush=True)
        if ok is False:
            failed.append(what)

    print(f"\n  Subtitles to Chromecast {update.VERSION}\n")
    say(None, "System", f"{platform.system()} {platform.mac_ver()[0] or platform.release()}, {platform.machine()}, "
                        f"Python {platform.python_version()}")
    cloned = (settings.FOLDER / ".git").exists()
    say(None, "Folder", short(settings.FOLDER) + ("" if cloned else " (not a git clone, so U can't update it)"))

    if cast.FFMPEG and cast.FFPROBE:
        version = first_line(cast.FFMPEG, "-version").removeprefix("ffmpeg version ").split(" ")[0]
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder, "å.srt"), Path(folder, "å.vtt")
            source.write_text("1\n00:00:01,000 --> 00:00:02,000\nå\n", encoding="utf-8")
            try:
                cast.convert(source, [([], out)])
                say(True, "ffmpeg", f"{version}, converts subtitles")
            except (cast.Problem, OSError) as e:
                say(False, "ffmpeg", f"{version}, but it can't convert subtitles: {e}")
    else:
        say(False, "ffmpeg", "missing. Run install.sh in this folder")

    try:
        settings.load()
        written = settings.FILE.exists()
        say(True, "Settings", settings.FILE.name + ("" if written else " can't be created here, so the defaults are used"))
    except ValueError as e:
        say(False, "Settings", f"{settings.FILE.name} {e}")
    videos = cast.find_videos(None)
    for folder in settings.folders:
        try:
            os.listdir(folder)
            count = sum(folder in v.parents for v in videos)
            say(True if count else None, "Videos", f"{count} in {short(folder)}")
        except OSError as e:
            say(False, "Videos", f"{short(folder)}: {e.strerror}")
    try:
        cast.CACHE.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(cast.CACHE).free
        say(True if free > 5e9 else None, "Disk", f"{free / 1e9:.0f} GB free, for copies of videos the TV can't read")
    except OSError as e:
        say(False, "Disk", f"can't write to {short(cast.CACHE)}: {e.strerror}")

    print(ui.dim("    Looking for Chromecasts, up to 12 seconds …"), flush=True)
    try:
        tvs = cast.find_tvs()
    except OSError as e:
        tvs = []
        say(False, "Network", f"can't search: {e.strerror or e}")
    for _, model, ip, port, _ in tvs:
        try:
            socket.create_connection((ip, port), timeout=5).close()
            say(True, "Chromecast", f"{model}, answers")
        except OSError as e:
            say(False, "Chromecast", f"{model}, found but doesn't answer: {e.strerror or e}")
    if not tvs:
        say(False, "Chromecast", "none with a screen found. Is it on, and on the same network?"
                                 + (" May Terminal find devices on the local network?" if system.MAC else ""))

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((tvs[0][2] if tvs else "192.0.2.1", 9))  # sends nothing, only picks the address to use
            ip = s.getsockname()[0]
        server = cast.serve_on(ip)
        try:
            with tempfile.NamedTemporaryFile() as f:
                f.write(b"test")
                f.flush()
                server.files = {"/test": (Path(f.name), "text/plain")}
                direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                ok = direct.open(f"http://{ip}:{server.server_address[1]}/test", timeout=5).read() == b"test"
        finally:
            server.shutdown()
            server.server_close()
        say(ok, "Web server", "works from this computer. A firewall can still keep the TV out")
    except OSError as e:
        say(False, "Web server", f"doesn't work: {e}")
    if system.MAC:
        state = first_line("/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate")
        say(None, "Firewall", "on. Allow incoming connections if macOS asks" if "enabled" in state else "off")
    else:
        try:
            on = "ENABLED=yes" in Path("/etc/ufw/ufw.conf").read_text(encoding="utf-8")
        except OSError:
            on = False
        say(None, "Firewall", "ufw is on. Let the TV through, see the README" if on else
            "ufw is off or not installed; there may be another")

    if system.MAC and any(app.exists() for app in VLC_APPS):
        try:
            # The third line is where the installer fills in the launcher.
            installed = update.EXTENSION.read_text(encoding="utf-8", errors="replace").split("\n")
            ours = (settings.FOLDER / "vlc/cast_with_subtitles.lua").read_text(encoding="utf-8").split("\n")
            here = str(update.LAUNCHER).replace("\\", "\\\\").replace('"', '\\"') in "\n".join(installed)
            same = [line for line in installed if not line.startswith("local LAUNCHER")] == \
                   [line for line in ours if not line.startswith("local LAUNCHER")]
            say(here and same, "VLC", "extension installed" if here and same else
                "the extension belongs to another folder. Run install.sh in this one" if not here else
                "the extension is from another version. Run install.sh, then restart VLC")
        except OSError:
            say(None, "VLC", "extension not installed. Run install.sh to add it")
    elif system.MAC:
        say(None, "VLC", "not installed, and not needed")
    leftovers = len(list(formats.COPIES.glob("*-*")))
    if leftovers:
        say(None, "Copies", f"{leftovers} temporary copies, in use or removed at the next start")
    converted = [p.stat().st_size for p in formats.KEPT.glob("*.mp4")]
    if converted:
        say(None, "Converted", f"{len(converted)} videos, {sum(converted) / 1e9:.1f} GB, kept until watched or for {formats.KEEP_DAYS} days")

    print(f"\n  {ui.bad('To fix: ') + ', '.join(failed) if failed else ui.good('Everything needed is in place')}\n")
    return len(failed)
