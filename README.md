<p align="center">
  <img src="assets/banner.svg" alt="Blender Cycles Rendering: Clean Cycles renders with settings you can justify" width="100%">
</p>

# Blender Cycles Rendering

> With this skill installed, Claude can audit, configure, benchmark and verify Blender Cycles renders from the command line.

[![Validate](https://github.com/cbevss/claude-blender-cycles-rendering/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-blender-cycles-rendering/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-blender-cycles-rendering?sort=semver)](https://github.com/cbevss/claude-blender-cycles-rendering/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

Render settings are often copied from one project to the next without anyone knowing what they
cost. This skill gives Claude the formulas behind the settings, scripts that apply and check them,
and a benchmark that measures noise, lost light and time on your own shot.

![Noisy and denoised renders at several sample counts beside a reference](assets/previews/noise-ladder.png)

*Crops of the demo scene. Top: 16 and 64 samples without denoising, and a 3072-sample reference.
Bottom: denoised. Produced by `scripts/noise_benchmark.py` and `scripts/contact_sheet.py`, Blender
5.3.1, Cycles CPU.*

## What it does

- Audits sampling, denoising, bounces, clamping, view and output settings, explaining each risk and
  its fix.
- Applies preview, review and final presets from JSON, with overrides and explicit device choice.
- Benchmarks sample counts, noise thresholds and setting changes against a high-sample reference.
- Configures passes, Cryptomatte and multilayer EXR on every enabled view layer, reads the header
  back and warns about lights that belong to no light group.
- Checks that light passes and light groups rebuild the rendered image.

## Use cases

- A product shot is grainy and the deadline leaves no room to raise samples blindly.
- Glass or liquid renders darker than it should.
- An inherited file needs checking before an overnight sequence.
- Comp asks for mattes, depth and per-light control in one EXR.
- A frame budget has to be justified with numbers.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-blender-cycles-rendering --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-blender-cycles-rendering --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-blender-cycles-rendering.git ~/.claude/skills/blender-cycles-rendering
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-blender-cycles-rendering.git "$HOME\.claude\skills\blender-cycles-rendering"`. For a single project, clone into `.claude/skills/blender-cycles-rendering` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/blender-cycles-rendering`.

To update: `npx skills update blender-cycles-rendering --global`. To remove: `npx skills remove blender-cycles-rendering --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request is about Cycles render settings, noise or output. You can
also call it directly with `/blender-cycles-rendering` followed by the task.

```text
My packaging render is full of white speckles on the foil. Find out why and fix it without flattening the highlights.
Audit shot_040.blend before I start the overnight render.
The bottle looks black where the liquid is. What is wrong with the bounces?
Benchmark frame 96 and tell me the loosest noise threshold I can use for this 6 second spot.
Set this file up to output multilayer EXR with cryptomattes, depth and light groups.
Why does my comp rebuild from passes not match the denoised beauty?
Which view transform keeps our brand orange closest to the swatch?
```

## Example output

Audit of the deliberately misconfigured file from `examples/basic` (first findings):

```text
[error] resolution-scale: resolution percentage is 50
    why: The delivered frame will not be the stated resolution.
    fix: Set resolution_percentage = 100.
[warning] adaptive-inert: max samples 64 is not above the first convergence check at 80 samples
    why: With threshold 0.01 the minimum is 64 samples, so no pixel can stop early.
    fix: Raise max samples well above 80, or set Min Samples lower on purpose.
```

A walled, liquid-filled glass sphere at different transmission bounce limits:

![Liquid renders black at 2 and 4 bounces and appears at 6](assets/previews/transmission-bounces.png)

*`examples/intermediate/nested_glass.py`, `scripts/noise_benchmark.py` and
`scripts/contact_sheet.py`, Blender 5.3.1, Cycles CPU, 256 samples against a 1024-sample
reference at 12 bounces.*

![Error against samples and against render time](assets/previews/noise-benchmark.png)

*`scripts/plot_benchmark.py` on the benchmark results, Blender 5.3.1, Cycles CPU, 4 threads.*

![One render rebalanced three ways from its light group passes](assets/previews/light-group-relight.jpg)

*Left to right: as rendered, warmer key, cooler rim. `examples/advanced/relight.py` from one EXR,
Blender 5.3.1. Light group passes are not denoised.*

![Final preset render of the demo scene](assets/previews/hero.jpg)

*`templates/preset-final.json` capped at 512 samples, applied by `scripts/apply_preset.py`,
960x540, Blender 5.3.1, Cycles CPU.*

## Compatibility

| Item | Status |
|---|---|
| Blender 5.3.1, Cycles on CPU, Windows 11 | Tested |
| Blender 5.0 to 5.2 | Documented, not tested |
| Blender 4.2 and 4.5 LTS | Conceptual |
| Linux and macOS | Conceptual |
| OptiX, CUDA, HIP, oneAPI, Metal rendering | Documented, not tested |
| Header inspector, contact sheet and chart tools, Python 3.13 | Tested |

Details and the differences before 5.0 are in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: Claude Code.

To run the scripts:

- Blender 5.x (tested on 5.3.1). It bundles NumPy and OpenImageIO.
- Python for `exr_info.py` (standard library only; tested on 3.13).
- Pillow for `contact_sheet.py`, matplotlib for `plot_benchmark.py`.

## Repository structure

```text
SKILL.md            workflow, decision table and rules Claude follows
references/         formulas, procedures, measured results, troubleshooting, sources
scripts/            audit, preset, benchmark, pass configuration and verification tools
templates/          presets, output configurations and benchmark variant lists
examples/           demo scene and three worked levels
tests/              tests that run without Blender, plus one that uses it when available
assets/             banner and previews rendered by this repository
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

The tests cover the sampling formulas, audit rules, preset and output validation, image metrics,
the EXR header reader and every command line's help and argument errors. CI runs the validator
and tests on Ubuntu with Python 3.13; there is no Blender there, so the Blender test is skipped.
To include it locally, set `BLENDER` to the Blender executable or put `blender` on `PATH`.

Local result on Windows 11 with Python 3.13.14 and Blender 5.3.1: the validator reported 0 errors
and 0 warnings, and 59 tests passed with none skipped, including the Blender test. The steps in
`examples/` were also run. No GPU rendering was tested.

## Troubleshooting

- **A script fails but Blender exits 0.** Add `--python-exit-code 1` before `--python`.
- **Arguments are not recognised.** Put script arguments after `--`.
- **`--cycles-device` swallows script arguments.** Use `apply_preset.py --device` instead.
- **A requested device is not found.** Select the backend in Blender's preferences or use `--device CPU`.
- **`verify_passes.py` reports nothing to check.** Render the EXR with `templates/output-comp.json`.

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Does it change my .blend file?** No. Configured copies are written only where `--save` points.

**Which noise threshold should I use?** Benchmark the hardest frame. 0.1 is a preview value and
0.01 a usual starting point for finals.

**Is more samples always better?** After denoising, the gain per doubling was small in the test
scene; see [references/measured-results.md](references/measured-results.md).

**Do the presets suit every scene?** They are starting points. The audit and benchmark exist to
check them against the shot.

## Known limitations

- Measurements come from one small procedural scene on one CPU.
- GPU backends, GPU denoisers and DLSS were not run.
- Temporal stability of denoising across frames was not measured.
- The benchmark measures one view layer at a time, and the check for lights without a light group
  covers lamps and the world, not emissive meshes.
- `configure_passes.py` header checks and `verify_passes.py` expect Blender 5 layer names.
- The audit reads settings and material types; it cannot see whether a picture looks right.

## Related skills

- [render-optimisation](https://github.com/cbevss/claude-render-optimisation): render budgets across tools and chunked, resumable renders.
- [blender-python](https://github.com/cbevss/claude-blender-python): bpy fundamentals and headless scripting.
- [cinematic-lighting](https://github.com/cbevss/claude-cinematic-lighting): lighting design.
- [video-compositing](https://github.com/cbevss/claude-video-compositing): combining rendered passes.
- [cinematic-motion-blur](https://github.com/cbevss/claude-cinematic-motion-blur): shutter and motion blur.

All skills: [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

Corrections with a source or a measurement are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE)
