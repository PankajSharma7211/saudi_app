"""Compose the Folium map from selected layers — Saudi Retail Intelligence."""
from __future__ import annotations
import base64
import math
import folium
from folium.plugins import HeatMap
import pandas as pd

from config import DUBAI_CENTER as MAP_CENTER, DEFAULT_ZOOM, BRAND_STYLES

# ── Tile layers (Esri = always English labels) ────────────────────────────
_BASE_URLS = {
    "Dark":   "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    "Light":  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    "Street": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
}
_LABEL_URLS = {
    "Dark":  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    "Light": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
}

# ── Bubble radius: sqrt scale so area ∝ reviews ───────────────────────────
_MIN_R = 5
_MAX_R = 22
_MAX_REV = 6000


def _bubble_radius(reviews) -> float:
    try:
        r = max(0.0, float(reviews))
    except (TypeError, ValueError):
        r = 0.0
    if r <= 0:
        return 8.0
    return _MIN_R + (_MAX_R - _MIN_R) * min(1.0, math.sqrt(r / _MAX_REV))


def build_map(
    stores: pd.DataFrame,
    selected_brands: list[str],
    boundary_geojson: dict | None,
    viirs_overlay: tuple | None,
    worldpop_overlay: tuple | None,
    poi_df: pd.DataFrame | None,
    layer_opts: dict,
    base_map: str = "Dark",
) -> folium.Map:

    m = folium.Map(location=MAP_CENTER, zoom_start=DEFAULT_ZOOM,
                   tiles=None, control_scale=True)

    folium.TileLayer(tiles=_BASE_URLS.get(base_map, _BASE_URLS["Dark"]),
                     attr="Esri", name=base_map).add_to(m)
    if base_map in _LABEL_URLS:
        folium.TileLayer(tiles=_LABEL_URLS[base_map], attr="Esri",
                         name=f"{base_map} labels", overlay=True, show=True).add_to(m)

    # Boundary
    if layer_opts.get("show_boundary") and boundary_geojson:
        folium.GeoJson(boundary_geojson, name="Riyadh Boundary",
                       style_function=lambda _: {"color": "#00d4ff", "weight": 2,
                                                  "fillOpacity": 0.03, "fillColor": "#00d4ff"}).add_to(m)

    # VIIRS
    if layer_opts.get("show_viirs") and viirs_overlay:
        png_bytes, bounds = viirs_overlay
        b64 = base64.b64encode(png_bytes).decode()
        folium.raster_layers.ImageOverlay(
            image=f"data:image/png;base64,{b64}", bounds=bounds,
            opacity=layer_opts.get("viirs_opacity", 0.7),
            name="VIIRS Nighttime Lights").add_to(m)

    # WorldPop
    if layer_opts.get("show_worldpop") and worldpop_overlay:
        png_bytes, bounds = worldpop_overlay
        b64 = base64.b64encode(png_bytes).decode()
        folium.raster_layers.ImageOverlay(
            image=f"data:image/png;base64,{b64}", bounds=bounds,
            opacity=layer_opts.get("worldpop_opacity", 0.6),
            name="Population Density (WorldPop)").add_to(m)

    # POI heatmap
    if layer_opts.get("show_poi_heatmap") and poi_df is not None and len(poi_df):
        HeatMap(poi_df[["lat", "lon"]].values.tolist(), name="POI Density Heatmap",
                radius=layer_opts.get("poi_radius", 12), blur=18, min_opacity=0.3).add_to(m)

    # Store bubbles — sorted so smallest render first, largest on top
    if not stores.empty and selected_brands:
        fmt_order = {"Express": 0, "Supermarket": 1, "Market": 2, "Hypermarket": 3}
        plot_df = stores[stores["brand"].isin(selected_brands)].copy()
        if "format" in plot_df.columns:
            plot_df["_fo"] = plot_df["format"].map(fmt_order).fillna(1)
            plot_df = plot_df.sort_values("_fo")

        for _, s in plot_df.iterrows():
            brand   = s["brand"]
            color   = BRAND_STYLES.get(brand, {}).get("color", "#757575")
            reviews = s.get("reviews", 0)
            rating  = s.get("rating", "—")
            fmt     = s.get("format", "—")
            popup_html = (
                f"<div style='font-family:Arial,sans-serif;min-width:180px'>"
                f"<div style='background:{color};color:white;padding:4px 8px;"
                f"border-radius:4px 4px 0 0;font-weight:700'>"
                f"{brand} &mdash; {fmt}</div>"
                f"<div style='padding:6px 8px'>"
                f"<b>{s['name']}</b><br>"
                f"<span style='color:#555'>{s.get('area','')}</span><br>"
                f"{s.get('address','')}<br><br>"
                f"&#9733; <b>{rating}</b> &nbsp;&nbsp;"
                f"&#128100; <b>{int(reviews):,}</b> reviews"
                f"</div></div>"
            )
            folium.CircleMarker(
                location=[s["lat"], s["lon"]],
                radius=_bubble_radius(reviews),
                color="white", weight=1.5,
                fill=True, fill_color=color, fill_opacity=0.85,
                tooltip=f"{brand} ({fmt}) · {s['name']} · {int(reviews):,} reviews",
                popup=folium.Popup(popup_html, max_width=280),
            ).add_to(m)

    return m
