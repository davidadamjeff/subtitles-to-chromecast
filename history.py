"""Remembers how far each video was watched, in a small file on this computer."""
import json, time
from pathlib import Path

import system

FILE = system.DATA / "positions.json"
KEEP = 500  # videos


def key(video):
    """Identify a video by name and size, so it is still recognised after being moved to another folder."""
    return f"{video.name}|{video.stat().st_size}"


def read():
    try:
        entries = json.loads(FILE.read_text(encoding="utf-8"))
        return entries if isinstance(entries, dict) else {}
    except (OSError, ValueError):
        return {}


def write(entries):
    latest = sorted(entries.items(), key=lambda e: e[1].get("when", 0))[-KEEP:]
    FILE.parent.mkdir(parents=True, exist_ok=True)
    part = FILE.with_suffix(".part")
    part.write_text(json.dumps(dict(latest), indent=1, ensure_ascii=False), encoding="utf-8")
    part.replace(FILE)


def get(video):
    """Return {"position": seconds, "subtitle": name} for a video that was started but not finished, or None."""
    entry = read().get(key(video))
    return entry if isinstance(entry, dict) and entry.get("position") else None


def last(videos):
    """Return (video, its entry) for the one watched last that isn't finished and still exists, or None."""
    for name, entry in sorted(read().items(), key=lambda e: e[1].get("when", 0), reverse=True):
        # It may have been moved since, so also look among the given videos.
        for video in [Path(entry.get("path", "")), *videos]:
            if name.startswith(video.name + "|") and video.is_file() and key(video) == name and entry.get("position"):
                return video, entry
    return None


def save(video, position, duration, subtitle):
    """Remember the position. The first minute and the last 5% don't count as being in the middle."""
    if position < 60:
        return
    if duration and position > duration - max(60, duration * 0.05):
        forget(video)
        return
    entries = read()
    entries[key(video)] = {"position": round(position), "subtitle": subtitle, "when": round(time.time()),
                           "path": str(video)}
    write(entries)


def forget(video):
    entries = read()
    if entries.pop(key(video), None):
        write(entries)
