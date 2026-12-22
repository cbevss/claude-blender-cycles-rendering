"""Image error metrics and pass recombination on NumPy arrays of scene-linear RGB (H, W, 3)."""
from __future__ import annotations

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])  # Rec.709 weights, matching Blender's default working space


def _pair(image, reference):
    a, b = np.asarray(image, dtype=np.float64), np.asarray(reference, dtype=np.float64)
    if a.shape != b.shape or a.ndim != 3 or a.shape[2] != 3:
        raise ValueError("image and reference must both be (H, W, 3) and the same size")
    return a, b


def rel_rmse(image, reference, epsilon: float = 0.01, trim: float = 0.001) -> float:
    """Root mean of squared error divided by (reference^2 + epsilon).

    Relative error weighs noise in shadows as heavily as noise in highlights, closer to what is
    seen than plain RMSE, which a few bright pixels dominate. The worst `trim` fraction of pixels
    is discarded: one tiny lamp reflection in a low-sample render can otherwise be larger than
    the error of the rest of the frame. Count those pixels with outlier_pixels instead.
    """
    a, b = _pair(image, reference)
    per_pixel = np.sort(np.mean((a - b) ** 2 / (b ** 2 + epsilon), axis=2), axis=None)
    keep = per_pixel.size - int(per_pixel.size * trim)
    return float(np.sqrt(np.mean(per_pixel[:keep])))


def outlier_pixels(image, reference, factor: float = 4.0, floor: float = 0.1) -> int:
    """Pixels brighter than factor x (reference + floor) in luminance: fireflies."""
    a, b = _pair(image, reference)
    return int(np.count_nonzero(a @ LUMA > factor * (b @ LUMA + floor)))


def srgb_encode(linear) -> np.ndarray:
    x = np.clip(np.asarray(linear, dtype=np.float64), 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def psnr_srgb(image, reference) -> float:
    """PSNR in dB after clipping to 0-1 and sRGB encoding. Not the AgX view; a fixed yardstick."""
    a, b = _pair(image, reference)
    mse = float(np.mean((srgb_encode(a) - srgb_encode(b)) ** 2))
    return float("inf") if mse == 0 else float(-10 * np.log10(mse))


def mean_luminance(image) -> float:
    return float(np.mean(np.asarray(image, dtype=np.float64) @ LUMA))


def energy_ratio(image, reference) -> float:
    """Mean luminance relative to the reference. Below 1 means light was lost."""
    a, b = _pair(image, reference)
    base = mean_luminance(b)
    if base <= 0:
        raise ValueError("reference is black")
    return mean_luminance(a) / base


def rebuild_beauty(passes: dict) -> np.ndarray:
    """Recombine Cycles light passes: colour x (direct + indirect) per lobe, plus the rest.

    Keys are Blender 5 layer names. Missing volume, emission and environment passes count as
    zero; a diffuse, glossy or transmission lobe must be complete or absent.
    """
    total = None
    for lobe in ("Diffuse", "Glossy", "Transmission"):
        names = [f"{lobe} {kind}" for kind in ("Color", "Direct", "Indirect")]
        present = [n for n in names if n in passes]
        if not present:
            continue
        if len(present) != 3:
            raise ValueError(f"{lobe} needs Color, Direct and Indirect; found {present}")
        term = passes[names[0]] * (passes[names[1]] + passes[names[2]])
        total = term if total is None else total + term
    for name in ("Volume Direct", "Volume Indirect", "Emission", "Environment"):
        if name in passes:
            total = passes[name].copy() if total is None else total + passes[name]
    if total is None:
        raise ValueError("no light passes to combine")
    return total


def difference_stats(image, target) -> dict:
    """Absolute error statistics, relative to the mean of the target."""
    a, b = _pair(image, target)
    scale = max(float(np.mean(np.abs(b))), 1e-9)
    difference = np.abs(a - b)
    return {"mean_abs": float(difference.mean()), "max_abs": float(difference.max()),
            "mean_abs_relative": float(difference.mean()) / scale}
