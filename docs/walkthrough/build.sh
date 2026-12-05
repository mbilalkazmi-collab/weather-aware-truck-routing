#!/usr/bin/env bash
# Merges the narration clips onto the recorded video at the scene offsets in timeline.json.
# Usage: docs/walkthrough/build.sh <audio-dir> <out-dir-with-video-and-timeline> <output.mp4>
set -euo pipefail
AUDIO=$1
OUT=$2
DEST=$3
VIDEO=$(ls -t "$OUT"/*.webm | head -1)

inputs=()
filters=""
labels=""
i=1
while IFS=$'\t' read -r id start; do
  inputs+=(-i "$AUDIO/$id.aiff")
  ms=$(python3 -c "print(int(float('$start')*1000) + 500)")
  filters+="[$i:a]adelay=${ms}|${ms}[a$i];"
  labels+="[a$i]"
  i=$((i + 1))
done < <(python3 -c "import json,sys; [print(f\"{s['id']}\t{s['start']}\") for s in json.load(open('$OUT/timeline.json'))]")
n=$((i - 1))

ffmpeg -y -loglevel error -i "$VIDEO" "${inputs[@]}" \
  -filter_complex "${filters}${labels}amix=inputs=${n}:normalize=0[aout]" \
  -map 0:v -map "[aout]" -c:v libx264 -preset medium -crf 26 -pix_fmt yuv420p \
  -c:a aac -b:a 128k -movflags +faststart "$DEST"
echo "wrote $DEST"
