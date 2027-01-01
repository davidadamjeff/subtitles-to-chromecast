#!/bin/zsh
# Check what's needed and install the VLC extension, pointing at the launcher in this folder.
# Safe to run again, for example after moving the folder.
here="${0:A:h}"
launcher="$here/Cast with subtitles.command"
target="$HOME/Library/Application Support/org.videolan.vlc/lua/extensions"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

if [[ -t 1 && -z "$NO_COLOR" ]]; then
  bold=$'\e[1m' dim=$'\e[90m' blue=$'\e[1;94m' green=$'\e[32m' yellow=$'\e[33m' red=$'\e[1;31m' off=$'\e[0m'
fi
ok()   { print -r -- "  ${green}✓${off} $1 ${dim}$2${off}" }
skip() { print -r -- "  ${yellow}–${off} $1 ${dim}$2${off}" }
fail() { print -r -- "  ${red}✗${off} $1 ${dim}$2${off}" }

print -r -- ""
print -r -- "  ${bold}Subtitles to Chromecast${off}"
print -r -- "  ${dim}Play local videos on a Chromecast, with their subtitles${off}"
print -r -- ""

missing=()
if [[ "$(uname -s)" == Darwin ]]; then ok "macOS" "$(sw_vers -productVersion)"
else fail "macOS" "this only runs on a Mac"; exit 1; fi
for tool in uv ffmpeg; do
  if command -v $tool >/dev/null; then ok "$tool" "$(command -v $tool)"
  else fail "$tool" "not installed"; missing+=$tool; fi
done

if [[ -d /Applications/VLC.app || -d "$HOME/Applications/VLC.app" ]]; then
  if mkdir -p "$target" && LAUNCHER="$launcher" /usr/bin/perl -pe \
      's/\@LAUNCHER\@/(my $p = $ENV{LAUNCHER}) =~ s{([\\"])}{\\$1}g; $p/e' \
      "$here/vlc/cast_with_subtitles.lua" > "$target/cast_with_subtitles.lua"; then
    ok "VLC extension" "installed"
    vlc=1
  else
    fail "VLC extension" "could not write to $target"; exit 1
  fi
else
  skip "VLC extension" "VLC isn't installed; the launcher works without it"
fi

print -r -- ""
if (( $#missing )); then
  print -r -- "  ${bold}One thing left:${off} ${blue}brew install ${missing}${off}"
  print -r -- ""
  exit 1
fi
print -r -- "  ${bold}Ready${off}"
print -r -- "  ${blue}❯${off} Double-click ${bold}Cast with subtitles.command${off} ${dim}in ${here/#$HOME/~}${off}"
[[ -n "$vlc" ]] && print -r -- "  ${blue}❯${off} Or restart VLC, open a video, then ${bold}VLC > Extensions > Cast with subtitles${off}"
print -r -- ""
