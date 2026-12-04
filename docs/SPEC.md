# gaussian-splatting: specification

**Status:** v1.0, 2026-10-12. First written spec, reverse-engineered from the code as it stands.
**Owner:** Laila Harrison (KSU Office of Research). **Reviewer:** unassigned.
**Source of requirements:** the code in `mist-splat/`, which is the only project in the repo. Specifically `make_mist_video.sh`, `make_still_video.sh`, `make_app.sh`, `render_video.py`, `depth_cut.py`, `preview_rerun.py`, `view_splats.py`, `render/index.html`, and `render/viewer.html`, plus `mist-splat/README.md`. There are no tests and no CI workflow.

This document is the contract for the code. Every change starts here: update the spec, then the code, then the tests, in one pull request. Each requirement has an ID and says how it is verified. **Auto** means a test checks it on every pull request. **Manual** means a reviewer checks it by hand before approving. **None** means nothing checks it today.

## 1. Purpose

mist-splat is for Laila and collaborators at the Kennesaw State University (KSU) Office of Research who want projection content for a mist screen. It takes an AI-generated clip or still image, builds a 3D Gaussian splat for each frame with Apple SHARP, and re-renders the scene from a moving camera on pure black. The parallax and the black background are what make the image read as depth inside fog. Done means a run finishes with a full and a floating MP4 in `mist-output/` that play with true black on the projector.

## 2. Scope

**In scope:** clip-to-video and still-to-video pipelines on an Apple Silicon Mac. Per-frame splat generation through SHARP. Depth-based background cut. Camera moves, views, and looping. Rendering through headless Chrome and Spark.js. A Rerun preview, an interactive browser viewer with recording, and a double-click Mac launcher for the viewer.

**Out of scope:** training splats from multi-view capture or 360 footage. CUDA or Linux rendering. Commercial use with the SHARP weights. Audio. Editing or compositing beyond the single black-background render. Any server, deploy, or multi-user access. Vendoring the three.js and Spark.js libraries for offline use. Automated tests.

## 3. Requirements

### Setup and environment (E)

| ID | Requirement | Verify |
|---|---|---|
| E1 | The pipelines use the Python interpreter and `sharp` binary at `.context/ml-sharp/.venv/bin/` relative to the repo root. | Manual: both wrapper scripts set `PY` and `SHARP` to those paths. |
| E2 | A wrapper exits with a message pointing to the setup steps when the `sharp` binary is not executable. | Manual: run a wrapper before setup and read the message. |
| E3 | Rendering launches the installed Google Chrome channel through Playwright with Metal ANGLE and GPU flags, headless unless `--headed` is passed. | Manual: inspect `render_video.py` launch args. |
| E4 | The renderer and viewer pages load three.js 0.180.0 and Spark.js 2.3.1 from their CDN import maps, so an internet connection is required. | Manual: import maps in `render/index.html` and `render/viewer.html`. |
| E5 | Work folders, outputs, the venv, and the built `.app` are gitignored. | Manual: `.gitignore` lists `mist-output/`, `.context/`, `*.app/`. |

### Clip pipeline, `make_mist_video.sh` (P)

