"""A small full-screen terminal interface: header with logo, arrow-key menus, spinner and player view."""
import os, re, select, shutil, subprocess, sys, termios, textwrap, threading, time, tty, unicodedata

import settings

TRUECOLOR = os.environ.get("COLORTERM") in ("truecolor", "24bit")
GRADIENT = [(66, 133, 244), (124, 92, 240), (217, 70, 160), (245, 130, 60)]
LOGO = ["▄▄▄▄▄▄▄▄▄▄▄▄▄▄",
        "█            █",
        "█  ▄▄▄▄  ▄▄  █",
        "█  ▄▄  ▄▄▄▄  █",
        "▀▀▀▀▀▀██▀▀▀▀▀▀"]
KEYS = {"\033[A": "up", "\033[B": "down", "\033[C": "right", "\033[D": "left", "\033OA": "up", "\033OB": "down",
        "\033OC": "right", "\033OD": "left", "\r": "enter", "\n": "enter", "\033": "esc", " ": "space", "\x15": "u"}


def paint(text, code):
    return text if "NO_COLOR" in os.environ else f"\033[{code}m{text}\033[0m"


def dim(t): return paint(t, "90")
def bold(t): return paint(t, "1")
def accent(t): return paint(t, "1;94")
def good(t): return paint(t, "32")
def bad(t): return paint(t, "1;31")


def gradient(text, width=None, offset=0):
    """Colour text from left to right; width is the length the whole gradient spans."""
    span, out = max((width or len(text)) - 1, 1), []
    for i, ch in enumerate(text):
        pos = min((i + offset) / span, 1) * (len(GRADIENT) - 1)
        a, b = GRADIENT[int(pos)], GRADIENT[min(int(pos) + 1, len(GRADIENT) - 1)]
        r, g, bl = (round(x + (y - x) * (pos % 1)) for x, y in zip(a, b))
        code = f"38;2;{r};{g};{bl}" if TRUECOLOR else \
            f"38;5;{16 + 36 * round(r / 51) + 6 * round(g / 51) + round(bl / 51)}"
        out.append(ch if ch == " " else paint(ch, code))
    return "".join(out)


def cells(ch):
    return 0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def width(text):
    return sum(map(cells, re.sub(r"\033\[[0-9;]*m", "", text)))


def fit(text, limit):
    """Shorten plain text to the given number of columns."""
    if width(text) <= limit:
        return text
    out = ""
    for ch in text:
        if width(out) + cells(ch) > limit - 1:
            break
        out += ch
    return out + "…"


CHANGED = "changed"


class Quit(Exception):
    """The user chose to leave the program."""


