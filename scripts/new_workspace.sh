#!/bin/sh
# Create a cutroom workspace and copy (never move) the raw files into raw/.
# Usage: sh scripts/new_workspace.sh <workspace> [raw-file ...]
set -eu

if [ "$#" -lt 1 ]; then
  echo "usage: sh scripts/new_workspace.sh <workspace> [raw-file ...]" >&2
  exit 2
fi

workspace=$1
shift

mkdir -p "$workspace"/{raw,audio,cuts,assets,renders,out}

for source in "$@"; do
  if [ ! -f "$source" ]; then
    echo "skip (not a file): $source" >&2
    continue
  fi
  name=$(basename "$source")
  target="$workspace/raw/$name"
  if [ -e "$target" ]; then
    echo "already there: $target"
  else
    cp -p "$source" "$target"
    echo "copied: $target"
  fi
done

echo "workspace: $(cd "$workspace" && pwd)"
