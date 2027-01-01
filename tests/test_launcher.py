# /// script
# requires-python = ">=3.11"
# dependencies = ["pychromecast>=14,<15"]
# ///
"""Tests without a TV, a network or any real videos. Run them with: uv run tests/test_launcher.py"""
import fcntl, io, os, pty, re, select, shutil, struct, subprocess, sys, tempfile, termios, time
import contextlib, unicodedata, unittest, unittest.mock, urllib.error, urllib.request, zipfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cast_with_subtitles as c
import doctor, history, mkv, settings, update

SRT = "1\n00:00:00,500 --> 00:00:01,500\nFöräldrar på äventyr\n"
TEMP = Path(tempfile.mkdtemp()).resolve()
c.CACHE, c.LAST_TV, mkv.COPIES = TEMP / "cache", TEMP / "tv.txt", TEMP / "copies"
history.FILE, settings.FOLDER, settings.FILE = TEMP / "positions.json", TEMP, TEMP / "settings.txt"


def ffmpeg(*arguments):
    subprocess.run([c.FFMPEG, "-v", "error", "-y", *map(str, arguments)], check=True)


PICTURE = ["-f", "lavfi", "-i", "color=s=64x64:d=2:r=10"]
SOUND = ["-f", "lavfi", "-i", "sine=d=2"]
SMALL = TEMP / "small.mp4"


def setUpModule():
    ffmpeg(*PICTURE, *SOUND, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", SMALL)


def tearDownModule():
    shutil.rmtree(TEMP, ignore_errors=True)


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TEMP))

    def files(self, *names, text=SRT):
        for name in names:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(SMALL, path) if path.suffix in c.VIDEOS else path.write_text(text, encoding="utf-8")
        return self.folder / names[0]


class Names(Case):
    def labels(self, *names):
        return [s[1] for s in c.subtitles(self.files(*names))]

    def test_language_codes_and_names_are_the_same(self):
        self.assertEqual(self.labels("Film.mp4", "Film.en.srt", "Film_swe.srt", "Film (Finnish).srt"),
                         ["Finnish (.srt file)", "English (.srt file)", "Swedish (.srt file)"])
        self.assertEqual({c.language_name(x) for x in ("eng", "en", "ENG", "English")}, {"English"})

    def test_subtitles_of_another_video_are_left_out(self):
        self.assertEqual(self.labels("Show 1.mp4", "Show 10.mp4", "Show 1.en.srt", "Show 10.en.srt"), ["English (.srt file)"])
        self.assertEqual(self.labels("Film.mp4", "Film Part Two.mp4", "Film Part Two.srt", "Film.srt"), ["Film.srt"])

    def test_stray_files_are_listed_but_not_suggested(self):
        subs = c.subtitles(self.files("A.mp4", "B.mp4", "English.srt"))
        self.assertEqual([(s[1], s[3]) for s in subs], [("English.srt", 0)])
        subs = c.subtitles(self.files("one/C.mp4", "one/English.srt"))
        self.assertEqual([(s[1], s[3]) for s in subs], [("English (.srt file)", 1)])

    def test_case_and_both_forms_of_å(self):
        video = self.files("Åsa.mp4", "Other.mp4", unicodedata.normalize("NFD", "åsa.sv.srt"))
        self.assertEqual([(s[1], s[3]) for s in c.subtitles(video)], [("Swedish (.srt file)", 1)])

    def test_forced_subtitles_come_last(self):
        subs = c.subtitles(self.files("Film.mp4", "Film.en.forced.srt", "Film.en.srt"))
        self.assertEqual(subs[c.with_language(subs, "eng") - 1][1], "English (.srt file)")

    def test_search_title(self):
        for name, title in (("The.Video.2019.1080p.WEB-DL.x264-GRP", "The Video 2019"), ("My Film (2019)", "My Film (2019)"),
                            ("Show.S01E04.720p", "Show S01E04")):
            self.assertEqual(c.search_title(Path(f"{name}.mp4")), title)

    def test_order_and_search(self):
        self.files("E10.mp4", "E2.mp4", "b.mp4", "A.mp4", ".hidden.mp4", "Räksmörgås/x.mp4")
        settings.folders = [self.folder]
        self.assertEqual([v.name for v in c.find_videos(None)], ["A.mp4", "b.mp4", "E2.mp4", "E10.mp4", "x.mp4"])
        self.assertEqual([v.name for v in c.find_videos("RÄKS")], ["x.mp4"])
        self.assertRaises(c.Problem, c.find_videos, "missing")


