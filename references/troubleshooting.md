# Symptom, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| Fireflies (isolated bright pixels) | rare bright path: small light, sharp reflector | enlarge the light; Clamp Indirect 10; Filter Glossy 1; light linking |
| Fireflies survive Clamp Indirect | contribution counts as direct (lamp or HDRI seen in a sharp surface) | change the light size or roughness; `sample_clamp_direct` last, it dims highlights |
| Blotchy, painterly patches after denoise | too much input noise for the guides | tighten threshold, raise cap, prefilter `ACCURATE` |
| Texture detail smeared | denoiser has colour only, or noisy albedo | `RGB_ALBEDO_NORMAL`, prefilter `ACCURATE`; compare with Noisy Image |
| Boiling or crawling in animation | per-frame denoising of residual noise | less input noise; animated seed; test consecutive frames |
| Noise pattern stuck to the screen | fixed seed in animation | `use_animated_seed = True` |
| Glass or liquid too dark, black patches | transmission or total bounces exhausted | raise `transmission_bounces` and `max_bounces` |
| Black rectangles in leaves or labels | transparent bounces exhausted | raise `transparent_max_bounces` |
| Smoke looks flat and dark | `volume_bounces = 0` | 2 or more, then check time |
| Volumes slower or different than in 4.x | unbiased null scattering is the 5.0 default | `volume_biased = True` for ray marching |
| Threshold changes nothing | cap at or below the first convergence check, or everything hits the cap | see the sample count pass; raise `samples` |
| Shadows noisy although threshold is tight | view exposure raised after the test is applied | light brighter, expose down |
| Washed out or unexpectedly grey | AgX default on flat graphics | `Standard` for graphics; choose a Look for scenes |
| EXR looks different from the PNG | EXR is scene linear, no view transform | view it through the same transform; `Save as Render` when converting |
| `enum "OPEN_EXR_MULTILAYER" not found` | media type not set (Blender 5) | `image_settings.media_type = 'MULTI_LAYER_IMAGE'` first |
| Comp script cannot find `DiffCol`, `Z`, `IndexOB` | passes renamed in 5.0 | `Diffuse Color`, `Depth`, `Object Index` |
| `scene.node_tree` missing | removed in 5.0 | `scene.compositing_node_group`; it warns of removal in 6.0, where `scene.compositor_effects` replaces it |
| Passes do not add up to the beauty | beauty is denoised, passes are not | compare with Noisy Image, or denoise in comp |
| Light groups do not add up to the beauty | a light, the world or an emissive object has no group, or the group name had a dot (Blender stores `key.001` as `key_001`) | assign every light; rename without dots; `configure_passes.py` lists ungrouped lamps |
| Raising `samples` changes nothing on one layer | `view_layer.samples` overrides the scene | set it to 0, or `cycles.use_layer_samples = 'IGNORE'` |
| Frame is far noisier than its sample count | `use_sample_subset` left on from a split render | `use_sample_subset = False` |
| Cryptomatte picks nothing | PXR24, or half-float transcode | render ZIP; keep 32-bit matte channels |
| Vector pass missing | motion blur enabled | disable motion blur for vector blur in comp |
| GPU render as slow as CPU, no error | device `GPU` but no backend in preferences | `apply_preset.py --device ...` |
| Out of GPU memory | scene larger than VRAM | texture cache or Simplify texture limit, smaller `tile_size`, denoise on CPU |
| Script fails but the job reports success | missing `--python-exit-code 1` | put it before `--python` |
| Re-render does not match the approved frame | seed, time limit, denoiser or Blender version differ | fix seed, `time_limit = 0`, record version and settings |
