"""Blender bindings shared by the scripts: read settings, apply a preset, choose a device."""
from __future__ import annotations

import sys

import bpy

from cycles_core import PRESET_SECTIONS

# Settings that the audit reads in addition to everything a preset can write.
EXTRA_CYCLES = ("device",)
EXTRA_RENDER = ("resolution_x", "resolution_y")
BACKENDS = ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI")
# Order matters: the list of looks depends on the view transform, which depends on the display.
SECTION_ORDER = ("cycles", "render", "display_settings", "view_settings")


def script_args() -> list[str]:
    """Arguments after '--' on the Blender command line."""
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def section(scene, name: str):
    return getattr(scene, name)


def _plain(value):
    return round(value, 6) if isinstance(value, float) else value


def pass_names(view_layer) -> list[str]:
    """Enabled passes other than Combined, using the short names of the pass configuration."""
    names = [p.identifier[len("use_pass_"):] for p in view_layer.bl_rna.properties
             if p.identifier.startswith("use_pass_") and getattr(view_layer, p.identifier)
             and p.identifier not in ("use_pass_combined", "use_pass_grease_pencil",
                                      "use_pass_cryptomatte_accurate")]
    cycles = view_layer.cycles
    for prop in cycles.bl_rna.properties:
        ident = prop.identifier
        if ident.startswith("use_pass_") and getattr(cycles, ident):
            names.append(ident[len("use_pass_"):])
    names += [n for n, flag in (("sample_count", cycles.pass_debug_sample_count),
                                ("render_time", cycles.pass_render_time),
                                ("denoising_data", cycles.denoising_store_passes)) if flag]
    if view_layer.aovs:
        names.append("aov")
    if view_layer.lightgroups:
        names.append("lightgroups")
    return names


def ungrouped_lights(scene, view_layer) -> list[str]:
    """Lamps and world whose light group is not one of the view layer's groups.

    Their light is in Combined but in no Combined_<group> pass. Emissive meshes are not checked.
    """
    groups = {group.name for group in view_layer.lightgroups}
    if not groups:
        return []
    names = sorted(f"{obj.name} ({obj.lightgroup or 'no group'})" for obj in view_layer.objects
                   if obj.type == "LIGHT" and not obj.hide_render and obj.lightgroup not in groups)
    if scene.world and scene.world.lightgroup not in groups:
        names.append(f"world ({scene.world.lightgroup or 'no group'})")
    return names


def scene_facts(scene) -> dict:
    """Facts about scene content that change which settings are risky."""
    facts = {"engine": scene.render.engine, "frame_count": scene.frame_end - scene.frame_start + 1,
             "has_transmission": False, "has_transparency": False, "has_volume": False}
    materials = {slot.material for obj in scene.objects for slot in obj.material_slots if slot.material}
    trees = [m.node_tree for m in materials if m.node_tree]
    if scene.world and scene.world.node_tree:
        trees.append(scene.world.node_tree)
    seen = set()
    while trees:
        tree = trees.pop()
        if tree.as_pointer() in seen:  # every material tree has the same name
            continue
        seen.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type == "GROUP" and node.node_tree:
                trees.append(node.node_tree)
            elif node.type in ("BSDF_GLASS", "BSDF_REFRACTION"):
                facts["has_transmission"] = True
            elif node.type == "BSDF_TRANSPARENT":
                facts["has_transparency"] = True
            elif node.type == "BSDF_PRINCIPLED":
                weight = node.inputs["Transmission Weight"]
                alpha = node.inputs["Alpha"]
                if weight.is_linked or weight.default_value > 0:
                    facts["has_transmission"] = True
                if alpha.is_linked or alpha.default_value < 1:
                    facts["has_transparency"] = True
            if node.type == "OUTPUT_MATERIAL" or node.type == "OUTPUT_WORLD":
                if node.inputs.get("Volume") is not None and node.inputs["Volume"].is_linked:
                    facts["has_volume"] = True
    if any(obj.type == "VOLUME" for obj in scene.objects):
        facts["has_volume"] = True
    return facts


def collect_settings(scene) -> dict:
    """A JSON-serialisable snapshot of everything the audit looks at."""
    data: dict = {}
    for name in SECTION_ORDER:
        owner = section(scene, name)
        extra = EXTRA_CYCLES if name == "cycles" else EXTRA_RENDER if name == "render" else ()
        data[name] = {prop: _plain(getattr(owner, prop))
                      for prop in (*PRESET_SECTIONS[name], *extra) if hasattr(owner, prop)}
    layer = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
    data["view_layer"] = {"name": layer.name, "use_denoising": layer.cycles.use_denoising}
    data["layer_samples"] = {item.name: item.samples for item in scene.view_layers if item.use and item.samples > 0}
    image = scene.render.image_settings
    data["output"] = {"file_format": image.file_format, "color_depth": image.color_depth,
                      "exr_codec": image.exr_codec, "extra_passes": pass_names(layer)}
    data["scene"] = scene_facts(scene)
    addon = bpy.context.preferences.addons.get("cycles")
    if addon:
        backend = addon.preferences.compute_device_type
        data["preferences"] = {"compute_device_type": backend,
                               "enabled_gpus": sum(1 for d in addon.preferences.devices if d.use and d.type == backend)}
    return data


def apply_preset(scene, preset: dict) -> list[dict]:
    """Write a validated preset to the scene. Returns one record per setting that changed.

    Raises RuntimeError if Blender rejects a value (for example a look that does not exist for the
    view transform, or a denoiser this build does not offer).
    """
    scene.render.engine = "CYCLES"
    changes = []
    for name in SECTION_ORDER:
        owner = section(scene, name)
        for prop, value in preset.get(name, {}).items():
            before = _plain(getattr(owner, prop))
            try:
                setattr(owner, prop, value)
            except (TypeError, AttributeError) as error:
                raise RuntimeError(f"Blender {bpy.app.version_string} rejected {name}.{prop}={value!r}: {error}")
            after = _plain(getattr(owner, prop))
            if before != after:
                changes.append({"setting": f"{name}.{prop}", "from": before, "to": after})
    for layer in scene.view_layers:
        if "use_denoising" in preset.get("cycles", {}):
            layer.cycles.use_denoising = preset["cycles"]["use_denoising"]
    return changes


def set_device(scene, device: str) -> list[str]:
    """Choose CPU or a GPU backend. Returns the names of the devices that will render.

    device is 'keep', 'CPU' or one of BACKENDS. A missing GPU is an error rather than a silent
    fall-back, so a farm job cannot quietly run many times slower than planned.
    """
    if device == "keep":
        return []
    if device == "CPU":
        scene.cycles.device = "CPU"
        return ["CPU"]
    preferences = bpy.context.preferences.addons["cycles"].preferences
    try:
        preferences.compute_device_type = device
    except TypeError as error:
        raise RuntimeError(f"backend {device} is not available in this Blender build: {error}")
    preferences.refresh_devices()
    used = []
    for item in preferences.devices:
        item.use = item.type == device
        if item.use:
            used.append(item.name)
    if not used:
        raise RuntimeError(f"no {device} device found; check the driver or use --device CPU")
    scene.cycles.device = "GPU"
    return used
