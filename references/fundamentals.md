# Cycles: the model behind the settings

Values and formulas below are for Blender 5.3.1. Defaults were read from a factory scene there;
formulas are from the Cycles source of the 5.3 release branch (see `references/sources.md`).

## What costs what

A frame is `pixels x samples per pixel x cost per sample`, plus per-frame overhead (scene sync,
BVH build, denoising, file writing).

| Lever | Effect on noise | Effect on time |
|---|---|---|
| Samples | error falls as 1/sqrt(samples): 4x samples halves the noise | linear |
| Resolution | none per pixel | linear in pixel count (200 % = 4x) |
| Bounces | more paths find more light and more noise | rises until paths die out |
| Lights and light size | small bright sources are found rarely: more noise | light tree adds a little per sample |
| Glossy sharpness near small lights | main source of fireflies | little |
| Denoiser | removes residual noise, guesses detail | fixed cost per frame |

Consequence: halving visible noise by samples alone costs four times the render. Change the thing
that makes paths hard (light size, roughness, clamping, guiding) before buying samples.

## Adaptive sampling

Cycles keeps a second buffer holding half the samples. Every 16 samples it compares the two per
pixel:

```text
I      = combined R+G+B x film exposure / samples so far
diff   = (|dR| + |dG| + |dB|) x film exposure / samples so far    (all samples vs half buffer)
error  = diff / (0.0001 + (sqrt(I) if I < 1 else I))
stop if error < 5 x Noise Threshold
```

A pixel that has not converged also keeps its neighbours sampling (a box filter pass in x and y).

Consequences:

- Dark pixels are divided by `sqrt(I)`, so shadows get relatively fewer samples than a purely
  relative error would give. Brightening them afterwards shows that noise.
- View exposure and the view transform are not part of the test. A scene rendered dark and pushed
  +2 stops in Color Management keeps more noise than the threshold suggests.
- Film exposure is part of the test.

### Threshold, minimum and maximum samples

| Setting | 0 means | Rule |
|---|---|---|
| `adaptive_threshold` | `max(0.001, 1 / samples)` | UI value; multiplied by 5 internally |
| `adaptive_min_samples` | `max(4, ceil(16 / threshold^0.3))` | a manual value below 4 becomes 4 |
| `samples` | not allowed | cap for pixels that never converge |

| Threshold | Automatic minimum | First possible stop |
|---|---|---|
| 0.1 | 32 | 48 samples |
| 0.02 | 52 | 64 samples |
| 0.01 | 64 | 80 samples |
| 0.005 | 79 | 96 samples |
| 0.001 | 128 | 144 samples |

The first test happens at 0-based sample `(minimum + 1) | 15`, so a pixel can first stop after
that many samples plus one. A maximum at or below that figure makes adaptive sampling inert: the
render is a plain fixed-count render. `audit_settings.py` reports this as `adaptive-inert`.

`View Layer > Passes > Debug Sample Count` stores the samples taken divided by a maximum. In
5.3.1 the divisor was the highest sample count the render actually reached, not the Max Samples
setting (the manual says "maximum number of samples"): with cap 2048 and threshold 0.1 the render
finished at 512 and the longest-sampled pixel read 1.0. To get absolute numbers, multiply by the
last `Sample N/M` reported by a `render_stats` handler or by `--log cycles`. White pixels hit the
cap only when N equals Max Samples.

## Denoising

Open Image Denoise (the only final-render denoiser available on CPU; OptiX needs NVIDIA hardware,
DLSS is viewport only).

| Property | Default | Meaning |
|---|---|---|
| `denoising_input_passes` | `RGB_ALBEDO_NORMAL` | guides; `RGB` alone blurs texture |
| `denoising_prefilter` | `ACCURATE` | cleans noisy guides first; `NONE` assumes clean guides |
| `denoising_quality` | `HIGH` | `BALANCED` and `FAST` trade quality for time |
| `denoising_use_gpu` | off | same network on a configured GPU |

The denoiser is applied to the combined image (and shadow catcher), not to the light passes,
light groups or mattes. Open Image Denoise states that its ray tracing filter is not temporally
stable: each frame is filtered on its own, so residual noise turns into boiling texture in
motion. The cure is less noise going in, not a stronger filter.

`View Layer > Passes > Denoising Data` adds Noisy Image, Denoising Albedo, Specular Albedo,
Normal, Roughness and Depth, so denoising can be redone in the compositor without re-rendering.

## Light paths

| Property | Default | Notes |
|---|---|---|
| `max_bounces` | 12 | caps every type below |
| `diffuse_bounces` | 4 | interiors may want more |
| `glossy_bounces` | 4 | facing mirrors and nested chrome need more |
| `transmission_bounces` | 12 | each glass surface crossed costs one |
| `volume_bounces` | 0 | 0 = single scattering |
| `transparent_max_bounces` | 8 | alpha cards; counted separately from `max_bounces` |

