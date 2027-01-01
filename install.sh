#!/bin/zsh
# Install the VLC extension, pointing at the launcher in this folder. Run again if the folder moves.
set -e
here="${0:A:h}"
target="$HOME/Library/Application Support/org.videolan.vlc/lua/extensions"
mkdir -p "$target"
LAUNCHER="$here/Cast with subtitles.command" /usr/bin/perl -pe \
  's/\@LAUNCHER\@/(my $p = $ENV{LAUNCHER}) =~ s{([\\"])}{\\$1}g; $p/e' \
  "$here/vlc/cast_with_subtitles.lua" > "$target/cast_with_subtitles.lua"
echo "Installed. Restart VLC, then use VLC > Extensions > Cast with subtitles."
