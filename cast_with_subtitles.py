# /// script
# requires-python = ">=3.11"
# dependencies = ["pychromecast>=14,<15"]
# ///
"""Cast local videos to a Chromecast, with their subtitles as WebVTT."""
import argparse, hashlib, ipaddress, itertools, json, os, re, secrets, shutil, signal, socket, subprocess, sys, tempfile, threading
import time
import unicodedata, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from pathlib import Path
from urllib.parse import quote_plus

import pychromecast
import zeroconf
from pychromecast.discovery import CastBrowser, SimpleCastListener

sys.dont_write_bytecode = True
import doctor
import formats
import history
import settings
import system
import ui
import update

CACHE = system.CACHE
LAST_TV = CACHE / "last-tv.txt"
FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
VIDEOS, SIDE_FILES = (".mp4", ".m4v", ".mkv"), (".srt", ".vtt")
FORMATS = ".mp4, .m4v or .mkv"
SEARCH = -1
STYLE = {"backgroundColor": "#00000000", "foregroundColor": "#FFFFFFFF", "edgeType": "OUTLINE",
         "edgeColor": "#000000FF", "fontScale": 1.0}
LANGUAGES = dict(zip(
    "ara bul chi zho cze ces dan dut nld eng est fin fre fra ger deu gre ell heb hin hrv hun ice ind ita jpn kor lav "
    "lit may nob nor per pol por rum ron rus slo slv spa swe tha tur ukr vie".split(),
    "Arabic,Bulgarian,Chinese,Chinese,Czech,Czech,Danish,Dutch,Dutch,English,Estonian,Finnish,French,French,German,"
    "German,Greek,Greek,Hebrew,Hindi,Croatian,Hungarian,Icelandic,Indonesian,Italian,Japanese,Korean,Latvian,"
    "Lithuanian,Malay,Norwegian,Norwegian,Persian,Polish,Portuguese,Romanian,Romanian,Russian,Slovak,Slovenian,"
    "Spanish,Swedish,Thai,Turkish,Ukrainian,Vietnamese".split(",")))
LANGUAGES |= {short: LANGUAGES[code] for short, code in zip(
    "ar bg zh cs da nl en et fi fr de el he hi hr hu is id it ja ko lv lt ms nb no fa pl pt ro ru sk sl es sv th tr uk vi".split(),
    "ara bul chi cze dan dut eng est fin fre ger gre heb hin hrv hun ice ind ita jpn kor lav lit may nob nor per pol por "
    "rum rus slo slv spa swe tha tur ukr vie".split())}


class Problem(Exception):
    """Something the user needs to know about; shown without a traceback."""


class Refused(Problem):
    """The TV says that it can't play the video."""


def read_text(path):
    """Read a subtitle file as text. Many older .srt files are Windows-1252 rather than UTF-8."""
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def convert(source, outputs):
    """Turn a video's text tracks or a subtitle file into WebVTT files, given [(ffmpeg mapping, vtt_path)]."""
    side = source.suffix.lower() in SIDE_FILES
    cmd = [FFMPEG, "-v", "error", "-y", *(["-f", source.suffix[1:].lower().replace("vtt", "webvtt"), "-i", "pipe:0"]
                                          if side else ["-nostdin", "-i", str(source)])]
    for mapping, vtt in outputs:
        cmd += [*mapping, "-c:s", "webvtt", "-f", "webvtt", f"{vtt}.{os.getpid()}.part"]
    if subprocess.run(cmd, input=read_text(source).encode() if side else b"", capture_output=True).returncode:
        raise Problem(f"Couldn't read the subtitles in {source.name}.")
    # ffmpeg turns a file that isn't subtitles, such as a web page, into an empty list without complaining.
    if side and "-->" not in Path(f"{outputs[0][1]}.{os.getpid()}.part").read_text(encoding="utf-8"):
        raise Problem(f"There are no subtitles in {source.name}.")
    for _, vtt in outputs:
        Path(f"{vtt}.{os.getpid()}.part").rename(vtt)


def language_name(code):
    """Return the language's name, so that eng, en and English are the same. Other text is returned as it is."""
    return LANGUAGES.get(code.lower(), code.capitalize() if code.capitalize() in LANGUAGES.values() else code.lower())


def language_in(text):
    """Return the code of the language that a part of a file name ends or starts with, or None."""
    words = re.findall(r"[^\W\d_]+", text)
    name = next((language_name(w) for w in words[-1:] + words[:1] if language_name(w) in LANGUAGES.values()), None)
    return next((code for code, n in LANGUAGES.items() if n == name), None)


def with_language(subs, code):
    """Return the number of the subtitle in this language, or None. Forced ones, for signs only, come last.

    Leaves out files that may be for another video.
    """
    numbers = [i for i, s in enumerate(subs, 1) if s[3] and language_name(s[0]) == language_name(code)]
    return min(numbers, key=lambda i: "forced" in subs[i - 1][1].lower(), default=None)


