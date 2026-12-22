"""Read multilayer EXR pixels with OpenImageIO, which Blender 5 bundles in its Python."""
from __future__ import annotations

import numpy as np

from exr_info import split_view_layers


def read_view_layers(path: str) -> dict[str, dict]:
    """Return {view layer: {layer: (H, W, C) float32 array}} with channels in R,G,B,A order."""
    try:
        import OpenImageIO as oiio
    except ImportError as error:
        raise RuntimeError("OpenImageIO is not available; run this script with Blender's Python") from error
    stream = oiio.ImageInput.open(str(path))
    if stream is None:
        raise RuntimeError(f"cannot open {path}: {oiio.geterror()}")
    flat: dict = {}
    index = 0
    order = {"R": 0, "G": 1, "B": 2, "A": 3, "X": 0, "Y": 1, "Z": 2, "W": 3, "U": 0, "V": 1}
    try:
        while stream.seek_subimage(index, 0):
            spec = stream.spec()
            data = np.asarray(stream.read_image(index, 0, 0, spec.nchannels, "float"))
            grouped: dict = {}
            for column, channel in enumerate(spec.channelnames):
                layer, _, component = str(channel).rpartition(".")
                grouped.setdefault(layer, []).append((order.get(component.upper(), 9), column))
            for layer, columns in grouped.items():
                flat[layer] = data[..., [column for _, column in sorted(columns)]]
            index += 1
    finally:
        stream.close()
    views: dict[str, dict] = {}
    for full, (view, name) in split_view_layers(flat).items():
        views.setdefault(view, {})[name] = flat[full]
    if len(views) > 1:
        views.pop("Composite", None)  # the compositor's result, not a view layer
    return views


def read_layers(path: str, view_layer: str | None = None) -> dict:
    """Layers of one view layer. The name is needed only when the file holds several."""
    views = read_view_layers(path)
    if view_layer is None and len(views) == 1:
        return next(iter(views.values()))
    if view_layer not in views:
        raise RuntimeError(f"choose one view layer of: {', '.join(sorted(views))}")
    return views[view_layer]
