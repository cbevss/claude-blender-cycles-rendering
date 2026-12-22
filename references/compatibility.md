# Versions and platforms

Status words: **Tested** (run here), **Documented, not tested** (from documentation),
**Conceptual** (reasoned only).

Test machine: Windows 11, Blender 5.3.1, Cycles on CPU limited to 4 threads.

| Item | Status | Notes |
|---|---|---|
| Blender 5.3.1, CPU | Tested | all scripts, presets and examples |
| Blender 5.0 to 5.2 | Documented, not tested | same property names in release notes; `--set` anything Blender rejects is reported with exit 1 |
| Blender 4.5 LTS and 4.2 LTS | Conceptual | `apply_preset.py` and `audit_settings.py` use properties that predate 5.0, but were not run there; see below |
| Linux, macOS | Conceptual | scripts use `pathlib` and no shell features; only Windows was run |
| OptiX, CUDA, HIP, oneAPI, Metal rendering | Documented, not tested | no GPU render was made; selecting HIP with `--device` found a device and exited 0 |
| Device-missing error from `--device` | Tested | `OPTIX` and `ONEAPI` without such hardware, `METAL` on Windows: message and exit 1 |
| OptiX denoiser, DLSS | Documented, not tested | need NVIDIA hardware; DLSS is viewport only |
| `exr_info.py`, `contact_sheet.py`, `plot_benchmark.py` | Tested | Python 3.13 |
| Blender's OpenEXR output read by other applications | Documented, not tested | check multi-part support in the receiving tool |

## Differences to expect before Blender 5.0

Taken from the 5.0 release notes:

- `image_settings.media_type` does not exist; multilayer EXR is chosen with `file_format` alone.
- Render passes have short names in files (`DiffCol`, `Z`, `IndexMA`), so
  `configure_passes.py` header verification and `verify_passes.py` will not find the layers.
- The compositor is reached through `scene.node_tree`, not `scene.compositing_node_group`. The latter
  is itself deprecated in the 5.3 API (removal planned for 6.0) in favour of `scene.compositor_effects`.
- ACES 1.3 and 2.0 views and per-file working spaces are not built in.
- Volume rendering is ray marched by default.

## Changes inside 5.x that affect renders

| Version | Change |
|---|---|
| 5.0 | unbiased null-scattering volumes by default; tiling always on |
| 5.1 | HIP RT on by default for AMD; faster CPU rendering on Windows |
| 5.2 | texture cache (`.tx` files); OptiX driver 575 or newer; no GPU OIDN on AMD RDNA2 |
| 5.3 | DLSS viewport denoiser; glass dispersion and anisotropy |

Renders from different versions are not expected to match pixel for pixel. Finish a sequence on
the version it started on.

## GPU notes (documented, not tested here)

- Path guiding runs on CPU only.
- The Render Time pass is not supported on GPU.
- GPU memory, not system memory, limits the scene on most cards.
- Shadow caustics are unsupported on HIP without hardware ray tracing.