def plain(text):
    """Return text in a form to compare: case doesn't matter, nor does whether å is stored as one character or two."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())


def rest_of_name(side, video):
    """Return what a subtitle file has after the video's name, or None if it isn't named after the video."""
    name, start = unicodedata.normalize("NFC", side.stem), unicodedata.normalize("NFC", video.stem)
    rest = name[len(start):]
    return rest if plain(name[:len(start)]) == plain(start) and not rest[:1].isalnum() else None


def belongs(side, video, videos):
    """Whether a subtitle file is for this video: it has the video's name, perhaps with more after it.

    'Show 10.srt' is not for 'Show 1', and 'Film Part Two.srt' not for 'Film' if there is a 'Film Part Two' as well.
    """
    rest = rest_of_name(side, video)
    others = [rest_of_name(side, v) for v in videos]
    return rest is not None and not any(o is not None and len(o) < len(rest) for o in others)


def subtitles(video, broken=None):
    """Return [(language, label, vtt_path, position)] for embedded tracks and .srt/.vtt files in its folder.

    The position counts every subtitle track, as VLC does, including picture-based ones that can't be used here.
    It is 0 for files that are named after none of the videos there, so they may be for something else. Files named
    after another video are left out, and so are those that can't be read, whose names are added to broken.
    """
    st = video.stat()
    out = CACHE / hashlib.sha1(f"{video}{st.st_size}{st.st_mtime_ns}".encode()).hexdigest()[:16]
    out.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "s", "-show_streams", "-of", "json", str(video)],
                           capture_output=True, text=True)
    if probe.returncode:
        raise Problem(f"{video.name} can't be read as a video. It may be damaged, or not fully downloaded.")
    info = json.loads(probe.stdout)
    found, todo, seen = [], [], {}
    position = 0
    codes = [s.get("tags", {}).get("language", "und") for s in info.get("streams", [])]
    for position, s in enumerate(info.get("streams", []), 1):
        if s.get("codec_name") not in ("mov_text", "subrip", "ass", "ssa", "webvtt"):
            continue
        lang = s.get("tags", {}).get("language", "und")
        seen[lang] = seen.get(lang, 0) + 1
        vtt = out / f"{s['index']}.vtt"
        name = LANGUAGES.get(lang, "Unknown language" if lang == "und" else lang)
        title = s.get("tags", {}).get("title", "").strip()
        if codes.count(lang) > 1 and title:
            name = f"{name} ({title[:40]})"
        elif s.get("disposition", {}).get("forced"):
            name += " (forced)"
        if seen[lang] > 1 and (not title or name in [f[1] for f in found]):
            name += f" {seen[lang]}"
        found.append((lang, name, vtt, position))
        if not vtt.exists():
            todo.append((["-map", f"0:{s['index']}"], vtt))
    if todo:
        convert(video, todo)
    beside = sorted(f for f in video.parent.iterdir() if not hidden(f))
    videos = [f for f in beside if f.suffix.lower() in VIDEOS]
    sides = [f for f in beside if f.suffix.lower() in SIDE_FILES]
    own = [f for f in sides if belongs(f, video, videos)]
    stray = [f for f in sides if all(rest_of_name(f, v) is None for v in videos)]
    for side in own + stray:
        sure = side in own or len(videos) == 1
        position += sure
        tag = rest_of_name(side, video) if side in own else side.stem
        lang = language_in(tag) if sure else None
        tag = tag.strip(". ")
        if not lang:
            lang = tag.lower() if side in own and tag and not tag.isdigit() else "und"
            name = f"{tag} ({side.suffix} file)" if side in own and tag and not tag.isdigit() else side.name
        elif language_name(tag.strip("_-()[] ")) == language_name(lang):
            name = f"{language_name(lang)} ({side.suffix} file)"
        else:
            name = f"{language_name(lang)} ({side.name})"
        if name in [f[1] for f in found]:
            name = side.name
        try:
            st = side.stat()
            vtt = out / f"{side.name}.{st.st_size}.{st.st_mtime_ns}.vtt"
            if not vtt.exists():
                convert(side, [([], vtt)])
            found.append((lang, name, vtt, position if sure else 0))
        except (Problem, OSError):
            if sure and broken is not None:
                broken.append(side.name)
    return found


def serve_on(my_ip):
    """Serve only the files in server.files, {url_path: (file, content_type)}, with Range and CORS."""
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Range, Content-Type, Accept-Encoding")
            self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range")

        def do_OPTIONS(self):
            self.send_response(204)
            self.cors()
            self.end_headers()

        def do_HEAD(self):
            self.do_GET()

        def missing(self):
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            found = self.server.files.get(self.path)
            if not found:
                self.missing()
                return
            path, ctype = found
            try:
                size = path.stat().st_size
            except OSError:
                self.missing()
                return
            start, end, code = 0, size - 1, 200
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and (m[1] or m[2]):
                code = 206
                if m[1]:
                    start, end = int(m[1]), min(int(m[2]) if m[2] else end, end)
                else:
                    start = max(size - int(m[2]), 0)
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            self.send_response(code)
            self.cors()
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            left = end - start + 1
            try:
                with path.open("rb") as f:
                    f.seek(start)
                    while left and (chunk := f.read(min(1 << 20, left))):
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except OSError:  # the TV hung up, or the file is gone
                self.close_connection = True

    class Server(ThreadingHTTPServer):
        def server_bind(self):
            """Skip looking up this computer's name, which isn't used and takes half a minute on some networks."""
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address[:2]

    server = Server((my_ip, 0), Handler)
    server.daemon_threads = True
    server.handle_error = lambda *_: None  # the default prints over the screen
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def find_tvs(seconds=3, longest=12):
    """Return the cast devices with a screen on this network, as [(name, model, ip, port, id)].

    Keeps looking past the usual time if none has answered yet. Only IPv4 addresses are used: casting to a
    Chromecast's IPv6 address can fail.
    """
    zc = zeroconf.Zeroconf(ip_version=zeroconf.IPVersion.V4Only)
    browser = CastBrowser(SimpleCastListener(), zc)
    browser.start_discovery()
    began, tvs = time.time(), {}
    try:
        while time.time() - began < (seconds if tvs else longest):
            time.sleep(0.25)
            for d in list(browser.devices.values()):
                if d.uuid in tvs or d.cast_type in ("audio", "group"):
                    continue
                for service in list(d.services):
                    info = zc.get_service_info("_googlecast._tcp.local.", getattr(service, "name", None) or "",
                                               timeout=1000)
                    ipv4 = info.parsed_addresses(zeroconf.IPVersion.V4Only) if info else []
                    if ipv4:
                        tvs[d.uuid] = (d.friendly_name or ipv4[0], d.model_name or "Chromecast", ipv4[0], info.port,
                                       str(d.uuid))
                        break
    finally:
        browser.stop_discovery()
        zc.close()
    return sorted(tvs.values())


def choose_tv(app, wanted, ask):
    """Pick a TV by name or address if given, the only one if there is one, otherwise ask. With ask, always ask."""
    tvs = app.wait("Looking for Chromecasts …", find_tvs)
    if wanted:
        named = [t for t in tvs if plain(wanted) in plain(t[0]) or wanted == t[2]]
        if not named:
            try:
                return wanted, "Chromecast", str(ipaddress.IPv4Address(wanted)), 8009, None
            except ValueError:
                raise Problem(f"No TV called '{wanted}'. Found: {', '.join(t[0] for t in tvs) or 'none'}")
        tvs = named
    while not tvs:
        if app.notice("No Chromecast with a screen answered. Check that it's on and on the same network as this computer.",
                      ok=False, then="search again") == "q":
            raise ui.Quit
        tvs = app.wait("Looking for Chromecasts …", find_tvs)
    if len(tvs) == 1 and not ask:
        return tvs[0]
    last = LAST_TV.read_text(encoding="utf-8").strip() if LAST_TV.exists() else ""
    default = next((i for i, t in enumerate(tvs) if t[4] == last), 0)
    picked = app.menu("Where do you want to watch?", [(t[0], t[1]) for t in tvs], default, None)
    CACHE.mkdir(parents=True, exist_ok=True)
    LAST_TV.write_text(tvs[picked][4], encoding="utf-8")
    return tvs[picked]


def length(video):
    """Return the video's length as text, or nothing if it can't be read."""
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True).stdout.strip()
    try:
        minutes = round(float(out) / 60)
    except ValueError:
        return ""
    return f"{minutes // 60} h {minutes % 60:02} min" if minutes >= 60 else f"{minutes} min"


def by_name(name):
    """Sort key that ignores case and puts 'Part 2' before 'Part 10'."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"([0-9]+)", name) if part]


