# splat-video

![A still becomes a 3D Gaussian splat, then the camera pushes in on black so the figure gains depth](docs/hero.gif)

Turn a short AI-generated clip (Midjourney, Genie, etc.) or a single still into a Gaussian-splat
video with real parallax. Every frame becomes its own 3D splat with Apple SHARP, then gets
re-rendered from a slowly drifting camera on pure black, so the scene gains depth and the lit
form floats in the dark. Built for projection and large-format display, where black means no light.
Everything runs on an Apple Silicon Mac; no CUDA is needed.

**Status:** working prototype, built in 2026. Solo project. Expect rough edges.

> SHARP's model weights are licensed for **non-commercial research only**. Fine for tests
> and student or academic work; get a different depth model before a paid or commercial show.
> Apache-2.0 alternatives to swap in: Video Depth Anything (Small) and FlashWorld.
## Setup (once)

```sh
git clone --depth 1 https://github.com/apple-aiml-research/ml-sharp.git .context/ml-sharp
uv venv --python 3.13 .context/ml-sharp/.venv
uv pip install --python .context/ml-sharp/.venv/bin/python -r .context/ml-sharp/requirements.txt rerun-sdk playwright
```

Rendering uses your installed Google Chrome (headless) plus Spark.js from a CDN, so it needs
an internet connection.

## Quick start (one command)

```sh
splat-video/make_clip_video.sh ~/Downloads/my_midjourney_clip.mp4
```

Videos land in `output/`: `<name>_full.mp4` and `<name>_floating.mp4`, the latter with
the background removed. To change settings, put them in front of the command:

```sh
FPS=24 SWAY=0.08 CUT=45 splat-video/make_clip_video.sh clip.mp4   # smoother, more drift, more cut
START=2 DURATION=1 splat-video/make_clip_video.sh clip.mp4        # quick 1-second test
VIEWS=front,left,high splat-video/make_clip_video.sh clip.mp4     # one video per camera side
```

## Stills: slow camera moves (best for long pieces)

One image becomes one splat (~7 s), and the camera then moves slowly through it for as long
as you like. This is far cheaper than video, where every frame needs its own splat.

```sh
splat-video/make_still_video.sh ~/Downloads/art1.png ~/Downloads/art2.png   # or a folder
MOVE=push LENGTH=45 splat-video/make_still_video.sh ~/Downloads/midjourney_stills/
```

Each image gives `<name>_<move>_full.mp4` and `<name>_<move>_floating.mp4` in `output/`.
Settings: `MOVE` (default `float`), `LENGTH` seconds (default 30), `FPS` (default 30),
`AMOUNT`, `LOOP` (default 1), `CUT` (default 55).

| `MOVE` | What the camera does | Safe default `AMOUNT` |
|---|---|---|
| `float` | Slow figure-eight, always loops; good for ambient shots | 0.05 |
| `push` | Dolly in toward the scene | 0.15 |
| `pull` | Dolly out from the scene | 0.15 |
| `drift` | Slide sideways | 0.05 |
| `orbit` | Arc around the middle of the scene | 0.05 |
| `rise` | Crane up | 0.03 |

`AMOUNT` is how far the camera travels as a fraction of scene depth. Slower means a longer
`LENGTH`, not a bigger `AMOUNT`. SHARP only rebuilds what the image shows, so sideways and
vertical moves past about 0.08 start to tear and smear at the edges. Push and pull tolerate
more. With `LOOP=1`, one-way moves go there and back (push in, then ease back out) so
clips can repeat seamlessly.

`render_video.py` takes the same controls directly, for a single `.ply` or a folder:
`--move`, `--amount`, `--seconds` (holds a still, or slows a sequence down to fill the time).

## Camera views: shoot the splat from different sides

Because every frame is a real 3D splat, the camera doesn't have to sit where the source
image was taken. `--view` swings the whole camera path (sway, push, any `--move`) around
the scene's pivot, so you can record the same clip from several sides:

```sh
# One video per view, in a single run (writes out_front.mp4, out_left.mp4, out_high.mp4):
$PY splat-video/render_video.py $W/splats $W/out.mp4 --loop --view front --view left --view high

# Or a custom angle in degrees (+yaw = from the right, +pitch = from above):
$PY splat-video/render_video.py $W/splats $W/out.mp4 --yaw 20 --pitch 10

# Through the wrapper:
VIEWS=front,left,right,high splat-video/make_clip_video.sh clip.mp4
```

