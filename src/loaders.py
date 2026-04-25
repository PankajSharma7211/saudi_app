"""Data loaders with Streamlit caching.
Cache keys include file mtime so cache auto-busts on file change.
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
import streamlit as st

from config import STORES_CSV, BOUNDARY_GEOJSON, VIIRS_RASTER, WORLDPOP_RASTER


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return 0.0


@st.cache_data(show_spinner=False)
def load_stores(mtime: float = 0.0) -> pd.DataFrame:
    if not STORES_CSV.exists():
        return pd.DataFrame(columns=["brand", "name", "lat", "lon", "address", "area", "format", "reviews", "rating"])
    df = pd.read_csv(STORES_CSV)
    required = {"brand", "name", "lat", "lon"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"stores.csv missing columns: {missing}")
    df = df.dropna(subset=["lat", "lon"])
    for col in ("reviews", "rating"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


@st.cache_data(show_spinner=False)
def load_boundary(mtime: float = 0.0) -> dict | None:
    if not BOUNDARY_GEOJSON.exists():
        return None
    with open(BOUNDARY_GEOJSON) as f:
        return json.load(f)


@st.cache_resource(show_spinner=False)
def load_viirs_raster(mtime: float = 0.0):
    if not VIIRS_RASTER.exists():
        return None
    import rasterio
    with rasterio.open(VIIRS_RASTER) as src:
        return {"array": src.read(1), "transform": src.transform,
                "bounds": src.bounds, "crs": src.crs}


@st.cache_resource(show_spinner=False)
def load_worldpop_raster(mtime: float = 0.0):
    if not WORLDPOP_RASTER.exists():
        return None
    import rasterio
    with rasterio.open(WORLDPOP_RASTER) as src:
        return {"array": src.read(1), "transform": src.transform,
                "bounds": src.bounds, "crs": src.crs}
