"""Render a SHARP splat sequence to an MP4 on macOS (no CUDA needed).

Drives Spark.js (WebGL Gaussian splat renderer) inside Chrome via Playwright:
one splat .ply per output frame, a slow camera sway + push-in for parallax,
pure black background for mist projection.

Usage:
    python render_video.py SPLAT_DIR OUT.mp4 [--fps 12] [--sway 0.06] [--push 0.08]
                           [--loop] [--depth-from DIR] [--width W] [--headed]
    python render_video.py ONE.ply OUT.mp4 --seconds 30 --fps 30 --move push --amount 0.12
    python render_video.py SPLAT_DIR OUT.mp4 --view front --view left --view high

--seconds stretches the input over that duration: a single still splat is held while the
camera moves, and a sequence plays slower (each splat held for several frames).
--move picks a named camera move (push, pull, drift, orbit, rise, float); the default
"sway" uses --sway/--push.
--view shoots from a different side (front, left, right, high, low, back); repeat it to
get one video per view in a single run, or use --yaw/--pitch for a custom angle.
"""

import argparse
import base64
import functools
import http.server
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import numpy as np
from playwright.sync_api import sync_playwright
from plyfile import PlyData

HERE = Path(__file__).resolve().parent

# Camera viewpoints as (yaw, pitch) in degrees around the scene pivot. SHARP rebuilds the
# scene from a single image, so moderate angles look best; past ~40-50° the unseen side
# shows holes and smears ("back" is there for experiments — expect a hollow shell).
VIEWS = {
    "front": (0, 0),
    "left": (-35, 0),
    "right": (35, 0),
    "high": (0, 25),
    "low": (0, -20),
    "back": (180, 0),
}


