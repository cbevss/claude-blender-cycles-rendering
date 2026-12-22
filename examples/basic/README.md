# Basic: audit a badly configured file and fix it

Status: **Tested** on Blender 5.3.1, Cycles CPU.

`risky_settings.py` saves a copy of the demo scene with mistakes often found in inherited files:
a cap of 64 samples, direct and indirect clamping, two transmission bounces, +2 stops of view
exposure, 50 % resolution and extra passes with PNG output.

Run from the repository root. `blender` must be Blender 5.x.

```bash
blender -b --python-exit-code 1 --python examples/demo_scene.py -- --out out/demo.blend
blender -b out/demo.blend --python-exit-code 1 --python examples/basic/risky_settings.py -- --out out/risky.blend
blender -b out/risky.blend --python-exit-code 1 --python scripts/audit_settings.py -- --intent final
blender -b out/risky.blend --python-exit-code 1 --python scripts/apply_preset.py -- --preset templates/preset-final.json --set view_settings.exposure=0 --set cycles.sample_clamp_direct=0 --save out/fixed.blend --report out/changes.json
blender -b out/fixed.blend --python-exit-code 1 --python scripts/configure_passes.py -- --config templates/output-beauty.json --save out/ready.blend
blender -b out/ready.blend --python-exit-code 1 --python scripts/audit_settings.py -- --intent final
```

Expected results:

- The first audit exits 1 (Blender reports the error through `--python-exit-code`) with one error
  (`resolution-scale`) and warnings including `transmission-low`, `clamp-tight`, `clamp-direct`,
  `samples-low`, `adaptive-inert` and `view-exposure`.
- `apply_preset.py` reports 10 changed settings.
- The last audit exits 0 and prints only an `info` note that the light groups are not written to a
  PNG.