def find_videos(text):
    """Return the videos in the chosen folders and their subfolders whose path contains text, if any, in order."""
    found = []
    for top in settings.folders:
        videos = []
        for folder, subfolders, names in os.walk(top):
            subfolders[:] = [f for f in subfolders if not f.startswith(".")]
            videos += [Path(folder, n) for n in names if n.lower().endswith(VIDEOS) and not n.startswith(".")]
        videos = [v for v in videos if plain(text or "") in plain(str(v.relative_to(top)))]
        found += sorted(videos, key=lambda v: [by_name(part) for part in v.relative_to(top).parts])
    if text and not found:
        raise Problem(f"No video matching '{text}' in {' or '.join(map(str, settings.folders))}.")
    return found


def listed(path):
    """Whether a folder has a row of its own. The chosen folders only do if there are several."""
    return any(top in path.parents for top in settings.folders) or len(settings.folders) > 1 and path in settings.folders


def one_video(text):
    """Return the video if text is the path of one, or None if it is something to search for."""
    if not text or not Path(text).is_file():
        return None
    video = Path(text).resolve()
    if video.suffix.lower() not in VIDEOS:
        raise Problem(f"Only {FORMATS} videos can be cast, not {video.name}.")
    return video


def unfold(videos, unfolded):
    """Return the visible rows as [(depth, path, number of videos in it or None)], given the unfolded folders."""
    rows, seen = [], set()
    for video in videos:
        parents = [p for p in reversed(video.parents) if listed(p)]
        for depth, folder in enumerate(parents):
            if folder not in seen:
                seen.add(folder)
                rows.append((depth, folder, sum(folder in v.parents for v in videos)))
            if folder not in unfolded:
                break
        else:
            rows.append((len(parents), video, None))
    return rows


FROM_VLC, CONTINUE, GIVEN = "from VLC", "continue", "given"


