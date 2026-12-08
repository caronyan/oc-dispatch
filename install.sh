#!/bin/sh
# Install orca-dispatch: link the skills and the ocd tool, and give the dispatch bot its SOUL.md.
# Safe to run again. Links point into this checkout, so keep it where it is.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
bot_home="${OCD_BOT_HOME:-$HOME/.orca/bots/bot}"

link() {  # link <target> <link path>: replace an earlier link, never a real file or folder
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    echo "skip $2: a real file or folder is there"
    return
  fi
  ln -sfn "$1" "$2"
  echo "linked $2"
}

for dir in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
  [ -d "$(dirname "$dir")" ] || continue
  mkdir -p "$dir"
  for skill in "$here"/skills/orca-dispatch-*; do
    link "$skill" "$dir/$(basename "$skill")"
  done
done

mkdir -p "$HOME/.local/bin"
link "$here/bin/ocd" "$HOME/.local/bin/ocd"

if [ -d "$bot_home" ]; then
  cp "$here/bot/SOUL.md" "$bot_home/SOUL.md"
  echo "wrote $bot_home/SOUL.md"
else
  echo "no bot at $bot_home; create the 调度 bot in Orca, then run this again (or set OCD_BOT_HOME)"
fi
