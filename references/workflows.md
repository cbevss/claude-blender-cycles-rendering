# Procedures

Commands assume Blender 5.3 on PATH and the skill folder in `SKILL_DIR`. Put
`--python-exit-code 1` before `--python` in every call, or a Python error exits 0.

## 1. Take over an existing shot

1. Snapshot and audit without changing anything.
   ```bash
   blender -b shot.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/audit_settings.py" -- --intent final --dump out/settings.json --fail-on never
   ```
2. Note what the audit cannot know: delivery format, whether comp needs passes, whether the noise
   pattern must match already-approved frames (then keep `seed` and bounces).
3. Apply a preset to a copy (`--save`), never over the artist's file.
   Presets do not touch per-layer sample overrides. If the audit lists `layer-samples`, add
   `--set cycles.use_layer_samples=IGNORE` or accept the override knowingly.
4. Audit the copy. Exit: no `warning` or `error` that you cannot explain in one sentence.

## 2. Preview, review, final

| Stage | Preset | Purpose | Decide |
|---|---|---|---|
| Preview | `preset-preview.json` | composition, light direction, timing | nothing about noise |
| Review | `preset-review.json` | look approval at full resolution | bounces, clamping, look |
| Final | `preset-final.json` | delivery | noise threshold, from a benchmark |

Keep light-transport settings (bounces, clamping, caustics, Filter Glossy) identical between
review and final, so the approved brightness is the delivered brightness. Change only sampling,
denoising quality and resolution.

```bash
blender -b shot.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/apply_preset.py" -- --preset "$SKILL_DIR/templates/preset-final.json" --save out/shot_final.blend --report out/final.json
```

Override single values without editing the preset: `--set cycles.adaptive_threshold=0.005`.

## 3. Choose the noise threshold for a shot

1. Pick the hardest frame: darkest, most glass, smallest light in a sharp reflection.
2. Benchmark at quarter area (half width and height) to keep it short. Noise per pixel does not
   depend on resolution much, but the denoiser does better with more pixels, so confirm the
   choice with one full-resolution crop.
   ```bash
   blender -b shot.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/noise_benchmark.py" -- --out out/bench --width 480 --height 270 --reference-samples 4096 --samples 32,128,512 --thresholds 0.1,0.03,0.01,0.005
   python "$SKILL_DIR/scripts/plot_benchmark.py" out/bench/results.json --out out/bench/chart.png
   ```
3. Open the denoised PNGs beside `reference.png` at 100 %, not the numbers alone. Numbers rank
   candidates; eyes accept them. Look at glass edges, fine texture, shadow contact and type.
4. Take the loosest threshold whose denoised image you cannot tell from the reference.
5. For animation, render a short run of consecutive frames at that threshold and watch it in
   motion; a threshold that passes on one still can boil across frames.

Check `noisy_slope` in the summary first. It should be near -0.5. If it is much flatter, the
reference is not clean enough or a few pixels dominate the error: multiply the reference samples by
four, or look for the light path behind those pixels, before trusting the ranking.

The benchmark renders one view layer (the first enabled) and ignores its sample override, the
render region, compositing and the sequencer. Seconds per frame therefore exclude other layers.

Stop when doubling the render time no longer changes what you can see.

## 4. Chase down noise

Work in this order; each step is cheaper than more samples.

1. Identify which light path is noisy: enable Diffuse, Glossy and Transmission direct and
   indirect passes at low samples and see which one carries the grain.
2. Fireflies from a small bright light: enlarge the light (same power), or raise the roughness of
   the reflector, or exclude it from that surface with light linking.
3. Indirect fireflies: keep `sample_clamp_indirect = 10`, keep Filter Glossy at 1.
4. Noisy interiors lit through openings: portals on the windows; path guiding (CPU only).
5. Emissive meshes that barely light anything: set the material's emission sampling to `NONE`.
6. Noisy only in dark areas that will be brightened: light brighter and expose down, instead of
   light dim and expose up.
7. Only then tighten the threshold or raise the cap.

After each change compare mean brightness with the previous render. A change that reduces noise by
removing light (bounces, clamping, caustics) is a look change and needs sign-off.

## 5. Passes and delivery for comp

1. Agree what comp will actually do. Every pass costs memory and disk.
2. Choose a configuration: `output-comp.json` (rebuild and relight), `output-mattes.json`
   (isolate in the grade), `output-beauty.json` (finished picture).
3. Name light groups on lights and world before rendering if levels may change later. Avoid dots:
   Blender turns `key.001` into `key_001` when the group is created, and a light still assigned to
   `key.001` then falls out of every group. `configure_passes.py` warns about such lights.
4. Configure, render and verify the header.
   ```bash
   blender -b shot.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/configure_passes.py" -- --config "$SKILL_DIR/templates/output-comp.json" --render out/shot.exr
   ```
5. Verify the passes rebuild the beauty.
   ```bash
   blender -b --python-exit-code 1 --python "$SKILL_DIR/scripts/verify_passes.py" -- out/shot.exr
   ```
   Exit 0 means every view layer is within 1 % of its image mean. When only `light_groups` fails, a
   light, the world or an emissive object has no group.
6. If comp needs the denoised beauty and the passes to agree, denoise in the compositor from the
   Denoising Data passes, or deliver the denoised Combined and use passes only for mattes and
   small grades.

## 6. Animation

1. `use_animated_seed = True`, unless frames must be re-rendered to match exactly (then fix the
   seed and accept a static pattern, or re-render the whole shot).
2. `render.use_persistent_data = True` if memory allows.
3. Fix `time_limit = 0`; a time limit makes noise depend on machine load.
4. Render to an image sequence, never straight to video, with `use_overwrite = False` and
   `use_placeholder = True` so an interrupted job resumes. Chunking and farms belong to the
   render-optimisation skill.
5. Check consecutive frames for boiling before rendering the rest.

## 7. GPU rendering

```bash
blender -b shot.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/apply_preset.py" -- --preset "$SKILL_DIR/templates/preset-final.json" --device OPTIX --render out/shot.png
```

`--device` accepts `OPTIX`, `CUDA`, `HIP`, `METAL`, `ONEAPI` or `CPU` and fails when no matching
device exists. Setting only `scene.cycles.device = 'GPU'` renders on the CPU without any error
when the preferences have no backend selected (the normal state of a fresh install or a render
node). Blender's own `--cycles-device` flag is an alternative for plain `-f` / `-a` renders; do
not combine it with these scripts, because both are read from after `--`.
