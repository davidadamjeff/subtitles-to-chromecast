#!/bin/zsh
# Double-click: pick a TV, a film and a subtitle. Keep this window open while watching.
cd "${0:A:h}" || exit 1
exec caffeinate -i /opt/homebrew/bin/uv run --no-project --script cast_with_subtitles.py "$@"
