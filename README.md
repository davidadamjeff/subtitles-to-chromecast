# Subtitles to Chromecast

Play local films on a Chromecast **with their subtitles**, from a Mac.

VLC 3 drops subtitles when casting. This sends the original file plus the subtitles as WebVTT instead, so
nothing is re-encoded and the picture quality stays the same.

It works in two ways:

| | What you need |
|---|---|
| **On its own** | Just the launcher. VLC does not have to be installed. |
| **From VLC** | The launcher plus a small VLC extension that hands over the open film. |

## Requirements

- macOS on Apple Silicon, with Homebrew in `/opt/homebrew`
- `brew install uv ffmpeg` (uv downloads the Python parts on first run)
- A Chromecast on the same network

## Setup

Write the Chromecast's IPv4 address or Bonjour hostname on one line in `tv-host.txt` in this folder:

```bash
echo "192.168.1.50" > tv-host.txt
```

## Use on its own

Put films in this folder and double-click `Cast Fernseher.command`. Pick a film, then a subtitle.

It also works from a terminal, with part of a film's name or the full path of a film anywhere on the Mac:

```bash
"./Cast Fernseher.command" "Inventor" --sub eng
"./Cast Fernseher.command" "/path/to/film.mp4" --start 600
```

`--sub` takes a language code such as `eng`, or `none`. `--start` is in seconds.

## Use from VLC

Install the extension once, then restart VLC:

```bash
./install.sh
```

Open a film and choose VLC > Extensions > Cast with subtitles (Fernseher). It continues from the same position
with the same subtitle, or asks for one if subtitles are off in VLC. Playback in VLC stops, and a Terminal window takes over. Run `./install.sh` again if you
move this folder.

## Keys

| Key | Action |
|---|---|
| Space | Pause / play |
| ← / → | Back / forward 30 s |
| S | Next subtitle |
| Q | Stop |

Keep the Terminal window open and the Mac awake while watching.

## Limits

- `.mp4` and `.m4v` only, with codecs the Chromecast can play itself (H.264 and AAC are safe).
- Text subtitles only: embedded tracks, or `.srt`/`.vtt` files next to the film whose names start with the film's name.
- While a film plays, it and its subtitles are served over plain HTTP to the local network.
