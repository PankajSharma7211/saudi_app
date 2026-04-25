"""Fetch POIs from OpenStreetMap via the Overpass API.
Results cached to CSV; multiple fallback endpoints; stale CSV used if all fail.
"""
from __future__ import annotations
import time
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

from config import OVERPASS_URLS, DUBAI_BBOX as BBOX, OSM_CACHE_HOURS, poi_csv_path


def _build_query(osm_filter: dict, bbox: tuple) -> str:
    minx, miny, maxx, maxy = bbox
    s, w, n, e = miny, minx, maxy, maxx
    tag_str = "".join(f'["{k}"="{v}"]' for k, v in osm_filter.items())
    return (
        f"[out:json][timeout:90][maxsize:67108864];\n"
        f"(\n"
        f"  node{tag_str}({s},{w},{n},{e});\n"
        f"  way{tag_str}({s},{w},{n},{e});\n"
        f");\n"
        f"out center tags;"
    )


def _parse_elements(data: dict, category_name: str) -> pd.DataFrame:
    rows = []
    for el in data.get("elements", []):
        if el["type"] == "node":
            lat, lon = el.get("lat"), el.get("lon")
        else:
            center = el.get("center", {})
            lat, lon = center.get("lat"), center.get("lon")
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        rows.append({"lat": lat, "lon": lon, "name": tags.get("name", ""),
                     "category": category_name, "cuisine": tags.get("cuisine", ""),
                     "rating": tags.get("stars", "")})
    return pd.DataFrame(rows) if rows else pd.DataFrame(
        columns=["lat", "lon", "name", "category", "cuisine", "rating"])


def _csv_is_fresh(path: Path) -> bool:
    if not path.exists():
        return False
    return (time.time() - path.stat().st_mtime) / 3600 < OSM_CACHE_HOURS


@st.cache_data(ttl=OSM_CACHE_HOURS * 3600, show_spinner=False)
def fetch_pois(category_name: str, osm_filter: dict) -> pd.DataFrame:
    csv = poi_csv_path(category_name)
    if _csv_is_fresh(csv):
        return pd.read_csv(csv)
    query = _build_query(osm_filter, BBOX)
    last_err = None
    for url in OVERPASS_URLS:
        try:
            r = requests.post(url, data={"data": query}, timeout=100)
            r.raise_for_status()
            df = _parse_elements(r.json(), category_name)
            if not df.empty:
                df.to_csv(csv, index=False)
            return df
        except Exception as exc:
            last_err = exc
            continue
    if csv.exists():
        st.warning(f"Overpass unreachable. Using cached data for **{category_name}**.")
        return pd.read_csv(csv)
    st.error(f"Could not fetch **{category_name}**: {last_err}")
    return pd.DataFrame(columns=["lat", "lon", "name", "category", "cuisine", "rating"])