| ID | Requirement | Verify |
|---|---|---|
| P1 | The script takes one clip path as its only positional argument and reads all settings from the environment variables `FPS`, `START`, `DURATION`, `SWAY`, `PUSH`, `CUT`, `LOOP`, and `VIEWS`. | Manual: header comment and variable block. |
| P2 | Defaults are `FPS=12`, `START=0`, `DURATION` empty for the whole clip, `SWAY=0.06`, `PUSH=0.08`, `CUT=55`, `LOOP=1`, `VIEWS=front`. | Manual: variable block. |
| P3 | The run name is the clip basename without its extension, with spaces replaced by underscores. Work goes to `.context/mist-runs/<name>/` and outputs to `mist-output/`. | Manual: run a clip and check both folders. |
| P4 | Frames are extracted with `ffmpeg` at `FPS` from `START` for `DURATION` seconds into `frames/f_%05d.png`, and the script exits if zero frames result. | Manual: count PNGs in `frames/`. |
| P5 | `sharp predict` writes one `.ply` per frame to `splats/`. The script exits and prints the last 20 lines of `sharp.log` if SHARP fails or the splat count differs from the frame count. | Manual: compare counts, or corrupt a frame and watch the exit. |
| P6 | The background cut writes `splats_cut/` using `depth_cut.py --pct $CUT` with the default temporal smoothing. | Manual: inspect the printed cut depth range. |
| P7 | Two videos are rendered: `<name>_full.mp4` from `splats/` and `<name>_floating.mp4` from `splats_cut/`. The floating render passes `--depth-from splats/` so both share one camera path. | Manual: both files exist and the camera motion matches when played side by side. |
| P8 | With `LOOP=1` the renders get `--loop`. With more than one entry in `VIEWS` each video gets a `--view` flag per entry and one file per view. | Manual: run `VIEWS=front,left` and check for `_full_left.mp4`. |
| P9 | A Rerun preview `preview.rrd` is written to the work folder with `--keep 0.15`, and the output folder opens in Finder when the run completes. | Manual: open the `.rrd` with `rerun`. |

### Stills pipeline, `make_still_video.sh` (T)

| ID | Requirement | Verify |
|---|---|---|
| T1 | The script accepts one or more image files or folders. Folders are scanned one level deep for png, jpg, jpeg, and webp. A missing path exits with `Not found`. | Manual: pass a folder and a file together. |
| T2 | Settings come from `MOVE`, `LENGTH`, `FPS`, `AMOUNT`, `LOOP`, and `CUT` with defaults `float`, `30`, `30`, empty, `1`, `55`. | Manual: variable block. |
| T3 | All inputs are copied into one `in/` folder under `.context/mist-stills/run_<timestamp>/` so SHARP loads its model once. | Manual: inspect the run folder. |
| T4 | The background cut runs with `--smooth 1` so each still uses its own cut depth and no cut is shared across unrelated images. | Manual: comment in script and `depth_cut.py` call. |
| T5 | Each image yields `<name>_<MOVE>_full.mp4` and `<name>_<MOVE>_floating.mp4` in `mist-output/`, rendered with `--seconds $LENGTH --fps $FPS --move $MOVE`, plus `--amount` when `AMOUNT` is set and `--loop` when `LOOP=1`. | Manual: file names and length. |

### Background cut, `depth_cut.py` (C)

| ID | Requirement | Verify |
|---|---|---|
| C1 | For every `.ply` the script takes the `--pct` percentile of vertex `z`, default 55, as that frame's cut depth. | Manual: printed cut range. |
| C2 | With `--smooth N` greater than zero the cut depths are averaged over a centered window of N frames. With `--smooth 0` every frame uses the first frame's cut. Default is 9. | Manual: compare printed range with and without smoothing. |
| C3 | Vertices with `z` at or beyond the cut are dropped. Surviving opacity is multiplied by a linear fade that starts at `cut * (1 - fade)` and reaches zero at the cut. Default `--fade` is 0.25 and `0` gives a hard slice. | Manual: play the floating render during sway and look for rims. |
| C4 | A frame with nothing in front of the cut is still written as an empty `.ply` and a WARNING is printed, so frame counts stay aligned. | Manual: force a low `--pct` and watch output. |
| C5 | Non-vertex PLY elements such as `intrinsic` and `image_size` are copied through unchanged so the cut file still carries camera data. | Manual: read the output with `plyfile`. |

### Render, `render_video.py` and `render/index.html` (R)

