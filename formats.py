"""Checks whether the Chromecast can play a video, and makes the copies it needs: repackaged or converted to .mp4."""
import hashlib, json, os, shutil, subprocess, tempfile, time
from collections import namedtuple
from pathlib import Path

import system

COPIES = system.CACHE / "repackaged"  # removed after playing
KEPT = system.CACHE / "converted"  # took a while to make, so they stay until the video has been watched
KEEP_DAYS = 30
NO, MAYBE, YES = 0, 1, 2
SOUND = ("aac", "mp3", "opus", "flac")
NAMES = {"ac3": "Dolby Digital", "eac3": "Dolby Digital Plus", "dts": "DTS", "truehd": "Dolby TrueHD", "alac": "Apple Lossless",
         "h264": "H.264", "hevc": "HEVC", "vp9": "VP9", "av1": "AV1", "mpeg2video": "MPEG-2", "mpeg4": "MPEG-4"}
# Every Chromecast plays H.264. These play more: https://developers.google.com/cast/docs/media
MODELS = {"Chromecast Ultra": ("hevc", "vp9"), "Google TV Streamer": ("hevc", "vp9", "av1", "4K H.264")}

# What the video has and how it fits the TV. picture and sound are ffprobe's streams, with sound None if there is none.
# The next two are YES, MAYBE or NO. about says what may not fit. direct means that the file can be sent as it is.
Check = namedtuple("Check", "picture sound picture_fits sound_fits about direct length")


class Unplayable(Exception):
    """This video can't be played; the message says why."""


