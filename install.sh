#!/bin/sh
# Install orca-dispatch: link the skills and the ocd tool, and set up the CC and Neon bots
# (SOUL.md, plus slim settings for the Claude bot). Safe to run again. Links point into this
# checkout, so keep it where it is.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"

link() {  # link <target> <link path>: replace an earlier link, never a real file or folder
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    echo "skip $2: a real file or folder is there"
    return
  fi
  ln -sfn "$1" "$2"
  echo "linked $2"
}

# Claude Code, Codex and Antigravity each read skills from their own folder.
for dir in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.gemini/config/skills"; do
  [ -d "$(dirname "$dir")" ] || continue
  mkdir -p "$dir"
  for skill in "$here"/skills/orca-dispatch-*; do
    link "$skill" "$dir/$(basename "$skill")"
  done
done

mkdir -p "$HOME/.local/bin"
link "$here/bin/ocd" "$HOME/.local/bin/ocd"

# The bots: names and agents come from config/dispatch.json.
python3 -c "import json,sys; [print(n, b['agent']) for n, b in json.load(open(sys.argv[1]))['bots'].items()]" \
  "$here/config/dispatch.json" | while read -r name agent; do
  if "$here/bin/ocd" bot home "$name" >/dev/null 2>&1; then
    # </dev/null: setup runs claude, which would otherwise read the rest of this loop's input.
    "$here/bin/ocd" bot setup "$name" --agent "$agent" --soul "$here/bot/$name.md" </dev/null
  else
    echo "no bot named $name in Orca yet; create it, then run this again"
  fi
done
