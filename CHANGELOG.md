# Changelog

The newest version is first. Press U in a menu to update, and pick What's new to read this before you do.

## v1.19

- Play it as it is now warns that there may be no sound, when the TV may not be able to play the sound
- A converted video starts on the TV as soon as it's ready, however long it took

## v1.18

- Every video is checked when you pick it. If the TV may not be able to play the picture or the sound, you're told before it starts
- Offers to convert such a video, or only its sound, which usually takes a few minutes
- A converted video is kept until you've watched it, so it only has to be converted once
- If the TV refuses a video, you're back at the list instead of the launcher ending

## v1.17

- A damaged video, or one that has disappeared, gives a message instead of ending the launcher
- If ffmpeg is missing, the message stays on screen instead of closing with the window
- Hidden files that macOS leaves on other disks no longer get in the way of subtitles
- A downloaded subtitle can't end up with another video
- Fetch from VLC finds the position also when the video has a title of its own inside
- `--sub` also applies to Continue last video

## v1.16

- No more blank screen for half a minute on networks where looking up the computer's name is slow

## v1.15

- `--doctor` checks that everything needed is in place, without playing anything
- What's new can be read before updating
- A troubleshooting page, and tests that run on macOS and Ubuntu at every change

## v1.14

- Plays `.mkv`, repackaged as a temporary `.mp4` without re-encoding
- Several subtitles in the same language are told apart by their titles
- Two launchers preparing the same subtitle no longer clash

## v1.13

- Subtitles and searches match whatever the case, and however å is stored
- The address the TV fetches the video from has a random part
- `--tv` no longer looks up names on the internet

## v1.12

- Every subtitle file in the video's folder is listed, unless it belongs to another video
- `eng`, `en` and `English` mean the same language

## v1.11

- `settings.txt`, for video folders, TV, subtitle, subtitle size, jump length and downloads

## v1.10

- The TV is stopped also when it starts slowly, still reports an older video, or has lost contact
- "Show 1" no longer gets the subtitles of "Show 10"
- VLC keeps playing until you have chosen where to start

## v1.9

- Closing the window always stops the TV
- Quick presses on ← and → add up

## v1.8

- Searching by name suggests the first match
- Tested on Ubuntu

## v1.7

- Runs on Linux, as an experiment

## v1.6

- Starts in the normal menus, with 0 for the last video
- The installer offers to install uv and ffmpeg
- First public version

## v1.5

- Downloaded files without subtitles in them are refused
- Fetch from VLC is only shown when VLC has a video open

## v1.4

- Continue last video

## v1.3

- Always asks before continuing where you stopped

## v1.2

- Subfolders unfold in the list
- Continues where you stopped

## v1.1

- Esc steps back to the TVs, and Fetch from VLC comes first

## v1.0

- Menus, online subtitle search, Fetch from VLC and updating with U
