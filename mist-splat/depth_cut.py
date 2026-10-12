"""Keep only the near part of each SHARP splat so the background falls away to black.

In mist, every lit pixel becomes glowing fog, so a full-frame scene reads as a wall of
light. Cutting splats beyond a depth (with a soft opacity fade) makes the foreground
float in the dark instead.

Usage:
    python depth_cut.py SPLAT_DIR OUT_DIR [--pct 55] [--fade 0.25] [--smooth 9]

SHARP reconstructs every frame independently, so its depth scale drifts a little from
frame to frame. A single absolute cut depth would slice through different content as the
scale breathes, making the background boundary pop. Instead we take the --pct depth
percentile of every frame and smooth that over time (--smooth frames), so the cut follows
the drift without jittering. --smooth 0 falls back to a fixed cut from the first frame.
"""

import argparse
from pathlib import Path

import numpy as np
from plyfile import PlyData, PlyElement


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("splat_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--pct", type=float, default=55, help="cut depth percentile")
    ap.add_argument("--fade", type=float, default=0.25, help="fade width, fraction of cut depth (0 = hard slice)")
    ap.add_argument("--smooth", type=int, default=9,
                    help="frames of temporal smoothing for the cut depth (even values round up "
                         "to the next odd window); 0 = fixed cut from the first frame")
    args = ap.parse_args()

    plys = sorted(args.splat_dir.glob("*.ply"))
    if not plys:
        raise SystemExit(f"no .ply files in {args.splat_dir}")

    pcts = np.array([
        float(np.percentile(np.asarray(PlyData.read(str(p))["vertex"]["z"]), args.pct))
        for p in plys
    ])
    if args.smooth > 0:
        half = args.smooth // 2
        cuts = np.array([pcts[max(0, i - half):i + half + 1].mean() for i in range(len(pcts))])
    else:
        cuts = np.full(len(pcts), pcts[0])
    print(f"cut depth {cuts.min():.2f}..{cuts.max():.2f} (pct {args.pct}, smooth {args.smooth})")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for ply, cut in zip(plys, cuts):
        data = PlyData.read(str(ply))
        v = data["vertex"].data
        keep = v["z"] < cut
        if not keep.any():
            print(f"{ply.name}: WARNING nothing in front of the cut — writing an empty (black) frame")
        v = v[keep].copy()
        if len(v):
            fade_start = cut * (1 - args.fade)
            denom = max(cut - fade_start, 1e-9)
            w = np.clip((cut - v["z"]) / denom, 0, 1)  # 1 = fully kept, 0 = at the cut
            alpha = 1 / (1 + np.exp(-v["opacity"]))
            v["opacity"] = logit(alpha * w)
        elements = [PlyElement.describe(v, "vertex")] + [e for e in data.elements if e.name != "vertex"]
        PlyData(elements, byte_order="<").write(str(args.out_dir / ply.name))
        print(f"{ply.name}: kept {keep.mean():.0%} of splats (cut {cut:.2f})")


if __name__ == "__main__":
    main()
