"""Repackages .mkv videos as .mp4, which the Chromecast can play. Picture and sound are copied, not re-encoded."""
import json, os, shutil, subprocess, tempfile
from pathlib import Path

import system

COPIES = system.CACHE / "repackaged"
SOUND = {"aac": "AAC", "mp3": "MP3", "opus": "Opus", "flac": "FLAC"}
OTHER = {"ac3": "Dolby Digital (AC-3)", "eac3": "Dolby Digital Plus (E-AC-3)", "dts": "DTS", "truehd": "Dolby TrueHD"}


class Unplayable(Exception):
    """The Chromecast can't play this video; the message says why."""


def streams(video, ffprobe):
    """Return (picture, sound) to copy, with sound None if there is none. Raises Unplayable."""
    done = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-of", "json", str(video)], capture_output=True)
    found = json.loads(done.stdout or b"{}").get("streams", [])
    pictures = [s for s in found if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
    sounds = [s for s in found if s.get("codec_type") == "audio"]
    if done.returncode or not pictures:
        raise Unplayable(f"{video.name} can't be read as a video.")
    picture = pictures[0]
    codec = picture.get("codec_name", "unknown")
    if codec not in ("h264", "hevc", "vp9", "av1"):
        raise Unplayable(f"The Chromecast can't play the picture in {video.name} ({codec}).")
    if codec == "h264" and "10" in picture.get("pix_fmt", ""):
        raise Unplayable(f"The Chromecast can't play the picture in {video.name} (10-bit H.264).")
    # Take the main sound, or another one in the same language that isn't commentary.
    sounds.sort(key=lambda s: not s.get("disposition", {}).get("default"))
    sound = next((s for s in sounds if s.get("codec_name") in SOUND and (s is sounds[0] or (
        s.get("tags", {}).get("language") == sounds[0].get("tags", {}).get("language")
        and "comment" not in s.get("tags", {}).get("title", "").lower()))), None)
    if sounds and not sound:
        name = sounds[0].get("codec_name", "unknown")
        raise Unplayable(f"The Chromecast can't play the sound in {video.name}: {OTHER.get(name, name)}. "
                         f"It needs {', '.join(SOUND.values())}.")
    return picture, sound


class Copy:
    """A temporary .mp4 in the making. It is removed again by remove()."""

    def __init__(self, video, ffmpeg, picture, sound):
        self.size = video.stat().st_size
        clean_up()
        COPIES.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(COPIES).free < self.size * 1.02 + 500_000_000:
            raise Unplayable(f"{video.name} needs a temporary copy of {self.size / 1e9:.1f} GB, and the disk is too full.")
        # The process number in the name tells which launcher uses it.
        self.folder = Path(tempfile.mkdtemp(prefix=f"{os.getpid()}-", dir=COPIES))
        self.path = self.folder / "video.mp4"
        self.log = (self.folder / "log.txt").open("w+", encoding="utf-8", errors="replace")
        tracks = [x for s in (picture, sound) if s for x in ("-map", f"0:{s['index']}")]
        tag = ["-tag:v", "hvc1"] if picture["codec_name"] == "hevc" else []
        self.process = subprocess.Popen(
            [ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(video), *tracks, "-c", "copy", *tag, "-strict", "-2",
             "-map_chapters", "-1", "-movflags", "+faststart", str(self.path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.log)

    def done(self):
        """Return how much is done, from 0 to 1, or None when it is ready. Raises Unplayable if it failed."""
        code = self.process.poll()
        if code is None:
            return min(self.path.stat().st_size / max(self.size, 1), 1) if self.path.exists() else 0
        if code:
            self.log.seek(0)
            lines = self.log.read().strip().splitlines()
            raise Unplayable(f"Repackaging failed: {lines[-1] if lines else f'ffmpeg ended with {code}'}")
        return None

    def remove(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self.log.close()
        shutil.rmtree(self.folder, ignore_errors=True)


def clean_up():
    """Remove copies left behind by launchers that are no longer running, such as after a power cut."""
    for folder in COPIES.glob("*-*"):
        try:
            os.kill(int(folder.name.split("-")[0]), 0)
        except ProcessLookupError:
            shutil.rmtree(folder, ignore_errors=True)
        except (ValueError, OSError):
            pass  # not ours to judge