def choose_video(app, a, state, vlc):
    """Let the user pick a video, unfolding folders on the way. Returns (video, how), or None.

    how is CONTINUE, GIVEN or FROM_VLC for the rows at the top, and None for a video picked from the list.
    """
    while True:
        videos = find_videos(a.video)
        last = history.last(videos)
        if not (videos or vlc or state.given or last):
            raise Problem(f"Put {FORMATS} videos in {' or '.join(map(str, settings.folders))} first.")
        if a.video and state.unfolded <= set(settings.folders):
            state.unfolded = {p for v in videos for p in v.parents}
        rows = unfold(videos, state.unfolded)
        new = [path for _, path, count in rows if count is None and path not in state.lengths]
        if new:
            with ThreadPoolExecutor(8) as pool:
                state.lengths.update(zip(new, app.wait("Reading videos …", lambda: list(pool.map(length, new)))))
        folders = any(count is not None for _, _, count in rows)
        options = []
        for depth, path, count in rows:
            if count is None:
                mark, detail = "  " if folders else "", state.lengths[path]
                twins = sum(v.with_suffix("") == path.with_suffix("") for v in videos) > 1
                name = path.name if twins else path.stem
                seen = history.get(path)
                if seen:
                    detail += f" · stopped at {ui.clock(seen['position'])}"
            else:
                mark, name = "▾ " if path in state.unfolded else "▸ ", path.name
                detail = f"{count} video{'s' * (count != 1)}"
            options.append(("  " * depth + mark + name, detail))
        paths = [path for _, path, _ in rows]
        head, opened = [], video_in_vlc() if vlc else None
        if last:
            head.append((CONTINUE, "Continue last video", f"{ui.clock(last[1]['position'])} @ {last[0].stem}"))
        if state.given:
            at = f"{ui.clock(a.start)} @ " if a.start else ""
            head.append((GIVEN, "Fetch from VLC" if a.from_vlc or a.sub_number else "Chosen video", at + state.given.stem))
        if opened and opened != state.given:
            head.append((FROM_VLC, "Fetch from VLC", opened.stem))
        elif vlc and not (videos or head):
            head.append((FROM_VLC, "Fetch from VLC", f"open an {FORMATS} video there first"))
        keys = [h[0] for h in head] + paths
        if state.at in keys:
            selected = keys.index(state.at)
        else:
            # Suggest what is open in VLC, then the last video, then the first in the list. After a search, suggest
            # the first match instead.
            selected = len(head) - 1 if opened and opened != state.given else 0
            if a.video:
                selected = len(head) + next((i for i, (_, _, count) in enumerate(rows) if count is None), 0)
        picked = app.menu("What do you want to watch?", [h[1:] for h in head] + options, selected, "back to TVs",
                          zero=bool(last), tree=True, head=len(head),
                          changed=(lambda: video_in_vlc() != opened) if vlc else None)
        if picked is None:
            return None
        if picked == ui.CHANGED:
            state.at = keys[app.selected]
            continue
        folding = picked < 0
        state.at = keys[-1 - picked if folding else picked]
        path = state.at if isinstance(state.at, Path) else None
        if folding:
            # Left folds the folder you are on or in.
            inside = next((p for p in [path, *path.parents] if p in state.unfolded and listed(p)), None) \
                if path else None
            if inside:
                state.unfolded.discard(inside)
                state.at = inside
        elif state.at == CONTINUE:
            state.at = last[0]
            return last[0], CONTINUE
        elif state.at == GIVEN:
            return state.given, GIVEN
        elif path is None:
            video = video_in_vlc()
            if video:
                return video, FROM_VLC
            app.notice(f"VLC has no {FORMATS} video open. Open one and try again.", ok=False)
        elif path.suffix.lower() in VIDEOS and not path.is_dir():
            state.at = path
            return path, None
        else:
            state.at = path
            state.unfolded ^= {path}


def video_in_vlc():
    """Return the video VLC has open, or None. Looks at VLC's open files, which needs no permission."""
    out = subprocess.run(["/usr/sbin/lsof", "-a", "-c", "VLC", "-Fn"], capture_output=True, text=True, errors="replace",
                         env={**os.environ, "LC_ALL": "en_US.UTF-8"}).stdout
    videos = [Path(line[1:]) for line in out.splitlines() if line[:1] == "n" and line.lower().endswith(VIDEOS)]
    return next((f for f in videos if f.is_file()), None)


def tell_vlc(command):
    """Send VLC an AppleScript command. The first time, macOS asks whether Terminal may control VLC."""
    return subprocess.run(["/usr/bin/osascript", "-e", f'tell application "VLC" to {command}'],
                          capture_output=True, text=True, timeout=60).stdout.strip()


def position_in_vlc(video):
    """Return how far the video has come in VLC, in seconds, or None if VLC didn't say."""
    try:
        # The name is the title inside the video if it has one, so look at the path too.
        names = [tell_vlc("get name of current item"), Path(tell_vlc("get path of current item")).name]
        position = tell_vlc("get current time")
        if not {plain(n) for n in names} & {plain(video.name), plain(video.stem)}:
            return None
        return max(int(position), 0)
    except (subprocess.TimeoutExpired, ValueError):
        return None


def stop_vlc():
    try:
        tell_vlc("stop")
    except subprocess.TimeoutExpired:
        pass


def search_title(video):
    """Turn a file name into something to search for: 'The.Video.2019.1080p.WEB-DL' becomes 'The Video 2019'."""
    name = re.sub(r"[._]+", " ", video.stem)
    short = re.split(r"(?i)[\[({ ]+(?:\d{3,4}p|4k|uhd|web|web-?dl|web-?rip|blu-?ray|b[dr]rip|dvdrip|hdtv|[xh] ?26[45]|hevc)\b",
                     name)[0]
    return short.strip(" -") or name


def hidden(path):
    """Whether a name starts with a dot, like the '._Film.mp4' that macOS leaves on other disks and in archives."""
    return Path(path).name.startswith(".")