| ID | Requirement | Verify |
|---|---|---|
| R1 | Input is a folder of `.ply` files or a single `.ply`. An empty folder exits with `no .ply files`. | Manual. |
| R2 | Vertical field of view and output size come from the first splat's `intrinsic` and `image_size` elements. Pivot depth is the median vertex `z`. `--depth-from` replaces the pivot depth with that of another splat folder or file. | Manual: `scene:` line printed at start. |
| R3 | A non-finite pivot depth exits with an error that suggests `--depth-from` with an uncut folder. | Manual: render a `splats_cut` folder whose first frame is empty. |
| R4 | Output width and height are forced even. `--width` rescales keeping aspect. | Manual: `ffprobe` the MP4. |
| R5 | With `--seconds S` the output holds `round(S * fps)` frames. A single still is held for all of them. A sequence is stretched by index so each splat is held for several frames. | Manual: frame count equals `S * fps`. |
| R6 | With `--loop` frame `i` of `n` uses `t = i / n`, and without it `t = i / (n - 1)`, so the looped seam does not repeat a pose. | Manual: code comment and seam check in playback. |
| R7 | `--view` accepts `front`, `left`, `right`, `high`, `low`, `back` and may repeat. Presets are yaw and pitch pairs of 0 and 0, minus 35 and 0, 35 and 0, 0 and 25, 0 and minus 20, 180 and 0. `--yaw` and `--pitch` set a custom view and cannot be combined with `--view`. | Manual: `VIEWS` dict and the argparse guard. |
| R8 | One view keeps the requested output name. Extra views append `_<view>` before the extension. | Manual: run with two views. |
| R9 | The page keeps a loaded splat mesh when the URL does not change, so a held still loads once. | Manual: timing of a `--seconds` still render. |
| R10 | Named moves `push`, `pull`, `drift`, `orbit`, `rise` ease in and out and, with loop, go there and back. `float` is a figure-eight that always loops. Default `--amount` per move is push and pull 0.15, drift, orbit, and float 0.05, rise 0.03. | Manual: `DEFAULT_AMOUNT` and `MOVES` in `index.html`. |
| R11 | The default `sway` move uses `--sway` and `--push`. With loop the path is closed so position and velocity match at the ends. | Manual: `placeCamera` in `index.html`. |
| R12 | Before capturing a frame the page renders until Spark.js reports no pending sort for three consecutive frames, bounded at 240 frames. | Manual: `renderFrame` loop. |
| R13 | PNG frames are encoded with libx264 at CRF 16, `yuv420p`, and tagged bt709 limited range in the stream and in the x264 params. | Manual: `ffprobe -show_streams` on an output. |
| R14 | Page errors from Chrome are printed with a `[page]` prefix and the browser and local server are always closed. | Manual: `try/finally` blocks. |

### Preview, `preview_rerun.py` (V)

| ID | Requirement | Verify |
|---|---|---|
| V1 | Each `.ply` is logged at sequence index `i` on a `frame` timeline as a Rerun `GaussianSplats3D` entity under `scene/splats`, with OpenCV right-down-forward view coordinates. | Manual: scrub the `.rrd`. |
| V2 | Scales are exponentiated, opacity is passed through a sigmoid, colors come from the DC spherical harmonics term, and quaternions are reordered from `w x y z` to `x y z w` and normalized. | Manual: `load_sharp_ply`. |
| V3 | `--keep` randomly subsamples splats with a fixed seed and boosts scale by `keep` to the power of minus one half. Default is 0.25. | Manual: compare file size at two `--keep` values. |
| V4 | Without `--spawn` the result is saved to `--out`, default `preview.rrd`. With `--spawn` the Rerun viewer opens instead. | Manual. |

### Interactive viewer, `view_splats.py` and `render/viewer.html` (I)

