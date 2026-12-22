"""Rebalance the lights of a finished render from its light group passes, without re-rendering.

    blender -b out/final.blend --python-exit-code 1 --python examples/advanced/relight.py -- \
        --exr out/shot.exr --out out/relight --mix "warmer-key=key:1.0,0.8,0.55" --mix "spark-off=spark:0"

Each --mix is NAME=GROUP:GAIN[;GROUP:GAIN...]; a gain is one number or R,G,B. Unlisted groups keep
gain 1. The result is scene-linear sum of the groups, saved as PNG through the .blend file's view
transform. It equals the render only for passes without denoising (see the printed note).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


def parse_mix(text: str) -> tuple[str, dict]:
    name, separator, body = text.partition("=")
    if not separator or not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"--mix needs NAME=GROUP:GAIN, got {text!r}")
    gains = {}
    for item in body.split(";"):
        group, colon, value = item.partition(":")
        channels = [float(part) for part in value.split(",")] if colon else []
        if len(channels) not in (1, 3):
            raise ValueError(f"gain for {group!r} must be one number or R,G,B")
        gains[group] = channels * 3 if len(channels) == 1 else channels
    return name, gains


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Relight from light group passes.")
    parser.add_argument("--exr", required=True, help="multilayer EXR with Combined_<group> layers")
    parser.add_argument("--out", required=True, help="directory for the PNG files")
    parser.add_argument("--view-layer", help="needed only when the EXR holds several view layers")
    parser.add_argument("--mix", action="append", default=[], help="NAME=GROUP:GAIN[;GROUP:GAIN]; repeatable")
    args = parser.parse_args(argv)

    import bpy
    import numpy as np
    from exr_pixels import read_layers

    try:
        layers = read_layers(args.exr, args.view_layer)
    except RuntimeError as error:
        print(f"relight: {error}", file=sys.stderr)
        return 2
    groups = {name[len("Combined_"):]: data[..., :3] for name, data in layers.items() if name.startswith("Combined_")}
    if not groups:
        print("relight: the EXR has no Combined_<group> layers", file=sys.stderr)
        return 2
    try:
        mixes = [("as-rendered", {})] + [parse_mix(item) for item in args.mix]
    except ValueError as error:
        print(f"relight: {error}", file=sys.stderr)
        return 2
    unknown = {g for _, gains in mixes for g in gains} - set(groups)
    if unknown:
        print(f"relight: no such light group: {', '.join(sorted(unknown))}; have {', '.join(sorted(groups))}",
              file=sys.stderr)
        return 2

    scene = bpy.context.scene
    settings = scene.render.image_settings
    settings.media_type, settings.file_format = "IMAGE", "PNG"
    settings.color_mode, settings.color_depth = "RGB", "8"
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for name, gains in mixes:
        total = sum(data * np.array(gains.get(group, (1.0, 1.0, 1.0)), np.float32) for group, data in groups.items())
        height, width, _ = total.shape
        rgba = np.ones((height, width, 4), np.float32)
        rgba[..., :3] = total[::-1]
        image = bpy.data.images.new(name, width, height, float_buffer=True)
        image.pixels.foreach_set(rgba.ravel())
        image.save_render(str(out / f"{name}.png"), scene=scene)
        print(f"wrote {name}.png")
    print("note: light group passes are not denoised; denoise the recombined image in the compositor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
