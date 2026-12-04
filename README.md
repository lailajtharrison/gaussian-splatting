# gaussian-splatting

Gaussian-splat experiments for exhibit and projection work at Kennesaw State University (KSU) Office of Research. The repo holds one project so far, **mist-splat**, which turns an AI-generated clip or still image into a splat video made for projection into mist.

**Status:** Active, as of 2026-10-12. mist-splat landed on 2026-10-12 and is the only project in the repo.
**Owner:** Laila Harrison, KSU Office of Research.

> **License caveat.** mist-splat depends on Apple SHARP, whose model weights are licensed for non-commercial research only. That covers tests and academic work. Swap in a different depth model before any paid or commercial show.

## What it does

- **Clip to splat video.** One command takes a short clip from Midjourney, Genie, or similar, builds one 3D Gaussian splat per frame with Apple SHARP, and re-renders the sequence from a slowly drifting camera on pure black. The drift adds parallax and depth.
- **Still to slow camera move.** One image becomes one splat, then a named camera move plays through it for as long as you like. Moves are float, push, pull, drift, orbit, and rise.
- **Background cut for mist.** A depth cut removes the far scene so the foreground floats in the dark. Every run writes a full version and a floating version.
- **Camera views.** The same splat can be shot from the front, left, right, high, low, or back, or from any custom yaw and pitch.
- **Interactive viewer.** A browser viewer plays the splat sequence while you orbit, pan, and zoom. It records takes to a video file and reports the yaw and pitch for a repeatable render.
- **Mac launcher app.** `make_app.sh` builds Mist Splat Viewer.app so a non-technical user can pick a run folder and open the viewer by double-click.

Everything runs on an Apple Silicon Mac. No CUDA is needed. Full usage notes live in [mist-splat/README.md](mist-splat/README.md).

## Quick start

Required tools: macOS on Apple Silicon, `git`, `uv`, `ffmpeg`, and an installed Google Chrome. Rendering loads Spark.js and three.js from a content delivery network (CDN), so it needs an internet connection.

```sh
# Setup, once. SHARP and the Python environment live under .context/ and are gitignored.
git clone --depth 1 https://github.com/apple-aiml-research/ml-sharp.git .context/ml-sharp
uv venv --python 3.13 .context/ml-sharp/.venv
uv pip install --python .context/ml-sharp/.venv/bin/python -r .context/ml-sharp/requirements.txt rerun-sdk playwright

# Clip to splat video. Outputs land in mist-output/.
mist-splat/make_mist_video.sh ~/Downloads/my_clip.mp4

# Still image to a 30 second slow camera move.
mist-splat/make_still_video.sh ~/Downloads/art.png

# Optional: build the double-click viewer app.
mist-splat/make_app.sh
```

