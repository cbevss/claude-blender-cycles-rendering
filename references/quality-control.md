# Sign-off checklists

## Before committing a shot to final render

- [ ] `audit_settings.py --intent final` exits 0, or every warning has a written reason.
- [ ] Threshold chosen from a benchmark of the hardest frame, recorded with the render seconds.
- [ ] Frame time x frame count fits the schedule with at least 25 % spare for re-renders.
- [ ] `time_limit = 0`, resolution percentage 100, no render region, Simplify off or intended.
- [ ] Output format and passes agreed with comp; `configure_passes.py` verified the header.
- [ ] View transform and look agreed and recorded with the Blender version.

## On the rendered still

| Check | Pass condition |
|---|---|
| Fireflies | none visible at 100 %; `fireflies` in the benchmark is 0 for the chosen setting |
| Denoiser damage | label type, texture grain and thin edges match the reference at 200 % |
| Light loss | mean luminance within 2 % of an unclamped, high-bounce reference, or signed off |
| Glass | no black patches; contents visible through every layer |
| Clipping | no large flat white areas unless intended (check with False Color) |
| Banding | none in gradients; master is 16-bit or EXR |
| Passes | `verify_passes.py` exits 0 |

The 2 % and 25 % figures are working thresholds proposed by this skill, not standards. Tighten
them for packshots and colour-critical work.

## On an image sequence

- [ ] Frame numbers contiguous, no zero-byte or placeholder files left.
- [ ] Watched at speed: no boiling, popping denoiser patches or flickering highlights.
- [ ] First, middle and last frames inspected at 100 %.
- [ ] One frame re-rendered on the render machine matches the delivered frame.

## Record with the delivery

Blender version, device and backend, preset file with overrides, threshold and cap, seed policy,
view transform and look, output format and codec. `apply_preset.py --report` writes the changed
settings and render time as JSON; keep it beside the frames.
