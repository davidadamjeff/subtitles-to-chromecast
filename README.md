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

- macOS, on Apple Silicon or Intel
- `brew install uv ffmpeg` (uv downloads the Python parts on first run)
- A Chromecast on the same network

Run `./install.sh` to check that everything is there. It also adds the VLC extension if VLC is installed.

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

### No subtitle?

The subtitle menu always has **Search online**. It opens a web search for the film in your browser. Download an
`.srt` or `.zip`, and the launcher spots it in Downloads and offers to use it. It is saved next to the film under the
film's name, so it's there next time too. Nothing is downloaded automatically.

## Use from VLC

Install the extension once with the command below, then restart VLC:

```bash
./install.sh
```

Open a film and choose VLC > Extensions > Cast with subtitles. It continues from the same position
with the same subtitle, or asks for one if subtitles are off in VLC. Playback in VLC stops, and a Terminal window takes over, where you pick the TV if there are several. Run `./install.sh` again if you
move this folder.

## Keys

| Key | In menus | While watching |
|---|---|---|
| ↑ / ↓ | Choose | |
| Enter | Confirm | |
| Number | Pick that row (0 is Exit) | |
| Esc | Back or exit | |
| Space | | Pause / play |
| ← / → | | Back / forward 30 s |
| S | | Choose subtitle |
| Q | Back or exit | Stop |

Exit also closes the Terminal window if you started by double-clicking. Keep the window open and the Mac awake
while watching.

## Permissions

No administrator rights, Accessibility or Screen Recording access are needed. Depending on the Mac, macOS may ask:

- **Terminal wants to find devices on your local network:** needed to find the Chromecast and send it the film.
- **Terminal wants to access your Downloads, Desktop or Documents folder:** only if the films or this folder are there.
- **Accept incoming network connections:** only if the macOS firewall is on. The Chromecast fetches the film from the Mac.

If you downloaded this as a ZIP, macOS may block the first double-click. Allow it in System Settings > Privacy & Security.

## Limits

- `.mp4` and `.m4v` only, with codecs the Chromecast can play itself (H.264 and AAC are safe).
- Text subtitles only: embedded tracks, or `.srt`/`.vtt` files next to the film whose names start with the film's name.
- IPv4 only, on purpose: casting to a Chromecast over IPv6 can fail.
- While a film plays, it and its subtitles are served over plain HTTP to the local network.
