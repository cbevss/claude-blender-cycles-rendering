#!/usr/bin/env python3
"""Measure noise, bias and time against a high-sample reference of your own shot.

    blender -b shot.blend --python-exit-code 1 --python noise_benchmark.py -- \
        --out out/bench --width 480 --height 270 --reference-samples 4096 \
        --samples 32,64,128,256,512 --thresholds 0.1,0.03,0.01 --variants templates/variants-light-paths.json

Three kinds of run, all compared with one reference rendered from the same scene settings with no
adaptive sampling, no denoising and a different seed (the same seed would share samples with the
test renders and understate their error):

  ladder      fixed sample counts, adaptive sampling off
  thresholds  adaptive sampling on, --threshold-cap samples at most
  variants    --variant-samples fixed samples with the settings listed in --variants changed

Each run records wall time, error of the noisy and the denoised image (relative RMSE with the
worst 0.1% of pixels discarded, and sRGB PSNR), mean luminance relative to the reference, the
number of firefly pixels, and the mean samples per pixel actually taken.
Writes results.json, results.csv and PNG files (with the scene's view transform) to --out.

Only the first enabled view layer is rendered. Its sample override, sample subsets, the render
region, compositing and the sequencer are switched off for the measurement, because each of them
would silently change what is being compared. The .blend file is not modified. Exit codes: 0 success, 1 a render failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cycles_core import PRESET_SECTIONS, loglog_slope, samples_for_target_error, validate_preset  # noqa: E402


def int_list(text: str) -> list[int]:
    values = [int(item) for item in text.split(",") if item.strip()]
    if any(value < 1 for value in values):
        raise argparse.ArgumentTypeError("sample counts must be positive")
    return values


def float_list(text: str) -> list[float]:
    values = [float(item) for item in text.split(",") if item.strip()]
    if any(not 0 < value <= 1 for value in values):
        raise argparse.ArgumentTypeError("thresholds must be above 0 and at most 1")
    return values


SAMPLE_PROGRESS = re.compile(r"Sample (\d+)/\d+")


def reached_samples(messages: list[str], cap: int) -> int:
    """Highest sample count the render reported; adaptive renders can finish before the cap.

    The Debug Sample Count pass is divided by this number, not by the Max Samples setting.
    """
    seen = [int(match.group(1)) for text in messages if (match := SAMPLE_PROGRESS.search(text))]
    return max(seen, default=cap)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="noise_benchmark.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--width", type=int, default=480)
    parser.add_argument("--height", type=int, default=270)
    parser.add_argument("--reference-samples", type=int, default=4096)
    parser.add_argument("--samples", type=int_list, default=[32, 64, 128, 256, 512], help="ladder, comma separated")
    parser.add_argument("--thresholds", type=float_list, default=[], help="noise thresholds, comma separated")
    parser.add_argument("--threshold-cap", type=int, default=2048, help="max samples for threshold runs")
    parser.add_argument("--variants", help='JSON file: [{"label": "...", "set": {"cycles.max_bounces": 2}}]')
    parser.add_argument("--variant-samples", type=int, default=256)
    parser.add_argument("--target", type=float, help="relative RMSE to extrapolate a sample count for")
    return parser


def load_variants(path: str) -> list[dict]:
    """Read and validate the variants file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("variants must be a non-empty list")
    labels = set()
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not isinstance(item.get("set"), dict):
            raise ValueError("each variant needs a 'label' string and a 'set' object")
        label = item["label"]
        if label in labels or not label.replace("-", "").replace("_", "").isalnum():
            raise ValueError(f"variant label {label!r} must be unique, letters, digits, '-' or '_'")
        labels.add(label)
        preset: dict = {"intent": "review"}
        for key, value in item["set"].items():
            section, _, prop = key.partition(".")
            if section not in PRESET_SECTIONS:
                raise ValueError(f"{label}: unknown section in {key}")
            preset.setdefault(section, {})[prop] = value
        if problems := validate_preset(preset):
            raise ValueError(f"{label}: " + "; ".join(problems))
    return data


