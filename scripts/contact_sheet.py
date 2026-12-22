#!/usr/bin/env python3
"""Lay labelled renders side by side, optionally cropped and enlarged, for comparing settings.

    python contact_sheet.py --out sheet.png --columns 3 --crop 0,120,200,120 --scale 2 \
        --item "32 samples=out/a.png" --item "reference=out/ref.png"

Crops are enlarged with nearest-neighbour so grain is shown as it is, not smoothed.
Needs Pillow. Exit codes: 0 success, 2 bad arguments or unreadable input.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def parse_crop(text: str) -> tuple[int, int, int, int]:
    values = [int(part) for part in text.split(",")]
    if len(values) != 4 or values[2] < 1 or values[3] < 1 or values[0] < 0 or values[1] < 0:
        raise argparse.ArgumentTypeError("--crop needs x,y,width,height")
    return tuple(values)


def grid_size(count: int, columns: int, cell: tuple[int, int], label: int, gap: int) -> tuple[int, int]:
    rows = (count + columns - 1) // columns
    return (columns * cell[0] + (columns - 1) * gap, rows * (cell[1] + label) + (rows - 1) * gap)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="contact_sheet.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--item", action="append", required=True, metavar="LABEL=PATH", help="repeatable")
    parser.add_argument("--out", required=True, help="output PNG, JPEG or WebP")
    parser.add_argument("--columns", type=int, default=3)
    parser.add_argument("--crop", type=parse_crop, help="x,y,width,height applied to every image")
    parser.add_argument("--scale", type=float, default=1.0, help="resize factor after cropping")
    parser.add_argument("--max-width", type=int, default=960, help="shrink the sheet to this width (default 960)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("contact_sheet: Pillow is required (python -m pip install pillow)", file=sys.stderr)
        return 2
    if args.columns < 1 or args.scale <= 0:
        print("contact_sheet: --columns and --scale must be positive", file=sys.stderr)
        return 2
    cells = []
    try:
        for item in args.item:
            label, separator, path = item.partition("=")
            if not separator:
                raise ValueError(f"--item needs LABEL=PATH, got {item!r}")
            image = Image.open(path).convert("RGB")
            if args.crop:
                x, y, w, h = args.crop
                if x + w > image.width or y + h > image.height:
                    raise ValueError(f"crop is outside {Path(path).name} ({image.width}x{image.height})")
                image = image.crop((x, y, x + w, y + h))
            if args.scale != 1:
                image = image.resize((round(image.width * args.scale), round(image.height * args.scale)),
                                     Image.Resampling.NEAREST)
            cells.append((label, image))
    except (OSError, ValueError) as error:
        print(f"contact_sheet: {error}", file=sys.stderr)
        return 2
    cell = (max(i.width for _, i in cells), max(i.height for _, i in cells))
    label_height, gap = 26, 6
    sheet = Image.new("RGB", grid_size(len(cells), args.columns, cell, label_height, gap), (24, 24, 26))
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=16)
    for index, (label, image) in enumerate(cells):
        x = (index % args.columns) * (cell[0] + gap)
        y = (index // args.columns) * (cell[1] + label_height + gap)
        draw.text((x + 6, y + 4), label, fill=(232, 232, 232), font=font)
        sheet.paste(image, (x, y + label_height))
    if sheet.width > args.max_width:
        sheet = sheet.resize((args.max_width, round(sheet.height * args.max_width / sheet.width)),
                             Image.Resampling.LANCZOS)
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target, optimize=True, quality=90)
    print(f"wrote {target.name} ({sheet.width}x{sheet.height})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
