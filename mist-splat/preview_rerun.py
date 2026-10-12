"""Log a sequence of SHARP .ply splats onto a Rerun timeline so it plays like a video.

Usage:
    python preview_rerun.py SPLAT_DIR [--out preview.rrd] [--keep 0.25] [--spawn]

SHARP writes standard 3DGS PLYs (log scales, logit opacity, SH DC colors) in OpenCV
camera coordinates (x right, y down, z forward). Rerun's GaussianSplats3D wants
natural values, so we convert here. --keep randomly subsamples splats to keep the
.rrd small (each SHARP frame is ~1.2M splats / 66 MB).
"""

import argparse
from pathlib import Path

import numpy as np
import rerun as rr
from plyfile import PlyData

SH_C0 = 0.28209479177387814


def load_sharp_ply(path: Path, keep: float, rng: np.random.Generator) -> dict:
    v = PlyData.read(str(path))["vertex"].data
    if keep < 1.0:
        v = v[rng.random(len(v)) < keep]
        # Compensate for dropped splats so the image doesn't thin out too much.
        # Perceived coverage is projected area (~scale^2), so boost by keep^(-1/2).
        scale_boost = keep ** (-1 / 2)
    else:
        scale_boost = 1.0

    centers = np.stack([v["x"], v["y"], v["z"]], axis=1)
    scales = np.exp(np.stack([v["scale_0"], v["scale_1"], v["scale_2"]], axis=1)) * scale_boost
    # 3DGS stores quaternions as (w, x, y, z); Rerun wants (x, y, z, w).
    quats = np.stack([v["rot_1"], v["rot_2"], v["rot_3"], v["rot_0"]], axis=1)
    quats /= np.linalg.norm(quats, axis=1, keepdims=True)
    rgb = np.clip(np.stack([v["f_dc_0"], v["f_dc_1"], v["f_dc_2"]], axis=1) * SH_C0 + 0.5, 0, 1)
    alpha = 1 / (1 + np.exp(-v["opacity"]))
    colors = (np.concatenate([rgb, alpha[:, None]], axis=1) * 255).astype(np.uint8)
    return dict(centers=centers, scales=scales, quaternions=quats, colors=colors)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("splat_dir", type=Path)
    ap.add_argument("--out", type=Path, default=Path("preview.rrd"))
    ap.add_argument("--keep", type=float, default=0.25, help="fraction of splats to keep per frame")
    ap.add_argument("--spawn", action="store_true", help="open the Rerun viewer instead of saving")
    args = ap.parse_args()

    plys = sorted(args.splat_dir.glob("*.ply"))
    if not plys:
        raise SystemExit(f"no .ply files in {args.splat_dir}")

    rr.init("mist_splat_preview", spawn=args.spawn)
    if not args.spawn:
        rr.save(args.out)
    rr.log("scene", rr.ViewCoordinates.RDF, static=True)  # OpenCV: right, down, forward

    rng = np.random.default_rng(0)
    for i, ply in enumerate(plys):
        rr.set_time("frame", sequence=i)
        rr.log("scene/splats", rr.GaussianSplats3D(**load_sharp_ply(ply, args.keep, rng)))
        print(f"logged {ply.name} ({i + 1}/{len(plys)})")

    if not args.spawn:
        print(f"wrote {args.out} — open with: rerun {args.out}")


if __name__ == "__main__":
    main()