def recent(folder, since):
    """Return what appeared in a folder after the given time, leaving out anything that can't be read."""
    found = []
    try:
        for entry in folder.iterdir():
            try:
                if not hidden(entry) and entry.stat().st_ctime > since:
                    found.append(entry)
            except OSError:
                pass  # a broken link, or gone again
    except OSError:
        pass
    return found


def downloads(video, since):
    """Return subtitle files that appeared after the given time, newest first, as [(name, path, name in zip)]."""
    found = []
    for folder in {video.parent, settings.downloads or system.downloads()}:
        entries = recent(folder, since)
        # Safari unpacks archives into a folder of their own.
        entries += [f for e in entries if e.is_dir() for f in recent(e, 0)]
        for e in entries:
            try:
                if e.suffix.lower() in SIDE_FILES:
                    found.append((e.stat().st_ctime, e.name, e, None))
                elif e.suffix.lower() == ".zip":
                    with zipfile.ZipFile(e) as z:
                        found += [(e.stat().st_ctime, Path(i.filename).name, e, i.filename) for i in z.infolist()
                                  if Path(i.filename).suffix.lower() in SIDE_FILES and not hidden(i.filename)
                                  and i.file_size < 5_000_000]
            except (OSError, zipfile.BadZipFile):
                pass  # still downloading, or not for us
    return [f[1:] for f in sorted(found, key=lambda f: f[0], reverse=True)]


def add_subtitle(video, path, inside):
    """Copy a downloaded subtitle next to the video under the video's name, never replacing a file.

    Raises Problem, and adds nothing, if there are no subtitles in it.
    """
    name = Path(inside or path).name
    try:
        if inside:
            with zipfile.ZipFile(path) as z:
                data = z.read(inside)
        else:
            data = path.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder, name)
            draft.write_bytes(data)
            convert(draft, [([], Path(folder, "check"))])
        videos = [f for f in video.parent.iterdir() if f.suffix.lower() in VIDEOS]
        for number in itertools.count(1):
            target = video.with_name(video.stem + (f".{number}" if number > 1 else "") + draft.suffix.lower())
            if not belongs(target, video, videos):
                continue  # 'Film.2.srt' is for 'Film.2.mp4', if there is one
            try:
                with target.open("xb") as f:  # fails if the file exists
                    f.write(data)
                return
            except FileExistsError:
                pass
    except (OSError, RuntimeError, zipfile.BadZipFile, zlib.error) as e:
        raise Problem(f"Couldn't use {name}: {e}")


def search_online(app, video):
    """Open a web search for the video's subtitles and pick up the file the user downloads. True if one was added."""
    since = time.time()
    query = quote_plus(f"{search_title(video)} subtitles srt opensubtitles")
    if not system.open_url(f"https://www.google.com/search?q={query}"):
        app.notice("Couldn't open your browser.", ok=False)
        return False
    frame, ignored = 0, set()
    while True:
        new = [] if frame % 10 else [d for d in downloads(video, since) if d[1:] not in ignored]
        if new:
            picked = app.menu("Use this subtitle?", [(d[0], "") for d in new] + [("Keep waiting", "")], 0, update=False)
            if picked is None:
                return False
            if picked < len(new):
                try:
                    add_subtitle(video, *new[picked][1:])
                    return True
                except Problem as e:
                    app.notice(f"{e} Try another one.", ok=False, then="keep looking")
                    ignored.add(new[picked][1:])
                    continue
            ignored.update(d[1:] for d in new)
        app.waiting(frame, f"Searching Google for {search_title(video)}",
                    ["Download an .srt or .zip file in your browser.", "It shows up here by itself."], "back")
        frame += 1
        key = app.key(0.1)
        if key == "q":
            raise ui.Quit
        if key in ("esc", "left"):
            return False


def first_subtitle(app, video, subs, code, number, language, last):
    """Return the subtitle to start with: the one with the language code if given, otherwise ask.

    Suggests the one with the number VLC gave, then the last one used for this video, then the last language used.
    Returns None if the user backed out and SEARCH for an online search.
    """
    if code:
        found = with_language(subs, code) or 0
        if not found and code.lower() != "none":
            raise Problem(f"No '{code}' subtitle. Available: {', '.join(s[0] for s in subs) or 'none'}")
        return found
    options = [("Off", "")] + [(s[1], "") for s in subs] + [(f"Search online for {search_title(video)}", "opens Google in your browser")]
    default = 0 if language == "none" else next((i for i, s in enumerate(subs, 1) if s[3]), 0)
    default = language and with_language(subs, language) or default
    default = next((i for i, o in enumerate(options[:-1]) if o[0] == last), default)
    default = next((i for i, s in enumerate(subs, 1) if s[3] == number), default)
    picked = app.menu("Which subtitle?" if subs else "This video has no subtitles", options, default)
    return SEARCH if picked == len(options) - 1 else picked


def choose_start(app, video, given, source):
    """Ask whether to continue or start over, if there is a place to continue from. Returns seconds, or None for Esc.

    There can be two places: the one given, which comes from source, and the one saved the last time.
    """
    seen = history.get(video)
    places = [(given, source)] if given else []
    if seen and not (given and abs(given - seen["position"]) < 30):
        places.append((seen["position"], "where you stopped last time"))
    if not places:
        return 0
    rows = [(f"Continue from {ui.clock(at)}", detail if len(places) > 1 else "") for at, detail in places]
    picked = app.menu("You've already started this video", rows + [("Start over", "")])
    if picked is None:
        return None
    return places[picked][0] if picked < len(places) else 0


