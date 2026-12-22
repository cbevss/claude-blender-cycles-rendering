# What separates professional from competent

## Cost the whole shot, not the frame

Multiply one benchmarked frame by the frame count before promising a threshold. 40 s against 70 s
per frame is nothing on a still and 72 minutes on a 6 s spot at 24 fps (144 frames).

## Use the sample count pass as a map

Render once with `pass_debug_sample_count` and read the sample count the render reached (values
are fractions of that number, not of Max Samples). If it reached the cap, white regions are where
the threshold is not deciding: raise the cap or fix those pixels' light paths. The darkest regions
stopped at the minimum: if they still look noisy, raise Min Samples rather than tightening the
threshold everywhere.

## Do not let exposure hide from the sampler

The stop test works on scene-linear values times film exposure. Lighting a set at a quarter of the
power and adding +2 stops of view exposure gives the same picture with more noise at the same
threshold. Set exposure by the lights; use view exposure for small trims.

## Size the light, not the sample count

A lamp's radiance rises as its area shrinks at constant power. A 12 cm disc of 70 W has a
radiance near 2000 in scene-linear units; its reflection in a polished surface is a pixel-sized
spike that no reasonable sample count resolves evenly, and `Clamp Indirect` does not touch the
part of it seen directly. Make the source larger, soften the reflector, or give the highlight its
own card with light linking, before touching global clamps (which dim every highlight).

## Isolate the expensive element

A glass hero in a simple set can be rendered as two view layers: the set at a loose threshold,
the hero with `view_layer.samples` raised and more bounces. `cycles.use_layer_samples` controls
whether layer overrides are honoured. Combine in comp with Cryptomatte or holdouts.

## Distribute one heavy still

`cycles.use_sample_subset`, `sample_offset` and `sample_subset_length` render disjoint sample
ranges on different machines. Render each to multilayer EXR with denoising off and combine with
`bpy.ops.cycles.merge_images`, then denoise. Keep `samples` equal to the grand total on every
machine so the noise patterns are compatible. Verified on CPU: two 32-sample halves of a 64-sample
render merged to the same picture (mean difference 1.2e-8).

## Seeds for comparisons

When comparing two settings, keep the seed fixed so differences come from the setting. When
building a reference to measure against, use a different seed: with the same seed, the test
render's samples are a subset of the reference's and its error is understated.

## Glass, liquids, packaging

- Count the surfaces along the longest ray and set transmission bounces above that with margin.
- Alpha-cut labels and foliage use transparent bounces, not transmission bounces.
- For glass over a plate, `film_transparent` plus `film_transparent_glass`; keep frosted parts
  opaque with `film_transparent_roughness`.
- Focused light patterns under glass need Shadow Caustics (MNEE) or many samples with caustics on
  and Filter Glossy at 0. Test both; MNEE is approximate and only works inside shadows.

## Cryptomatte survives only lossless float

IDs are stored in 32-bit floats. PXR24 rounds them to 24 bits, and every ID in the frame changes
(measured: all 1,053,232 non-zero ID values in a 960x540 frame). ZIP, ZIPS, PIZ, RLE, HTJ2K, DWAA
and DWAB left them bit-identical as written by Blender. Never transcode mattes through a tool
that converts to half float.

## Brand colour

Decide the view transform with the client's colour in the frame, before lighting approval. Under
AgX a saturated brand colour shifts and lifts as intensity rises; under Standard it is exact only
while the surface stays below clipping under neutral light; Khronos PBR Neutral is designed to
reproduce sRGB base colours under neutral light but subtracts a small offset. None of them
guarantees a swatch under coloured light. Where a logo must be exact, comp it over the render in
display space.
