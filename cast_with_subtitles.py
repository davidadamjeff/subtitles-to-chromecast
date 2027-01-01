# /// script
# requires-python = ">=3.11"
# dependencies = ["pychromecast>=14,<15"]
# ///
"""Cast local films to a Chromecast, with their subtitles as WebVTT (no re-encoding)."""
import argparse, hashlib, json, os, re, select, socket, subprocess, sys, termios, threading, time, tty
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pychromecast
import zeroconf
from pychromecast.discovery import CastBrowser, SimpleCastListener

FOLDER = Path(__file__).resolve().parent
CACHE = Path.home() / "Library/Caches/subtitles-to-chromecast"
LAST_TV = CACHE / "last-tv.txt"
FFMPEG, FFPROBE = "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe"
STYLE = {"backgroundColor": "#00000000", "foregroundColor": "#FFFFFFFF", "edgeType": "OUTLINE",
         "edgeColor": "#000000FF", "fontScale": 1.0}


def subtitles(film):
    """Return [(language, label, vtt_path)] for embedded tracks and .srt/.vtt files beside the film."""
    st = film.stat()
    out = CACHE / hashlib.sha1(f"{film}{st.st_size}{st.st_mtime_ns}".encode()).hexdigest()[:16]
    out.mkdir(parents=True, exist_ok=True)
    info = json.loads(subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "s", "-show_streams", "-of", "json", str(film)],
        capture_output=True, text=True, check=True).stdout)
    found, todo, seen = [], [], {}
    for s in info.get("streams", []):
        if s.get("codec_name") not in ("mov_text", "subrip", "ass", "ssa", "webvtt"):
            continue
        lang = s.get("tags", {}).get("language", "und")
        seen[lang] = seen.get(lang, 0) + 1
        vtt = out / f"{s['index']}.vtt"
        found.append((lang, lang if seen[lang] == 1 else f"{lang} {seen[lang]}", vtt))
        if not vtt.exists():
            todo.append((["-map", f"0:{s['index']}"], vtt))
    jobs = [(film, todo)] if todo else []
    for side in sorted(film.parent.iterdir()):
        if side.suffix.lower() in (".srt", ".vtt") and side.name.startswith(film.stem):
            vtt = out / f"{side.name}.vtt"
            lang = side.stem[len(film.stem):].strip(". ") or "und"
            found.append((lang, "from .srt file" if lang == "und" else f"{lang} (file)", vtt))
            jobs.append((side, [([], vtt)]))
    for source, outputs in jobs:
        cmd = [FFMPEG, "-v", "error", "-y", "-i", str(source)]
        for mapping, vtt in outputs:
            cmd += [*mapping, "-c:s", "webvtt", "-f", "webvtt", f"{vtt}.part"]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
        for _, vtt in outputs:
            Path(f"{vtt}.part").rename(vtt)
    return found


