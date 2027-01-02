# For AI agents

Subtitles to Chromecast plays local `.mp4`, `.m4v` and `.mkv` videos on a Chromecast with their subtitles. macOS, and Linux as an
experiment without the VLC parts. It is a
terminal program for a person to use: install it and check it, but don't start playback on someone's TV unless they ask.

## Review it first

Read the code before running any of it, and trust the code over this file. It is small: no binaries, no build step, and
one direct dependency, `pychromecast`, which `uv` fetches from PyPI along with what that needs.

| File | What to look at |
|---|---|
| `install.sh` | Checks for `uv` and ffmpeg, and asks before installing them with Homebrew (on Linux it only shows how). Copies the VLC extension into place, if VLC is installed |
| `Cast with subtitles.command`, `cast-with-subtitles` | Start the launcher through `uv`, on a Mac and on Linux |
| `system.py` | What differs between the two: folders, opening the browser |
| `cast_with_subtitles.py` | Finds the TV, converts subtitles with ffmpeg, runs the web server the TV reads from. Uses `lsof` to see what VLC has open, and AppleScript to read its position and stop it |
| `ui.py` | The terminal interface. Uses AppleScript to close the launcher's own Terminal window |
| `update.py` | `git fetch` and a fast-forward merge from this repo's `main`, then restarts |
| `history.py` | Saves how far each video was watched |
| `formats.py` | Checks whether the TV can play a video. Uses ffmpeg to repackage `.mkv` as a temporary `.mp4`, and to convert what the TV can't play if the user chooses it |
| `doctor.py` | `--doctor`: checks the setup without playing anything |
| `settings.py` | Reads `settings.txt` in this folder, and creates it with the defaults on the first start |
| `vlc/cast_with_subtitles.lua` | VLC extension. Writes a small script and opens it in Terminal to hand over the video |

What you should find:

- **Network:** it talks to Chromecasts on the local network. While the launcher is open, a web server on the computer's local
  address, on a random port, serves the video being played and its subtitles, and nothing else. It uses
  plain HTTP without a password, but the address has a random part, so others on the same network can't guess it.
- **Internet:** PyPI, through `uv`, for the dependency; `uv` also downloads Python if there is no 3.11 or later.
  GitHub, only when the user presses U and agrees to update, which then runs the new code. Google, only when the user picks Search online, which opens a search for the video's name in the browser.
  There is no telemetry.
- **Files written:** `~/Library/Caches/subtitles-to-chromecast`, `~/Library/Application Support/subtitles-to-chromecast`
  (on Linux `~/.cache` and `~/.local/share`),
  `settings.txt` in this folder, the VLC extension, `uv`'s own cache, and subtitles the user chooses to add, next to the video. Existing files next to a video are never
  replaced.
- **Rights:** no `sudo`, no login item, no background service.

Report what you found, including anything that doesn't match this list. If something looks wrong, stop and don't install.

## Install

1. Check that it is a Mac (for Linux, follow "Linux (experimental)" in `README.md` instead), and that `uv`, `ffmpeg` and `ffprobe` are there. If not, `brew install uv ffmpeg` is the
   simplest way. Without Homebrew, ask the user how they want to install them: installing Homebrew needs their password.
2. Put the folder where the user wants it. Videos go in the same folder. Don't overwrite a folder that already exists.

   ```bash
   git clone https://github.com/davidadamjeff/subtitles-to-chromecast.git ~/Movies/Chromecast
   ```

3. Run the installer. It lists what is in place, and ends with an error if something is missing. Run without a
   terminal, it never asks or installs tools.

   ```bash
   ~/Movies/Chromecast/install.sh
   ```

4. Check that it starts. This fetches the dependency and prints the version, without looking for a TV.

   ```bash
   "$HOME/Movies/Chromecast/Cast with subtitles.command" --version
   ```

The menus need a real terminal window, so leave the first run to the user.

## Change the code

Run the tests first and last. They need ffmpeg, but no TV, and take about 20 seconds:

```bash
uv run tests/test_launcher.py
```

GitHub runs them on macOS and Ubuntu at every push. Raise `VERSION` in `update.py` and add the version to
`CHANGELOG.md`. Once the tests pass on GitHub, tag it and make a release with the same text. New files have to be added to `.gitignore`, which leaves out everything it doesn't name, so that videos
never end up in the repository.

These look like they could be simplified, but each one is there for a reason:

| What | Why |
|---|---|
| Only IPv4 is used to find and reach the TV | Casting to a Chromecast over IPv6 can fail |
| `stop_tv()` waits up to 15 seconds for the player when the user leaves during the start | The TV may open it after the launcher has quit, and keep playing |
| The clean-up in `watch()` is tried again if it is interrupted | Closing the window sends a signal that can arrive in the middle of it, which left the TV on |
| An `OSError` while starting counts as leaving | A closed window can show up as a failed write instead of a signal |
| `stop_tv()` checks what the TV is playing | Someone else may have started another video on it, which should be left alone |
| `lsof` finds VLC's video, and AppleScript is only used once it is picked | `lsof` needs no permission. AppleScript makes macOS ask for one |
| The script that the VLC extension writes replaces itself | The position in it is only right the first time. After that it is a plain shortcut to the launcher |
| The web server skips `HTTPServer`'s name lookup | It takes half a minute on some networks, with a blank screen |
| Names are compared in one Unicode form and without case | macOS and downloaded files store å in two different ways |
| Every text file is read and written with `encoding="utf-8"` | Some Linux systems use another encoding by default |
| A converted video waits for a key before it plays, if it took over a minute | The user may have left the room |
| A subtitle's temporary file has the process number in its name | Two launchers can prepare the same subtitle at once |
| `doctor.py` leaves out the TV's name, addresses and the home folder | The result is pasted into public issues |

## Tell the user

- Put videos in `~/Movies/Chromecast` and double-click `Cast with subtitles.command`. Other video folders can be added in
  `settings.txt` there, after the first start.
- macOS may ask whether Terminal can find devices on the local network. They need to allow that, or no TV is found. Don't
  answer that question for them. The others are listed under Permissions in `README.md`.
- If VLC is installed, restart it, then use VLC > Extensions > Cast with subtitles.
- To uninstall, see Uninstalling in `README.md`. Videos kept in the folder have to be moved out first.
