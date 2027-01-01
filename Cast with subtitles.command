#!/bin/zsh
# Double-click: pick a TV, a video and a subtitle. Keep this window open while watching.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null; then
  print "uv is missing. Run ${0:A:h}/install.sh to install it."
  exit 1
fi
# Hide the login lines Terminal prints first, but keep the screen when the answer is only text.
[[ "$1" == (--doctor|--version|--help|-h) ]] || printf '\e[H\e[2J\e[90m  Starting …\e[0m\n'
exec caffeinate -i uv run --quiet --no-project --script "${0:A:h}/cast_with_subtitles.py" "$@"
