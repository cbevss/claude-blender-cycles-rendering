# Intermediate: choose samples and bounces from measurements

Status: **Tested** on Blender 5.3.1, Cycles CPU, 4 threads. The first benchmark took about four
minutes there.

Needs `out/demo.blend` from the basic example, plus Pillow and matplotlib for the last two
commands.

```bash
blender -b out/demo.blend --python-exit-code 1 --python scripts/noise_benchmark.py -- --out out/bench --width 384 --height 216 --reference-samples 3072 --samples 16,32,64,128,256,512 --thresholds 0.1,0.03,0.01 --target 0.05
blender -b out/demo.blend --python-exit-code 1 --python examples/intermediate/nested_glass.py -- --out out/nested.blend
blender -b out/nested.blend --python-exit-code 1 --python scripts/noise_benchmark.py -- --out out/glass --width 384 --height 216 --reference-samples 1024 --samples "" --variants templates/variants-transmission.json
blender -b --python-exit-code 1 --python examples/intermediate/view_transforms.py -- --out out/views
python scripts/plot_benchmark.py out/bench/results.json --out out/bench/chart.png
python scripts/contact_sheet.py --columns 4 --crop 0,40,192,160 --max-width 768 --item "transmission 2=out/glass/transmission-2_denoised.png" --item "transmission 4=out/glass/transmission-4_denoised.png" --item "transmission 6=out/glass/transmission-6_denoised.png" --item "reference, 12=out/glass/reference.png" --out out/glass/sheet.png
```

Expected results, recorded in `references/measured-results.md`:

- Noisy error falls roughly as one over the square root of the sample count; denoised error falls
  far more slowly.
- Adaptive sampling reaches a lower error than a fixed count at the same time.
- With the walled, filled sphere, 2 and 4 transmission bounces render the contents black and 6
  bounces recovers them.

Times depend on the machine. Error values should be close but not identical on other hardware.

To benchmark your own shot, replace `out/demo.blend` with your file and use the delivery aspect
ratio.
