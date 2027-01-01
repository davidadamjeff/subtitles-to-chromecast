#!/bin/zsh
# Install the VLC extension, pointing at the launcher in this folder. Run again if the folder moves.
set -e
here="${0:A:h}"
target="$HOME/Library/Application Support/org.videolan.vlc/lua/extensions"
mkdir -p "$target"
LAUNCHER="$here/Cast Fernseher.command" /usr/bin/perl -pe \
  's/\@LAUNCHER\@/(my $p = $ENV{LAUNCHER}) =~ s{([\\"])}{\\$1}g; $p/e' \
  "$here/vlc/cast_fernseher.lua" > "$target/cast_fernseher.lua"
echo "Installed. Restart VLC, then use VLC > Extensions > Cast with subtitles (Fernseher)."