class Subtitles(Case):
    def test_encodings(self):
        video = self.files("F.mp4")
        for code in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
            (self.folder / f"F.{code}.srt").write_bytes(SRT.encode(code))
        texts = [s[2].read_text(encoding="utf-8") for s in c.subtitles(video)]
        self.assertEqual(["Föräldrar på äventyr" in t for t in texts], [True] * 4)

    def test_unreadable_files_are_reported(self):
        video = self.files("F.mp4", "F.html.srt", text="<html>Not found</html>")
        (self.folder / "F.gone.srt").symlink_to(self.folder / "nowhere")
        broken = []
        self.assertEqual(c.subtitles(video, broken), [])
        self.assertEqual(sorted(broken), ["F.gone.srt", "F.html.srt"])

    def test_a_damaged_video_gives_a_message(self):
        (self.folder / "bad.mp4").write_bytes(b"x" * 5000)
        self.assertRaisesRegex(c.Problem, "can't be read", c.subtitles, self.folder / "bad.mp4")

    def test_hidden_files_are_ignored(self):
        video = self.files("F.mp4", "English.srt")
        for name in ("._F.mp4", "._F.srt"):
            (self.folder / name).write_bytes(b"\0\5\x16\7")
        broken = []
        self.assertEqual([(s[1], s[3]) for s in c.subtitles(video, broken)], [("English (.srt file)", 1)])
        with zipfile.ZipFile(self.folder / "new.zip", "w") as z:
            z.writestr("__MACOSX/._F.srt", "x")
            z.writestr("F.srt", SRT)
        settings.downloads = self.folder
        self.assertEqual((broken, [d[2] for d in c.downloads(video, 0) if d[2]]), ([], ["F.srt"]))

    def test_an_added_subtitle_stays_with_its_video(self):
        video = self.files("F.mp4", "F.2.mp4", "F.srt", "new/x.srt")
        c.add_subtitle(video, self.folder / "new/x.srt", None)
        self.assertTrue((self.folder / "F.3.srt").exists())
        self.assertEqual(len(c.subtitles(video)), 2)

    def test_unknown_files_are_never_suggested(self):
        subs = c.subtitles(self.files("A.mp4", "B.mp4", "misc.srt"))
        self.assertIsNone(c.with_language(subs, "und"))

    def test_adding_never_replaces_a_file(self):
        video = self.files("F.mp4", "F.srt", text="mine")
        with zipfile.ZipFile(self.folder / "x.zip", "w") as z:
            z.writestr("../../evil.srt", SRT)
        c.add_subtitle(video, self.folder / "x.zip", "../../evil.srt")
        self.assertEqual((self.folder / "F.srt").read_text(encoding="utf-8"), "mine")
        self.assertEqual(sorted(f.name for f in self.folder.iterdir()), ["F.2.srt", "F.mp4", "F.srt", "x.zip"])


class Positions(Case):
    def test_only_the_middle_counts(self):
        video = self.files("Łódź 日本.mp4")
        history.save(video, 30, 6000, "Off")
        self.assertIsNone(history.get(video))
        history.save(video, 600, 6000, "Чешский")
        self.assertEqual(history.get(video)["position"], 600)
        self.assertEqual(history.last([])[0], video)
        history.save(video, 5900, 6000, "Off")
        self.assertIsNone(history.get(video))

    def test_a_damaged_file_is_ignored(self):
        history.FILE.write_text("{broken", encoding="utf-8")
        self.assertIsNone(history.last([]))


