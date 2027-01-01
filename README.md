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

## Choosing the TV

The launcher looks for Chromecasts on the network. If it finds several, it asks which one to use and suggests the
last one you picked; if it finds only one, it uses that. Speakers and speaker groups are left out.

If yours isn't found, give its IP address: `--tv 192.168.1.50`.

## Use on its own

Put films in this folder and double-click `Cast with subtitles.command`. Pick a TV, a film and a subtitle.

It also works from a terminal, with part of a film's name or the full path of a film anywhere on the Mac:

```bash
"./Cast with subtitles.command" "Inventor" --sub eng --tv "Living Room"
"./Cast with subtitles.command" "/path/to/film.mp4" --start 600
```

`--tv` takes part of the TV's name or its IP address. `--sub` takes a language code such as `eng`, or `none`. `--start` is in seconds.

## Use from VLC

Install the extension once, then restart VLC:

```bash
./install.sh
```

Open a film and choose VLC > Extensions > Cast with subtitles. It continues from the same position
with the same subtitle, or asks for one if subtitles are off in VLC. Playback in VLC stops, and a Terminal window takes over, where you pick the TV if there are several. Run `./install.sh` again if you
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
- IPv4 only, on purpose: casting to a Chromecast over IPv6 can fail.
- While a film plays, it and its subtitles are served over plain HTTP to the local network.
