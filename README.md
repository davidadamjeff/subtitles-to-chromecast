# Subtitles to Chromecast

Play local films on a Chromecast **with their subtitles**, from a Mac.

VLC 3 drops subtitles when casting. This sends the original file plus the subtitles as WebVTT instead, so
nothing is re-encoded and the picture quality stays the same.

It works in two ways, and one install covers both:

- **On its own:** double-click the launcher and pick a film. VLC isn't needed.
- **From VLC:** open a film in VLC and choose Extensions > Cast with subtitles.

## Install

You need a Mac (Apple Silicon or Intel), [Homebrew](https://brew.sh) and a Chromecast on the same network. Paste this
into Terminal:

```bash
brew install uv ffmpeg && git clone https://github.com/davidadamjeff/subtitles-to-chromecast.git ~/Movies/Chromecast && ~/Movies/Chromecast/install.sh
```

The launcher and your films then live in `Movies/Chromecast`. If VLC is installed, its extension is added too; restart
VLC to see it. If you install VLC later, or move the folder, run `install.sh` in the folder again.

To uninstall, delete the folder and
`~/Library/Application Support/org.videolan.vlc/lua/extensions/cast_with_subtitles.lua`.

## Choosing the TV

The launcher looks for Chromecasts on the network. If it finds several, it asks which one to use and suggests the
last one you picked; if it finds only one, it uses that. Speakers and speaker groups are left out.

If yours isn't found, give its IP address: `--tv 192.168.1.50`.

## Use on its own

Put films in the `Chromecast` folder and double-click `Cast with subtitles.command`. Pick a TV, a film and a subtitle.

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

Open a film and choose VLC > Extensions > Cast with subtitles. It continues from the same position
with the same subtitle, or asks for one if subtitles are off in VLC. Playback in VLC stops, and a Terminal window takes over, where you pick the TV if there are several.

You can also start from the other end: **Open in VLC** in the launcher's film list fetches the film VLC has open and
continues from the same position. That works without the extension.

## Keys

| Key | In menus | While watching |
|---|---|---|
| ↑ / ↓ | Choose | |
| Number | Pick that row (0 is Exit) | |
| Enter | Confirm | |
| Space | | Pause / play |
| ← / → | | Back / forward 30 s |
| S | | Choose subtitle |
| Esc | Back one step | Stop, back to the films |
| U | Check for an update | |
| Q | Exit | Stop and exit |

Exit also closes the Terminal window if you started by double-clicking. Keep the window open and the Mac awake
while watching.

## Updating

Press U (or Ctrl+U) in a menu. If GitHub has a newer version, the launcher offers to install it and restart. It never
checks by itself, and never overwrites files you have changed. This needs a copy made with `git clone`; with a ZIP,
download the new one instead.

## Permissions

No administrator rights, Accessibility or Screen Recording access are needed. Depending on the Mac, macOS may ask:

- **Terminal wants to find devices on your local network:** needed to find the Chromecast and send it the film.
- **Terminal wants to access your Downloads, Desktop or Documents folder:** only if the films or this folder are there.
- **Terminal wants to control VLC:** only if you pick Open in VLC, to read the position and stop VLC.
- **Accept incoming network connections:** only if the macOS firewall is on. The Chromecast fetches the film from the Mac.

If you downloaded this as a ZIP, macOS may block the first double-click. Allow it in System Settings > Privacy & Security.

## Limits

- `.mp4` and `.m4v` only, with codecs the Chromecast can play itself (H.264 and AAC are safe).
- Text subtitles only: embedded tracks, or `.srt`/`.vtt` files next to the film whose names start with the film's name.
- IPv4 only, on purpose: casting to a Chromecast over IPv6 can fail.
- While a film plays, it and its subtitles are served over plain HTTP to the local network.
