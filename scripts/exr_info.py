#!/usr/bin/env python3
"""List the parts, channels, pixel types and compression of an OpenEXR file from its header.

    python exr_info.py render.exr
    python exr_info.py render.exr --require "Combined,Depth,CryptoObject00" --json

Reads only the header, so it needs nothing beyond the standard library and works on any size of
file. Handles single-part and multi-part files (Blender 5 writes one part per pass by default).

--require takes layer names; "Depth" matches "Depth" or "ViewLayer.Depth" (also single-part
channels such as "ViewLayer.Depth.Z"). Exit codes: 0 all required layers present, 1 some missing,
2 not a readable EXR file.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

MAGIC = 20000630
MULTIPART_FLAG = 0x1000
PIXEL_TYPES = {0: "uint", 1: "half", 2: "float"}
COMPRESSION = {0: "NONE", 1: "RLE", 2: "ZIPS", 3: "ZIP", 4: "PIZ", 5: "PXR24", 6: "B44", 7: "B44A",
               8: "DWAA", 9: "DWAB", 10: "HTJ2K256", 11: "HTJ2K32"}


class ExrError(ValueError):
    pass


def _read_exact(stream, count: int) -> bytes:
    data = stream.read(count)
    if len(data) != count:
        raise ExrError("file ends inside the header")
    return data


def _read_string(stream) -> str:
    out = bytearray()
    while (char := _read_exact(stream, 1)) != b"\0":
        out += char
        if len(out) > 255:
            raise ExrError("attribute or channel name is too long")
    return out.decode("utf-8", "replace")


def _parse_channels(data: bytes) -> list[dict]:
    channels, offset = [], 0
    while offset < len(data) and data[offset] != 0:
        end = data.index(b"\0", offset)
        name = data[offset:end].decode("utf-8", "replace")
        pixel_type = struct.unpack_from("<i", data, end + 1)[0]
        channels.append({"name": name, "type": PIXEL_TYPES.get(pixel_type, str(pixel_type))})
        offset = end + 1 + 16  # pixelType, pLinear + 3 reserved, xSampling, ySampling
    return channels


def read_header(path: str | Path) -> list[dict]:
    """Return one dict per part: name, compression, width, height, channels."""
    with open(path, "rb") as stream:
        magic, version = struct.unpack("<ii", _read_exact(stream, 8))
        if magic != MAGIC:
            raise ExrError("not an OpenEXR file")
        multipart = bool(version & MULTIPART_FLAG)
        parts: list[dict] = []
        while True:
            part = {"name": "", "compression": "", "width": 0, "height": 0, "channels": []}
            count = 0
            while name := _read_string(stream):
                _read_string(stream)  # attribute type
                size = struct.unpack("<i", _read_exact(stream, 4))[0]
                if size < 0 or size > 1 << 26:
                    raise ExrError(f"implausible size for attribute {name}")
                value = _read_exact(stream, size)
                count += 1
                if name == "channels":
                    part["channels"] = _parse_channels(value)
                elif name == "compression":
                    part["compression"] = COMPRESSION.get(value[0], f"code {value[0]}")
                elif name == "dataWindow":
                    x0, y0, x1, y1 = struct.unpack("<4i", value)
                    part["width"], part["height"] = x1 - x0 + 1, y1 - y0 + 1
                elif name == "name":
                    part["name"] = value.decode("utf-8", "replace")
            if count == 0:
                break  # the empty header that terminates a multi-part header list
            parts.append(part)
            if not multipart:
                break
    if not parts:
        raise ExrError("no header found")
    return parts


def split_view_layers(names) -> dict[str, tuple[str, str]]:
    """Map each full layer name to (view layer, layer).

    View layer names may contain dots (Blender calls a second one "ViewLayer.001"), so the prefix
    is taken from the "<view layer>.Combined" entries, not from the first dot.
    """
    names = list(names)
    prefixes = sorted((n[:-len(".Combined")] for n in names if n.endswith(".Combined")), key=len, reverse=True)
    result = {}
    for name in names:
        prefix = next((p for p in prefixes if name.startswith(p + ".")), None)
        if prefix is None:
            prefix = name.partition(".")[0] if "." in name else ""
        result[name] = (prefix, name[len(prefix) + 1:] if prefix else name)
    return result


def layer_names(parts: list[dict]) -> set[str]:
    """Layer names present, with and without the view layer prefix."""
    names: set[str] = set()
    for part in parts:
        candidates = {part["name"]} if part["name"] else set()
        candidates |= {c["name"].rpartition(".")[0] for c in part["channels"]}
        names |= set(filter(None, candidates))
    return names | {short for _, short in split_view_layers(names).values()}


def missing_layers(parts: list[dict], required: list[str]) -> list[str]:
    present = layer_names(parts)
    return [name for name in required if name not in present]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="exr_info.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="OpenEXR file to inspect")
    parser.add_argument("--require", default="", help="comma-separated layer names that must be present")
    parser.add_argument("--json", action="store_true", help="print JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        parts = read_header(args.file)
    except (OSError, ExrError, ValueError, struct.error) as error:
        print(f"exr_info: {Path(args.file).name}: {error}", file=sys.stderr)
        return 2
    required = [name.strip() for name in args.require.split(",") if name.strip()]
    missing = missing_layers(parts, required)
    if args.json:
        print(json.dumps({"parts": parts, "missing": missing}, indent=2))
    else:
        first = parts[0]
        print(f"{first['width']}x{first['height']}, {len(parts)} part(s)")
        for part in parts:
            kinds = sorted({c["type"] for c in part["channels"]})
            channels = " ".join(c["name"].rpartition(".")[2] for c in part["channels"])
            label = part["name"] or "(single part)"
            if not part["name"]:
                channels = " ".join(c["name"] for c in part["channels"])
            print(f"  {label:40s} {'/'.join(kinds):6s} {part['compression']:6s} {channels}")
        if missing:
            print("missing layers: " + ", ".join(missing))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
