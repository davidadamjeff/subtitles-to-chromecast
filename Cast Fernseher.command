#!/bin/zsh
# Double-click: pick a film and subtitle, play it on the TV. Keep this window open while watching.
cd "${0:A:h}" || exit 1
exec caffeinate -i /opt/homebrew/bin/uv run --no-project --script cast_fernseher.py "$@"