def choose_format(app, video, check):
    """Say so if the TV may not be able to play the video, and offer to convert it.

    Returns whether to convert (picture, sound), or None to go back.
    """
    if not check.about:
        return False, False
    possible = formats.MAYBE <= min(check.picture_fits, check.sound_fits)
    slow = "a film can take half an hour or more" + (", and HDR colours turn paler" if formats.is_hdr(check.picture) else "")
    rows = []
    if check.sound_fits != formats.YES:
        if check.picture_fits != formats.NO:
            rows.append(((False, True), "Convert the sound", "usually a few minutes"))
        if check.picture_fits != formats.YES:
            rows.append(((True, True), "Convert the picture and the sound", slow))
    else:
        rows.append(((True, False), "Convert the picture", slow))
    if possible:
        # Newer Chromecasts play most pictures, but few TVs take Dolby sound.
        rows.insert(0 if check.sound_fits == formats.YES else len(rows), ((False, False), "Play it as it is", "no waiting"))
    ready = [any(make) and formats.kept(video, *make).exists() for make, _, _ in rows]
    verdict = "may not play on this TV" if possible else "this TV can't play that"
    picked = app.menu(f"{check.about}: {verdict}",
                      [(label, "ready" if done else detail) for (_, label, detail), done in zip(rows, ready)],
                      ready.index(True) if True in ready else 0, update=False)
    return None if picked is None else rows[picked][0]


def prepare(app, video, check, make):
    """Make the .mp4 that the TV plays, showing how far it has come. Returns the formats.Copy, or None for Esc."""
    copy = formats.Copy(video, FFMPEG, check, *make)
    try:
        frame = 0
        while (done := copy.done()) is not None:
            left = (time.time() - copy.began) * (1 - done) / done if done > 0.01 else 0
            app.waiting(frame, f"{'Converting' if any(make) else 'Repackaging'} {video.stem} …",
                        [f"{done:.0%}" + (f" · about {left / 60:.0f} min left" if left > 90 else "")], "back")
            frame += 1
            key = app.key(0.1)
            if key == "q":
                raise ui.Quit
            if key == "esc" or (key == "left" and not any(make)):
                copy.remove()
                return None
        return copy
    except BaseException:
        copy.remove()
        raise


def play(app, cast, base, video, subs, active, start, seconds, back, started=lambda: None):
    """Play one video until it ends or the user goes back. Returns None if it ended, otherwise the position.

    The position is saved whenever the TV reports it, so it survives the computer or the TV being switched off.
    Calls started() once the TV is playing.
    """
    mc = cast.media_controller
    tracks = [{"trackId": i, "type": "TEXT", "subtype": "SUBTITLES", "name": s[1], "language": s[0],
               "trackContentId": f"{base}/{i}.vtt", "trackContentType": "text/vtt"}
              for i, s in enumerate(subs, 1)]

    refused = threading.Event()
    mc.register_status_listener(argparse.Namespace(new_media_status=lambda status: None,
                                                   load_media_failed=lambda item, code: refused.set()))

    def begin():
        mc.play_media(f"{base}/video.mp4", "video/mp4", title=video.stem, current_time=start,
                      media_info={"tracks": tracks, "textTrackStyle": {**STYLE, "fontScale": settings.subtitle_size},
                                  "metadata": {"metadataType": 0, "title": video.stem}})
        mc.block_until_active(timeout=30)
        for _ in range(60):
            if mc.status.content_id == f"{base}/video.mp4" and mc.status.player_state in ("PLAYING", "PAUSED"):
                return
            if refused.is_set():
                raise Refused(f"The TV can't play {video.name} as it is. Try to convert it, if that is offered.")
            time.sleep(0.5)
        raise Problem(f"The TV did not start playing ({mc.status.player_state}, {mc.status.idle_reason}).{system.FIREWALL}")

    def show(number):
        mc.update_status()
        mc.enable_subtitle(number) if number else mc.disable_subtitle()

    app.wait(f"Starting {video.stem} …", begin)
    started()
    if active:
        show(active)
    began = asked = time.time()
    position, reported, ours = start, None, cast.app_id
    target = jumped = 0
    while seconds is None or time.time() - began < seconds:
        st = mc.status
        if cast.app_id != ours or (st.content_id and st.content_id != f"{base}/video.mp4"):
            return position  # the TV was switched off, or someone started something else on it
        if st.player_state == "IDLE" and st.idle_reason:
            if st.idle_reason != "FINISHED":
                return position
            history.forget(video)
            return None
        on = [t for t in st.current_subtitle_tracks or [] if 1 <= t <= len(subs)]
        name = subs[on[0] - 1][1] if on else "Off"
        if st.last_updated != reported and st.player_state in ("PLAYING", "PAUSED", "BUFFERING") and st.current_time:
            reported, position = st.last_updated, st.current_time
            history.save(video, position, st.duration, name)
        if time.time() - asked > 10:
            asked = time.time()
            mc.update_status()
        app.player(video.stem, st.player_state.lower(), st.adjusted_current_time or 0, st.duration or 0,
                   name, back)
        key = app.key(0.5)
        if key == "space":
            mc.play() if st.player_state == "PAUSED" else mc.pause()
        elif key in ("left", "right"):
            # Right after a jump the TV may still report the old position, so count on from where we asked it to go.
            now = target if time.time() - jumped < 2 else st.adjusted_current_time or 0
            target, jumped = max(now + (settings.jump if key == "right" else -settings.jump), 0), time.time()
            mc.seek(target)
        elif key == "s" and subs:
            picked = app.menu("Which subtitle?", [("Off", "")] + [(s[1], "") for s in subs],
                              on[0] if on else 0, "back to video", update=False)
            if picked is not None:
                show(picked)
        elif key == "esc":
            mc.stop()
            return position
        elif key == "q":
            raise ui.Quit
    return None


