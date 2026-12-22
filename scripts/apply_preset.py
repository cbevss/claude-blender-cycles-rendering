#!/usr/bin/env python3
"""Apply a JSON render preset (preview, review or final) to a .blend file, and optionally render.

    blender -b shot.blend --python-exit-code 1 --python apply_preset.py -- \
        --preset templates/preset-final.json --report out/final.json --render out/final.png

Only the settings named in the preset are changed. Resolution, frame range, camera and passes are
left alone. The .blend file is not overwritten; pass --save to write a configured copy.

Exit codes: 0 success, 1 Blender rejected a setting or the render failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cycles_core import load_preset  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="apply_preset.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--preset", required=True, help="preset JSON file (see templates/)")
    parser.add_argument("--device", default="keep", choices=("keep", "CPU", "OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"),
                        help="compute device; 'keep' leaves the file's choice (default)")
    parser.add_argument("--set", action="append", default=[], metavar="SECTION.PROP=VALUE",
                        help="override one preset value, for example cycles.samples=512 (repeatable)")
    parser.add_argument("--save", help="write the configured scene to this new .blend file")
    parser.add_argument("--render", help="render the current frame to this image (.png, .jpg or .exr)")
    parser.add_argument("--report", help="write the list of changed settings and timing as JSON")
    return parser


def with_overrides(preset: dict, overrides: list[str]) -> dict:
    """Apply --set values to a copy of the preset and validate the result."""
    from cycles_core import validate_preset

    result = json.loads(json.dumps(preset))
    for item in overrides:
        key, separator, raw = item.partition("=")
        section, _, prop = key.partition(".")
        if not separator or not prop:
            raise ValueError(f"--set needs SECTION.PROP=VALUE, got {item!r}")
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw
        result.setdefault(section, {})[prop] = value
    if problems := validate_preset(result):
        raise ValueError("; ".join(problems))
    return result


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        preset = with_overrides(load_preset(args.preset), args.set)
    except ValueError as error:
        print(f"apply_preset: {error}", file=sys.stderr)
        return 2
    try:
        import bpy
        from cycles_bpy import apply_preset, set_device
    except ImportError:
        print("apply_preset: run this inside Blender: blender -b file.blend --python apply_preset.py -- ...",
              file=sys.stderr)
        return 2
    scene = bpy.context.scene
    try:
        changes = apply_preset(scene, preset)
        devices = set_device(scene, args.device)
    except RuntimeError as error:
        print(f"apply_preset: {error}", file=sys.stderr)
        return 1
    report = {"preset": preset.get("name"), "blender": bpy.app.version_string,
              "device": scene.cycles.device, "devices": devices, "changes": changes}
    print(f"applied preset '{preset.get('name')}': {len(changes)} settings changed")

    if args.save:
        target = Path(args.save).resolve()
        if bpy.data.filepath and target == Path(bpy.data.filepath).resolve():
            print("apply_preset: --save must not be the input file", file=sys.stderr)
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True, compress=True)

    if args.render:
        target = Path(args.render).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".exr": "OPEN_EXR"}
        if target.suffix.lower() not in formats:
            print("apply_preset: --render needs a .png, .jpg or .exr path", file=sys.stderr)
            return 2
        image = scene.render.image_settings
        if hasattr(image, "media_type"):  # Blender 5.0 and later
            image.media_type = "IMAGE"
        image.file_format = formats[target.suffix.lower()]
        if image.file_format == "PNG":
            image.color_mode, image.color_depth = ("RGBA" if scene.render.film_transparent else "RGB"), "8"
        scene.render.filepath = str(target)
        started = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        report["render_seconds"] = round(time.perf_counter() - started, 2)
        if not target.is_file():
            print(f"apply_preset: render did not produce {target.name}", file=sys.stderr)
            return 1
        print(f"rendered {target.name} in {report['render_seconds']} s")

    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(argv))