class App:
    def __init__(self, title, version="", info=(), update=None):
        self.title, self.version, self.info, self.update, self.keys = title, version, list(info), update, []
        self.fd, self.old = sys.stdin.fileno(), None

    def __enter__(self):
        self.old = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        sys.stdout.write(f"\033[?1049h\033[?25l\033]0;{self.title}\007")
        return self

    def __exit__(self, *_):
        try:
            sys.stdout.write("\033[?25h\033[?1049l")
            sys.stdout.flush()
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
        except (OSError, termios.error):
            pass  # the window is already gone

    def draw(self, body, hints, status=""):
        cols, rows = shutil.get_terminal_size()
        cols = min(cols, 100)
        side = [f"{bold(fit(self.title, cols - 20))} {dim(self.version)}"] + [dim(fit(line, cols - 20)) for line in self.info]
        lines = [""]
        for i, row in enumerate(LOGO):
            lines.append(f"  {gradient(row)}   {side[i] if i < len(side) else ''}" if cols >= 50
                         else f"  {side[i] if i < len(side) else ''}")
        rule = dim("─" * cols)
        foot = "  " + dim(" · ").join(f"{accent(k)} {dim(what)}" for k, what in hints)
        gap = cols - width(foot) - width(status) - 1
        if status and gap > 0:
            foot += " " * gap + dim(status)
        lines += ["", rule, "", *body, "", rule, foot]
        sys.stdout.write("\033[H" + "\033[K\n".join(lines[:rows]) + "\033[K\033[J")
        sys.stdout.flush()

    def key(self, timeout):
        """Return the next key's name, or None if none was pressed in time."""
        if not self.keys:
            if not select.select([self.fd], [], [], timeout)[0]:
                return None
            data = os.read(self.fd, 64)
            if not data:
                raise KeyboardInterrupt
            self.keys = re.findall(r"\033[\[O][0-9;]*[A-Za-z~]|.", data.decode(errors="ignore"), re.S)
        k = self.keys.pop(0) if self.keys else ""
        return KEYS.get(k, k.lower())

    def menu(self, question, options, selected=0, back="back", zero=False, update=True, tree=False, head=0, changed=None):
        """Let the user pick one of [(label, detail)]. Returns its index, or None for Esc.

        Esc goes back one step; on the first screen, where back is None, it does nothing. Q raises Quit.

        Rows are numbered from 1, or from 0 with zero. The first head rows are set apart. Typing a number picks that
        row: at once if no longer number could be meant, otherwise after a short pause.

        If changed is given, it is asked every second. When it says yes, CHANGED is returned, and self.selected has
        the row, so that the menu can be shown again with new contents.

        In a tree, Left returns -1 - index, to fold the folder there, instead of going back.
        """
        first = 0 if zero else 1
        last, typed = len(options) - 1 + first, ""
        digits = len(str(last))
        update = update and self.update
        hints = [("↑/↓", "choose"), (f"{first}-9", "pick"), ("enter", "confirm"), *([("esc", back)] if back else []),
                 *([("u", "update")] if update else []), ("q", "exit")]
        while True:
            cols, rows = shutil.get_terminal_size()
            room = min(cols, 100) - 8 - digits
            show = max(3, min(len(options), rows - 15))
            top = min(max(selected - show // 2, 0), len(options) - show) if len(options) > show else 0
            # The rows set apart get a label column of their own.
            columns = [min(max((width(o[0]) for o in part), default=0), room - 12)
                       for part in (options[:head], options[head:])]
            body = [f"  {bold(question)}", ""]
            for i, (label, detail) in list(enumerate(options))[top:top + show]:
                labels = columns[i >= head]
                text = fit(label, labels)
                text += " " * (labels - width(text) + 3)
                number = f"{i + first}.".rjust(digits + 1)
                body.append(f"  {accent(f'❯ {number} {text}') if i == selected else f'  {dim(number)} {text}'}"
                            f"{dim(fit(detail, max(room - labels - 3, 1)))}")
                if i == head - 1:
                    body.append("")
            self.draw(body, hints, f"{selected + first}/{last}" if len(options) > show else "")
            k = self.key(0.8 if typed else 1)
            if k is None and typed:
                return selected
            if k is None and changed and changed():
                self.selected = selected
                return CHANGED
            if k and k in "0123456789":
                number = int(typed + k)
                if first <= number <= last:
                    typed, selected = typed + k, number - first
                    if number == 0 or number * 10 > last:
                        return selected
                continue
            typed = ""
            if k in ("up", "k"):
                selected = (selected - 1) % len(options)
            elif k in ("down", "j"):
                selected = (selected + 1) % len(options)
            elif k in ("enter", "right"):
                return selected
            elif k == "left" and tree:
                return -1 - selected
            elif k in ("esc", "left") and back:
                return None
            elif k == "q":
                raise Quit
            elif k == "u" and update:
                self.update(self)

    def waiting(self, frame, message, details=(), back=None):
        """Draw one frame of a spinner with a message."""
        room = min(shutil.get_terminal_size().columns, 100) - 6
        self.draw([f"  {accent('⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[frame % 10])} {fit(message, room)}"] +
                  [f"    {dim(fit(d, room))}" for d in details], [("esc", back), ("q", "exit")] if back else [("ctrl+c", "exit")])

    def wait(self, message, work):
        """Show a spinner while work() runs in the background, then return its result."""
        box = {}

        def run():
            try:
                box["result"] = work()
            except BaseException as e:
                box["error"] = e

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        frame = 0
        while thread.is_alive():
            self.waiting(frame, message)
            frame += 1
            thread.join(0.08)
        if "error" in box:
            raise box["error"]
        return box["result"]

    def notice(self, message, ok=True, then="back"):
        """Show a message until the user presses a key, and return that key."""
        room = min(shutil.get_terminal_size().columns, 100) - 6
        lines = [line for part in str(message).split("\n") for line in textwrap.wrap(part, room) or [""]]
        self.keys = []
        while True:
            self.draw([f"  {good('✓') if ok else bad('✗')} {line}" if i == 0 else f"    {line}"
                       for i, line in enumerate(lines)], [("any key", then), *([("q", "exit")] if then == "search again" else [])])
            key = self.key(1)
            if key:
                return key

    def player(self, video, state, position, duration, subtitle, back):
        cols = min(shutil.get_terminal_size().columns, 100)
        times = f"{clock(position)} / {clock(duration)}"
        bar = max(cols - 4, 10)
        done = round(bar * min(position / duration, 1)) if duration else 0
        line = gradient("━" * done, bar) + dim("─" * (bar - done))
        icon = {"playing": good("▶"), "paused": paint("❚❚", "33")}.get(state, accent("◌"))
        left = f"  {icon} {state.capitalize()}   {dim('Subtitle')} {subtitle}"
        ends = time.strftime("ends %H:%M", time.localtime(time.time() + duration - position)) \
            if duration and state == "playing" else ""
        self.draw([f"  {bold(fit(video, cols - 4))}", "", f"  {line}",
                   f"  {times}{dim(ends.rjust(max(bar - len(times), 0)))}", "", left],
                  [("space", "pause" if state != "paused" else "play"), ("←/→", f"{settings.jump:g} s"), ("s", "subtitle"),
                   ("esc", back), ("q", "exit")])


def close_window():
    """Close this Terminal window once its shell has ended.

    A double-clicked .command ends its shell, which leaves a dead window behind. If the launcher was typed
    into a shell instead, that shell lives on and the window is left alone.
    """
    if os.environ.get("TERM_PROGRAM") != "Apple_Terminal":
        return
    try:
        terminal = os.ttyname(0)
    except OSError:
        return  # the window is already gone
    script = f'''repeat 20 times
        delay 0.25
        tell application "Terminal"
            repeat with w in windows
                try
                    if (count tabs of w) is 1 and tty of tab 1 of w is "{terminal}" ¬
                        and (count processes of tab 1 of w) is 0 then
                        close w saving no
                        return
                    end if
                end try
            end repeat
        end tell
    end repeat'''
    subprocess.Popen(["/usr/bin/osascript", "-e", script], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def clock(seconds):
    s = int(seconds or 0)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"