def check(video, ffprobe, model=""):
    """Find out whether a Chromecast of this model can play the video. Raises Unplayable if it isn't a video."""
    done = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
                          capture_output=True)
    found = json.loads(done.stdout or b"{}")
    streams = found.get("streams", [])
    pictures = [s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
    sounds = [s for s in streams if s.get("codec_type") == "audio"]
    if done.returncode or not pictures:
        raise Unplayable(f"{video.name} can't be read as a video.")
    about = []

    picture, more = pictures[0], MODELS.get(model, ())
    codec, pixels = picture.get("codec_name", "unknown"), picture.get("pix_fmt", "")
    name = NAMES.get(codec, codec)
    if codec == "h264" and picture.get("width", 0) * picture.get("height", 0) > 1920 * 1088:
        codec = name = "4K H.264"
    if codec in ("h264", "4K H.264") and pixels not in ("yuv420p", "yuvj420p"):
        picture_fits, name = NO, f"H.264 ({pixels})"
    elif codec in ("hevc", "vp9", "av1") and pixels not in ("yuv420p", "yuvj420p", "yuv420p10le"):
        picture_fits, name = NO, f"{name} ({pixels})"
    elif codec == "h264" or codec in more:
        picture_fits = YES
    else:
        picture_fits = MAYBE if codec in ("4K H.264", "hevc", "vp9", "av1") else NO
    if picture_fits != YES:
        about.append(f"{name} picture")

    # Take the main sound, or another one in the same language that isn't commentary.
    sounds.sort(key=lambda s: not s.get("disposition", {}).get("default"))
    sound = next((s for s in sounds if s.get("codec_name") in SOUND and (s is sounds[0] or (
        s.get("tags", {}).get("language") == sounds[0].get("tags", {}).get("language")
        and "comment" not in s.get("tags", {}).get("title", "").lower()))), None)
    sound_fits = YES
    if sounds and not sound:
        sound = sounds[0]
        codec = sound.get("codec_name", "unknown")
        # Some TVs and receivers take Dolby Digital as it is.
        sound_fits = MAYBE if codec in ("ac3", "eac3") else NO
        about.append(f"{NAMES.get(codec, codec)} sound")

    direct = video.suffix.lower() != ".mkv" and (not sounds or sound is sounds[0])
    try:
        length = float(found.get("format", {}).get("duration", 0))
    except ValueError:
        length = 0
    return Check(picture, sound, picture_fits, sound_fits, " and ".join(about), direct, length)


def is_hdr(picture):
    return picture.get("color_transfer") in ("smpte2084", "arib-std-b67")


def kept(video, picture, sound):
    """Return where a converted copy of this video is kept. It may not be there yet."""
    about = video.stat()
    key = hashlib.sha256(f"{video.resolve()}|{about.st_size}|{about.st_mtime_ns}".encode()).hexdigest()[:24]
    return KEPT / f"{key}-{'picture' * picture}{'sound' * sound}.mp4"


def has_encoder(ffmpeg, name):
    done = subprocess.run([ffmpeg, "-v", "error", "-encoders"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    return f" {name} " in done.stdout


class Copy:
    """An .mp4 in the making. Converts the picture or the sound if asked to, and copies the rest unchanged.

    It is temporary and removed again by remove(), unless keep() has moved it.
    """

    def __init__(self, video, ffmpeg, check, picture=False, sound=False):
        self.length, self.began = check.length, time.time()
        # Up to full HD, at a rate that looks good: 8 Mbit/s for full HD, and less for smaller pictures.
        pixels = min(check.picture.get("width", 1920) * check.picture.get("height", 1080), 1920 * 1080)
        rate = max(int(8_000_000 * pixels / (1920 * 1080)), 2_000_000)
        size = check.length * (rate + 200_000) / 8 if picture else video.stat().st_size * 1.02
        clean_up()
        COPIES.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(COPIES).free < size + 500_000_000:
            raise Unplayable(f"{video.name} needs a copy of about {size / 1e9:.1f} GB, and the disk is too full.")

        tracks = [x for s in (check.picture, check.sound) if s for x in ("-map", f"0:{s['index']}")]
        if picture:
            look = ("yadif=deint=interlaced,scale=w='trunc(iw*sar/2)*2':h=ih,"
                    "scale=w='min(1920,iw)':h='min(1080,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1")
            # The Mac's own encoder is several times faster than libx264.
            encoder = ["h264_videotoolbox", "-allow_sw", "1", "-b:v", str(rate)] \
                if system.MAC and has_encoder(ffmpeg, "h264_videotoolbox") else ["libx264", "-preset", "veryfast", "-crf", "20"]
            how = ["-vf", look, "-c:v", *encoder, "-pix_fmt", "yuv420p", "-profile:v", "high"]
        else:
            how = ["-c:v", "copy", *(["-tag:v", "hvc1"] if check.picture["codec_name"] == "hevc" else [])]
        how += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"] if sound else ["-c:a", "copy"]

        # The process number in the name tells which launcher uses it.
        self.folder = Path(tempfile.mkdtemp(prefix=f"{os.getpid()}-", dir=COPIES))
        self.path, self.progress = self.folder / "video.mp4", self.folder / "progress.txt"
        self.log = (self.folder / "log.txt").open("w+", encoding="utf-8", errors="replace")
        self.process = subprocess.Popen(
            [ffmpeg, "-v", "error", "-nostdin", "-y", "-progress", str(self.progress), "-i", str(video), *tracks, *how,
             "-strict", "-2", "-map_chapters", "-1", "-movflags", "+faststart", str(self.path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.log)

    def done(self):
        """Return how much is done, from 0 to 1, or None when it is ready. Raises Unplayable if it failed."""
        code = self.process.poll()
        if code is None:
            try:
                times = [x[12:] for x in self.progress.read_text(encoding="utf-8").splitlines() if x.startswith("out_time_us=")]
                return min(max(int(times[-1]) / 1e6 / self.length, 0), 1)
            except (OSError, ValueError, IndexError, ZeroDivisionError):
                return 0  # nothing to go by yet
        if code:
            self.log.seek(0)
            lines = self.log.read().strip().splitlines()
            raise Unplayable(f"Making the copy failed: {lines[-1] if lines else f'ffmpeg ended with {code}'}")
        return None

    def keep(self, path):
        """Move the finished copy to where it is kept."""
        path.parent.mkdir(parents=True, exist_ok=True)
        os.replace(self.path, path)
        self.remove()

    def remove(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self.log.close()
        shutil.rmtree(self.folder, ignore_errors=True)


def clean_up():
    """Remove copies left behind by launchers that are no longer running, and converted ones not used for a month."""
    for folder in COPIES.glob("*-*"):
        try:
            os.kill(int(folder.name.split("-")[0]), 0)
        except ProcessLookupError:
            shutil.rmtree(folder, ignore_errors=True)
        except (ValueError, OSError):
            pass  # not ours to judge
    for path in KEPT.glob("*.mp4"):
        try:
            if time.time() - path.stat().st_mtime > KEEP_DAYS * 86400:
                path.unlink()
        except OSError:
            pass  # in use or already gone
