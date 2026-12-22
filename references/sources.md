# Research record

Claims marked "measured" or "observed" elsewhere in this skill come from running this
repository's scripts on Blender 5.3.1. Where the documentation and the behaviour differed (the
divisor of the sample count pass), the behaviour is reported and noted.

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Blender manual, Cycles sampling | https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/sampling.html | 5.3 | adaptive sampling, denoise settings, seed, subsets | 2026-12-22 |
| Blender manual, light paths | https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/light_paths.html | 5.3 | bounces, clamping, Filter Glossy, caustics, Fast GI | 2026-12-22 |
| Blender manual, reducing noise | https://docs.blender.org/manual/en/5.3/render/cycles/optimizations/reducing_noise.html | 5.3 | portals, emission sampling, noise order of work | 2026-12-22 |
| Blender manual, passes | https://docs.blender.org/manual/en/5.3/render/layers/passes.html | 5.3 | pass definitions, light groups, Cryptomatte | 2026-12-22 |
| Blender manual, denoise node | https://docs.blender.org/manual/en/5.3/compositing/types/filter/denoise.html | 5.3 | denoising in the compositor | 2026-12-22 |
| Blender manual, displays and views | https://docs.blender.org/manual/en/5.3/render/color_management/displays_views.html | 5.3 | view transforms, exposure, white balance | 2026-12-22 |
| Blender manual, film | https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/film.html | 5.3 | pixel filter, transparent film and glass | 2026-12-22 |
| Blender manual, performance | https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/performance.html | 5.3 | tiles, texture cache, persistent data | 2026-12-22 |
| Blender manual, GPU rendering | https://docs.blender.org/manual/en/5.3/render/cycles/gpu_rendering.html | 5.3 | backends, drivers, limitations | 2026-12-22 |
| Blender manual, object settings | https://docs.blender.org/manual/en/5.3/render/cycles/object_settings/object_data.html | 5.3 | shadow caustics limits | 2026-12-22 |
| Blender manual, volumes | https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/volumes.html | 5.3 | unbiased and biased volumes | 2026-12-22 |
| Blender manual, motion blur | https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/motion_blur.html | 5.3 | motion blur limits | 2026-12-22 |
| Blender manual, command line | https://docs.blender.org/manual/en/5.3/advanced/command_line/arguments.html | 5.3 | `--python-exit-code`, `--cycles-device` | 2026-12-22 |
| Cycles source, integrator.cpp | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/intern/cycles/scene/integrator.cpp | 5.3 release branch | automatic threshold and minimum, clamp factor | 2026-12-22 |
| Cycles source, adaptive_sampling.h | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/intern/cycles/kernel/film/adaptive_sampling.h | 5.3 release branch | convergence test and neighbour filter | 2026-12-22 |
| Cycles source, adaptive_sampling.cpp | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/intern/cycles/integrator/adaptive_sampling.cpp | 5.3 release branch | first convergence check | 2026-12-22 |
| Cycles source, light_passes.h | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/intern/cycles/kernel/film/light_passes.h | 5.3 release branch | clamping of a contribution | 2026-12-22 |
| Cycles source, pass_accessor.cpp | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/intern/cycles/integrator/pass_accessor.cpp | 5.3 release branch | sample count pass divisor | 2026-12-22 |
| Blender 5.0 release notes, Cycles | https://developer.blender.org/docs/release_notes/5.0/cycles/ | 5.0 | null scattering volumes, tiling | 2026-12-22 |
| Blender 5.0 release notes, Python API | https://developer.blender.org/docs/release_notes/5.0/python_api/ | 5.0 | `media_type`, renamed passes, compositor | 2026-12-22 |
| Blender 5.0 release notes, rendering | https://developer.blender.org/docs/release_notes/5.0/rendering/ | 5.0 | pass renames | 2026-12-22 |
| Blender 5.0 release notes, color management | https://developer.blender.org/docs/release_notes/5.0/color_management/ | 5.0 | ACES views, working space | 2026-12-22 |
| Blender 5.1 release notes, Cycles | https://developer.blender.org/docs/release_notes/5.1/cycles/ | 5.1 | HIP RT default, CPU performance | 2026-12-22 |
| Blender 5.2 LTS release notes, Cycles | https://developer.blender.org/docs/release_notes/5.2/cycles/ | 5.2 | texture cache, GPU driver minimums | 2026-12-22 |
| Blender Python API, Scene | https://docs.blender.org/api/5.3/bpy.types.Scene.html | 5.3 | deprecation of `compositing_node_group` | 2026-12-22 |
| Blender 5.3 release notes, Cycles | https://developer.blender.org/docs/release_notes/5.3/cycles/ | 5.3 | DLSS viewport denoiser | 2026-12-22 |
| Blender 4.0 release notes, color management | https://developer.blender.org/docs/release_notes/4.0/color_management/ | 4.0 | AgX default | 2026-12-22 |
| Blender 4.2 LTS release notes, Cycles | https://developer.blender.org/docs/release_notes/4.2/cycles/ | 4.2 | blue noise sampling, GPU denoising on CPU renders | 2026-12-22 |
| Open Image Denoise documentation | https://www.openimagedenoise.org/documentation.html | read 2026-12-22 | temporal stability, auxiliary images | 2026-12-22 |
| Khronos PBR Neutral tone mapper | https://github.com/KhronosGroup/ToneMapping/blob/main/PBR_Neutral/README.md | read 2026-12-22 | formula and reproduction range | 2026-12-22 |
| OpenEXR technical introduction | https://openexr.com/en/latest/TechnicalIntroduction.html | current | compression methods and which are lossy | 2026-12-22 |
| OpenEXR file layout | https://openexr.com/en/latest/OpenEXRFileLayout.html | current | header parsing in `exr_info.py` | 2026-12-22 |