class Settings(Case):
    def load(self, text):
        settings.FILE.write_text(text, encoding="utf-8")
        settings.load()

    def test_defaults_are_written_once(self):
        settings.FILE.unlink(missing_ok=True)
        settings.load()
        self.assertEqual(settings.FILE.read_text(encoding="utf-8"), settings.DEFAULTS)
        self.assertEqual((settings.folders, settings.tv, settings.jump), ([TEMP], "", 30))

    def test_values(self):
        self.load('folders = [“.”, "~/Movies", "./inside"]\njump = 10\nsubtitle = "SWE"')
        self.assertEqual(settings.folders, [TEMP, (Path.home() / "Movies").resolve()])
        self.assertEqual((settings.jump, settings.subtitle), (10, "swe"))

    def test_mistakes_are_explained(self):
        for text, part in (("folders = [~/Movies]", "quotes"), ('folder = ["."]', "unknown setting, folder"), ("tv = 5", "quotes"),
                           ("jump = 0", "from 1 to 600"), ("folders = []", "like this"), ('subtitle_size = "big"', "number")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, part):
                self.load(text)


class WebServer(Case):
    def setUp(self):
        super().setUp()
        self.file = self.folder / "v.mp4"
        self.file.write_bytes(bytes(range(200)))
        self.server = c.serve_on("127.0.0.1")
        self.server.files = {"/secret/v.mp4": (self.file, "video/mp4")}
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, **headers):
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{path}", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, b"", e.headers

    def test_whole_file_and_parts(self):
        status, body, headers = self.get("/secret/v.mp4")
        self.assertEqual((status, body, headers["Access-Control-Allow-Origin"]), (200, self.file.read_bytes(), "*"))
        status, body, headers = self.get("/secret/v.mp4", Range="bytes=10-19")
        self.assertEqual((status, body, headers["Content-Range"]), (206, bytes(range(10, 20)), "bytes 10-19/200"))
        self.assertEqual(self.get("/secret/v.mp4", Range="bytes=190-")[1], bytes(range(190, 200)))
        self.assertEqual(self.get("/secret/v.mp4", Range="bytes=500-")[0], 416)

    def test_starts_without_looking_up_the_computers_name(self):
        with unittest.mock.patch("socket.getfqdn", side_effect=AssertionError("slow on some networks")):
            c.serve_on("127.0.0.1").server_close()

    def test_nothing_else_is_served(self):
        for path in ("/", "/v.mp4", "/etc/passwd", "/secret/../v.mp4"):
            self.assertEqual(self.get(path)[0], 404)
        self.file.unlink()
        self.assertEqual(self.get("/secret/v.mp4")[0], 404)


class Vlc(Case):
    def test_position_needs_the_same_video(self):
        video = self.files("Åsa.mkv")
        for name, path, expected in (("Åsa.mkv", "", 90), ("A title", str(video), 90), ("Other", "/x/Other.mkv", None)):
            answers = {"get name of current item": name, "get path of current item": path, "get current time": "90"}
            with self.subTest(name), unittest.mock.patch.object(c, "tell_vlc", answers.get):
                self.assertEqual(c.position_in_vlc(video), expected)


class Mkv(Case):
    def make(self, name, *arguments):
        ffmpeg(*PICTURE, *SOUND, *arguments, self.folder / name)
        return self.folder / name

    def test_copies_without_encoding_and_cleans_up(self):
        video = self.make("a.mkv", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
        copy = mkv.Copy(video, c.FFMPEG, *mkv.streams(video, c.FFPROBE))
        while copy.done() is not None:
            time.sleep(0.05)
        picture, sound = mkv.streams(copy.path, c.FFPROBE)
        self.assertEqual((picture["codec_name"], sound["codec_name"]), ("h264", "aac"))
        copy.remove()
        self.assertEqual(list(mkv.COPIES.iterdir()), [])

    def test_unplayable_sound_and_picture(self):
        for name, part, arguments in (("b.mkv", "Dolby", ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "ac3"]),
                                      ("c.mkv", "mpeg4", ["-c:v", "mpeg4", "-c:a", "aac"])):
            with self.subTest(name), self.assertRaisesRegex(mkv.Unplayable, part):
                mkv.streams(self.make(name, *arguments), c.FFPROBE)