| ID | Requirement | Verify |
|---|---|---|
| I1 | The server binds to `127.0.0.1` on a random port, serves the splat folder and `viewer.html`, writes `manifest.json` with file list, fps, vfov, and depth, and opens the browser. | Manual: printed `viewer:` URL. |
| I2 | A run folder with no `.ply` files but a `splats/` subfolder is redirected to that subfolder. | Manual: pass the run folder. |
| I3 | `--every N` loads every Nth frame. The script prints total MB and suggests `--every 2` above 4000 MB. | Manual. |
| I4 | The viewer plays the sequence at manifest fps, loops, and supports drag to orbit, right-drag to pan, wheel to zoom, space to pause, and a scrubber. | Manual: use the controls. |
| I5 | The Record button or `R` captures the canvas at 30 fps through MediaRecorder, preferring `video/mp4` then `video/webm`, and downloads `splat-view-<timestamp>.<ext>` on stop. | Manual: record a take. |
| I6 | The HUD shows live yaw, pitch, and distance, and a copy button places `--yaw X --pitch Y` on the clipboard. | Manual: paste onto a `render_video.py` command. |
| I7 | The page pings `/ping` every 2 seconds. With `--auto-quit` the server stops after 20 seconds without a ping, or after 120 seconds if no ping ever arrived. | Manual: close the tab and watch the log. |

### Mac launcher, `make_app.sh` (A)

| ID | Requirement | Verify |
|---|---|---|
| A1 | The script compiles an AppleScript into `Mist Splat Viewer.app` at the repo root with `osacompile` and copies it to `~/Applications`. | Manual: both paths exist after a run. |
| A2 | The absolute repo path is substituted into the script at build time, so the app must be rebuilt if the repo moves. | Manual: `sed` line and header comment. |
| A3 | On launch the app asks for a folder, defaulting to `.context/mist-runs` when it exists, with a 24 hour dialog timeout. | Manual: open the app. |
| A4 | The app starts `view_splats.py <folder> --auto-quit` unbuffered under `nohup` with output to `/tmp/mist-viewer.log`. | Manual: read the log. |

### Data and privacy (D)

| ID | Requirement | Verify |
|---|---|---|
| D1 | No script reads or stores an API key, credential, or user account. All work is local files. | Manual: grep for `token`, `key`, `password`. |
| D2 | Inputs stay on the local machine. The only network traffic is fetching three.js and Spark.js from their CDNs. | Manual: import maps. |
| D3 | SHARP weights are non-commercial research only. Any commercial or paid use requires a different depth model and a spec change. | Manual: license note in both READMEs. |

## 4. Interfaces

### Wrapper scripts

| Command | Positional | Environment settings |
|---|---|---|
| `mist-splat/make_mist_video.sh CLIP` | one clip file | `FPS` `START` `DURATION` `SWAY` `PUSH` `CUT` `LOOP` `VIEWS` |
| `mist-splat/make_still_video.sh IMG_OR_DIR...` | one or more images or folders | `MOVE` `LENGTH` `FPS` `AMOUNT` `LOOP` `CUT` |
| `mist-splat/make_app.sh` | none | none |

Defaults are listed in P2 and T2.

### `render_video.py`

| Flag | Default | Meaning |
|---|---|---|
| `splat_dir` | required | folder of `.ply` or one `.ply` |
| `out` | required | output `.mp4` path |
| `--fps` | `12` | output frame rate |
| `--sway` | `0.06` | side travel, fraction of depth, sway move only |
| `--push` | `0.08` | dolly-in, fraction of depth, sway move only |
| `--move` | `sway` | `sway` `push` `pull` `drift` `orbit` `rise` `float` |
| `--amount` | per move | travel for named moves, fraction of depth |
| `--seconds` | none | output length, holds a still or stretches a sequence |
| `--view` | `front` | repeatable preset view |
| `--yaw`, `--pitch` | none | custom view in degrees, exclusive with `--view` |
| `--width` | source | output width, keeps aspect |
| `--loop` | off | close the camera path |
| `--depth-from` | none | folder or file to take pivot depth from |
| `--headed` | off | show the Chrome window |

### `depth_cut.py`

| Flag | Default | Meaning |
|---|---|---|
| `splat_dir`, `out_dir` | required | input and output folders |
| `--pct` | `55` | cut depth percentile |
| `--fade` | `0.25` | fade width as a fraction of cut depth, `0` is hard |
| `--smooth` | `9` | frames of temporal smoothing, `0` pins the first frame's cut |

### `preview_rerun.py`