def summarise(rows: list[dict], target: float | None) -> dict:
    ladder = [r for r in rows if r["kind"] == "ladder"]
    summary: dict = {}
    if len(ladder) >= 2:
        samples = [r["samples"] for r in ladder]
        summary["noisy_slope"] = round(loglog_slope(samples, [r["noisy_rel_rmse"] for r in ladder]), 3)
        summary["denoised_slope"] = round(loglog_slope(samples, [r["denoised_rel_rmse"] for r in ladder]), 3)
        if target:
            last = ladder[-1]
            summary["samples_for_target_noisy"] = samples_for_target_error(
                last["samples"], last["noisy_rel_rmse"], target)
    return summary


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        variants = load_variants(args.variants) if args.variants else []
    except (OSError, ValueError) as error:
        print(f"noise_benchmark: {error}", file=sys.stderr)
        return 2
    try:
        import bpy
        import numpy as np
        from cycles_bpy import apply_preset
        from exr_pixels import read_layers
        from noise_metrics import energy_ratio, outlier_pixels, psnr_srgb, rel_rmse
    except ImportError as error:
        print(f"noise_benchmark: run this inside Blender ({error})", file=sys.stderr)
        return 2

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    render, cycles = scene.render, scene.cycles
    layer = next((item for item in scene.view_layers if item.use), None)
    if layer is None:
        print("noise_benchmark: no view layer is enabled for rendering", file=sys.stderr)
        return 1
    for item in scene.view_layers:
        item.use = item == layer
    layer.samples = 0  # a view layer override would replace every requested sample count
    cycles.use_sample_subset = False
    render.use_border = render.use_compositing = render.use_sequencer = False
    render.resolution_x, render.resolution_y, render.resolution_percentage = args.width, args.height, 100
    render.use_persistent_data = True
    cycles.time_limit = 0.0
    cycles.use_animated_seed = False
    base_seed = cycles.seed
    exr = out / "_last.exr"

    def save_png(name: str, rgb) -> None:
        height, width, _ = rgb.shape
        rgba = np.ones((height, width, 4), np.float32)
        rgba[..., :3] = rgb[::-1]  # Blender images are stored bottom row first
        image = bpy.data.images.new(name, width, height, float_buffer=True)
        image.pixels.foreach_set(rgba.ravel())
        settings = render.image_settings
        settings.media_type, settings.file_format = "IMAGE", "PNG"
        settings.color_mode, settings.color_depth = "RGB", "8"
        image.save_render(str(out / f"{name}.png"), scene=scene)
        bpy.data.images.remove(image)

    messages: list[str] = []

    def on_stats(*arguments) -> None:
        messages.extend(item for item in arguments if isinstance(item, str))

    bpy.app.handlers.render_stats.append(on_stats)

    def shoot(samples: int, *, threshold: float | None, denoise: bool, seed: int):
        cycles.samples = samples
        cycles.use_adaptive_sampling = threshold is not None
        if threshold is not None:
            cycles.adaptive_threshold = threshold
        cycles.seed = seed
        cycles.use_denoising = layer.cycles.use_denoising = denoise
        layer.cycles.denoising_store_passes = denoise
        layer.cycles.pass_debug_sample_count = True
        settings = render.image_settings
        settings.media_type = "MULTI_LAYER_IMAGE"
        settings.file_format, settings.color_depth, settings.exr_codec = "OPEN_EXR_MULTILAYER", "32", "ZIP"
        render.filepath = str(exr)
        messages.clear()
        started = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        seconds = time.perf_counter() - started
        layers = read_layers(exr)
        final = layers["Combined"][..., :3]
        noisy = layers["Noisy Image"][..., :3] if denoise else final
        used = float(layers["Debug Sample Count"].mean()) * reached_samples(messages, samples)
        return noisy, final, used, seconds

    try:
        print(f"reference: {args.reference_samples} samples", flush=True)
        _, reference, _, reference_seconds = shoot(args.reference_samples, threshold=None, denoise=False,
                                                   seed=base_seed + 1)
        save_png("reference", reference)

        rows: list[dict] = []

        def measure(kind: str, label: str, samples: int, threshold: float | None = None) -> None:
            noisy, denoised, used, seconds = shoot(samples, threshold=threshold, denoise=True, seed=base_seed)
            row = {"kind": kind, "label": label, "samples": samples, "threshold": threshold,
                   "mean_samples": round(used, 1), "seconds": round(seconds, 2),
                   "noisy_rel_rmse": round(rel_rmse(noisy, reference), 5),
                   "denoised_rel_rmse": round(rel_rmse(denoised, reference), 5),
                   "noisy_psnr": round(psnr_srgb(noisy, reference), 2),
                   "denoised_psnr": round(psnr_srgb(denoised, reference), 2),
                   "energy_ratio": round(energy_ratio(noisy, reference), 5),
                   "fireflies": outlier_pixels(noisy, reference)}
            rows.append(row)
            save_png(f"{label}_noisy", noisy)
            save_png(f"{label}_denoised", denoised)
            print(f"{label}: {row['seconds']} s, mean samples {row['mean_samples']}, "
                  f"relRMSE {row['noisy_rel_rmse']} -> {row['denoised_rel_rmse']}, "
                  f"energy {row['energy_ratio']}, fireflies {row['fireflies']}", flush=True)

        for samples in args.samples:
            measure("ladder", f"samples-{samples}", samples)
        for threshold in args.thresholds:
            measure("threshold", f"threshold-{threshold:g}", args.threshold_cap, threshold)
        for variant in variants:
            preset: dict = {}
            for key, value in variant["set"].items():
                section, _, prop = key.partition(".")
                preset.setdefault(section, {})[prop] = value
            before = {(s, p): getattr(getattr(scene, s), p) for s, values in preset.items() for p in values}
            apply_preset(scene, preset)
            measure("variant", variant["label"], args.variant_samples)
            for (section, prop), value in before.items():
                setattr(getattr(scene, section), prop, value)
    except RuntimeError as error:
        print(f"noise_benchmark: {error}", file=sys.stderr)
        return 1
    finally:
        exr.unlink(missing_ok=True)

    result = {
        "blender": bpy.app.version_string,
        "machine": {"system": platform.system(), "threads": render.threads, "logical_cpus": os.cpu_count()},
        "device": cycles.device,
        "view_layer": layer.name,
        "resolution": [args.width, args.height],
        "reference": {"samples": args.reference_samples, "seconds": round(reference_seconds, 2)},
        "variant_samples": args.variant_samples,
        "runs": rows,
        "summary": summarise(rows, args.target),
    }
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if rows:
        with open(out / "results.csv", "w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print("summary: " + json.dumps(result["summary"]))
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(argv))
