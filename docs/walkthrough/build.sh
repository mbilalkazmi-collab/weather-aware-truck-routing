#!/usr/bin/env bash
# Merges the narration clips onto the recorded video at the scene offsets in timeline.json.
# Usage: docs/walkthrough/build.sh <audio-dir> <out-dir-with-video-and-timeline> <output.mp4>
set -euo pipefail
AUDIO=$1
OUT=$2
DEST=$3
[[ -f "$OUT/timeline.json" ]] || { echo "missing $OUT/timeline.json" >&2; exit 1; }

# Newest recording, and one "id<TAB>start-ms" line per scene (narration starts 0.5 s into its scene).
VIDEO=$(python3 -c 'import glob, os, sys; print(max(glob.glob(os.path.join(sys.argv[1], "*.webm")), key=os.path.getmtime))' "$OUT")
SCENES=$(python3 -c 'import json, sys; [print(s["id"], int(s["start"] * 1000) + 500, sep="\t") for s in json.load(open(sys.argv[1]))]' "$OUT/timeline.json")

inputs=()
filters=""
labels=""
i=1
while IFS=$'\t' read -r id ms; do
  inputs+=(-i "$AUDIO/$id.aiff")
  filters+="[$i:a]adelay=${ms}|${ms}[a$i];"
  labels+="[a$i]"
  i=$((i + 1))
done <<< "$SCENES"
n=$((i - 1))

ffmpeg -y -loglevel error -i "$VIDEO" "${inputs[@]}" \
  -filter_complex "${filters}${labels}amix=inputs=${n}:normalize=0[aout]" \
  -map 0:v -map "[aout]" -c:v libx264 -preset medium -crf 26 -pix_fmt yuv420p \
  -c:a aac -b:a 128k -movflags +faststart "$DEST"
echo "wrote $DEST"
