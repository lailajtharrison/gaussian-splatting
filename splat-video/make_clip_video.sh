#!/usr/bin/env bash
# One-command pipeline: clip -> SHARP splats per frame -> splat-look video on black.
#
#   splat-video/make_clip_video.sh path/to/clip.mp4
#
# Optional settings (put them before the command, e.g. FPS=24 SWAY=0.08 splat-video/make_clip_video.sh clip.mp4):
#   FPS=12        frames per second to process (higher = smoother, slower)
#   START=0       where to start in the clip, in seconds
#   DURATION=     how many seconds to process (default: whole clip)
#   SWAY=0.06     side-to-side camera drift (more = more depth, more holes)
#   PUSH=0.08     slow push-in
#   CUT=55        background cut for the floating version (lower = cut more)
#   LOOP=1        camera ends where it started so the clip loops cleanly (0 = one-way drift)
#   VIEWS=front   comma-separated camera sides to render: front,left,right,high,low,back
#                 (more than one gives one video per view, e.g. name_full_left.mp4)
set -euo pipefail

CLIP="${1:?usage: make_clip_video.sh path/to/clip.mp4}"
FPS="${FPS:-12}"; START="${START:-0}"; DURATION="${DURATION:-}"
SWAY="${SWAY:-0.06}"; PUSH="${PUSH:-0.08}"; CUT="${CUT:-55}"; LOOP="${LOOP:-1}"
VIEWS="${VIEWS:-front}"

REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="$REPO/.context/ml-sharp/.venv/bin/python"
SHARP="$REPO/.context/ml-sharp/.venv/bin/sharp"
[[ -x "$SHARP" ]] || { echo "SHARP isn't installed yet. Run the Setup steps in splat-video/README.md first."; exit 1; }

# Strip the extension only after taking the basename, so dots in directory names survive.
NAME="$(basename "$CLIP")"; NAME="${NAME%.*}"; NAME="${NAME// /_}"
WORK="$REPO/.context/runs/$NAME"
OUT="$REPO/output"
mkdir -p "$WORK/frames" "$OUT"

LOOPARG=""
if [[ "$LOOP" == "1" ]]; then LOOPARG="--loop"; fi
VIEWARGS=""
IFS=',' read -ra VIEW_LIST <<< "$VIEWS"
for v in "${VIEW_LIST[@]}"; do VIEWARGS+=" --view $v"; done

echo "==> 1/4 Extracting frames ($FPS fps)"
rm -f "$WORK"/frames/*.png
ffmpeg -v error -y -ss "$START" ${DURATION:+-t "$DURATION"} -i "$CLIP" -vf "fps=$FPS" "$WORK/frames/f_%05d.png"
NFRAMES=$(find "$WORK/frames" -name '*.png' | wc -l | tr -d ' ')
[[ "$NFRAMES" -gt 0 ]] || { echo "No frames extracted. Check the clip path and START/DURATION."; exit 1; }
echo "    $NFRAMES frames"

echo "==> 2/4 Turning each frame into a 3D splat (about 7 s per frame)"
rm -rf "$WORK/splats" "$WORK/splats_cut"
if ! "$SHARP" predict -i "$WORK/frames" -o "$WORK/splats" > "$WORK/sharp.log" 2>&1; then
  echo "SHARP failed. Last lines of $WORK/sharp.log:"
  tail -20 "$WORK/sharp.log"
  exit 1
fi
# `|| true` so a missing splats dir reaches the friendly guard below instead of
# silently killing the script via errexit+pipefail inside the substitution.
NSPLATS=$( (find "$WORK/splats" -name '*.ply' 2>/dev/null || true) | wc -l | tr -d ' ')
if [[ "$NSPLATS" -ne "$NFRAMES" ]]; then
  echo "SHARP made $NSPLATS splats for $NFRAMES frames. Last lines of $WORK/sharp.log:"
  tail -20 "$WORK/sharp.log"
  exit 1
fi
echo "    $NSPLATS splats"

echo "==> 3/4 Cutting away the background for the floating version"
# Hide the per-frame "kept" lines but let the cut-depth summary and WARNINGs through.
"$PY" "$REPO/splat-video/depth_cut.py" "$WORK/splats" "$WORK/splats_cut" --pct "$CUT" | grep -v ' kept '

echo "==> 4/4 Rendering videos"
"$PY" "$REPO/splat-video/render_video.py" "$WORK/splats" "$OUT/${NAME}_full.mp4" \
  --fps "$FPS" --sway "$SWAY" --push "$PUSH" $LOOPARG $VIEWARGS | grep '^wrote '
# --depth-from keeps the camera path identical to the full render even though the cut
# splats have a nearer median depth.
"$PY" "$REPO/splat-video/render_video.py" "$WORK/splats_cut" "$OUT/${NAME}_floating.mp4" \
  --fps "$FPS" --sway "$SWAY" --push "$PUSH" $LOOPARG $VIEWARGS --depth-from "$WORK/splats" | grep '^wrote '
"$PY" "$REPO/splat-video/preview_rerun.py" "$WORK/splats" --out "$WORK/preview.rrd" --keep 0.15 | tail -1

echo
echo "Done! Your videos are in: $OUT"
echo "  ${NAME}_full.mp4      whole scene, splat look, drifting camera"
echo "  ${NAME}_floating.mp4  background removed, foreground floats on black"
if [[ "$VIEWS" != "front" ]]; then echo "  (one video per view: $VIEWS)"; fi
echo "3D preview: $REPO/.context/ml-sharp/.venv/bin/rerun \"$WORK/preview.rrd\""
open "$OUT"
