"""Open an interactive viewer for a SHARP splat sequence in your browser.

The sequence plays like a video while you orbit/pan/zoom with the mouse. A Record
button captures exactly what you see and downloads it as a video file; recording can
be started and stopped as often as you like while you keep moving.

Usage:
    python view_splats.py SPLAT_DIR [--fps 12] [--every 1] [--depth-from DIR]

Every frame is held in memory at full quality (~66 MB each as loaded), so for long
clips use --every N to view every Nth frame.
"""

import argparse
import functools
import http.server
import json
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

import numpy as np

from render_video import scene_params

HERE = Path(__file__).resolve().parent

last_ping: dict = {"t": None}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        # The viewer pings every couple of seconds; with --auto-quit the server
        # shuts down once the tab closes (see watchdog below).
        if self.path == "/ping":
            last_ping["t"] = time.time()
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("splat_dir", type=Path, help="folder of .ply splats, or a single .ply")
    ap.add_argument("--fps", type=float, default=12, help="playback speed")
    ap.add_argument("--every", type=int, default=1, help="load every Nth frame (saves memory)")
    ap.add_argument("--depth-from", type=Path,
                    help="take the orbit pivot depth from this splat dir instead")
    ap.add_argument("--auto-quit", action="store_true",
                    help="shut the server down when the viewer tab closes (used by the Mac app)")
    args = ap.parse_args()

    src = args.splat_dir.resolve()
    # Picking a run folder instead of its splats subfolder is an easy mistake — fix it up.
    if src.is_dir() and not any(src.glob("*.ply")) and (src / "splats").is_dir():
        src = src / "splats"
    plys = [src] if src.suffix == ".ply" else sorted(src.glob("*.ply"))[::max(args.every, 1)]
    if not plys:
        raise SystemExit(f"no .ply files in {args.splat_dir}")

    params = scene_params(plys[0])
    if args.depth_from:
        ref = sorted(args.depth_from.glob("*.ply"))
        if not ref:
            raise SystemExit(f"no .ply files in {args.depth_from}")
        params["depth"] = scene_params(ref[0])["depth"]
    if not np.isfinite(params["depth"]):
        raise SystemExit("scene depth is NaN — is the first splat file empty? "
                         "(use --depth-from with an uncut splat dir)")

    total_mb = sum(p.stat().st_size for p in plys) / 1e6
    print(f"{len(plys)} frames, {total_mb:,.0f} MB of splats")
    if total_mb > 4000:
        print("that's a lot to hold in memory — consider --every 2 (or higher)")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "index.html").symlink_to(HERE / "render" / "viewer.html")
        (root / "splats").symlink_to(plys[0].parent)
        (root / "manifest.json").write_text(json.dumps({
            "files": [p.name for p in plys],
            "fps": args.fps,
            "vfov": params["vfov"],
            "depth": params["depth"],
        }))

        handler = functools.partial(QuietHandler, directory=str(root))
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        url = f"http://127.0.0.1:{httpd.server_address[1]}/index.html"
        print(f"viewer: {url}")
        print("recordings download through the browser (usually to ~/Downloads); Ctrl+C here to quit")

        if args.auto_quit:
            def watchdog() -> None:
                start = time.time()
                while True:
                    time.sleep(2)
                    t = last_ping["t"]
                    if (time.time() - start > 120) if t is None else (time.time() - t > 20):
                        break
                print("viewer tab closed — shutting down")
                httpd.shutdown()
            threading.Thread(target=watchdog, daemon=True).start()

        webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nbye")
        finally:
            httpd.server_close()


if __name__ == "__main__":
    main()
