"""Print the 8-bit code value that each view transform gives to flat scene-linear greys.

    blender -b --python-exit-code 1 --python examples/intermediate/view_transforms.py -- --out out/views
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

VIEWS = ("Standard", "AgX", "Khronos PBR Neutral", "ACES 2.0")
LEVELS = (0.18, 1.0, 4.0, 16.0)


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Measure view transforms on flat greys.")
    parser.add_argument("--out", required=True, help="output directory")
    args = parser.parse_args(argv)

    import bpy
    import numpy as np
    import OpenImageIO as oiio

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    settings = scene.render.image_settings
    settings.media_type, settings.file_format = "IMAGE", "PNG"
    settings.color_mode, settings.color_depth = "RGB", "8"
    image = bpy.data.images.new("grey", 8, 8, float_buffer=True)
    table = {}
    for view in VIEWS:
        scene.view_settings.view_transform = view
        for level in LEVELS:
            pixels = np.tile(np.array([level, level, level, 1.0], np.float32), 64)
            image.pixels.foreach_set(pixels)
            image.update()
            path = out / "grey.png"
            image.save_render(str(path), scene=scene)
            value = int(oiio.ImageBuf(str(path)).get_pixels(oiio.UINT8)[0, 0, 0])
            table.setdefault(view, {})[str(level)] = value
        print(f"{view:20s} " + "  ".join(f"{k}->{v}" for k, v in table[view].items()))
    (out / "grey.png").unlink(missing_ok=True)
    (out / "views.json").write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