def on_stop(action):
    """Set what happens on Ctrl+C and when the window is closed."""
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, action)


def leave(*_):
    on_stop(signal.SIG_IGN)
    raise KeyboardInterrupt


def run(app, a):
    if not (FFMPEG and FFPROBE):
        raise Problem("ffmpeg is missing. Run install.sh in this folder to install it.")
    try:
        settings.load()
    except ValueError as e:
        raise Problem(f"{settings.FILE.name} {e}")
    given = one_video(a.video)
    if given:
        a.video = None
    find_videos(a.video)  # complains right away if nothing matches
    vlc = system.MAC and not a.video and any((f / "VLC.app").exists() for f in (Path("/Applications"), Path.home() / "Applications"))
    formats.clean_up()
    missing = [str(f) for f in settings.folders if not f.is_dir()]
    if missing:
        app.notice(f"Can't find {' or '.join(missing)}. Is the disk connected? The folders are set in {settings.FILE.name}.",
                   ok=False, then="continue")
    state = argparse.Namespace(unfolded=set(settings.folders), lengths={}, at=GIVEN, given=given)
    try:
        tv = choose_tv(app, a.tv or settings.tv, False)
    except Problem as e:
        if a.tv:
            raise
        app.notice(f"{e}. The TV is set in {settings.FILE.name}.", ok=False, then="choose another")
        tv = choose_tv(app, None, True)
    while not watch(app, a, tv, state, vlc):
        app.info[0] = ""
        tv = choose_tv(app, None, True)


def stop_tv(app, cast, base, interrupted):
    """Close the player on the TV, unless something else has been started on it since, and disconnect.

    interrupted means that the user left while the video was starting.
    """
    try:
        # The TV may still be opening its player: wait for that, or it stays open.
        began = time.time()
        while interrupted and cast.app_id != pychromecast.APP_MEDIA_RECEIVER and time.time() - began < 15:
            try:
                app.waiting(int((time.time() - began) * 10), "Stopping the TV …")
            except (OSError, ValueError):
                pass  # the window is gone
            time.sleep(0.1)
        # When interrupted while starting, the TV may still report what it played before.
        playing = cast.media_controller.status.content_id
        if cast.app_id == pychromecast.APP_MEDIA_RECEIVER and (interrupted or not playing or playing.startswith(base)):
            cast.quit_app()
            time.sleep(1)
    except pychromecast.error.PyChromecastError:
        pass  # lost contact, so there is nothing left to stop
    finally:
        cast.disconnect()