A glass bottle holding liquid is commonly four to six surfaces along one ray before any internal
reflection. When a path reaches the limit it stops and contributes nothing, so too few bounces
read as black or grey patches, not as noise.

### Clamping

The limit applies to the sum `|R| + |G| + |B|` of one light contribution, and Cycles multiplies
the UI value by 3. `Clamp Indirect = 10` (default) scales down contributions whose channel sum
exceeds 30, preserving hue. Direct clamping (default 0, off) applies to contributions that have
not bounced; indirect to the rest. Clamping removes energy: always compare mean brightness with
an unclamped render before lowering it.

### Filter Glossy and caustics

`blur_glossy` (default 1.0) raises roughness for glossy surfaces seen after a blurry bounce, which
removes many fireflies at the price of softened indirect reflections. `0` is the accurate setting.
`caustics_reflective` and `caustics_refractive` switch off light focused by mirrors and glass onto
diffuse surfaces; turning them off removes real light.

Shadow caustics (MNEE) is a separate, opt-in approximation: enable Shadow Caustics on the light
(`light.cycles.is_caustics_light`), Cast on the glass (`object.cycles.is_caustics_caster`) and
Receive on the surface (`object.cycles.is_caustics_receiver`). Limits from the manual: refractive
only, only inside shadows, smooth normals required, bump and normal maps ignored, at most six
caster surfaces, Filter Glossy ignored.

## Film, pixel filter and seed

- `film_transparent` removes the world from the background (it still lights the scene) and writes
  alpha. `film_transparent_glass` also lets transmissive surfaces pass alpha for comping glass
  over plates; `film_transparent_roughness` keeps rougher glass opaque.
- `film_exposure` scales the rendered data, unlike view exposure.
- Pixel filter: Blackman-Harris width 1.5. Below 1.0 edges alias and crawl; above 2.0 fine type
  and texture soften. Box is unfiltered.
- `seed` fixes the noise pattern. `use_animated_seed` changes it every frame, which the manual
  recommends for animation because moving noise is less noticeable than a fixed screen-door
  pattern. Fix both when a re-render must match exactly.

## Colour management

Render output is scene linear. The view transform is applied when a display format is written
(PNG, JPEG, the viewport) and not to EXR, which stays linear.

Measured here with a flat linear value saved through each view (8-bit sRGB code values):

| Linear value | Standard | AgX | Khronos PBR Neutral | ACES 2.0 |
|---|---|---|---|---|
| 0.18 | 118 | 118 | 105 | 89 |
| 1.0 | 255 | 197 | 239 | 180 |
| 4.0 | 255 | 233 | 253 | 229 |
| 16.0 | 255 | 255 | 255 | 249 |

| View | Use for | Watch for |
|---|---|---|
| AgX (default) | photographic scenes, strong light, emissives | bright saturated colours move towards white; choose a Look for contrast |
| Khronos PBR Neutral | product colour that must stay close to the material's sRGB base colour | assumes neutral, well-exposed light; darkens by 0.04 linear below its compression point |
| Standard | flat graphics, logos, screen content that must reproduce exactly | hard clip at 1.0 |
| ACES 1.3 / 2.0 | pipelines that finish in ACES | different contrast and grey level from AgX |
| False Color | exposure checking | never a delivery |

Looks are specific to the view (`AgX - Medium High Contrast` exists only under AgX), so set the
view transform before the look. `exposure` is in stops: `display input = linear x 2^exposure`.
The working space (`Linear Rec.709` by default; Rec.2020 and ACEScg available from 5.0) is a
property of the .blend file and should be chosen at the start of a project.

## Output formats

| Need | Format |
|---|---|
| Comp or grade with relighting | multilayer EXR, half float, ZIP |
| Single linear image | EXR half, ZIP or DWAA |
| Review, edit, web | PNG 16-bit or 8-bit, view transform baked |
| Never as a master | JPEG |

In Blender 5 set `image_settings.media_type = 'MULTI_LAYER_IMAGE'` before
`file_format = 'OPEN_EXR_MULTILAYER'`; the format is not in the list otherwise. Multilayer files
are written as multi-part EXR (one part per pass); older tools may need
`use_exr_interleave = True`. With half-float selected, Depth, Position, normals used for
denoising and Cryptomatte are still written as 32-bit float.

## Passes

The combined image equals:

```text
Diffuse Color x (Diffuse Direct + Diffuse Indirect)
+ Glossy Color x (Glossy Direct + Glossy Indirect)
+ Transmission Color x (Transmission Direct + Transmission Indirect)
+ Volume Direct + Volume Indirect + Emission + Environment
```

With denoising on, that sum matches the Noisy Image, not the denoised Combined.

Light groups (assign each light and the world a group) give one `Combined_<group>` layer each;
their sum is the combined image when nothing is left unassigned, so light levels and colours can
be rebalanced in comp. Depth, Position, Object Index and Material Index are not anti-aliased;
use Cryptomatte for edges. Cycles does not produce the Vector pass while motion blur is on.
