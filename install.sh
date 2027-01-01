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

if [[ "$(uname -s)" == Darwin ]]; then ok "macOS" "$(sw_vers -productVersion)"
else fail "macOS" "this only runs on a Mac"; exit 1; fi
check_tools() {
  missing=()
  if command -v uv >/dev/null; then ok "uv" "$(command -v uv)"
  else fail "uv" "not installed; it runs the launcher"; missing+=uv; fi
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then ok "ffmpeg" "$(command -v ffmpeg)"
  else fail "ffmpeg" "not installed; it reads the subtitles"; missing+=ffmpeg; fi
}
check_tools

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
  if ! command -v brew >/dev/null; then
    print -r -- "  ${bold}One thing left:${off} install ${(j: and :)missing}. The easiest way is with Homebrew:"
    print -r -- "  ${blue}1.${off} Install Homebrew from ${blue}https://brew.sh${off} ${dim}(asks for your Mac password)${off}"
    print -r -- "  ${blue}2.${off} Run this again: ${blue}${(q-)here}/install.sh${off}"
    print -r -- ""
    exit 1
  fi
  # Only ask a person: not when run by the updater or an AI agent.
  answer=n
  if [[ -t 0 && -t 1 ]]; then
    read -r "answer?  ${bold}Install ${(j: and :)missing} with Homebrew now?${off} ${dim}[Y/n]${off} " || answer=n
    print -r -- ""
  fi
  if [[ "$answer" == (|[Yy]*) ]]; then
    brew install $missing
    print -r -- ""
    check_tools
    print -r -- ""
  fi
  if (( $#missing )); then
    print -r -- "  ${bold}One thing left:${off} ${blue}brew install ${missing}${off}"
    print -r -- ""
    exit 1
  fi
fi
print -r -- "  ${bold}Ready${off}"
print -r -- "  ${blue}❯${off} Double-click ${bold}Cast with subtitles.command${off} ${dim}in ${here/#$HOME/~}${off}"
[[ -n "$vlc" ]] && print -r -- "  ${blue}❯${off} Or restart VLC, open a video, then ${bold}VLC > Extensions > Cast with subtitles${off}"
print -r -- ""
