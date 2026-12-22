#!/usr/bin/env python3
"""Configure view layer passes and file output from a JSON file, and optionally render and verify.

    blender -b shot.blend --python-exit-code 1 --python configure_passes.py -- \
        --config templates/output-comp.json --render out/shot.exr --report out/passes.json

The same passes are set on every view layer that is enabled for rendering. Passes that are not
listed are switched off, so the file contents are predictable. Light groups and AOVs already
defined in the file are kept. After rendering a multilayer EXR the header is read
back and the run fails if a requested pass is missing.

Exit codes: 0 success, 1 render failed or a pass is missing, 2 bad arguments or configuration.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cycles_core import CRYPTOMATTE, PASSES, expected_layers, validate_output  # noqa: E402
from exr_info import missing_layers, read_header  # noqa: E402

SUFFIX = {"OPEN_EXR_MULTILAYER": ".exr", "OPEN_EXR": ".exr", "PNG": ".png"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="configure_passes.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, help="output configuration JSON (see templates/)")
    parser.add_argument("--render", help="render the current frame to this file")
    parser.add_argument("--save", help="write the configured scene to this new .blend file")
    parser.add_argument("--report", help="write a JSON report")
    return parser


def rendered_layers(scene) -> list:
    return [layer for layer in scene.view_layers if layer.use]


def apply_output(scene, config: dict) -> None:
    wanted = set(config.get("passes", []))
    mattes = config.get("cryptomatte", [])
    for layer in rendered_layers(scene):
        for name, (owner, prop, _) in PASSES.items():
            setattr(layer if owner == "layer" else layer.cycles, prop, name in wanted)
        for kind in CRYPTOMATTE:
            setattr(layer, f"use_pass_cryptomatte_{kind}", kind in mattes)
        layer.pass_cryptomatte_depth = config.get("cryptomatte_levels", 6)

    output, image = config["output"], scene.render.image_settings
    # media_type must change first: the multilayer format is not offered for single images.
    if hasattr(image, "media_type"):  # Blender 5.0 and later
        image.media_type = "MULTI_LAYER_IMAGE" if output["format"] == "OPEN_EXR_MULTILAYER" else "IMAGE"
    image.file_format = output["format"]
    image.color_depth = output["color_depth"]
    if output["format"] != "PNG":
        image.exr_codec = output.get("codec", "ZIP")
    if output["format"] != "OPEN_EXR_MULTILAYER":  # do not inherit greyscale or a missing alpha
        image.color_mode = "RGBA" if scene.render.film_transparent else "RGB"


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"configure_passes: cannot read configuration: {error}", file=sys.stderr)
        return 2
    if problems := validate_output(config):
        print("configure_passes: " + "; ".join(problems), file=sys.stderr)
        return 2
    try:
        import bpy
        from cycles_bpy import ungrouped_lights
    except ImportError:
        print("configure_passes: run this inside Blender", file=sys.stderr)
        return 2

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    apply_output(scene, config)
    layers = rendered_layers(scene)
    if not layers:
        print("configure_passes: no view layer is enabled for rendering", file=sys.stderr)
        return 1
    groups = {layer.name: [group.name for group in layer.lightgroups] for layer in layers}
    report = {"config": config.get("name"), "blender": bpy.app.version_string, "light_groups": groups,
              "ungrouped_lights": {layer.name: ungrouped_lights(scene, layer) for layer in layers}}
    for name, lights in report["ungrouped_lights"].items():
        if lights:
            print(f"configure_passes: warning: {name}: not in any light group of this layer: " + ", ".join(lights),
                  file=sys.stderr)

    if args.save:
        target = Path(args.save).resolve()
        if bpy.data.filepath and target == Path(bpy.data.filepath).resolve():
            print("configure_passes: --save must not be the input file", file=sys.stderr)
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True, compress=True)

    code = 0
    if args.render:
        target = Path(args.render).resolve()
        suffix = SUFFIX[config["output"]["format"]]
        if target.suffix.lower() != suffix:
            print(f"configure_passes: --render path must end in {suffix}", file=sys.stderr)
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(target)
        bpy.ops.render.render(write_still=True)
        if not target.is_file():
            print("configure_passes: render produced no file", file=sys.stderr)
            return 1
        report["bytes"] = target.stat().st_size
        if config["output"]["format"] == "OPEN_EXR_MULTILAYER":
            parts = read_header(target)
            wanted = [f"{name}.{item}" for name, names in groups.items()
                      for item in expected_layers(config, tuple(names))]
            missing = missing_layers(parts, wanted)
            report["layers"] = [part["name"] for part in parts]
            report["missing"] = missing
            if missing:
                print("configure_passes: missing from the EXR: " + ", ".join(missing), file=sys.stderr)
                code = 1
            else:
                print(f"verified {len(parts)} parts in {target.name}")

    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(argv))
