#!/usr/bin/env bash
# run_demo.sh: run the demo inside the kit's .venv (no need to activate it).
#
#   bash run_demo.sh                       guided demo, 7 steps, Enter between each
#   bash run_demo.sh --offline --skip-bq   placeholder images, no API, no cost
#   bash run_demo.sh --hook-id abc123      show that piece's record in the last step
#   bash run_demo.sh --notes               add a one-line note on what each step shows
#   bash run_demo.sh lineage <command>     run one lineage_demo.py command, e.g.
#   bash run_demo.sh lineage list
#   bash run_demo.sh lineage generate --prompt-id miami_deco --open

cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "No .venv yet. Run bash setup.sh first."
  exit 1
fi
# Offline runs keep their placeholders apart from your real pieces
for a in "$@"; do
  if [ "$a" = "--offline" ] && [ -z "${LINEAGE_STORE:-}" ]; then export LINEAGE_STORE=lineage_rehearsal; fi
done
if [ "${1:-}" = "lineage" ]; then
  shift
  exec .venv/bin/python lineage_demo.py "$@"
fi
exec .venv/bin/python guided_demo.py "$@"