def watch(app, a, tv, state, vlc):
    """Choose and play videos on one TV. Returns True when done, or False to go back to choosing the TV."""
    tv_name, model, ip, port, _ = tv
    app.info[0] = f"{tv_name} · {model}"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((ip, port))
        my_ip = s.getsockname()[0]
    cast, starting, files, server = None, threading.Event(), {}, serve_on(my_ip)
    server.files = files
    secret = secrets.token_urlsafe(12)  # so that others on the network can't guess the address
    base = f"http://{my_ip}:{server.server_address[1]}/{secret}"
    language, rounds, copy = settings.subtitle, 0, None
    try:
        while True:
            picked = choose_video(app, a, state, vlc)
            if not picked:
                return False
            video, how = picked
            if not video.is_file():
                app.notice(f"{video.name} is gone. Is the disk still connected?", ok=False)
                continue
            try:
                check = app.wait("Checking the video …", lambda: formats.check(video, FFPROBE, model))
            except formats.Unplayable as e:
                app.notice(e, ok=False)
                continue
            make = choose_format(app, video, check)
            if make is None:
                continue
            from_vlc = how == FROM_VLC
            seen = history.get(video)
            # A position and subtitle from the command line belong to the video given there.
            start, number = (a.start, a.sub_number) if how == GIVEN or a.video else (None, None)
            if how == CONTINUE and seen:
                start = seen["position"]
            elif not from_vlc:
                start = choose_start(app, video, start, "where VLC was" if a.from_vlc or number else "given with --start")
                if start is None:
                    continue
            last = seen["subtitle"] if seen else None
            broken = []
            try:
                subs = app.wait("Preparing subtitles …", lambda: subtitles(video, broken))
            except Problem as e:
                app.notice(e, ok=False)
                continue
            if broken:
                app.notice(f"Left out {', '.join(broken)}: no subtitles could be read from it.", ok=False, then="continue")
            names = ["Off"] + [s[1] for s in subs]
            if how == CONTINUE and last in names and not a.sub:
                active = names.index(last)
            else:
                active = first_subtitle(app, video, subs, a.sub, number, language, last)
            while active == SEARCH:
                known = {s[2] for s in subs}
                if search_online(app, video):
                    subs = app.wait("Preparing subtitles …", lambda: subtitles(video))
                added = next((i for i, s in enumerate(subs, 1) if s[2] not in known), 0)
                active = added or first_subtitle(app, video, subs, a.sub, number, language, last)
            if active is None:
                continue
            language = subs[active - 1][0] if active else language
            if from_vlc:
                at = app.wait("Asking VLC where you are …", lambda: position_in_vlc(video))
                if at is None:
                    app.notice("VLC didn't say how far you've come. Allow Terminal to control VLC in System Settings > "
                               "Privacy & Security > Automation.", ok=False, then="continue")
                start = choose_start(app, video, at, "where VLC was")
                if start is None:
                    continue
            path, ready = video, formats.kept(video, *make)
            if any(make) and ready.exists():
                path = ready
                os.utime(path)  # so that it is kept for another month
            elif any(make) or not check.direct:
                try:
                    copy = prepare(app, video, check, make)
                except formats.Unplayable as e:
                    app.notice(e, ok=False)
                if not copy:
                    continue
                path = copy.path
                if any(make):
                    took, path = time.time() - copy.began, ready
                    copy.keep(path)
                    copy = None
                    if took > 60:  # the user may have left, so don't just start the TV
                        key = app.notice(f"{video.stem} is ready", then="play it")
                        if key == "q":
                            raise ui.Quit
                        if key == "esc":
                            continue
            if from_vlc and at is not None:
                app.wait("Stopping VLC …", stop_vlc)
            rounds += 1
            files[f"/{secret}/{rounds}/video.mp4"] = (path, "video/mp4")
            for i, s in enumerate(subs, 1):
                files[f"/{secret}/{rounds}/{i}.vtt"] = (s[2], "text/vtt; charset=utf-8")
            if not cast:
                cast = pychromecast.get_chromecast_from_host((ip, port, None, None, tv_name))
                app.wait(f"Connecting to {tv_name} …", lambda: cast.wait(timeout=15))
            starting.set()
            refused = None
            try:
                position = play(app, cast, f"{base}/{rounds}", video, subs, active, start, a.seconds,
                                "stop, back to videos", starting.clear)
            except Refused as e:
                refused = e
                starting.clear()
            files.clear()  # the TV is done with them
            if copy:
                copy.remove()
                copy = None
            if refused:
                app.notice(refused, ok=False)
                continue
            if a.seconds:
                return True
            a.start = a.sub = a.sub_number = a.from_vlc = None
            if how == GIVEN and any(top in video.parents for top in settings.folders):
                state.given = None  # it is in the list
            if position is None and any(make):
                ready.unlink(missing_ok=True)  # watched to the end
            if position is None and not from_vlc:
                # Ended by itself: move on to the next one in the same folder.
                rest = [v for v in find_videos(a.video) if v.parent == video.parent]
                state.at = next(iter(rest[rest.index(video) + 1:] if video in rest else []), video)
    finally:
        # Closing the window both ends the input and sends signals. None of them may interrupt stopping the TV, so
        # try again if one arrives before they are all ignored.
        interrupted = False
        while True:
            try:
                before = signal.getsignal(signal.SIGINT)
                on_stop(signal.SIG_IGN)
                break
            except KeyboardInterrupt:
                interrupted = True
        try:
            if cast:
                # A closed window can show up as a failed write too, so only the TV's own failures don't count.
                failed = isinstance(sys.exc_info()[1], (Problem, pychromecast.error.PyChromecastError))
                stop_tv(app, cast, base, starting.is_set() and not failed)
        finally:
            server.shutdown()
            if copy:
                copy.remove()
        if interrupted:
            raise KeyboardInterrupt
        on_stop(before)


def main():
    p = argparse.ArgumentParser(description="Play local videos on a Chromecast, with their subtitles.")
    p.add_argument("--version", action="version", version=update.VERSION)
    p.add_argument("--doctor", action="store_true", help="check that everything needed is in place, without playing anything")
    p.add_argument("video", nargs="?", help="part of the file name, or a full path")
    p.add_argument("--tv", help="part of the TV's name, or its IP address")
    p.add_argument("--sub", help="language such as eng, en or English, or none")
    p.add_argument("--sub-number", type=int, help="subtitle by position, 1 = first (used by the VLC extension)")
    p.add_argument("--from-vlc", action="store_true", help="the video was open in VLC (used by the VLC extension)")
    p.add_argument("--start", type=float, help="offer to continue from this many seconds in")
    p.add_argument("--seconds", type=float, help="stop after this many seconds (for testing)")
    a = p.parse_args()
    if a.doctor:
        sys.exit(1 if doctor.run(sys.modules[__name__]) else 0)

    failed = None
    on_stop(leave)
    try:
        if not sys.stdin.isatty():
            raise Problem("Run this in a terminal window.")
        with ui.App("Subtitles to Chromecast", update.VERSION, ["", update.REPO], update.offer) as app:
            try:
                run(app, a)
            except (Problem, pychromecast.error.PyChromecastError) as e:
                app.notice(e if isinstance(e, Problem) else f"Lost contact with the TV ({type(e).__name__}).",
                           ok=False, then="close")
                raise
        ui.close_window()
    except (KeyboardInterrupt, ui.Quit):
        ui.close_window()
    except update.Restart:
        os.execv(update.LAUNCHER, [str(update.LAUNCHER), *sys.argv[1:]])
    except Problem as e:
        failed = str(e)
    except pychromecast.error.PyChromecastError as e:
        failed = f"Lost contact with the TV ({type(e).__name__})."
    if failed:
        if sys.stdin.isatty():
            ui.close_window()
        sys.exit(f"{ui.bad('✗')} {failed}")


if __name__ == "__main__":
    main()
