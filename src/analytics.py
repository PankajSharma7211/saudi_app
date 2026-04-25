"""Retail analytics on top of the geodata.

Three functions worth caring about:
- catchment_stats: POI count & mean VIIRS within radius of each store
- nearest_competitor: distance from each store to nearest store of other brands
- coverage_gaps: H3 hexes with high activity but no nearby store
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from shapely.geometry import Point
import geopandas as gpd


def _to_gdf(df: pd.DataFrame) -> gpd.GeoDataFrame:
    geom = [Point(xy) for xy in zip(df["lon"], df["lat"])]
    # UTM zone 40N covers Dubai — use it for accurate meter distances
    return gpd.GeoDataFrame(df.copy(), geometry=geom, crs="EPSG:4326").to_crs(32640)


def nearest_competitor(stores: pd.DataFrame) -> pd.DataFrame:
    """For each store, distance (meters) to nearest store of a different brand."""
    if stores.empty:
        return stores
    gdf = _to_gdf(stores)
    results = []
    for idx, row in gdf.iterrows():
        others = gdf[gdf["brand"] != row["brand"]]
        if others.empty:
            results.append(np.nan)
            continue
        dists = others.geometry.distance(row.geometry)
        results.append(dists.min())
    out = stores.copy()
    out["nearest_competitor_m"] = results
    return out


def catchment_stats(stores: pd.DataFrame, poi_df: pd.DataFrame,
                     radius_m: int = 1500) -> pd.DataFrame:
    """POI count within radius_m of each store."""
    if stores.empty:
        return stores
    stores_gdf = _to_gdf(stores)
    if poi_df is None or poi_df.empty:
        stores_gdf["poi_count"] = 0
        return pd.DataFrame(stores_gdf.drop(columns="geometry"))

    poi_gdf = _to_gdf(poi_df[["lat", "lon"]])
    counts = []
    for _, s in stores_gdf.iterrows():
        buf = s.geometry.buffer(radius_m)
        counts.append(poi_gdf.within(buf).sum())
    stores_gdf["poi_count"] = counts
    return pd.DataFrame(stores_gdf.drop(columns="geometry"))


def coverage_gap_score(poi_df: pd.DataFrame, stores: pd.DataFrame,
                       min_distance_m: int = 2000) -> pd.DataFrame:
    """Find POI clusters that are far from any existing store.

    Simple heuristic: for each POI, distance to nearest store of ANY brand.
    POIs with large distances are in under-served areas.
    """
    if poi_df is None or poi_df.empty or stores.empty:
        return pd.DataFrame()

    poi_gdf = _to_gdf(poi_df)
    stores_gdf = _to_gdf(stores)

    # Distance from each POI to nearest store
    nearest = poi_gdf.geometry.apply(
        lambda g: stores_gdf.geometry.distance(g).min()
    )
    result = poi_df.copy()
    result["dist_to_nearest_store_m"] = nearest.values
    result = result[result["dist_to_nearest_store_m"] >= min_distance_m]
    return result.sort_values("dist_to_nearest_store_m", ascending=False)
