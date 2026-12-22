---
name: blender-cycles-rendering
description: "Configure and audit Blender Cycles renders: noise threshold, samples, denoising, bounces, clamping, fireflies, view transform, passes and multilayer EXR, render presets, noise benchmarks. Use for noisy, grainy, slow, dark-glass or washed-out Cycles renders, or setting up final output for comp. Not for farm or chunked renders (render-optimisation), lighting design (cinematic-lighting) or bpy basics (blender-python)."
license: MIT
compatibility: "Scripts need Blender 5.x (tested on 5.3.1, CPU). The EXR inspector needs only Python (tested on 3.13); contact sheets need Pillow and charts need matplotlib."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: advanced-blender
---

# Blender Cycles Rendering

Set up Cycles so that every setting has a reason: the noise threshold comes from a measurement of
the shot, light-transport changes are checked for lost light, and output is verified rather than
assumed. The core principle: **noise is a property of light paths first and of sample counts
second, and any setting that removes noise by removing light is a look change.**

## Settle first

Inspect before changing anything: Blender version, the audit snapshot (step 1), materials
(glass, liquid, alpha cards, volumes), frame range, and who consumes the output.

Ask only what the file cannot tell you:

1. Delivery: stills or sequence, resolution, frame count, deadline per frame.
2. Does comp need passes or mattes, or is a finished picture enough?
3. Must new frames match already-approved ones? If so keep seed, bounces, clamping and view.
4. CPU or which GPU? Never assume a GPU exists.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Cleaner image, same look | tighter noise threshold, then higher cap | fixed huge sample counts |
| Fireflies | bigger light, rougher reflector; then Clamp Indirect from 10 down to 5 or 3, checking brightness | clamp 1; direct clamping |
| Faster final | loosest threshold that matches the reference when denoised | fewer bounces without comparing |
| Dark interior lit through openings | portals, path guiding (CPU) | raising samples alone |
| Glass, liquid | transmission and total bounces above the surface count | caustics off |
| Relight in comp | light groups, multilayer EXR | re-rendering for each level change |
| Isolate objects | Cryptomatte, ZIP or DWAA | Object Index for soft edges; PXR24 |
| Brand colour on product | Khronos PBR Neutral, or comp the logo in display space | judging colour under AgX by hex value |

## Workflow

Always put `--python-exit-code 1` before `--python`. Write outputs under `out/`, and never
overwrite the input .blend.

1. **Snapshot and audit.** Run `audit_settings.py --dump`. Exit check: you can explain every
   `warning` and `error` it prints.
2. **Apply a preset** (preview, review or final) to a copy with `--save`. Exit check: the report
   lists the changes and a second audit has no unexplained warning.
3. **Test render** with the preview preset. Exit check: framing and light are right; do not judge
   noise here.
4. **Fix light paths** if noisy: find the noisy lobe in the direct/indirect passes, then act on
   lights and materials (`references/workflows.md` section 4). Exit check: mean brightness is
   unchanged, or the change is approved.
5. **Benchmark the hardest frame** with `noise_benchmark.py`, at least three thresholds against a
   reference. Exit check: the chosen denoised image matches the reference at 100 %, and seconds x
   frame count fits the schedule.
6. **Configure output** with `configure_passes.py`. Exit check: it verifies the EXR header, and
   `verify_passes.py` exits 0 when light passes are delivered.
7. **Render** to an image sequence. Exit check: `references/quality-control.md`.

## Rules and reasons

- **Threshold controls quality; samples is only a ceiling.** Start at 0.01 for finals, 0.1 for
  previews. A cap below the first convergence check (80 samples at 0.01) makes adaptive sampling
  do nothing.
- **Keep bounces and clamping identical from review to final.** They change brightness.
- **Clamp Indirect limits R+G+B of one contribution to 3 x the value.** Default 10. Compare mean
  luminance before going lower; in the test scene, 1 lost 1.4 % and visibly raised error.
- **Expose with lights, not with view exposure.** The noise test ignores view exposure.
- **Denoise with albedo and normal, prefilter Accurate, quality High** for finals. The denoiser is
  not temporally stable, so test consecutive frames before an animation.
- **Every light needs a light group, named without dots.** Blender stores `key.001` as `key_001`, and
  the light silently drops out of the group passes. `verify_passes.py` catches it.
- **View layers can override samples.** `view_layer.samples` beats the scene and any preset.
- **Light passes are not denoised.** Their sum equals the Noisy Image, not the denoised beauty.
- **Set `media_type = 'MULTI_LAYER_IMAGE'` before the multilayer EXR format** (Blender 5).
- **Never PXR24 with Cryptomatte.** It corrupts every ID. ZIP for masters, DWAA when size matters
  and exact recombination does not.
