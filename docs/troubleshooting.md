# Troubleshooting

Start with the built-in check. It plays nothing, and shows what is missing:

```bash
"$HOME/Movies/Chromecast/Cast with subtitles.command" --doctor
```

On Linux:

```bash
~/Videos/Chromecast/cast-with-subtitles --doctor
```

If that doesn't help, [open an issue](https://github.com/davidadamjeff/subtitles-to-chromecast/issues) and paste the
result. It leaves out the TV's name, network addresses and your user name, but it does show the names of your video folders.

## "No Chromecast with a screen answered"

- Is the TV on, and on the same network as the computer? Guest networks often keep devices apart.
- Mac: turn on Terminal in System Settings > Privacy & Security > Local Network, then start the launcher again.
- A VPN can hide the local network. Try without it.
- If you know the TV's IP address, set it in `settings.txt`: `tv = "192.168.1.50"`.

## "The TV did not start playing"

The TV was found, but didn't play the video. Either it couldn't fetch the video, or it can't play the format.

- **Mac with the firewall on:** allow incoming connections when macOS asks. If you said no, change it in System Settings >
  Network > Firewall > Options.
- **Linux with `ufw`:** let the TV through: `sudo ufw allow from 192.168.1.50`, with the TV's address.
- **The format:** try another video. H.264 picture with AAC sound is safe; older Chromecasts can't play HEVC.

## Picture but no sound, or "can't play the sound"

The sound is probably Dolby (AC-3, E-AC-3) or DTS, which many TVs can't play through a Chromecast. This makes a new file
with AAC sound. The picture is copied as it is:

```bash
ffmpeg -i "Film.mkv" -map 0:v:0 -map 0:a:0 -map "0:s?" -c copy -c:a aac -ac 2 "Film AAC.mkv"
```

## "can't play the picture"

Chromecasts can't play 10-bit H.264 or older formats such as MPEG-4 (DivX, Xvid). The video has to be re-encoded, for
example with [HandBrake](https://handbrake.fr).

## A subtitle isn't listed

- It has to be an `.srt` or `.vtt` file in the same folder as the video, or a text track inside it. Picture-based
  subtitles (PGS, VobSub) can't be shown.
- A file that starts with the name of another video in the folder is taken to belong to that one.

## "no subtitles could be read from it"

The file is empty, or something else, often a web page saved by mistake. Download it again.

## Strange letters in the subtitles

The launcher reads UTF-8, UTF-16 and Western European (Windows-1252). Save files in another encoding as UTF-8: open
them in a text editor, then choose UTF-8 when you save.

## macOS won't open the launcher

If you downloaded a ZIP, the first double-click may be blocked. Go to System Settings > Privacy & Security and choose Open
Anyway. A copy made with `git clone` isn't blocked.

## Nothing happens in VLC

- Restart VLC after installing or updating, then look under VLC > Extensions.
- If the folder has been moved, run `install.sh` in it again. The extension remembers where the launcher is.
- Picked Fetch from VLC, but it doesn't know the position? Allow Terminal to control VLC in System Settings >
  Privacy & Security > Automation.

## The video stops when the computer sleeps

The TV fetches the video from the computer the whole time. Keep the window open, and a laptop's lid too.
