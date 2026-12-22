#!/usr/bin/env python3
"""Chart a noise_benchmark.py results.json: error against samples, and error against render time.

    python plot_benchmark.py out/bench/results.json --out out/bench/chart.png

Needs matplotlib. Exit codes: 0 success, 2 unreadable input or nothing to plot.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="plot_benchmark.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", help="results.json from noise_benchmark.py")
    parser.add_argument("--out", required=True, help="output image")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        data = json.loads(Path(args.results).read_text(encoding="utf-8"))
        ladder = [r for r in data["runs"] if r["kind"] == "ladder"]
        adaptive = [r for r in data["runs"] if r["kind"] == "threshold"]
        if len(ladder) < 2:
            raise ValueError("need at least two ladder runs")
    except (OSError, ValueError, KeyError) as error:
        print(f"plot_benchmark: {error}", file=sys.stderr)
        return 2
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("plot_benchmark: matplotlib is required (python -m pip install matplotlib)", file=sys.stderr)
        return 2

    figure, (left, right) = plt.subplots(1, 2, figsize=(9.6, 3.9), dpi=100)
    samples = [r["samples"] for r in ladder]
    left.loglog(samples, [r["noisy_rel_rmse"] for r in ladder], "o-", label="noisy")
    left.loglog(samples, [r["denoised_rel_rmse"] for r in ladder], "s-", label="denoised")
    first = ladder[0]["noisy_rel_rmse"]
    left.loglog(samples, [first * (s / samples[0]) ** -0.5 for s in samples], ":", color="grey",
                label="1/sqrt(samples)")
    left.set_xlabel("fixed samples per pixel")
    left.set_ylabel("relative RMSE against reference")
    left.set_xticks(samples, [str(s) for s in samples])
    left.minorticks_off()
    left.legend(frameon=False)
    right.plot([r["seconds"] for r in ladder], [r["denoised_rel_rmse"] for r in ladder], "s-",
               color="tab:orange", label="fixed samples, denoised")
    if adaptive:
        right.plot([r["seconds"] for r in adaptive], [r["denoised_rel_rmse"] for r in adaptive], "^-",
                   color="tab:green", label="adaptive threshold, denoised")
        for row in adaptive:
            right.annotate(f"{row['threshold']:g}", (row["seconds"], row["denoised_rel_rmse"]),
                           textcoords="offset points", xytext=(4, 5), fontsize=8)
    right.set_xlabel("seconds per frame")
    right.set_ylim(bottom=0)
    right.legend(frameon=False)
    width, height = data["resolution"]
    figure.suptitle(f"Blender {data['blender']}, {data['device']}, {data['machine']['threads']} threads, "
                    f"{width}x{height}, reference {data['reference']['samples']} samples", fontsize=9)
    figure.tight_layout()
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(target)
    plt.close(figure)
    print(f"wrote {target.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
