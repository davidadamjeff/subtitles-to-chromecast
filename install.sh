#!/usr/bin/env bash
# Check what's needed, and on a Mac install the VLC extension, pointing at the launcher in this folder.
# Safe to run again, for example after moving the folder. Works with the old bash that comes with macOS.
here="$(cd "$(dirname "$0")" && pwd -P)" || exit 1
short="$here"
[[ "$here" == "$HOME"/* ]] && short="~${here#"$HOME"}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

if [[ -t 1 && -z "$NO_COLOR" ]]; then
  bold=$'\e[1m' dim=$'\e[90m' blue=$'\e[1;94m' green=$'\e[32m' yellow=$'\e[33m' red=$'\e[1;31m' off=$'\e[0m'
fi
say()  { printf '%s\n' "${1:+  }$1"; }
ok()   { say "${green}✓${off} $1 ${dim}$2${off}"; }
skip() { say "${yellow}–${off} $1 ${dim}$2${off}"; }
fail() { say "${red}✗${off} $1 ${dim}$2${off}"; }

say
say "${bold}Subtitles to Chromecast${off}"
say "${dim}Play local videos on a Chromecast, with their subtitles${off}"
say

system="$(uname -s)"
case "$system" in
  Darwin) ok "macOS" "$(sw_vers -productVersion)" ;;
  Linux)  ok "Linux" "$(. /etc/os-release 2>/dev/null; printf '%s' "${PRETTY_NAME:-unknown}"), experimental" ;;
  *)      fail "$system" "only Mac and Linux are supported"; exit 1 ;;
esac

check_tools() {
  missing=()
  if command -v uv >/dev/null; then ok "uv" "$(command -v uv)"
  else fail "uv" "not installed; it runs the launcher"; missing+=(uv); fi
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then ok "ffmpeg" "$(command -v ffmpeg)"
  else fail "ffmpeg" "not installed; it reads the subtitles"; missing+=(ffmpeg); fi
}
check_tools

vlc=
if [[ "$system" == Linux ]]; then
  skip "VLC extension" "only on the Mac for now"
elif [[ -d /Applications/VLC.app || -d "$HOME/Applications/VLC.app" ]]; then
  target="$HOME/Library/Application Support/org.videolan.vlc/lua/extensions"
  if mkdir -p "$target" && LAUNCHER="$here/Cast with subtitles.command" /usr/bin/perl -pe \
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
say

if (( ${#missing[@]} )) && [[ "$system" == Linux ]]; then
  say "${bold}Left to install:${off}"
  for tool in "${missing[@]}"; do
    how="with your package manager"
    if [[ $tool == uv ]]; then how="https://docs.astral.sh/uv/getting-started/installation/"
    elif command -v apt-get >/dev/null; then how="sudo apt install ffmpeg"
    elif command -v dnf >/dev/null; then how="sudo dnf install ffmpeg-free"
    elif command -v pacman >/dev/null; then how="sudo pacman -S ffmpeg"
    elif command -v zypper >/dev/null; then how="sudo zypper install ffmpeg"; fi
    say "${blue}❯${off} $tool: ${blue}$how${off}"
  done
  say
  exit 1
fi

if (( ${#missing[@]} )); then
  names="${missing[*]}"
  names="${names/ / and }"
  if ! command -v brew >/dev/null; then
    say "${bold}One thing left:${off} install $names. The easiest way is with Homebrew:"
    say "${blue}1.${off} Install Homebrew from ${blue}https://brew.sh${off} ${dim}(asks for your Mac password)${off}"
    say "${blue}2.${off} Run this again: ${blue}$(printf '%q' "$here/install.sh")${off}"
    say
    exit 1
  fi
  # Only ask a person: not when run by the updater or an AI agent.
  answer=n
  if [[ -t 0 && -t 1 ]]; then
    read -r -p "  ${bold}Install $names with Homebrew now?${off} ${dim}[Y/n]${off} " answer || answer=n
    say
  fi
  if [[ -z "$answer" || "$answer" == [Yy]* ]]; then
    brew install "${missing[@]}"
    say
    check_tools
    say
  fi
  if (( ${#missing[@]} )); then
    say "${bold}One thing left:${off} ${blue}brew install ${missing[*]}${off}"
    say
    exit 1
  fi
fi

say "${bold}Ready${off}"
if [[ "$system" == Linux ]]; then
  say "${blue}❯${off} Put videos in $short, then run ${bold}$(printf '%q' "$here/cast-with-subtitles")${off}"
else
  say "${blue}❯${off} Double-click ${bold}Cast with subtitles.command${off} ${dim}in $short${off}"
  [[ -n "$vlc" ]] && say "${blue}❯${off} Or restart VLC, open a video, then ${bold}VLC > Extensions > Cast with subtitles${off}"
fi
say
