"""Pure logic for Cycles settings: sampling formulas, preset validation and the audit rules.

No Blender imports, so this module is importable and testable anywhere. The formulas follow the
Cycles source of the Blender 5.3 release branch (intern/cycles/scene/integrator.cpp,
integrator/adaptive_sampling.cpp and kernel/film/light_passes.h).
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

ADAPTIVE_STEP = 16  # Cycles checks convergence every 16 samples.
INTENTS = ("preview", "review", "final")
SEVERITIES = ("info", "warning", "error")


# ---------------------------------------------------------------------------
# Formulas
# ---------------------------------------------------------------------------

def auto_threshold(max_samples: int) -> float:
    """Noise threshold Cycles picks when the threshold is 0."""
    return max(0.001, 1.0 / max_samples)


def resolved_threshold(threshold: float, max_samples: int) -> float:
    return auto_threshold(max_samples) if threshold == 0 else threshold


def auto_min_samples(threshold: float) -> int:
    """Minimum samples Cycles picks when Min Samples is 0 (threshold as typed in the UI)."""
    if threshold <= 0:
        raise ValueError("threshold must be positive; resolve 0 with auto_threshold first")
    return max(4, math.ceil(16.0 / threshold ** 0.3))


def effective_min_samples(threshold: float, min_samples: int, max_samples: int) -> int:
    if min_samples == 0:
        return auto_min_samples(resolved_threshold(threshold, max_samples))
    return max(4, min_samples)


def first_convergence_check(min_samples: int) -> int:
    """Number of samples a pixel has received when it can first be stopped.

    Cycles filters on the 0-based sample index (min_samples + 1) | 15, then every 16th index.
    """
    return ((min_samples + 1) | (ADAPTIVE_STEP - 1)) + 1


def clamp_sum_limit(clamp: float) -> float:
    """Largest R+G+B one path contribution may have. The UI value is multiplied by three."""
    return math.inf if clamp == 0 else clamp * 3.0


def samples_for_target_error(samples: int, error: float, target: float, slope: float = -0.5) -> int:
    """Extrapolate the sample count that reaches `target` error, assuming error ~ samples**slope."""
    if samples < 1 or error <= 0 or target <= 0 or slope >= 0:
        raise ValueError("samples >= 1, error > 0, target > 0 and slope < 0 are required")
    return max(1, math.ceil(samples * (target / error) ** (1.0 / slope)))


def loglog_slope(samples, errors) -> float:
    """Least-squares slope of log(error) against log(samples). Unbiased path tracing gives -0.5."""
    if len(samples) != len(errors) or len(samples) < 2:
        raise ValueError("need at least two (samples, error) pairs")
    xs = [math.log(s) for s in samples]
    ys = [math.log(e) for e in errors]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("sample counts must differ")
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx


# ---------------------------------------------------------------------------
# Preset format
# ---------------------------------------------------------------------------

_BOOL = ("bool",)


def _int(low, high):
    return ("int", low, high)


def _float(low, high):
    return ("float", low, high)


def _enum(*values):
    return ("enum", values)


_STR = ("str",)

PRESET_SECTIONS: dict[str, dict[str, tuple]] = {
    "cycles": {
        "samples": _int(1, 1 << 24),
        "use_adaptive_sampling": _BOOL,
        "adaptive_threshold": _float(0.0, 1.0),
        "adaptive_min_samples": _int(0, 4096),
        "time_limit": _float(0.0, 1e9),
        "use_layer_samples": _enum("USE", "BOUNDED", "IGNORE"),
        "use_sample_subset": _BOOL,
        "use_denoising": _BOOL,
        "denoiser": _enum("OPENIMAGEDENOISE", "OPTIX"),
        "denoising_input_passes": _enum("RGB", "RGB_ALBEDO", "RGB_ALBEDO_NORMAL"),
        "denoising_prefilter": _enum("NONE", "FAST", "ACCURATE"),
        "denoising_quality": _enum("HIGH", "BALANCED", "FAST"),
        "max_bounces": _int(0, 1024),
        "diffuse_bounces": _int(0, 1024),
        "glossy_bounces": _int(0, 1024),
        "transmission_bounces": _int(0, 1024),
        "volume_bounces": _int(0, 1024),
        "transparent_max_bounces": _int(0, 1024),
        "sample_clamp_direct": _float(0.0, 1e8),
        "sample_clamp_indirect": _float(0.0, 1e8),
        "blur_glossy": _float(0.0, 10.0),
        "caustics_reflective": _BOOL,
        "caustics_refractive": _BOOL,
        "light_sampling_threshold": _float(0.0, 1.0),
        "use_light_tree": _BOOL,
        "use_guiding": _BOOL,
        "seed": _int(0, 2147483647),
        "use_animated_seed": _BOOL,
        "pixel_filter_type": _enum("BOX", "GAUSSIAN", "BLACKMAN_HARRIS"),
        "filter_width": _float(0.01, 10.0),
        "film_exposure": _float(0.0, 10.0),
        "film_transparent_glass": _BOOL,
        "film_transparent_roughness": _float(0.0, 1.0),
        "use_fast_gi": _BOOL,
        "tile_size": _int(8, 8192),
    },
    "render": {
        "resolution_percentage": _int(1, 32767),
        "use_border": _BOOL,
        "film_transparent": _BOOL,
        "use_persistent_data": _BOOL,
        "use_motion_blur": _BOOL,
        "motion_blur_shutter": _float(0.0, 1e4),
        "use_simplify": _BOOL,
        "dither_intensity": _float(0.0, 2.0),
    },
    "display_settings": {"display_device": _STR},
    "view_settings": {"view_transform": _STR, "look": _STR, "exposure": _float(-32.0, 32.0),
                      "gamma": _float(0.0, 5.0)},
}
PRESET_META = {"name", "description", "intent"}


def _check_value(spec: tuple, value) -> str | None:
    kind = spec[0]
    if kind == "bool":
        return None if isinstance(value, bool) else "must be true or false"
    if kind == "str":
        return None if isinstance(value, str) and value else "must be a non-empty string"
    if kind == "enum":
        return None if value in spec[1] else f"must be one of {', '.join(spec[1])}"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "must be a number"
    if kind == "int" and not isinstance(value, int):
        return "must be a whole number"
    if not spec[1] <= value <= spec[2]:
        return f"must be between {spec[1]} and {spec[2]}"
    return None


def validate_preset(preset: dict) -> list[str]:
    """Return a list of problems; an empty list means the preset is valid."""
    if not isinstance(preset, dict):
        return ["the preset must be a JSON object"]
    problems = []
    if preset.get("intent") not in INTENTS:
        problems.append(f"intent must be one of {', '.join(INTENTS)}")
    for key, value in preset.items():
        if key in PRESET_META:
            continue
        if key not in PRESET_SECTIONS:
            problems.append(f"unknown section '{key}'")
            continue
        if not isinstance(value, dict):
            problems.append(f"section '{key}' must be an object")
            continue
        for prop, setting in value.items():
            spec = PRESET_SECTIONS[key].get(prop)
            if spec is None:
                problems.append(f"{key}.{prop} is not a supported setting")
            elif message := _check_value(spec, setting):
                problems.append(f"{key}.{prop} {message}")
    return problems


def load_preset(path: str | Path) -> dict:
    path = Path(path)
    try:
        preset = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read preset {path.name}: {error}") from error
    if problems := validate_preset(preset):
        raise ValueError(f"invalid preset {path.name}: " + "; ".join(problems))
    return preset


# ---------------------------------------------------------------------------
# Passes and outputs
# ---------------------------------------------------------------------------

# short name -> (owner, property, layer names written to a multilayer EXR in Blender 5.x)
PASSES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "z": ("layer", "use_pass_z", ("Depth",)),
    "mist": ("layer", "use_pass_mist", ("Mist",)),
    "position": ("layer", "use_pass_position", ("Position",)),
    "normal": ("layer", "use_pass_normal", ("Normal",)),
    "vector": ("layer", "use_pass_vector", ("Vector",)),
    "uv": ("layer", "use_pass_uv", ("UV",)),
    "object_index": ("layer", "use_pass_object_index", ("Object Index",)),
    "material_index": ("layer", "use_pass_material_index", ("Material Index",)),
    "diffuse_direct": ("layer", "use_pass_diffuse_direct", ("Diffuse Direct",)),
    "diffuse_indirect": ("layer", "use_pass_diffuse_indirect", ("Diffuse Indirect",)),
    "diffuse_color": ("layer", "use_pass_diffuse_color", ("Diffuse Color",)),
    "glossy_direct": ("layer", "use_pass_glossy_direct", ("Glossy Direct",)),
    "glossy_indirect": ("layer", "use_pass_glossy_indirect", ("Glossy Indirect",)),
    "glossy_color": ("layer", "use_pass_glossy_color", ("Glossy Color",)),
    "transmission_direct": ("layer", "use_pass_transmission_direct", ("Transmission Direct",)),
    "transmission_indirect": ("layer", "use_pass_transmission_indirect", ("Transmission Indirect",)),
    "transmission_color": ("layer", "use_pass_transmission_color", ("Transmission Color",)),
    "volume_direct": ("cycles", "use_pass_volume_direct", ("Volume Direct",)),
    "volume_indirect": ("cycles", "use_pass_volume_indirect", ("Volume Indirect",)),
    "emit": ("layer", "use_pass_emit", ("Emission",)),
    "environment": ("layer", "use_pass_environment", ("Environment",)),
    "ambient_occlusion": ("layer", "use_pass_ambient_occlusion", ("Ambient Occlusion",)),
    "shadow_catcher": ("cycles", "use_pass_shadow_catcher", ("Shadow Catcher",)),
    "sample_count": ("cycles", "pass_debug_sample_count", ("Debug Sample Count",)),
    "render_time": ("cycles", "pass_render_time", ("Render Time",)),
    "denoising_data": ("cycles", "denoising_store_passes",
                       ("Noisy Image", "Denoising Albedo", "Denoising Normal", "Denoising Depth")),
}
CRYPTOMATTE = {"object": "CryptoObject", "material": "CryptoMaterial", "asset": "CryptoAsset"}
OUTPUT_FORMATS = ("OPEN_EXR_MULTILAYER", "OPEN_EXR", "PNG")
EXR_CODECS = ("NONE", "ZIP", "ZIPS", "PIZ", "RLE", "PXR24", "B44", "B44A", "DWAA", "DWAB", "HTJ2K")
LIGHT_PASSES = ("diffuse_direct", "diffuse_indirect", "diffuse_color", "glossy_direct", "glossy_indirect",
                "glossy_color", "transmission_direct", "transmission_indirect", "transmission_color",
                "volume_direct", "volume_indirect", "emit", "environment")


def validate_output(config: dict) -> list[str]:
    """Return a list of problems in a pass and output configuration."""
    if not isinstance(config, dict):
        return ["the configuration must be a JSON object"]
    problems = [f"unknown key '{k}'" for k in config
                if k not in ("name", "description", "passes", "cryptomatte", "cryptomatte_levels", "output")]
    passes = config.get("passes", [])
    problems += [f"unknown pass '{p}'" for p in passes if p not in PASSES]
    mattes = config.get("cryptomatte", [])
    problems += [f"unknown cryptomatte type '{m}'" for m in mattes if m not in CRYPTOMATTE]
    levels = config.get("cryptomatte_levels", 6)
    if not isinstance(levels, int) or not 2 <= levels <= 16 or levels % 2:
        problems.append("cryptomatte_levels must be an even number from 2 to 16")
    output = config.get("output")
    if not isinstance(output, dict):
        return problems + ["output is required"]
    file_format = output.get("format")
    if file_format not in OUTPUT_FORMATS:
        problems.append(f"output.format must be one of {', '.join(OUTPUT_FORMATS)}")
    depth = output.get("color_depth")
    allowed = ("8", "16") if file_format == "PNG" else ("16", "32")
    if depth not in allowed:
        problems.append(f"output.color_depth must be one of {', '.join(allowed)} for {file_format}")
    if file_format != "PNG" and output.get("codec", "ZIP") not in EXR_CODECS:
        problems.append(f"output.codec must be one of {', '.join(EXR_CODECS)}")
    if file_format != "PNG" and depth == "32" and output.get("codec") in ("B44", "B44A"):
        problems.append("B44 and B44A are offered for half float only")
    if file_format != "OPEN_EXR_MULTILAYER" and (passes or mattes):
        problems.append(f"passes need output.format OPEN_EXR_MULTILAYER, not {file_format}")
    return problems


def expected_layers(config: dict, light_groups: tuple[str, ...] = ()) -> list[str]:
    """Layer names a multilayer EXR written from this configuration must contain."""
    names = ["Combined"]
    for item in config.get("passes", []):
        names += PASSES[item][2]
    levels = config.get("cryptomatte_levels", 6)
    for kind in config.get("cryptomatte", []):
        names += [f"{CRYPTOMATTE[kind]}{index:02d}" for index in range(levels // 2)]
    names += [f"Combined_{group}" for group in light_groups]
    return names


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    message: str
    reason: str
    fix: str

    def as_dict(self) -> dict:
        return asdict(self)


def audit(settings: dict, intent: str = "final") -> list[Finding]:
    """Check a settings snapshot (see cycles_bpy.collect_settings) for risky values.

    Missing keys are skipped rather than assumed, so partial snapshots are allowed.
    """
    if intent not in INTENTS:
        raise ValueError(f"intent must be one of {', '.join(INTENTS)}")
    cycles = settings.get("cycles", {})
    render = settings.get("render", {})
    view = settings.get("view_settings", {})
    layer = settings.get("view_layer", {})
    output = settings.get("output", {})
    scene = settings.get("scene", {})
    found: list[Finding] = []
    final = intent == "final"

    def add(rule, severity, message, reason, fix):
        found.append(Finding(rule, severity, message, reason, fix))

    engine = scene.get("engine")
    if engine and engine != "CYCLES":
        add("engine", "error", f"render engine is {engine}, not CYCLES",
            "None of the Cycles settings apply to another engine.", "Set scene.render.engine = 'CYCLES'.")

    samples = cycles.get("samples")
    adaptive = cycles.get("use_adaptive_sampling")
    threshold = cycles.get("adaptive_threshold")
    denoising = cycles.get("use_denoising")
    layer_denoising = layer.get("use_denoising")
    if layer_denoising is False and denoising:
        add("layer-denoise-off", "warning", "denoising is enabled on the scene but disabled on the view layer",
            "The view layer switch overrides the scene switch for that layer.",
            "Set view_layer.cycles.use_denoising = True or turn denoising off deliberately.")
    denoised = bool(denoising) and layer_denoising is not False

    if samples is not None and adaptive and threshold is not None:
        real = resolved_threshold(threshold, samples)
        minimum = effective_min_samples(threshold, cycles.get("adaptive_min_samples", 0), samples)
        first = first_convergence_check(minimum)
        if samples <= first:
            add("adaptive-inert", "warning",
                f"max samples {samples} is not above the first convergence check at {first} samples",
                f"With threshold {real:g} the minimum is {minimum} samples, so no pixel can stop early.",
                f"Raise max samples well above {first}, or set Min Samples lower on purpose.")
        if final and real > 0.02:
            add("threshold-loose", "warning", f"noise threshold {real:g} is loose for a final render",
                "Residual noise is left for the denoiser to guess, which smears fine detail and can flicker.",
                "Use 0.01 (0.005 for dark or product close-ups) and compare.")
        if real < 0.003:
            add("threshold-tight", "info", f"noise threshold {real:g} is very tight",
                "Noise falls with the square root of samples: a threshold 3x tighter costs about 9x the samples "
                "in pixels that have not hit the cap.", "Benchmark before committing to it.")
    overrides = settings.get("layer_samples") or {}
    if overrides and cycles.get("use_layer_samples", "USE") != "IGNORE":
        listed = ", ".join(f"{name} = {count}" for name, count in sorted(overrides.items()))
        add("layer-samples", "warning", f"view layer sample overrides are active: {listed}",
            "They replace the scene's max samples for that layer, so changing the scene value or applying "
            "a preset does not change its cap.",
            "Set view_layer.samples = 0, or use_layer_samples = 'IGNORE', unless intended.")
    if cycles.get("use_sample_subset"):
        add("sample-subset", "error" if final else "warning", "sample subset is on",
            "Only part of the samples is rendered; the frame is meant to be merged with others.",
            "Set use_sample_subset = False unless this machine renders one share of a split frame.")
    if final and adaptive is False:
        add("adaptive-off", "info", "adaptive sampling is off",
            "Every pixel gets the full sample count, including ones that were clean long before.",
            "Enable it with threshold 0.01 unless a fixed count is required.")
    if final and samples is not None and samples < 256 and not (adaptive and threshold == 0):
        add("samples-low", "warning", f"max samples is only {samples}",
            "Difficult pixels stop at the cap and keep their noise whatever the threshold says.",
            "Use a cap of 1024 or more and let the threshold do the work.")
    if final and denoising is not None and not denoised and (samples or 0) < 2048:
        add("denoise-off", "warning", "final render has no denoising and fewer than 2048 samples",
            "Visible grain is likely unless the scene is very easy.",
            "Enable OpenImageDenoise, or render Denoising Data and denoise in the compositor.")
    if denoised:
        passes = cycles.get("denoising_input_passes")
        prefilter = cycles.get("denoising_prefilter")
        if passes == "RGB":
            add("denoise-no-guides", "warning", "denoiser receives colour only",
                "Without albedo and normal guides, texture detail and edges are blurred.",
                "Set denoising_input_passes = 'RGB_ALBEDO_NORMAL'.")
        if final and prefilter == "NONE" and passes != "RGB":
            add("prefilter-none", "warning", "guide passes are not prefiltered",
                "Prefilter None assumes noise-free guides; noise in them stays in the result.",
                "Use prefilter 'ACCURATE' for finals.")
        if final and cycles.get("denoising_quality") in ("FAST", "BALANCED"):
            add("denoise-quality", "info", f"denoising quality is {cycles['denoising_quality']}",
                "High is the highest quality Open Image Denoise mode and the cost is per frame, not per sample.",
                "Set denoising_quality = 'HIGH'.")

    indirect = cycles.get("sample_clamp_indirect")
    direct = cycles.get("sample_clamp_direct")
    if indirect is not None:
        if indirect == 0:
            add("clamp-off", "info", "indirect clamping is off",
                "Unbiased, but rare bright paths can leave fireflies that the denoiser turns into blobs.",
                "Keep 10 (the default) unless matching an unclamped reference.")
        elif indirect < 3:
            add("clamp-tight", "warning", f"indirect clamp {indirect:g} removes real light",
                f"Any bounce contribution with R+G+B above {clamp_sum_limit(indirect):g} is scaled down.",
                "Start at 10, lower only as far as fireflies require, and compare mean brightness.")
    if direct:
        add("clamp-direct", "warning" if direct < 10 else "info", f"direct clamping is on ({direct:g})",
            "Direct clamping dims lamps, the world and highlights seen on the first hit.",
            "Leave sample_clamp_direct at 0 and clamp indirect light only.")

    total = cycles.get("max_bounces")
    transmission = cycles.get("transmission_bounces")
    if total is not None:
        if scene.get("has_transmission") and transmission is not None and min(total, transmission) < 8:
            add("transmission-low", "warning",
                f"scene has transmissive materials but only {min(total, transmission)} transmission bounces",
                "Paths that run out of bounces return black, so glass and liquids render too dark.",
                "Use at least 8, and 12 or more for nested glass.")
        if final and total < 4:
            add("bounces-low", "warning", f"total bounces limited to {total}",
                "Indirect light is cut off and interiors darken.", "Use 8 to 12.")
    transparent = cycles.get("transparent_max_bounces")
    if scene.get("has_transparency") and transparent is not None and transparent < 8:
        add("transparent-low", "warning", f"only {transparent} transparent bounces with transparent materials",
            "Stacked alpha cards turn black where the limit is reached.", "Raise transparent_max_bounces.")
    if scene.get("has_volume") and cycles.get("volume_bounces") == 0:
        add("volume-single", "info", "volume bounces are 0",
            "Volumes show single scattering only; dense smoke and clouds look dark and flat.",
            "Raise volume_bounces to 2 or more if the look needs it and check the time.")
    if cycles.get("caustics_reflective") is False or cycles.get("caustics_refractive") is False:
        add("caustics-off", "info", "caustics are disabled",
            "Light that would arrive through glass or off mirrors onto diffuse surfaces is missing.",
            "Keep them on and control noise with Filter Glossy and clamping first.")
    glossy = cycles.get("blur_glossy")
    if glossy is not None and glossy > 2:
        add("filter-glossy-high", "warning", f"Filter Glossy {glossy:g} visibly softens reflections",
            "It raises roughness after blurry bounces.", "Use 1.0 or lower for product work.")
    light_threshold = cycles.get("light_sampling_threshold")
    if light_threshold is not None and light_threshold > 0.05:
        add("light-threshold", "warning", f"light sampling threshold {light_threshold:g} adds noise from weak lights",
            "Light samples below the threshold are dropped at random.", "Use the default 0.01.")
    if final and cycles.get("use_fast_gi"):
        add("fast-gi", "warning", "Fast GI approximation is on",
            "Indirect diffuse light is replaced by ambient occlusion after a few bounces.", "Turn it off.")
    if cycles.get("time_limit") and final:
        add("time-limit", "warning", f"time limit of {cycles['time_limit']:g} s is set",
            "Noise then depends on machine load, so frames and re-renders do not match.",
            "Set time_limit = 0 and control cost with the threshold.")

    film = cycles.get("film_exposure")
    if film is not None and film != 1.0:
        add("film-exposure", "info", f"film exposure is {film:g}",
            "It scales the rendered data, including EXR output, and the noise estimate with it.",
            "Prefer light power or view exposure unless this is intended.")
    exposure = view.get("exposure")
    if adaptive and exposure is not None and exposure >= 1.5:
        add("view-exposure", "warning", f"view exposure is +{exposure:g} stops",
            "The noise threshold is measured before view exposure, so brightened shadows keep more noise "
            "than the threshold suggests.", "Raise the lights instead, or tighten the threshold.")
    width = cycles.get("filter_width")
    if width is not None and cycles.get("pixel_filter_type") != "BOX":
        if width < 1.0:
            add("filter-narrow", "warning", f"pixel filter width {width:g} aliases",
                "Thin highlights and edges crawl in motion.", "Use 1.5.")
        elif width > 2.0:
            add("filter-wide", "info", f"pixel filter width {width:g} is soft",
                "Fine texture and small type lose contrast.", "Use 1.5.")

    animated = scene.get("frame_count", 1) > 1
    if animated:
        if cycles.get("use_animated_seed") is False:
            add("static-seed", "warning" if final else "info",
                f"animated seed is off and the frame range holds {scene['frame_count']} frames",
                "The same noise pattern stays fixed to the screen while objects move under it.",
                "Set use_animated_seed = True.")
        if render.get("use_persistent_data") is False:
            add("no-persistent-data", "info", "persistent data is off for an animation",
                "Scene data and the acceleration structure are rebuilt every frame.",
                "Enable it if memory allows.")

    percentage = render.get("resolution_percentage")
    if final and percentage is not None and percentage != 100:
        add("resolution-scale", "error", f"resolution percentage is {percentage}",
            "The delivered frame will not be the stated resolution.", "Set resolution_percentage = 100.")
    if final and render.get("use_border"):
        add("border", "error", "render region is enabled", "Only part of the frame is rendered.",
            "Set use_border = False.")
    if final and render.get("use_simplify"):
        add("simplify", "warning", "Simplify is enabled",
            "Subdivision, hair and texture limits may be reduced in the final.", "Check or disable it.")

    transform = view.get("view_transform")
    if transform in ("Raw", "False Color", "Filmic Log"):
        add("inspection-view", "error" if final else "warning", f"view transform is {transform}",
            "It is for inspection or grading hand-off, not a finished picture.", "Use AgX or another display view.")
    elif transform == "Standard":
        add("standard-view", "info", "view transform is Standard",
            "Values above 1.0 clip hard; correct for flat brand colour graphics, harsh for lit scenes.",
            "Use AgX or Khronos PBR Neutral for photographic scenes.")

    file_format = output.get("file_format")
    passes = output.get("extra_passes") or []
    if file_format:
        if passes and file_format != "OPEN_EXR_MULTILAYER":
            # Light groups and AOVs are often left defined on the file; that alone is not a mistake.
            enabled = [name for name in passes if name not in ("lightgroups", "aov")]
            add("passes-dropped", "warning" if enabled else "info",
                f"{', '.join(passes)} enabled but output is {file_format}",
                "Only the combined image is written by the render output.",
                "Use multilayer EXR, or disable the passes to save memory.")
        if final and file_format == "JPEG":
            add("jpeg-master", "warning", "final output is JPEG", "Lossy, 8-bit and no alpha.",
                "Render 16-bit PNG or EXR and derive the JPEG.")
        if output.get("exr_codec") == "PXR24" and any(name.startswith("cryptomatte") for name in passes):
            add("cryptomatte-pxr24", "error", "PXR24 compression with Cryptomatte",
                "PXR24 rounds 32-bit floats to 24 bits and Cryptomatte IDs are floats, so every ID changes "
                "and no matte can be picked.", "Use ZIP, ZIPS, PIZ or DWAA.")
        if output.get("exr_codec") in ("DWAA", "DWAB") and passes:
            add("lossy-exr", "info", f"multilayer EXR uses lossy {output['exr_codec']}",
                "Colour passes are approximated, so they no longer recombine exactly; depth and Cryptomatte "
                "stay lossless.", "Use ZIP for a master, DWAA for review copies.")
    if "vector" in passes and render.get("use_motion_blur"):
        add("vector-motion-blur", "warning", "Vector pass with motion blur enabled",
            "Cycles does not produce the vector pass when motion blur is on.",
            "Turn motion blur off to use vector blur in the compositor, or drop the pass.")

    if cycles.get("device") == "GPU":
        preferences = settings.get("preferences", {})
        if preferences.get("compute_device_type") == "NONE" or preferences.get("enabled_gpus") == 0:
            add("gpu-unconfigured", "error", "scene asks for GPU but no GPU is enabled in preferences",
                "Cycles falls back to the CPU without an error when preferences have no device.",
                "Select a backend in preferences or pass --device to apply_preset.py.")
        if cycles.get("use_guiding"):
            add("guiding-gpu", "warning", "path guiding is enabled with GPU rendering",
                "Path guiding works on the CPU only.", "Render on the CPU or disable guiding.")

    order = {name: index for index, name in enumerate(reversed(SEVERITIES))}
    return sorted(found, key=lambda f: (order[f.severity], f.rule))


def worst_severity(findings: list[Finding]) -> int:
    """Index into SEVERITIES of the worst finding, or -1 when there is none."""
    return max((SEVERITIES.index(f.severity) for f in findings), default=-1)