class Launcher(Case):
    """Runs the whole launcher in a terminal of its own, with a pretend TV."""

    def start(self, mode="", *arguments):
        self.work = self.folder
        (self.work / "videos").mkdir()
        shutil.copy(SMALL, self.work / "videos/A.mp4")
        shutil.copy(SMALL, self.work / "videos/B.mp4")
        (self.work / "videos/A.en.srt").write_text(SRT, encoding="utf-8")
        # Not pty.fork(), which Python advises against when there are threads.
        self.fd, terminal = pty.openpty()
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 34, 100, 0, 0))
        self.process = subprocess.Popen([sys.executable, ROOT / "tests/fake_launcher.py", self.work, *arguments],
                                        stdin=terminal, stdout=terminal, stderr=terminal, start_new_session=True,
                                        env={**os.environ, "TERM": "xterm-256color", "FAKE_TV": mode})
        os.close(terminal)
        self.screen, self.open = "", True
        self.addCleanup(self.finish)

    def see(self, text, seconds=30):
        """Wait until text is on the screen."""
        end = time.time() + seconds
        while time.time() < end:
            if text in self.screen:
                return
            if select.select([self.fd], [], [], 0.2)[0]:
                try:
                    data = os.read(self.fd, 65536).decode(errors="replace")
                except OSError:
                    break
                self.screen += re.sub(r"\033(\[[0-9;?]*[A-Za-z]|\][^\007]*\007)", "", data)
        stuck = self.work / "stuck.txt"
        where = stuck.read_text(encoding="utf-8") if stuck.exists() else "it never started"
        self.fail(f"'{text}' never showed up. The screen ended with:\n{self.screen[-1500:]}\nStuck at: {where}")

    def press(self, key, then=None):
        self.screen = ""
        os.write(self.fd, key.encode())
        if then:
            self.see(then)

    def close(self):
        """Close the window, as with its red button."""
        if self.open:
            self.open = False
            os.close(self.fd)

    def log(self):
        file = self.work / "tv.log"
        return file.read_text(encoding="utf-8").splitlines() if file.exists() else []

    def wait_for_log(self, line, seconds=10):
        end = time.time() + seconds
        while line not in self.log():
            self.assertLess(time.time(), end, f"'{line}' never happened: {self.log()}")
            time.sleep(0.05)

    def ended(self, seconds=25):
        """Wait for the launcher to end, reading what it writes so that it isn't held up."""
        end = time.time() + seconds
        while time.time() < end:
            if self.process.poll() is not None:
                return
            if self.open and select.select([self.fd], [], [], 0.1)[0]:
                with contextlib.suppress(OSError):
                    os.read(self.fd, 65536)
            else:
                time.sleep(0.05)
        self.fail(f"The launcher is still running: {self.log()}")

    def assert_tv_stopped(self):
        # The TV's own "plays" line can come after "TV stopped", since it first fetches the video.
        log = [line for line in self.log() if not line.startswith("plays")]
        self.assertEqual(log[-2:], ["TV stopped", "disconnected"], f"The whole log: {self.log()}")

    def finish(self):
        self.close()
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()

    def play_first(self):
        self.see("What do you want to watch?")
        self.press("1", "Which subtitle?")
        self.press("\r")

    def test_plays_two_videos_and_stops_the_tv(self):
        self.start()
        self.play_first()
        self.see("Playing")
        self.press("\033[C")
        self.press("\033[C")
        self.wait_for_log("subtitle 1")
        time.sleep(1)
        self.press("\033", "What do you want to watch?")
        self.press("2", "This video has no subtitles")
        self.press("1", "Playing")
        self.press("q")
        self.ended()
        log = self.log()
        self.assertIn("plays from 0 videos 200 subtitles 200", log)
        self.assertIn("plays from 0 videos 404 200 subtitles", log)  # the first video is no longer served
        jumps = [int(line.split()[1]) for line in log if line.startswith("seek")]
        self.assertAlmostEqual(jumps[1] - jumps[0], 30, delta=3)
        self.assertEqual(log[-2:], ["TV stopped", "disconnected"])

    def test_closing_the_window_stops_the_tv(self):
        self.start()
        self.play_first()
        self.see("Playing")
        self.close()
        self.ended()
        self.assert_tv_stopped()

    def test_closing_the_window_while_starting_stops_the_tv(self):
        self.start("slow")
        self.play_first()
        self.wait_for_log("asked to play")
        self.close()
        self.ended()
        self.assert_tv_stopped()

    def test_leaving_while_the_tv_still_reports_an_older_video(self):
        self.start("other")
        self.play_first()
        self.wait_for_log("asked to play")
        self.press("\x03")
        self.ended()
        self.assert_tv_stopped()

    def test_a_damaged_or_missing_video_leads_back_to_the_list(self):
        self.start()
        self.see("What do you want to watch?")
        (self.work / "videos/A.mp4").write_bytes(b"x" * 5000)
        (self.work / "videos/B.mp4").unlink()
        self.press("2", "B.mp4 is gone")
        self.press("x", "What do you want to watch?")
        self.press("1", "can't be read as a video")
        self.press("x", "What do you want to watch?")
        self.press("\033", "Where do you want to watch?")
        self.press("q")
        self.ended()

    def test_losing_contact_does_not_get_in_the_way(self):
        self.start("lost")
        self.play_first()
        self.see("Playing")
        self.press("q")
        self.ended()
        self.assertEqual(self.log()[-2:], ["no contact", "disconnected"])

    def test_mkv_is_played_from_a_copy_that_is_removed(self):
        self.start()
        ffmpeg("-i", SMALL, "-c", "copy", self.work / "videos/C.mkv")
        self.see("What do you want to watch?")
        self.press("\033", "Where do you want to watch?")  # the list is read again afterwards
        self.press("\r", "C ")
        self.press("3", "This video has no subtitles")
        self.press("1", "Playing")
        self.press("q")
        self.ended()
        self.assertIn("plays from 0 videos 200 subtitles", self.log())
        self.assertEqual(list(self.work.glob("home/**/repackaged/*")), [])