| Flag | Default | Meaning |
|---|---|---|
| `splat_dir` | required | folder of `.ply` |
| `--out` | `preview.rrd` | output file |
| `--keep` | `0.25` | fraction of splats kept per frame |
| `--spawn` | off | open the viewer instead of saving |

### `view_splats.py`

| Flag | Default | Meaning |
|---|---|---|
| `splat_dir` | required | folder, run folder, or one `.ply` |
| `--fps` | `12` | playback speed |
| `--every` | `1` | load every Nth frame |
| `--depth-from` | none | folder to take orbit pivot depth from |
| `--auto-quit` | off | stop the server when the tab closes |

### `render/index.html` query parameters

Set by `render_video.py`. `w`, `h`, `vfov`, `depth`, `sway`, `push`, `loop`, `move`, `amount`, `yaw`, `pitch`. The page exposes `window.renderFrame(url, t)` returning a PNG data URL and sets `window.rendererReady` when loaded.

### File formats

| File | Format |
|---|---|
| SHARP splat `.ply` | Standard 3DGS vertex fields `x y z`, `scale_0..2` as log scales, `rot_0..3` as `w x y z`, `f_dc_0..2`, `opacity` as logit. Extra elements `intrinsic` with a 3 by 3 matrix and `image_size`. OpenCV axes, y down and z forward. |
| `manifest.json` | `files`, `fps`, `vfov`, `depth`. Written per viewer session in a temp folder. |
| Output `.mp4` | H.264, `yuv420p`, CRF 16, bt709 primaries, transfer, matrix, and limited range. |
| `preview.rrd` | Rerun recording with a `frame` sequence timeline. |
| Browser recording | `splat-view-<timestamp>.mp4` or `.webm` depending on MediaRecorder support. |

### Folders

| Path | Contents |
|---|---|
| `.context/ml-sharp/` | SHARP checkout and `.venv` |
| `.context/mist-runs/<name>/` | `frames/`, `splats/`, `splats_cut/`, `sharp.log`, `preview.rrd` |
| `.context/mist-stills/run_<timestamp>/` | `in/`, `splats/`, `splats_cut/`, `sharp.log` |
| `mist-output/` | finished MP4s |

## 5. Open decisions

1. **SHARP license.** The weights are non-commercial research only. No replacement depth model has been chosen for a paid show.
2. **CDN dependency.** three.js and Spark.js load from the internet on every render. Vendoring them for offline shows has not been decided.
3. **Spark.js internals.** Settle detection reads `spark.sorting` and `spark.sortDirty`, which are not public API. `index.html` warns and degrades to a short fixed wait if they disappear. A Spark.js upgrade needs a re-check.
4. **Per-frame shimmer.** Every frame is an independent SHARP reconstruction, so splats are re-randomized each frame. The README accepts this as inherent. Whether to add temporal consistency is unresolved.
5. **Depth-scale drift.** SHARP's depth scale wobbles a few percent between frames. The cut tracks it through smoothing, but the full render can still breathe. No fix planned.
6. **Stills pipeline has no `VIEWS`.** Off-axis views for stills are only reachable through `render_video.py --view` directly.
7. **Projector black level.** Only a manual check on the real playback chain confirms black stays black. No automated probe.
8. **No tests or CI.** Every requirement above is Manual or None.
9. **Repo scope.** The repo is named `gaussian-splatting` and holds one project. Whether future splat work such as 360 capture joins this repo is undecided.
10. **Root `.gitkeep`.** Its purpose is unknown. It arrived in the same single commit as mist-splat, likely as a placeholder from before the project was added.

## 6. How changes ship

1. Open a branch. If behavior changes, update this spec first, in the same branch.
2. Open a pull request into `main`.
3. No CI today. Run the quick-start commands by hand before asking for review. At minimum run `START=0 DURATION=1 mist-splat/make_mist_video.sh <clip>` and confirm both MP4s play with a black background.
4. One approving review before merge.

## 7. Review log

None yet.