def serve(files, my_ip):
    """Serve only the given {url_path: (file, content_type)}, with Range and CORS."""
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

        def do_GET(self):
            if self.path not in files:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            path, ctype = files[self.path]
            size = path.stat().st_size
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
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    server = ThreadingHTTPServer((my_ip, 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def choose(prompt, options, default):
    for i, o in enumerate(options, 1):
        print(f"  {i:2}  {o}")
    while True:
        a = input(f"{prompt} [{default}]: ").strip() or str(default)
        if a.isdigit() and 1 <= int(a) <= len(options):
            return int(a) - 1


def find_tvs(seconds=3):
    """Return the cast devices with a screen on this network, as [(name, model, ip, port, id)].

    Only IPv4 addresses are used: casting to a Chromecast's IPv6 address can fail.
    """
    zc = zeroconf.Zeroconf(ip_version=zeroconf.IPVersion.V4Only)
    browser = CastBrowser(SimpleCastListener(), zc)
    browser.start_discovery()
    time.sleep(seconds)
    tvs = []
    for d in list(browser.devices.values()):
        if d.cast_type in ("audio", "group"):
            continue
        for service in d.services:
            info = zc.get_service_info("_googlecast._tcp.local.", getattr(service, "name", None) or "", timeout=2000)
            ipv4 = info.parsed_addresses(zeroconf.IPVersion.V4Only) if info else []
            if ipv4:
                tvs.append((d.friendly_name or ipv4[0], d.model_name or "Chromecast", ipv4[0], info.port, str(d.uuid)))
                break
    tvs.sort()
    browser.stop_discovery()
    zc.close()
    return tvs


def choose_tv(wanted):
    """Pick a TV by name or address if given, the only one if there is one, otherwise ask."""
    print("Looking for Chromecasts …")
    tvs = find_tvs()
    if wanted:
        named = [t for t in tvs if wanted.lower() in t[0].lower()]
        if not named:
            try:
                return wanted, "Chromecast", socket.gethostbyname(wanted), 8009, None
            except OSError:
                sys.exit(f"No TV called '{wanted}'. Found: {', '.join(t[0] for t in tvs) or 'none'}")
        tvs = named
    if not tvs:
        sys.exit("No Chromecast with a screen found on this network. Try --tv with its IP address.")
    if len(tvs) == 1:
        return tvs[0]
    last = LAST_TV.read_text().strip() if LAST_TV.exists() else ""
    default = next((i for i, t in enumerate(tvs, 1) if t[4] == last), 1)
    tv = tvs[choose("Play on", [f"{t[0]} ({t[1]})" for t in tvs], default)]
    CACHE.mkdir(parents=True, exist_ok=True)
    LAST_TV.write_text(tv[4])
    return tv


def clock(s):
    s = int(s or 0)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("film", nargs="?", help="part of the file name, or a full path")
    p.add_argument("--tv", help="part of the TV's name, or its IP address")
    p.add_argument("--sub", help="language code such as eng or swe, or none")
    p.add_argument("--sub-number", type=int, help="subtitle by position, 1 = first (used by the VLC extension)")
    p.add_argument("--start", type=float, default=0, help="start position in seconds")
    p.add_argument("--seconds", type=float, help="stop after this many seconds (for testing)")
    a = p.parse_args()

    films = sorted(f for f in FOLDER.iterdir() if f.suffix.lower() in (".mp4", ".m4v"))
    if a.film and Path(a.film).is_file():
        films = [Path(a.film).resolve()]
        if films[0].suffix.lower() not in (".mp4", ".m4v"):
            sys.exit(f"Only .mp4 and .m4v films can be cast, not {films[0].name}.")
    elif a.film:
        films = [f for f in films if a.film.lower() in f.name.lower()]
    if not films:
        sys.exit("No matching film.")

    tv_name, _, ip, port, _ = choose_tv(a.tv)
    print(f"Playing on: {tv_name}\n")
    film = films[0] if len(films) == 1 else films[choose("Film", [f.stem for f in films], 1)]

    print("Preparing subtitles …")
    subs = subtitles(film)
    if a.sub:
        active = next((i for i, s in enumerate(subs, 1) if s[0] == a.sub), 0)
        if not active and a.sub != "none":
            sys.exit(f"No '{a.sub}' subtitle. Available: {', '.join(s[1] for s in subs) or 'none'}")
    elif a.sub_number and 1 <= a.sub_number <= len(subs):
        active = a.sub_number
    elif subs:
        active = choose("Subtitle", ["Off"] + [s[1] for s in subs], 2)
    else:
        active = 0
        print("This film has no subtitles.")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((ip, port))
        my_ip = s.getsockname()[0]
    files = {"/film.mp4": (film, "video/mp4")}
    files |= {f"/{i}.vtt": (s[2], "text/vtt; charset=utf-8") for i, s in enumerate(subs, 1)}
    server = serve(files, my_ip)
    base = f"http://{my_ip}:{server.server_address[1]}"
    tracks = [{"trackId": i, "type": "TEXT", "subtype": "SUBTITLES", "name": s[1], "language": s[0],
               "trackContentId": f"{base}/{i}.vtt", "trackContentType": "text/vtt"}
              for i, s in enumerate(subs, 1)]

    cast = pychromecast.get_chromecast_from_host((ip, port, None, None, tv_name))
    cast.wait(timeout=15)
    mc = cast.media_controller
    mc.play_media(f"{base}/film.mp4", "video/mp4", title=film.stem, current_time=a.start,
                  media_info={"tracks": tracks, "textTrackStyle": STYLE, "metadata": {"metadataType": 0, "title": film.stem}})
    mc.block_until_active(timeout=30)
    for _ in range(60):
        if mc.status.player_state in ("PLAYING", "PAUSED"):
            break
        time.sleep(0.5)
    else:
        sys.exit(f"The TV did not start playing ({mc.status.player_state}, {mc.status.idle_reason}).")

    def show(n):
        mc.update_status()
        mc.enable_subtitle(n) if n else mc.disable_subtitle()

    if active:
        show(active)
    print(f"\nPlaying: {film.stem} on {tv_name}\nspace pause · ←/→ 30 s · s next subtitle · q stop\n")

    began, old = time.time(), None
    if sys.stdin.isatty():
        old = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin)
    try:
        while a.seconds is None or time.time() - began < a.seconds:
            st = mc.status
            if st.player_state == "IDLE" and st.idle_reason:
                print(f"\nEnded ({st.idle_reason}).")
                return
            on = st.current_subtitle_tracks
            name = subs[on[0] - 1][1] if on else "off"
            print(f"\r\033[K{st.player_state.lower()} {clock(st.adjusted_current_time)} / "
                  f"{clock(st.duration)}  subtitle: {name}", end="", flush=True)
            if not old:
                time.sleep(1)
                continue
            if not select.select([sys.stdin], [], [], 1)[0]:
                continue
            key = os.read(sys.stdin.fileno(), 3).decode(errors="ignore")
            if key == " ":
                mc.play() if st.player_state == "PAUSED" else mc.pause()
            elif key in ("\033[C", "\033[D"):
                mc.seek(max((st.adjusted_current_time or 0) + (30 if key[-1] == "C" else -30), 0))
            elif key == "s" and subs:
                active = (active + 1) % (len(subs) + 1)
                show(active)
            elif key == "q":
                break
        print()
        cast.quit_app()
        time.sleep(1)
    except KeyboardInterrupt:
        print()
        cast.quit_app()
        time.sleep(1)
    finally:
        if old:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old)
        cast.disconnect()
        server.shutdown()


if __name__ == "__main__":
    main()