Presets: `front` (0°), `left`/`right` (±35°), `high` (25° above), `low` (20° below), and
`back` (180° — expect a hollow shell; it's there for experiments). SHARP rebuilds the
scene from a single image, so side views show stretching and holes where the image had no
information; it can read as intentional distortion, but keep angles moderate for
clean looks. Off-axis views of the *floating* (background-cut) version usually hold up
best, since the cut removes most of the far geometry that smears.

## Run step by step

```sh
PY=.context/ml-sharp/.venv/bin/python
SHARP=.context/ml-sharp/.venv/bin/sharp
W=.context/my-clip   # work dir (gitignored)

# 1. Frames (12 fps is plenty for tests; use the clip's native fps for finals)
mkdir -p $W/frames && ffmpeg -i clip.mp4 -vf fps=12 $W/frames/f_%05d.png

# 2. One splat per frame (~7 s/frame on an M4 Pro, ~66 MB each)
$SHARP predict -i $W/frames -o $W/splats

# 3. Optional: drop the background so the foreground floats on black (foreground floats on black)
$PY splat-video/depth_cut.py $W/splats $W/splats_cut --pct 55

# 4. Render the MP4 (~0.3 s/frame). --loop closes the camera path for seamless looping;
#    --depth-from keeps the cut render's camera identical to the full render's.
$PY splat-video/render_video.py $W/splats_cut $W/out.mp4 --fps 12 --sway 0.06 --push 0.08 --loop --depth-from $W/splats

# 5. Optional: scrub the 3D splat sequence in Rerun
$PY splat-video/preview_rerun.py $W/splats --out $W/preview.rrd --keep 0.15
.context/ml-sharp/.venv/bin/rerun $W/preview.rrd
```

## Fly through it yourself (interactive viewer)

Easiest: double-click **Splat Viewer.app** (in your Applications folder and at the
repo root), pick a run folder (or its `splats` / `splats_cut` subfolder), and the viewer
opens in your browser. The background server quits on its own when you close the tab.
If something misbehaves, check `/tmp/splat-viewer.log`; if the app is missing or the repo
moved, rebuild with `splat-video/make_app.sh`.

Or from the terminal:

```sh
$PY splat-video/view_splats.py $W/splats            # opens in your browser
$PY splat-video/view_splats.py $W/splats --every 2  # long clips: load every 2nd frame
```

The sequence plays on loop at full quality while you fly: drag to orbit, right-drag to
pan, wheel to zoom, space to pause, and a scrubber for stepping frames. The **Record**
button (or `R`) captures exactly what you see — camera moves included — and downloads it
as an `.mp4` when you stop; you can keep flying and record as many takes as you like.
The HUD shows the live `--yaw/--pitch` of your current view, with a copy button, so a
nice angle found in the viewer can be re-rendered as a clean fixed-path video with
`render_video.py`.

Every frame is held in memory at full quality (~66 MB each), so use `--every N` for
clips longer than a minute or so. Recordings are at screen resolution and compressed by
the browser — great for exploring and sharing takes; use `render_video.py` for final,
exactly-repeatable output.

## Options

| Flag | Script | What it does |
|---|---|---|
| `--sway` | `render_video.py` | Side-to-side camera travel, as a fraction of scene depth. More travel gives more parallax, and more holes past ~0.1. |
| `--push` | `render_video.py` | Dolly-in over the clip, as a fraction of scene depth. |
| `--loop` | `render_video.py` | Camera ends where it started, so the clip loops without a lurch. The wrapper script passes this by default (`LOOP=0` to disable). |
| `--depth-from` | `render_video.py` | Take the camera pivot depth from another splat dir — use the uncut dir when rendering a cut one so both videos share one camera path. |
| `--view` | `render_video.py` | Camera side: `front`, `left`, `right`, `high`, `low`, `back`. Repeat the flag for one video per view (`VIEWS=a,b,c` in the wrapper). |
| `--yaw`, `--pitch` | `render_video.py` | Custom view angle in degrees (+yaw = from the right, +pitch = from above). Alternative to `--view`. |
| `--pct` | `depth_cut.py` | Where the background cut sits, as a depth percentile. Lower values keep less of the scene. |
| `--fade` | `depth_cut.py` | How softly splats fade out approaching the cut. `0` gives a hard slice (visible shells/rims during sway). |
| `--smooth` | `depth_cut.py` | Frames of temporal smoothing for the cut depth, which tracks SHARP's frame-to-frame scale drift. `0` pins one absolute cut from the first frame. |
| `--keep` | `preview_rerun.py` | Fraction of splats logged to Rerun. Keeps the `.rrd` small. |

## What to expect (and projector checklist)

- **Shimmer / "boiling":** every frame is an independent SHARP reconstruction, so the
  ~1.2M Gaussians are re-randomized each frame even where the image is static. Some
  splat shimmer at the output frame rate is inherent to this design; soft or diffuse
  display surfaces hide most of it, and lower FPS trades shimmer speed for chunkiness.
- **Depth-scale drift:** SHARP's per-frame depth scale wobbles a few percent. The
  background cut tracks it (`--smooth`), but the full scene can still breathe slightly.
- **Black level:** the MP4s are tagged bt709 / limited range so black stays black, but
  verify the whole playback chain on the actual projector — one player or cable
  misreading full-vs-limited range turns the black background into a glowing gray
  wall, which defeats the floating-on-black effect entirely.

## License

Code in this repo is MIT, see [LICENSE](../LICENSE). SHARP weights are not included and carry
their own non-commercial license. Spark.js is loaded from its CDN under its own license.
