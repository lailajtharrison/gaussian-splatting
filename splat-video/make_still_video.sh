#!/usr/bin/env bash
# Stills pipeline: each image -> one SHARP splat -> a slow camera move through it, on black.
#
#   splat-video/make_still_video.sh image1.png [image2.png ...]
#   splat-video/make_still_video.sh path/to/folder_of_images
#
# Optional settings (put them before the command, e.g. MOVE=push LENGTH=45 splat-video/make_still_video.sh art.png):
#   MOVE=float     camera move: push, pull, drift, orbit, rise, float (see README)
#   LENGTH=30      length of each video, in seconds
#   FPS=30         output frame rate (smoother is free here: the splat is made once)
#   AMOUNT=        how far the camera travels (blank = safe default for that move)
#   LOOP=1         camera returns to its start so the clip loops cleanly (0 = one-way move)
#   CUT=55         background cut for the floating version (lower = cut more)
set -euo pipefail

[[ $# -gt 0 ]] || { echo "usage: make_still_video.sh image.png [more images...] | folder"; exit 1; }
MOVE="${MOVE:-float}"; LENGTH="${LENGTH:-30}"; FPS="${FPS:-30}"; AMOUNT="${AMOUNT:-}"
LOOP="${LOOP:-1}"; CUT="${CUT:-55}"

REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="$REPO/.context/ml-sharp/.venv/bin/python"
SHARP="$REPO/.context/ml-sharp/.venv/bin/sharp"
[[ -x "$SHARP" ]] || { echo "SHARP isn't installed yet. Run the Setup steps in splat-video/README.md first."; exit 1; }

WORK="$REPO/.context/stills/run_$(date +%Y%m%d_%H%M%S)"
OUT="$REPO/output"
mkdir -p "$WORK/in" "$WORK/splats" "$OUT"

# Gather images (files and/or folders) into one input folder so SHARP loads its model once.
for arg in "$@"; do
  if [[ -d "$arg" ]]; then
    find "$arg" -maxdepth 1 -type f \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \) \
      -exec cp {} "$WORK/in/" \;
  elif [[ -f "$arg" ]]; then
    cp "$arg" "$WORK/in/"
  else
    echo "Not found: $arg"; exit 1
  fi
done
NIMG=$(find "$WORK/in" -type f | wc -l | tr -d ' ')
[[ "$NIMG" -gt 0 ]] || { echo "No images found (png, jpg, jpeg, webp)."; exit 1; }

echo "==> 1/3 Turning $NIMG image(s) into 3D splats (about 7 s each)"
if ! "$SHARP" predict -i "$WORK/in" -o "$WORK/splats" > "$WORK/sharp.log" 2>&1; then
  echo "SHARP failed. Last lines of $WORK/sharp.log:"
  tail -20 "$WORK/sharp.log"
  exit 1
fi
NSPLATS=$(find "$WORK/splats" -name '*.ply' | wc -l | tr -d ' ')
if [[ "$NSPLATS" -ne "$NIMG" ]]; then
  echo "SHARP made $NSPLATS splats for $NIMG images. Last lines of $WORK/sharp.log:"
  tail -20 "$WORK/sharp.log"
  exit 1
fi

RENDER_ARGS=(--seconds "$LENGTH" --fps "$FPS" --move "$MOVE")
[[ -n "$AMOUNT" ]] && RENDER_ARGS+=(--amount "$AMOUNT")
[[ "$LOOP" == "1" ]] && RENDER_ARGS+=(--loop)

echo "==> 2/3 Cutting away backgrounds for the floating versions"
# --smooth 1 = every splat uses its own depth percentile. These are unrelated stills,
# so no cut depth may be shared or smoothed across files (unlike the video pipeline).
# Hide the per-file "kept" lines but let the summary and WARNINGs through.
"$PY" "$REPO/splat-video/depth_cut.py" "$WORK/splats" "$WORK/splats_cut" --pct "$CUT" --smooth 1 | grep -v ' kept '

echo "==> 3/3 Rendering ${LENGTH}s '$MOVE' videos at $FPS fps"
for ply in "$WORK"/splats/*.ply; do
  name="$(basename "${ply%.ply}")"; name="${name// /_}"
  "$PY" "$REPO/splat-video/render_video.py" "$ply" "$OUT/${name}_${MOVE}_full.mp4" "${RENDER_ARGS[@]}" | tail -1
  "$PY" "$REPO/splat-video/render_video.py" "$WORK/splats_cut/$(basename "$ply")" \
    "$OUT/${name}_${MOVE}_floating.mp4" "${RENDER_ARGS[@]}" --depth-from "$ply" | tail -1
done

echo
echo "Done! Your videos are in: $OUT"
echo "  *_full.mp4      whole scene"
echo "  *_floating.mp4  background removed, foreground floats on black"
open "$OUT"
