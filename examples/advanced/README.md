# Advanced: final render with passes, verified, then relit

Status: **Tested** on Blender 5.3.1, Cycles CPU, 4 threads. The beauty render at 960x540 with a
512-sample cap took about 60 s there.

Needs `out/demo.blend` from the basic example. `--set cycles.samples=512` shortens the final
preset for this small scene; remove it for real work.

```bash
blender -b out/demo.blend --python-exit-code 1 --python scripts/apply_preset.py -- --preset templates/preset-final.json --set cycles.samples=512 --save out/advanced/final.blend --render out/advanced/beauty.png --report out/advanced/final.json
blender -b out/advanced/final.blend --python-exit-code 1 --python scripts/configure_passes.py -- --config templates/output-comp.json --render out/advanced/shot.exr --report out/advanced/passes.json
python scripts/exr_info.py out/advanced/shot.exr --require "Combined,Depth,CryptoObject00,Combined_key"
blender -b --python-exit-code 1 --python scripts/verify_passes.py -- out/advanced/shot.exr --report out/advanced/verify.json
blender -b out/advanced/final.blend --python-exit-code 1 --python examples/advanced/relight.py -- --exr out/advanced/shot.exr --out out/advanced/relight --mix "warm-key=key:1.0,0.72,0.45" --mix "cool-rim=key:0.35;spark:1.6,2.2,3.2;world:0.6"
blender -b out/demo.blend --python-exit-code 1 --python examples/advanced/codec_compare.py -- --out out/codecs
```

Expected results:

- `exr_info.py` lists 32 parts and exits 0.
- `verify_passes.py` exits 0: light passes and light groups each rebuild the Noisy Image within
  0.1 %. The denoised Combined differs by a few per cent, which is expected.
- `relight.py` writes three PNG files that differ only in light balance, with no re-render.
- `codec_compare.py` shows PXR24 changing every Cryptomatte ID and DWAA changing colour layers
  only.