Settings go in front of the command as environment variables. See [Configuration](#configuration).

```sh
FPS=24 SWAY=0.08 CUT=45 mist-splat/make_mist_video.sh clip.mp4
START=2 DURATION=1 mist-splat/make_mist_video.sh clip.mp4
VIEWS=front,left,high mist-splat/make_mist_video.sh clip.mp4
MOVE=push LENGTH=45 mist-splat/make_still_video.sh ~/Downloads/stills/
```

## Repository layout

| Path | What lives here |
|---|---|
| `mist-splat/README.md` | Full project guide: setup, step-by-step runs, camera moves, viewer controls, projector checklist. |
| `mist-splat/make_mist_video.sh` | One-command clip pipeline. Frames, splats, background cut, two videos, Rerun preview. |
| `mist-splat/make_still_video.sh` | One-command stills pipeline. One splat per image, then a long camera move. |
| `mist-splat/make_app.sh` | Builds and installs Mist Splat Viewer.app with AppleScript. |
| `mist-splat/render_video.py` | Renders a splat folder or a single `.ply` to an MP4 through headless Chrome and Spark.js. |
| `mist-splat/depth_cut.py` | Drops splats beyond a depth percentile, with a soft opacity fade, so the foreground floats. |
| `mist-splat/preview_rerun.py` | Logs a splat sequence onto a Rerun timeline for 3D scrubbing. |
| `mist-splat/view_splats.py` | Serves the interactive browser viewer for a splat folder. |
| `mist-splat/render/index.html` | Offline renderer page driven by `render_video.py`. Holds the camera move math. |
| `mist-splat/render/viewer.html` | Interactive viewer page with playback, record, and view readout. |
| `.context/` | Gitignored. SHARP checkout, Python venv, and per-run work folders. |
| `mist-output/` | Gitignored. Finished MP4s. |

## How it works

- **Frames.** `make_mist_video.sh` runs `ffmpeg` to pull PNG frames at `FPS`, honoring `START` and `DURATION`, into `.context/mist-runs/<name>/frames/`.
- **Splats.** `sharp predict` turns every frame into its own 3D Gaussian splat `.ply`. The script checks that the splat count matches the frame count and prints the SHARP log on failure. Each frame takes about 7 seconds on an M4 Pro and is about 66 MB.
- **Background cut.** `depth_cut.py` reads the depth percentile `CUT` of every frame, smooths that cut over a window of frames to follow SHARP's frame-to-frame scale drift, and writes `splats_cut/`. Opacity fades to zero approaching the cut. The stills pipeline uses `--smooth 1` so unrelated images never share a cut.
- **Render.** `render_video.py` reads the camera intrinsics and median depth from the first `.ply`, serves the splat folder on a local port, and drives `render/index.html` in Chrome through Playwright. The page loads each `.ply` with Spark.js, places the camera for time `t`, waits for the splat sort to settle, and returns a PNG. `ffmpeg` then encodes the PNGs to H.264 tagged bt709 limited range so black stays black.
- **Two outputs.** The full scene renders first. The floating render passes `--depth-from` pointing at the uncut folder so both videos share one camera path.
- **Preview.** `preview_rerun.py` subsamples each frame, converts the 3DGS encoding to natural values, and writes a `.rrd` file for the Rerun viewer.
- **Viewer.** `view_splats.py` writes a `manifest.json`, serves `render/viewer.html`, and opens the browser. With `--auto-quit` a watchdog stops the server once the tab stops pinging.
- **Launcher.** `make_app.sh` compiles an AppleScript that asks for a folder and starts `view_splats.py --auto-quit` in the background, logging to `/tmp/mist-viewer.log`. The repo path is baked in at build time.

## Configuration

All settings are environment variables placed before the wrapper command. None are required. Defaults come from the scripts.

| Variable | Script | Default | What it does |
|---|---|---|---|
| `FPS` | `make_mist_video.sh` | `12` | Frames per second to extract and render. Higher is smoother and slower. |
| `FPS` | `make_still_video.sh` | `30` | Output frame rate. Smoother is free here because the splat is made once. |
| `START` | `make_mist_video.sh` | `0` | Where to start in the clip, in seconds. |
| `DURATION` | `make_mist_video.sh` | whole clip | How many seconds of the clip to process. |
| `SWAY` | `make_mist_video.sh` | `0.06` | Side-to-side camera drift as a fraction of scene depth. More gives more depth and more holes. |
| `PUSH` | `make_mist_video.sh` | `0.08` | Slow dolly-in over the clip as a fraction of scene depth. |
| `CUT` | both | `55` | Depth percentile for the background cut in the floating version. Lower cuts more. |
| `LOOP` | both | `1` | Camera ends where it started so the clip loops cleanly. `0` gives a one-way move. |
| `VIEWS` | `make_mist_video.sh` | `front` | Comma-separated camera sides: `front`, `left`, `right`, `high`, `low`, `back`. More than one gives one video per view. |
| `MOVE` | `make_still_video.sh` | `float` | Camera move: `float`, `push`, `pull`, `drift`, `orbit`, `rise`. |
| `LENGTH` | `make_still_video.sh` | `30` | Length of each still video, in seconds. |
| `AMOUNT` | `make_still_video.sh` | per move | How far the camera travels as a fraction of scene depth. Blank uses the safe default for that move. |

Safe default `AMOUNT` per move: push and pull `0.15`, drift, orbit, and float `0.05`, rise `0.03`. Sideways and vertical moves past about `0.08` start to tear at the edges. Slower means a longer `LENGTH`, not a bigger `AMOUNT`.

The Python scripts take the same controls as flags. `render_video.py` adds `--seconds`, `--yaw`, `--pitch`, `--width`, `--depth-from`, and `--headed`. `depth_cut.py` adds `--fade` and `--smooth`. `preview_rerun.py` adds `--keep` and `--spawn`. `view_splats.py` adds `--every` and `--auto-quit`. The flag table in [mist-splat/README.md](mist-splat/README.md#options) explains each one.

No config files and no secrets. Nothing reads an API key.

## Deploy / distribute

Nothing deploys. Everything runs locally on one Mac.

- **Videos** are written to `mist-output/` at the repo root and the folder opens in Finder when a run finishes. Play them on the projector chain you will use for the show. One player or cable that misreads full range for limited range turns black into glowing gray and defeats the mist effect.
- **Mist Splat Viewer.app** is built by `mist-splat/make_app.sh`, copied to `~/Applications`, and left at the repo root. Rebuild it if the repo moves. The `.app` is gitignored.
- **Work folders** under `.context/mist-runs/` and `.context/mist-stills/` keep frames, splats, logs, and Rerun previews for each run. They are large and gitignored.

## Related

- [mist-splat/README.md](mist-splat/README.md), the full project guide.
- [Apple ml-sharp](https://github.com/apple-aiml-research/ml-sharp), the per-image splat model this pipeline depends on.
- [Spark.js](https://sparkjs.dev), the WebGL Gaussian-splat renderer loaded from its CDN, pinned at 2.3.1.
- [This repo on GitHub](https://github.com/lailajtharrison/gaussian-splatting).

## Spec

See [docs/SPEC.md](docs/SPEC.md) for requirements and how changes ship.
