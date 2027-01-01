#!/bin/zsh
# Double-click: pick a TV, a video and a subtitle. Keep this window open while watching.
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null; then
  print "uv is missing. Run ./install.sh to see what to install."
  exit 1
fi
# Hide the login lines Terminal prints first.
printf '\e[H\e[2J\e[90m  Starting …\e[0m\n'
exec caffeinate -i uv run --quiet --no-project --script cast_with_subtitles.py "$@"
