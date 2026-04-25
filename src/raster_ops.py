"""Raster processing: convert GeoTIFFs to PNG overlays for Folium.

VIIRS nighttime radiance has a long-tailed distribution — a few bright pixels
(highways, airports) dominate unless we log-transform. WorldPop is similar.
"""
from __future__ import annotations
import io
import numpy as np
import matplotlib.cm as cm
from PIL import Image


def raster_to_png_overlay(raster_dict: dict, cmap_name: str = "inferno",
                          log_scale: bool = True, alpha: float = 0.7) -> tuple | None:
    """Convert a raster dict to (png_bytes, bounds_for_folium).

    Folium ImageOverlay wants bounds as [[south, west], [north, east]].
    """
    if raster_dict is None:
        return None

    arr = raster_dict["array"].astype("float32")
    bounds = raster_dict["bounds"]

    # Replace nodata / negatives with 0
    arr = np.where(np.isfinite(arr) & (arr > 0), arr, 0)

    if log_scale:
        arr = np.log1p(arr)

    # Normalize 0..1 with a high percentile clip to suppress outliers
    if arr.max() > 0:
        p99 = np.percentile(arr[arr > 0], 99) if (arr > 0).any() else arr.max()
        arr = np.clip(arr / p99, 0, 1) if p99 > 0 else arr

    try:
        cmap = cm.get_cmap(cmap_name)  # matplotlib <3.9
    except AttributeError:
        import matplotlib
        cmap = matplotlib.colormaps[cmap_name]  # matplotlib ≥3.9
    rgba = (cmap(arr) * 255).astype("uint8")
    # Make zero cells transparent, scale alpha elsewhere
    rgba[..., 3] = (arr * 255 * alpha).astype("uint8")

    img = Image.fromarray(rgba, mode="RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    folium_bounds = [[bounds.bottom, bounds.left], [bounds.top, bounds.right]]
    return buf.getvalue(), folium_bounds
