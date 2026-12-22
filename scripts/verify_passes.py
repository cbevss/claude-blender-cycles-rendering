#!/usr/bin/env python3
"""Check that a multilayer EXR from Cycles can be put back together.

    blender -b --python-exit-code 1 --python verify_passes.py -- out/shot.exr --report out/verify.json

Two checks for every view layer in the file, each against the combined image before denoising ("Noisy Image" when the file has it,
otherwise "Combined"):
  1. light passes: colour x (direct + indirect) per lobe, plus volume, emission, environment
  2. light groups: the sum of every Combined_<group> layer
It also reports how far the denoised Combined is from the same sum, which is why a comp that
rebuilds from passes does not match a denoised beauty.

Needs OpenImageIO and NumPy, both bundled with Blender 5.
Exit codes: 0 within tolerance, 1 a check exceeds --tolerance or nothing to check, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="verify_passes.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="multilayer EXR written by Cycles")
    parser.add_argument("--tolerance", type=float, default=0.01,
                        help="allowed mean absolute difference relative to the image mean (default 0.01)")
    parser.add_argument("--report", help="write a JSON report")
    return parser


def verify(layers: dict, tolerance: float) -> dict:
    from noise_metrics import difference_stats, rebuild_beauty

    rgb = {name: array[..., :3] for name, array in layers.items() if array.shape[-1] >= 3}
    if "Combined" not in rgb:
        raise ValueError("the file has no Combined layer")
    noisy = rgb.get("Noisy Image")
    target = rgb["Combined"] if noisy is None else noisy
    report = {"target": "Combined" if noisy is None else "Noisy Image", "checks": {}}
    if any(f"{lobe} Color" in rgb for lobe in ("Diffuse", "Glossy", "Transmission")):
        rebuilt = rebuild_beauty(rgb)
        report["checks"]["light_passes"] = difference_stats(rebuilt, target)
        if noisy is not None:
            report["denoised_combined_vs_light_passes"] = difference_stats(rebuilt, rgb["Combined"])
    groups = [array for name, array in rgb.items() if name.startswith("Combined_")]
    if groups:
        report["checks"]["light_groups"] = difference_stats(sum(groups[1:], groups[0]), target)
    for check in report["checks"].values():
        check["passed"] = check["mean_abs_relative"] <= tolerance
    report["passed"] = bool(report["checks"]) and all(c["passed"] for c in report["checks"].values())
    return report


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        from exr_pixels import read_view_layers
        views = {name or "(unnamed)": verify(layers, args.tolerance)
                 for name, layers in read_view_layers(args.file).items()}
        report = {"view_layers": views, "passed": bool(views) and all(v["passed"] for v in views.values())}
    except (ImportError, RuntimeError, ValueError) as error:
        print(f"verify_passes: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    for name, view in report["view_layers"].items():
        if view["checks"].get("light_groups", {}).get("passed") is False:
            print(f"verify_passes: {name}: light groups do not add up; a light, the world or an emissive "
                  "object is probably in no group. Blender turns dots in group names into underscores, "
                  "which breaks assignments made with the dotted name.", file=sys.stderr)
    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(argv))
