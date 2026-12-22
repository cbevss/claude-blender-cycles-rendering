# Measured results

All figures: Blender 5.3.1, Cycles CPU limited to 4 threads on a Windows 11 desktop (16 logical
processors), the procedural scene from `examples/demo_scene.py` (glass sphere, polished metal
cylinder, a small bright light, a large soft light, dim world). One scene, one machine: use the
figures to understand the behaviour, and benchmark your own shot before choosing values.

Metrics: **relRMSE** is root mean of `(x - ref)^2 / (ref^2 + 0.01)` in scene-linear light with the
worst 0.1 % of pixels discarded (lower is better). **PSNR** is after clipping to 0-1 and sRGB
encoding (higher is better). **Fireflies** counts pixels brighter than 4 x (reference + 0.1).

## Fixed sample counts

384x216, reference 3072 samples, denoised with albedo and normal, prefilter Accurate, quality High.
Seconds include denoising.

| Samples | Seconds | relRMSE noisy | relRMSE denoised | PSNR noisy | PSNR denoised | Fireflies (noisy) |
|---|---|---|---|---|---|---|
| 16 | 0.93 | 0.1410 | 0.0292 | 27.6 | 38.5 | 8 |
| 32 | 1.55 | 0.1033 | 0.0240 | 30.5 | 40.3 | 0 |
| 64 | 2.94 | 0.0757 | 0.0206 | 33.0 | 41.2 | 0 |
| 128 | 5.61 | 0.0557 | 0.0180 | 35.5 | 42.2 | 0 |
| 256 | 10.92 | 0.0400 | 0.0158 | 38.1 | 45.3 | 0 |
| 512 | 21.80 | 0.0293 | 0.0145 | 40.5 | 46.5 | 0 |

- Noisy error falls with slope -0.454 on log-log axes, close to the theoretical -0.5.
- Denoised error falls with slope -0.202: after denoising, doubling samples buys far less than the
  raw noise suggests. Past the point where the denoised image matches by eye, stop.

## Noise threshold (max samples 2048)

| Threshold | Seconds | Mean samples | relRMSE noisy | relRMSE denoised | PSNR denoised |
|---|---|---|---|---|---|
| 0.1 | 2.56 | 50 | 0.0738 | 0.0194 | 43.7 |
| 0.03 | 4.53 | 90 | 0.0413 | 0.0163 | 46.0 |
| 0.01 | 12.42 | 250 | 0.0252 | 0.0140 | 47.1 |

Threshold 0.03 reached the noisy error of 256 fixed samples (0.041 against 0.040) in 41 % of the
time. Threshold 0.01 had less error than 512 fixed samples, noisy and denoised, in 57 % of the time.

![Error against samples and against time](../assets/previews/noise-benchmark.png)

## Light-path changes

256 fixed samples, reference 2048 samples rendered with the scene's own settings (clamp indirect
10, Filter Glossy 1, bounces 12/4/4/12). "Energy" is mean luminance relative to that reference,
so it shows what each change adds or removes compared with the defaults.

| Change | Seconds | relRMSE denoised | Energy | Reading |
|---|---|---|---|---|
| clamp indirect off | 11.0 | 0.0188 | 1.010 | the default clamp removes about 1 % here; 6 firefly pixels without it |
| clamp indirect 1 | 11.0 | 0.0484 | 0.986 | visible bias |
| clamp direct 10 | 11.0 | 0.0263 | 0.982 | dims highlights |
| Filter Glossy 0 | 10.6 | 0.1672 | 1.036 | restores sharp caustic light; 16 fireflies |
| total and transmission bounces 4 | 11.0 | 0.0186 | 1.000 | no loss on this open set, and no time saved either |
| transmission bounces 2 | 11.2 | 0.0197 | 1.001 | a solid sphere needs only two crossings |
| caustics off | 10.2 | 0.0856 | 0.945 | 5.5 % of the light is gone for 8 % less time |
| path guiding | 18.6 | 0.0185 | 1.005 | 68 % slower here; its case is light through small openings |

The same run with the scene's own settings took 11.1 s with a denoised error of 0.0181 and energy
1.000. On this open set most paths end early, so lowering bounces buys nothing; an enclosed interior
can behave differently. Error figures repeated to four decimals between runs; times moved by up to
two times when other programs were busy, so treat differences under about 15 % as noise and time
your own shot on an idle machine.

## Transmission bounces through a filled vessel

The glass sphere given a wall and a liquid core (six surfaces along a central ray, with a thin
air gap between wall and liquid so that each surface is a separate crossing), 256 samples.

| Transmission bounces | 2 | 4 | 6 | 8 |
|---|---|---|---|---|
| Frame mean luminance vs 12 bounces | 0.906 | 0.928 | 0.997 | 1.003 |
| relRMSE denoised | 0.163 | 0.140 | 0.033 | 0.026 |

The whole-frame mean drops 9 % at 2 bounces although the vessel covers a small part of the frame:
inside it, the liquid is black. The threshold sits exactly at the surface count.

![Transmission bounces](../assets/previews/transmission-bounces.png)

## Merging sample subsets

192x108, fixed 64 samples, denoising off, 32-bit multilayer EXR. Samples 0-31 and 32-63 rendered
separately with `use_sample_subset`, then `bpy.ops.cycles.merge_images`: mean absolute difference
from the single 64-sample render was 1.2e-8 (one half alone: 4.0e-3).

## Pass recombination

The 960x540 comp render: light passes rebuild the Noisy Image to 0.028 % mean absolute difference
and light groups to 0.021 %; the denoised Combined differs from the same sum by 2.4 %.

## View transforms

8-bit sRGB code value written for a flat scene-linear grey (`examples/intermediate/view_transforms.py`).

| Linear value | Standard | AgX | Khronos PBR Neutral | ACES 2.0 |
|---|---|---|---|---|
| 0.18 | 118 | 118 | 105 | 89 |
| 1 | 255 | 197 | 239 | 180 |
| 4 | 255 | 233 | 253 | 229 |
| 16 | 255 | 255 | 255 | 249 |

## EXR codecs on a 32-part comp render

960x540, the `output-comp.json` pass set plus three light groups, 64 samples, half float
(`examples/advanced/codec_compare.py`).

| Codec | Size MB | Changes pixel values |
|---|---|---|
| NONE | 139.3 | no |
| ZIP | 29.2 | no |
| ZIPS | 33.3 | no |
| PIZ | 30.7 | no |
| RLE | 53.5 | no |
| HTJ2K | 22.2 | no, but new: check the receiving application |
| PXR24 | 21.9 | float layers, including every Cryptomatte ID |
| DWAA | 17.3 | colour layers only; depth and mattes exact |
| DWAB | 17.0 | colour layers only; depth and mattes exact |

A 144-frame shot with this pass set at 1920x1080 is about four times these sizes per frame:
roughly 17 GB as ZIP and 10 GB as DWAA (scaled from the figures above, not rendered).
