"""Saudi Retail Intelligence — Streamlit app (Riyadh focus).

Run with:  streamlit run app.py
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from config import (BRAND_STYLES, POI_CATEGORIES, STORES_CSV, RESTAURANTS_CSV,
                    BOUNDARY_GEOJSON, VIIRS_RASTER, WORLDPOP_RASTER)
from src.loaders import load_stores, load_boundary, load_viirs_raster, load_worldpop_raster, _mtime
from src.osm_fetcher import fetch_pois
from src.raster_ops import raster_to_png_overlay
from src.map_builder import build_map
from src.analytics import nearest_competitor, catchment_stats, coverage_gap_score


st.set_page_config(page_title="Saudi Retail Intelligence", layout="wide")
st.title("Saudi Retail Intelligence — Riyadh")
st.caption("Store locations · Nighttime lights (VIIRS) · Population proxy (POI density + WorldPop)")

# ─────────────────────────── Sidebar ────────────────────────────
with st.sidebar:
    st.header("Layers")

    base_map = st.selectbox("Base map", ["Dark", "Light", "Street"], index=0)
    show_boundary = st.checkbox("Riyadh boundary", value=True)

    # ── Stores ──
    st.subheader("Stores")
    stores_df = load_stores(mtime=_mtime(STORES_CSV))
    available_brands = (
        sorted(stores_df["brand"].unique()) if not stores_df.empty
        else list(BRAND_STYLES.keys())
    )
    selected_brands = st.multiselect("Brands", available_brands, default=available_brands)

    if not stores_df.empty and "format" in stores_df.columns:
        available_formats = sorted(stores_df["format"].dropna().unique())
        selected_formats = st.multiselect("Store formats", available_formats, default=available_formats)
    else:
        selected_formats = []

    with st.expander("Upload / edit stores.csv"):
        st.caption(f"File: `{STORES_CSV}`")
        uploaded = st.file_uploader("Upload replacement", type=["csv"])
        if uploaded:
            new_df = pd.read_csv(uploaded)
            new_df.to_csv(STORES_CSV, index=False)
            st.cache_data.clear()
            st.success("Uploaded. Reload the page.")

    st.markdown(
        " &nbsp; ".join(
            f'<span style="color:{v["color"]}">&#9679;</span> **{k}**'
            for k, v in BRAND_STYLES.items()
        ),
        unsafe_allow_html=True,
    )
    st.caption("Dot size = Google review count (proxy for store footfall)")

    # ── VIIRS ──
    st.subheader("VIIRS nighttime lights")
    show_viirs = st.checkbox("Show VIIRS", value=True)
    viirs_opacity = st.slider("VIIRS opacity", 0.0, 1.0, 0.7, 0.05)

    # ── Population ──
    st.subheader("Population density")
    show_worldpop = st.checkbox("Show WorldPop raster", value=False)
    worldpop_opacity = st.slider("WorldPop opacity", 0.0, 1.0, 0.6, 0.05)

    show_poi_heatmap = st.checkbox("Show POI heatmap", value=True)
    poi_types = st.multiselect("POI categories", list(POI_CATEGORIES.keys()),
                                default=["Restaurants", "Cafes"])
    poi_radius = st.slider("Heatmap radius", 5, 30, 12)

    # ── Restaurants ──
    st.subheader("Restaurants")
    show_restaurants = st.checkbox("Show restaurant markers", value=False)
    if show_restaurants:
        st.caption("Run `python notebooks/data_prep.py --restaurants` to populate.")

    st.divider()

    # ── Analytics ──
    st.subheader("Analytics")
    run_analytics = st.checkbox("Compute store analytics", value=False)
    catchment_radius = st.slider("Catchment radius (m)", 500, 5000, 1500, 100)

# ─────────────────────── Data preparation ───────────────────────
boundary     = load_boundary(mtime=_mtime(BOUNDARY_GEOJSON))
viirs_raw    = load_viirs_raster(mtime=_mtime(VIIRS_RASTER))
worldpop_raw = load_worldpop_raster(mtime=_mtime(WORLDPOP_RASTER))

viirs_overlay    = raster_to_png_overlay(viirs_raw,    cmap_name="inferno") if viirs_raw    else None
worldpop_overlay = raster_to_png_overlay(worldpop_raw, cmap_name="viridis") if worldpop_raw else None

if not stores_df.empty and selected_formats and "format" in stores_df.columns:
    filtered_stores = stores_df[
        stores_df["brand"].isin(selected_brands) &
        stores_df["format"].isin(selected_formats)
    ]
else:
    filtered_stores = stores_df[stores_df["brand"].isin(selected_brands)] if not stores_df.empty else stores_df

need_pois = (show_poi_heatmap or run_analytics) and bool(poi_types)
poi_df = pd.DataFrame()
if need_pois:
    frames = [fetch_pois(cat, POI_CATEGORIES[cat]) for cat in poi_types]
    poi_df = pd.concat([f for f in frames if not f.empty], ignore_index=True) if frames else pd.DataFrame()

restaurants_df = pd.DataFrame()
if show_restaurants and RESTAURANTS_CSV.exists():
    try:
        restaurants_df = pd.read_csv(RESTAURANTS_CSV).dropna(subset=["lat", "lon"])
    except Exception:
        pass

# ──────────────────────── Main layout ───────────────────────────
col_map, col_side = st.columns([3, 1])

with col_map:
    layer_opts = {
        "show_boundary": show_boundary, "show_viirs": show_viirs,
        "show_worldpop": show_worldpop, "show_poi_heatmap": show_poi_heatmap,
        "viirs_opacity": viirs_opacity, "worldpop_opacity": worldpop_opacity,
        "poi_radius": poi_radius,
    }
    combined_poi = poi_df
    if show_restaurants and not restaurants_df.empty:
        rest_subset = restaurants_df[["lat", "lon"]].copy()
        rest_subset["name"]     = restaurants_df.get("name", "")
        rest_subset["category"] = "Restaurants (cached)"
        rest_subset["cuisine"]  = restaurants_df.get("types", "")
        rest_subset["rating"]   = restaurants_df.get("rating", "")
        combined_poi = pd.concat([poi_df, rest_subset], ignore_index=True)

    fmap = build_map(
        stores=filtered_stores, selected_brands=selected_brands,
        boundary_geojson=boundary, viirs_overlay=viirs_overlay,
        worldpop_overlay=worldpop_overlay,
        poi_df=combined_poi if not combined_poi.empty else None,
        layer_opts=layer_opts, base_map=base_map,
    )
    st_folium(fmap, height=720, use_container_width=True, returned_objects=[])

with col_side:
    st.subheader("Store counts")
    if not filtered_stores.empty:
        st.dataframe(filtered_stores["brand"].value_counts().rename("Stores"))
        if "format" in filtered_stores.columns:
            st.caption("By format")
            fmt_counts = (filtered_stores.groupby(["brand", "format"])
                          .size().reset_index(name="count")
                          .sort_values(["brand", "count"], ascending=[True, False]))
            st.dataframe(fmt_counts, use_container_width=True, hide_index=True)
    else:
        st.info("No stores loaded.")

    if not poi_df.empty:
        st.subheader("POIs loaded")
        st.dataframe(poi_df["category"].value_counts().rename("Count"))

    if not restaurants_df.empty and show_restaurants:
        st.subheader("Restaurants")
        st.metric("Total", len(restaurants_df))

    st.divider()
    st.caption("Data status")
    if boundary:
        st.success("Boundary loaded")
    else:
        st.warning("Boundary missing — run `python notebooks/data_prep.py --demo`")
    if viirs_raw:
        st.success("VIIRS loaded")
    else:
        st.info("VIIRS missing — run `python notebooks/data_prep.py --demo`")
    if worldpop_raw:
        st.success("WorldPop loaded")
    elif show_worldpop:
        st.warning("WorldPop missing — run `python notebooks/data_prep.py --worldpop`")
    if show_restaurants and not RESTAURANTS_CSV.exists():
        st.warning("No restaurants CSV — run `python notebooks/data_prep.py --restaurants`")

# ─────────────────────── Analytics panel ────────────────────────
if run_analytics and not filtered_stores.empty:
    st.divider()
    st.header("Analytics")
    tab1, tab2, tab3 = st.tabs(["Catchment", "Competitor proximity", "Coverage gaps"])

    with tab1:
        st.caption(f"POI count within {catchment_radius} m of each store.")
        result = catchment_stats(filtered_stores, poi_df, radius_m=catchment_radius)
        cols = [c for c in ["brand", "format", "name", "area", "poi_count"] if c in result.columns]
        st.dataframe(result[cols].sort_values("poi_count", ascending=False), use_container_width=True)

    with tab2:
        result = nearest_competitor(filtered_stores)
        result["nearest_competitor_km"] = (result["nearest_competitor_m"] / 1000).round(2)
        cols = [c for c in ["brand", "format", "name", "area", "nearest_competitor_km"] if c in result.columns]
        st.dataframe(result[cols].sort_values("nearest_competitor_km"), use_container_width=True)

    with tab3:
        st.caption("POIs far from any store — potential expansion areas.")
        gaps = coverage_gap_score(poi_df, filtered_stores, min_distance_m=2000)
        if gaps.empty:
            st.info("No significant gaps found (or no POI data loaded).")
        else:
            st.dataframe(gaps.head(50)[["name", "category", "lat", "lon", "dist_to_nearest_store_m"]],
                         use_container_width=True)