class Doctor(Case):
    def report(self, tvs):
        out, find = io.StringIO(), c.find_tvs
        c.find_tvs = lambda: tvs
        settings.FILE.unlink(missing_ok=True)
        try:
            with contextlib.redirect_stdout(out):
                failed = doctor.run(c)
        finally:
            c.find_tvs = find
        return failed, out.getvalue()

    def test_says_what_is_missing_and_nothing_private(self):
        _, text = self.report([("Anna's bedroom", "Chromecast HD", "127.0.0.1", 9, "secret-id")])
        self.assertIn("Chromecast HD, found but doesn't answer", text)
        self.assertRegex(text, r"ffmpeg .*converts subtitles")
        self.assertRegex(text, r"Web server .*works")
        for private in ("Anna", "secret-id", "127.0.0.1", str(Path.home())):
            self.assertNotIn(private, text)
        failed, text = self.report([])
        self.assertGreaterEqual(failed, 1)
        self.assertIn("none with a screen found", text)


class Repository(unittest.TestCase):
    def test_the_changelog_starts_with_this_version(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        versions = re.findall(r"^## (\S+)", text, re.M)
        self.assertEqual(versions[0], update.VERSION)
        self.assertEqual(update.since(text, versions[0]), "")
        self.assertTrue(update.since(text, versions[1]).startswith(versions[0]))

    def test_text_files_always_say_their_encoding(self):
        for file in ROOT.glob("*.py"):
            for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"\.(read|write)_text\(", line):
                    self.assertIn("encoding=", line, f"{file.name}:{number}")

    def test_git_knows_every_file_the_launcher_needs(self):
        allowed = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        for file in ROOT.glob("*.py"):
            self.assertIn(f"!{file.name}", allowed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
