# Subtitles to Chromecast

[![Tests](https://github.com/davidadamjeff/subtitles-to-chromecast/actions/workflows/tests.yml/badge.svg)](https://github.com/davidadamjeff/subtitles-to-chromecast/actions/workflows/tests.yml)

Play local videos on a Chromecast **with their subtitles**, from a Mac. [Linux](#linux-experimental) is experimental.

VLC 3 currently drops subtitles when casting to a Chromecast
([VLC issue #19310](https://code.videolan.org/videolan/vlc/-/work_items/19310), marked as fixed for VLC 4). This sends
the original file plus the subtitles as WebVTT instead, so the picture quality stays the same. Only a video that the
TV can't play has to be converted, and you're asked first.

![The launcher's list of videos, with Continue last video at the top](docs/videos.png)

- **On its own:** double-click the launcher and pick a video. VLC isn't needed.
- **From VLC:** open a video in VLC and choose VLC > Extensions > Cast with subtitles.

## Install

You need a Mac (Apple Silicon or Intel) and a Chromecast on the same network. Paste this into Terminal:

```bash
git clone https://github.com/davidadamjeff/subtitles-to-chromecast.git ~/Movies/Chromecast && ~/Movies/Chromecast/install.sh
```

It needs two tools: [uv](https://docs.astral.sh/uv/), which runs the launcher, and [ffmpeg](https://ffmpeg.org), which
reads the subtitles. If they're missing, the installer asks whether to install them with [Homebrew](https://brew.sh). If
you don't have Homebrew either, it shows how to get it.

On a new Mac, `git` may first ask to install Apple's command line tools. Say yes, then paste the line again.

**Then put a video in `Movies/Chromecast` and double-click `Cast with subtitles.command` there.**

If VLC is installed, its extension is added too; restart VLC to see it. If you install VLC later, or move the folder, run
`install.sh` in the folder again.

**The first time you use it, macOS may ask whether Terminal can have access** to your local network, and sometimes to a
folder or to VLC. Choose Allow: without the local network, it can't find the TV. [What each question is for](#permissions).

## Use on its own

Double-click `Cast with subtitles.command`, then pick a video and a subtitle. If you have several Chromecasts, you pick one
first; Esc in the video list takes you back to them. To keep videos somewhere else, see [Settings](#settings).

Subfolders, such as one per series, show up as rows too. Enter, → or the row's number unfolds a folder, and the same
again folds it. ← folds the folder you are in.

### Continue where you stopped

Press `0` for **Continue last video**, which resumes the last video you didn't finish, with the same subtitle. If you
pick a video you've started before, you're asked whether to continue or start over. The first minute
isn't remembered, and the last 5% (at least a minute) counts as finished.

Positions are saved while you watch, so they survive the Mac or TV being switched off. They are kept only on your
computer, on a Mac in `~/Library/Application Support/subtitles-to-chromecast/positions.json`. Delete the file to forget everything.

### Videos the TV can't play

Each video is checked when you pick it. H.264 picture with AAC sound plays on every Chromecast, and starts right away. For
anything else you're told what may not work, and can choose:

- **Convert the sound**, for example from Dolby Digital. The picture is copied as it is. Usually a few minutes.
- **Convert the picture** to H.264, at most full HD. A film can take half an hour or more. HDR colours turn paler.
- **Play it as it is**, when it depends on the TV. Newer Chromecasts play HEVC, for example. Dolby sound may be silent.

The video starts on the TV as soon as the conversion is ready. Converted sound is stereo. Your own file is never changed: the converted copy is kept in
`~/Library/Caches/subtitles-to-chromecast/converted` until you've watched the video to the end, or for 30 days.

### Which subtitles are listed

First the ones inside the video, then files with its name, such as `Video.srt` or `Video.en.srt`, then other `.srt` and
`.vtt` files in the folder. Files named after another video are left out. If there are several videos in the folder, a file
that matches none of them is listed but not suggested.

### No subtitle?

The subtitle menu always has **Search online**. It opens a Google search for the video's name and "subtitles" in your
browser. Pick a site yourself and download an `.srt` or `.zip`, and the launcher spots it in Downloads and offers to use it. It is saved next to the video under the
video's name, so it's there next time too. Nothing is downloaded automatically.

### From a terminal

Give part of a video's name or the path of a video anywhere on the Mac:

```bash
"$HOME/Movies/Chromecast/Cast with subtitles.command" "Inventor" --sub eng --tv "Living Room"
"$HOME/Movies/Chromecast/Cast with subtitles.command" "/path/to/video.mp4" --start 600
```

`--tv` takes part of the TV's name, or its IP address if it isn't found. `--sub` takes a language such as `eng`, `en` or `English`, or `none`. `--start` is in seconds.

## Use from VLC

Open a video and choose VLC > Extensions > Cast with subtitles. Playback in VLC stops, and the launcher opens in a
Terminal window with the video already selected in the list, as **Fetch from VLC**. Press Enter to continue from where VLC was. The
subtitle you had on in VLC is suggested.

It works the other way around too, and without the extension: when VLC has a video open, **Fetch from VLC** shows up in
the launcher's list.

## Keys

![A video playing, with its position, subtitle and keys](docs/playing.png)

| Key | In menus | While watching |
|---|---|---|
| ↑ / ↓ | Choose | |
| Number | Pick that row | |
| Enter | Confirm | |
| Space | | Pause / play |
| ← / → | Fold / unfold a folder | Back / forward 30 s |
| S | | Choose subtitle |
| Esc | Back one step | Stop, back to the videos |
| U | Check for an update | |
| Q | Exit | Stop and exit |

Q also closes the Terminal window if you started by double-clicking. Keep the window open,
and a laptop's lid too, while watching.

## Settings

The first start creates `settings.txt` in the `Chromecast` folder, with the defaults filled in. Change a value, save, and
start the launcher again:

| Setting | Default | What it does |
|---|---|---|
| `folders` | `["."]` | Where to look for videos. `"."` is the `Chromecast` folder. With several folders, each gets its own row |
| `tv` | `""` | TV to use, by part of its name or its IP address. Empty uses the only one, or asks |
| `subtitle` | `""` | Subtitle to suggest: a language such as `"eng"`, `"en"` or `"English"`, or `"none"` |
| `subtitle_size` | `1.0` | Size of the subtitles, from 0.5 to 3 |
| `jump` | `30` | Seconds that ← and → jump |
| `downloads` | `""` | Where your browser saves downloads, for Search online. Empty is the normal Downloads folder |

For example, to add a folder and an external disk:

```toml
folders = [".", "~/Movies/Series", "/Volumes/My disk/Films"]
```

What you give on the command line goes before the settings. Updates leave the file alone. Delete it to get the defaults back.

## Updating

Press U (or Ctrl+U) in a menu. If GitHub has a newer version, the launcher shows what's new, and offers to install it and restart. It never
checks by itself, and never overwrites files you have changed in the folder. This needs a copy made with `git clone`; with a ZIP,
download the new one instead. Earlier versions are in the [changelog](CHANGELOG.md).

### Uninstalling

To uninstall, **move your videos out of the folder first**. Then delete it and
`~/Library/Application Support/org.videolan.vlc/lua/extensions/cast_with_subtitles.lua`. Saved positions are in
`~/Library/Application Support/subtitles-to-chromecast`, and converted
videos in `~/Library/Caches/subtitles-to-chromecast`.

## Permissions

No administrator rights, Accessibility or Screen Recording access are needed. (Installing Homebrew itself does ask for
an administrator password.)

Depending on the Mac, macOS may ask about the following. If you said no by mistake, change it in System Settings >
Privacy & Security.

- **Terminal wants to find devices on your local network:** needed to find the Chromecast and send it the video.
- **Terminal wants to access your Downloads, Desktop or Documents folder:** only if the videos or this
  folder are there (the same goes for external disks), or when you search online for a subtitle, to spot the file you download.
- **Terminal wants to control VLC:** only if you pick Fetch from VLC, to read the position and stop VLC.
- **Terminal wants to control Terminal:** only to close the launcher's own window when you exit. You can say no.
- **Accept incoming network connections:** only if the macOS firewall is on. The Chromecast fetches the video from the Mac.

If you downloaded this as a ZIP, macOS may block the first double-click. Allow it in System Settings > Privacy & Security.

## Troubleshooting

`--doctor` checks the setup without playing anything:

```bash
"$HOME/Movies/Chromecast/Cast with subtitles.command" --doctor
```

See [Troubleshooting](docs/troubleshooting.md) for the most common problems.

## Install with an AI agent

Paste this into Claude Code, Codex or another agent that can use your terminal:

```text
Do a security check of https://github.com/davidadamjeff/subtitles-to-chromecast. Read the code itself before you run any
of it, and tell me what you found. If it looks safe, ask me for a go-ahead, then install it by following AGENTS.md.
```

[AGENTS.md](AGENTS.md) tells the agent what to review, what the code should and shouldn't do, and how to install it.

## Linux (experimental)

The launcher also runs on Linux. It is tested on Ubuntu 22.04 and 26.04, but not yet with a real Chromecast from Linux.
[Tell me how it goes](https://github.com/davidadamjeff/subtitles-to-chromecast/issues). You need `git` and `bash`:

```bash
git clone https://github.com/davidadamjeff/subtitles-to-chromecast.git ~/Videos/Chromecast && ~/Videos/Chromecast/install.sh
```

The installer shows how to get uv and ffmpeg if they're missing. Put videos in `~/Videos/Chromecast` and start it with:

```bash
~/Videos/Chromecast/cast-with-subtitles
```

- Something wrong? Add `--doctor` to that command to check the setup, and paste the result when you
  [open an issue](https://github.com/davidadamjeff/subtitles-to-chromecast/issues).
- The VLC extension and **Fetch from VLC** are only on the Mac for now.
- If no TV is found, or the video doesn't start, a firewall may be blocking the TV. With `ufw`, let it through with its
  IP address: `sudo ufw allow from 192.168.1.50`.
- Saved positions are in `~/.local/share/subtitles-to-chromecast`, and temporary files in
  `~/.cache/subtitles-to-chromecast`.

## Limits

- Mac, and Linux as an experiment. Windows isn't supported.
- `.mp4`, `.m4v` and `.mkv` only. [Some have to be converted first](#videos-the-tv-cant-play).
- The Chromecast can't read `.mkv`, so the launcher first repackages it as a temporary `.mp4`. Picture and sound are copied
  as they are, which usually takes seconds. It needs as much free disk space as the video, and the copy is removed
  after playing.
- The check goes by the format, so a video can still turn out not to work on a certain TV.
- Text subtitles only: embedded tracks, or `.srt`/`.vtt` files in the same folder as the video.
- IPv4 only, on purpose: casting to a Chromecast over IPv6 can fail.
- While a video plays, it and its subtitles are served over plain HTTP to the local network.

## Licence

[MIT](LICENSE)
