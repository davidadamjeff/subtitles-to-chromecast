"""The real launcher with a pretend TV, for the tests. Arguments: a folder to work in, then the launcher's own.

The folder gets everything the launcher writes, plus tv.log, which says what the TV was asked to do.
FAKE_TV changes how the TV behaves: slow, lost, other, or picky, which refuses everything but converted videos.
"""
import faulthandler, fcntl, os, sys, termios, threading, time, types, urllib.error, urllib.request
from pathlib import Path

work = Path(sys.argv[1]).resolve()
sys.argv = ["launcher", *sys.argv[2:]]
fcntl.ioctl(0, termios.TIOCSCTTY, 0)  # so that closing the window is noticed
faulthandler.dump_traceback_later(25, file=open(work / "stuck.txt", "w"))  # shows where, if a test waits in vain
os.environ.update(HOME=str(work / "home"), XDG_CACHE_HOME=str(work / "home/cache"), XDG_DATA_HOME=str(work / "home/data"))
os.environ.pop("TERM_PROGRAM", None)  # no AppleScript from the tests
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cast_with_subtitles as launcher

launcher.settings.FOLDER = work / "videos"
launcher.settings.FILE = work / "videos/settings.txt"
launcher.video_in_vlc = lambda: None
launcher.find_tvs = lambda *_: [("Test TV", "Pretend", "127.0.0.1", 8009, "1")]
MODE, RECEIVER = os.environ.get("FAKE_TV", ""), launcher.pychromecast.APP_MEDIA_RECEIVER


def log(*words):
    with open(work / "tv.log", "a", encoding="utf-8") as f:
        print(*words, file=f)


def status_of(url):
    try:
        return urllib.request.urlopen(url, timeout=5).status
    except urllib.error.HTTPError as e:
        return e.code


class Media:
    def __init__(self, tv):
        self.tv, self.urls, self.url, self.at, self.since, self.on = tv, [], None, 0, None, []
        if MODE == "other":
            tv.app_id, self.url = RECEIVER, "http://192.0.2.9/someone-elses.mp4"

    @property
    def status(self):
        now = self.at + time.time() - self.since if self.since else 0
        return types.SimpleNamespace(
            content_id=self.url, player_state="PLAYING" if self.since else "IDLE", idle_reason=None, duration=6000,
            current_time=now, adjusted_current_time=now, last_updated=int(now), current_subtitle_tracks=self.on)

    def register_status_listener(self, listener):
        self.listener = listener

    def play_media(self, url, kind, current_time=0, media_info=None, **_):
        log("asked to play")
        if MODE == "other":
            time.sleep(60)  # never gets as far as reporting our video
        if MODE == "slow":
            opened = threading.Event()
            threading.Timer(3, lambda: (setattr(self.tv, "app_id", RECEIVER), log("player open"), opened.set())).start()
            opened.wait()
        self.tv.app_id = RECEIVER
        if MODE == "picky" and not list(launcher.formats.KEPT.glob("*.mp4")):
            log("refused")
            return self.listener.load_media_failed(1, 104)
        self.urls.append(url)
        self.url, self.at, self.since = url, current_time, time.time()
        tracks = media_info["tracks"]
        log("plays from", round(current_time), "videos", *map(status_of, self.urls),
            "subtitles", *(status_of(t["trackContentId"]) for t in tracks))

    def seek(self, position):
        log("seek", round(position))
        self.at, self.since = position, time.time()

    def enable_subtitle(self, number):
        log("subtitle", number)
        self.on = [number]

    def stop(self):
        log("stop")
        self.since = None

    def __getattr__(self, name):
        return lambda *_, **__: None


class TV:
    app_id = None

    def __init__(self):
        self.media_controller = Media(self)

    def wait(self, timeout=None):
        pass

    def quit_app(self):
        if MODE == "lost":
            log("no contact")
            raise launcher.pychromecast.error.NotConnected("gone")
        log("TV stopped")
        self.app_id = None

    def disconnect(self):
        log("disconnected")


launcher.pychromecast.get_chromecast_from_host = lambda *_: TV()
launcher.main()