- **Set the view transform before the look**, and record both with the Blender version.
- **A GPU setting is not a GPU render.** With no backend in preferences Cycles uses the CPU
  silently; pass `--device` so a missing device fails.
- **Animated seed on for sequences**, off only when frames must re-render identically.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| Threshold has no effect | cap too low, or every pixel hits it | read the sample count pass; raise `samples` |
| Fireflies survive Clamp Indirect | counted as direct (lamp seen in a sharp surface) | enlarge the light or raise roughness |
| Smeared texture | colour-only denoise or noisy guides | albedo + normal, prefilter Accurate |
| Black patches in glass | transmission/total bounces | raise both |
| Grain in shadows after brightening | view exposure after sampling | relight |
| `OPEN_EXR_MULTILAYER` rejected | media type | set it first |
| Comp cannot find `DiffCol`, `Z` | renamed in 5.0 | `Diffuse Color`, `Depth` |
| Job "succeeds" after a Python error | no `--python-exit-code` | add it |

More in `references/troubleshooting.md`.

## Acceptance criteria

- Audit at intent `final` has no `error`, and each remaining `warning` has a written reason.
- Threshold backed by a benchmark: denoised result indistinguishable from the reference at 100 %,
  no firefly pixels.
- Mean luminance within 2 % of the unclamped, default-bounce reference, or signed off.
- Multilayer output contains every agreed layer; `verify_passes.py` within 1 %.
- Delivery record: version, device, preset and overrides, threshold, seed policy, view, codec.
- Report which of these you ran and which you could not.

## Scripts

`${CLAUDE_SKILL_DIR}` is this skill's folder. `B` below stands for
`blender -b -t 4 shot.blend --python-exit-code 1 --python` (drop `-t 4` to use all cores).

```bash
# audit, explain risky values, exit 1 on warnings
B "${CLAUDE_SKILL_DIR}/scripts/audit_settings.py" -- --intent final --dump out/settings.json
# apply preview | review | final; optional --set, --device, --save, --render, --report
B "${CLAUDE_SKILL_DIR}/scripts/apply_preset.py" -- --preset "${CLAUDE_SKILL_DIR}/templates/preset-final.json" --save out/final.blend
# noise, bias and time against a reference
B "${CLAUDE_SKILL_DIR}/scripts/noise_benchmark.py" -- --out out/bench --samples 32,128,512 --thresholds 0.1,0.03,0.01
# passes and output format; renders and checks the EXR header
B "${CLAUDE_SKILL_DIR}/scripts/configure_passes.py" -- --config "${CLAUDE_SKILL_DIR}/templates/output-comp.json" --render out/shot.exr
# passes and light groups rebuild the beauty (no .blend needed)
blender -b --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/verify_passes.py" -- out/shot.exr
# plain Python
python "${CLAUDE_SKILL_DIR}/scripts/exr_info.py" out/shot.exr --require "Combined,Depth,CryptoObject00"
python "${CLAUDE_SKILL_DIR}/scripts/plot_benchmark.py" out/bench/results.json --out out/bench/chart.png
python "${CLAUDE_SKILL_DIR}/scripts/contact_sheet.py" --item "0.1=a.png" --item "0.01=b.png" --out out/sheet.png
```

`cycles_core.py`, `cycles_bpy.py`, `noise_metrics.py` and `exr_pixels.py` are modules the scripts
import.

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | you need a formula, default, threshold table or view transform value |
| `references/workflows.md` | taking over a shot, chasing noise, setting up comp passes, animation or GPU |
| `references/measured-results.md` | justifying a sample count, threshold, clamp or bounce choice |
| `references/advanced-techniques.md` | heavy stills, glass, brand colour, Cryptomatte, layer overrides |
| `references/troubleshooting.md` | something looks wrong or a script errors |
| `references/quality-control.md` | before launching a final render and before delivery |
| `references/compatibility.md` | Blender is not 5.3, or a GPU is involved |
| `references/sources.md` | a claim needs checking against its source |
| `templates/` | presets, output configurations and benchmark variants to copy and edit |
| `examples/basic/README.md` | first run: audit a badly configured scene and fix it |
| `examples/intermediate/README.md` | running a benchmark and reading it |
| `examples/advanced/README.md` | final render with passes, verified |

## Related skills

- `render-optimisation`: budgets across tools, chunked and resumable sequences. Without it, render
  an image sequence with overwrite off and placeholders on.
- `blender-python`: headless scripting and API differences. Without it, use the data API and
  `--python-exit-code 1`.
- `cinematic-lighting`: where lights go and why. Here only their size and visibility as noise
  sources are covered.
- `video-compositing`: combining the passes this skill writes.
- `cinematic-motion-blur`: shutter and motion blur settings.
