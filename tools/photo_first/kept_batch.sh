#!/bin/bash
# The 2026-12-01 cast refresh (owner: "stay true to the original kept images"): per character, the full signature sheet
# set (portrait in the kept look; turnaround, expressions, props, head angles, body views on grey), then the kept-look
# portrait for every other state. The approved grey portraits are kept as portrait-grey.png. GPU-gentle via gentle.py.
#   tools/photo_first/kept_batch.sh WHO [WHO ...]      (run from the repo root)
cd "$(dirname "$0")/../.."
PY=.venv/bin/python
for who in "$@"; do
  for f in design-data/$who/wardrobe/*/portrait.png; do
    [ -f "${f%.png}-grey.png" ] || cp "$f" "${f%.png}-grey.png"
  done
  $PY tools/photo_first/gentle.py tools/design_studio.py sheets "$who" --state signature --look kept --force --redo \
    && echo "done $who signature" || echo "FAILED $who signature"
  for st in $(ls design-data/$who/wardrobe/); do
    [ "$st" = signature ] && continue
    $PY tools/photo_first/gentle.py tools/design_studio.py sheets "$who" --state "$st" --only portrait --look kept --force --redo \
      && echo "done $who $st portrait" || echo "FAILED $who $st portrait"
  done
done
echo "batch finished"
