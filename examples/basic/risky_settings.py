"""Give the demo scene the kind of settings a hurried artist leaves behind, and save a copy.

    blender -b out/demo.blend --python-exit-code 1 --python examples/basic/risky_settings.py -- --out out/risky.blend
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Save the open scene with deliberately risky render settings.")
    parser.add_argument("--out", required=True, help="path of the .blend copy to write")
    args = parser.parse_args(argv)

    scene = bpy.context.scene
    cycles = scene.cycles
    cycles.samples = 64                      # below the first adaptive convergence check
    cycles.adaptive_threshold = 0.01
    cycles.use_denoising = True
    cycles.denoising_input_passes = "RGB"
    cycles.sample_clamp_indirect = 1.0
    cycles.sample_clamp_direct = 3.0
    cycles.transmission_bounces = 2
    scene.view_settings.exposure = 2.0
    scene.render.resolution_percentage = 50
    scene.view_layers[0].use_pass_z = True   # dropped: the output below is PNG
    scene.render.image_settings.file_format = "PNG"

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), copy=True, compress=True)
    print(f"written: {out.name}")


if __name__ == "__main__":
    main()