def scene_params(ply: Path) -> dict:
    """Camera FOV and pivot depth from SHARP's own intrinsics + the splat depths."""
    p = PlyData.read(str(ply))
    k = np.asarray(p["intrinsic"]["intrinsic"]).reshape(3, 3)
    w, h = (int(x) for x in p["image_size"]["image_size"])
    vfov = float(np.degrees(2 * np.arctan((h / 2) / k[1, 1])))
    depth = float(np.median(np.asarray(p["vertex"]["z"])))
    return {"w": w, "h": h, "vfov": round(vfov, 3), "depth": round(depth, 3)}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def serve(root: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("splat_dir", type=Path, help="folder of .ply splats, or a single .ply")
    ap.add_argument("out", type=Path)
    ap.add_argument("--fps", type=float, default=12)
    ap.add_argument("--sway", type=float, default=0.06, help="side-to-side travel, fraction of depth")
    ap.add_argument("--push", type=float, default=0.08, help="dolly-in, fraction of depth")
    ap.add_argument("--move", default="sway",
                    choices=["sway", "push", "pull", "drift", "orbit", "rise", "float"],
                    help="camera move; 'sway' uses --sway/--push, the others use --amount")
    ap.add_argument("--amount", type=float,
                    help="how far named moves travel, fraction of scene depth "
                         "(default per move: push/pull 0.15, drift/orbit/float 0.05, rise 0.03)")
    ap.add_argument("--seconds", type=float,
                    help="output length; holds a still / slows a sequence to fill it")
    ap.add_argument("--view", action="append", choices=sorted(VIEWS),
                    help="which side to shoot from (front/left/right/high/low/back); repeat the "
                         "flag to render one video per view — extra views get the view name "
                         "appended to the output filename")
    ap.add_argument("--yaw", type=float,
                    help="custom view: degrees around the subject (+ = from the right)")
    ap.add_argument("--pitch", type=float,
                    help="custom view: degrees up/down (+ = from above)")
    ap.add_argument("--width", type=int, help="override output width (keeps aspect)")
    ap.add_argument("--loop", action="store_true",
                    help="end the camera where it started, so the clip loops without a lurch")
    ap.add_argument("--depth-from", type=Path,
                    help="take the camera pivot depth from this splat dir instead "
                         "(use the uncut dir so full and floating renders share one camera path)")
    ap.add_argument("--headed", action="store_true", help="show the Chrome window while rendering")
    args = ap.parse_args()

    if args.yaw is not None or args.pitch is not None:
        if args.view:
            raise SystemExit("use --view presets or --yaw/--pitch, not both")
        views = [("custom", (args.yaw or 0.0, args.pitch or 0.0))]
    else:
        views = [(v, VIEWS[v]) for v in dict.fromkeys(args.view or ["front"])]

    src = args.splat_dir.resolve()
    plys = [src] if src.suffix == ".ply" else sorted(src.glob("*.ply"))
    if not plys:
        raise SystemExit(f"no .ply files in {args.splat_dir}")
    if args.seconds:
        n_out = max(1, round(args.seconds * args.fps))
        frame_plys = [plys[min(i * len(plys) // n_out, len(plys) - 1)] for i in range(n_out)]
    else:
        frame_plys = plys

    params = scene_params(plys[0])
    if args.depth_from:
        dfrom = args.depth_from
        ref = [dfrom] if dfrom.suffix == ".ply" else sorted(dfrom.glob("*.ply"))
        if not ref:
            raise SystemExit(f"no .ply files in {args.depth_from}")
        params["depth"] = scene_params(ref[0])["depth"]
    if not np.isfinite(params["depth"]):
        raise SystemExit("scene depth is NaN — is the first splat file empty? "
                         "(use --depth-from with an uncut splat dir)")
    if args.width:
        params["h"] = round(params["h"] * args.width / params["w"] / 2) * 2
        params["w"] = args.width
    # libx264 yuv420p needs even dimensions.
    params["w"] -= params["w"] % 2
    params["h"] -= params["h"] % 2
    params.update(sway=args.sway, push=args.push, loop=int(args.loop), move=args.move)
    if args.amount is not None:
        params["amount"] = args.amount
    print("scene:", params)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "index.html").symlink_to(HERE / "render" / "index.html")
        (root / "splats").symlink_to(plys[0].parent)
        frames = root / "frames"
        frames.mkdir()
        httpd, port = serve(root)

        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    channel="chrome",
                    headless=not args.headed,
                    args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"],
                )
                try:
                    page = browser.new_page(viewport={"width": params["w"], "height": params["h"]})
                    page.on("pageerror", lambda e: print("[page]", e))
                    n = len(frame_plys)
                    for vname, (yaw, pitch) in views:
                        vframes = frames / vname
                        vframes.mkdir()
                        vparams = {**params, "yaw": yaw, "pitch": pitch}
                        page.goto(f"http://127.0.0.1:{port}/index.html?{urlencode(vparams)}")
                        page.wait_for_function("window.rendererReady === true", timeout=60_000)

                        start = time.time()
                        for i, ply in enumerate(frame_plys):
                            # Looping: stop one step short of t=1, since the repeat supplies
                            # the t=0 pose — otherwise the seam holds one duplicate pose.
                            t = i / n if args.loop else i / max(n - 1, 1)
                            data_url = page.evaluate(
                                "([u, t]) => window.renderFrame(u, t)", [f"splats/{quote(ply.name)}", t]
                            )
                            png = base64.b64decode(data_url.split(",", 1)[1])
                            (vframes / f"{i:05d}.png").write_bytes(png)
                            print(f"[{vname}] rendered {i + 1}/{n} ({time.time() - start:.1f}s)")
                finally:
                    browser.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

        outs = []
        for vname, _ in views:
            # One view keeps the asked-for name; extra views get the view name appended.
            out = args.out if len(views) == 1 else \
                args.out.with_name(f"{args.out.stem}_{vname}{args.out.suffix}")
            out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-y",
                    "-framerate", str(args.fps), "-i", str(frames / vname / "%05d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16",
                    # Tag the stream explicitly so players don't lift black to gray
                    # (bt601-vs-709 and full-vs-limited range guesses).
                    "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                    "-colorspace", "bt709", "-color_primaries", "bt709",
                    "-color_trc", "bt709", "-color_range", "tv",
                    "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                    str(out),
                ],
                check=True,
            )
            outs.append(out)
    for out in outs:
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
