"""Write one comp render with each EXR codec; report size and which layers are no longer exact.

    blender -b out/demo.blend --python-exit-code 1 --python examples/advanced/codec_compare.py -- --out out/codecs
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Compare EXR codecs on the comp pass set.")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--samples", type=int, default=64)
    args = parser.parse_args(argv)

    import bpy
    import numpy as np
    from configure_passes import apply_output
    from exr_pixels import read_layers

    scene = bpy.context.scene
    apply_output(scene, json.loads((ROOT / "templates" / "output-comp.json").read_text(encoding="utf-8")))
    scene.cycles.samples = args.samples
    bpy.ops.render.render()
    result = bpy.data.images["Render Result"]
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    rows, baseline = [], None
    for codec in ("NONE", "ZIP", "ZIPS", "PIZ", "RLE", "HTJ2K", "PXR24", "DWAA", "DWAB"):
        scene.render.image_settings.exr_codec = codec
        path = out / f"{codec}.exr"
        result.save_render(str(path), scene=scene)
        layers = read_layers(path)
        if baseline is None:
            baseline = layers
        changed = sorted(name for name, data in layers.items()
                         if not np.array_equal(data, baseline[name], equal_nan=True))
        ids = [name for name in layers if name.startswith("Crypto")]
        changed_ids = sum(int((layers[n][..., [0, 2]] != baseline[n][..., [0, 2]]).sum()) for n in ids)
        total_ids = sum(int((baseline[n][..., [0, 2]] != 0).sum()) for n in ids)
        rows.append({"codec": codec, "bytes": path.stat().st_size, "changed_layers": changed,
                     "changed_cryptomatte_ids": changed_ids, "nonzero_cryptomatte_ids": total_ids})
        print(f"{codec:6s} {path.stat().st_size / 1e6:7.1f} MB  {len(changed):2d} layers changed  "
              f"{changed_ids} of {total_ids} matte IDs changed")
        path.unlink()
    (out / "codecs.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
