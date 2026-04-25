"""One-time data preparation for the Saudi Retail Intelligence app (Riyadh).

Usage (run from project root: C:/Users/Pankaj/Desktop/saudi_app):
    python notebooks/data_prep.py --demo          # boundary + synthetic VIIRS
    python notebooks/data_prep.py --worldpop      # download + clip WorldPop (SAU)
    python notebooks/data_prep.py --restaurants   # restaurants CSV (OSM or Google)
    python notebooks/data_prep.py --pois          # pre-cache all POI categories
    python notebooks/data_prep.py --enrich-stores # enrich stores.csv via Google Places
    python notebooks/data_prep.py --all           # full pipeline
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import (
    RIYADH_BBOX, DATA_DIR, BOUNDARY_GEOJSON, VIIRS_RASTER, WORLDPOP_RASTER,
    STORES_CSV, RESTAURANTS_CSV, OVERPASS_URLS, GOOGLE_PLACES_API_KEY,
    poi_csv_path, POI_CATEGORIES,
)

BBOX = RIYADH_BBOX
DATA_DIR.mkdir(exist_ok=True)


# ─────────────────────────── 1. Riyadh boundary ──────────────────────────────

def fetch_boundary() -> None:
    print("Fetching Riyadh boundary from Nominatim...")
    params = {"q": "Riyadh, Saudi Arabia", "format": "json",
              "polygon_geojson": 1, "limit": 1}
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", params=params,
                         headers={"User-Agent": "saudi-retail-app/1.0"}, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        print(f"  Failed: {exc}. Skipping boundary.")
        return
    if not data:
        print("  No results. Skipping.")
        return
    fc = {"type": "FeatureCollection",
          "features": [{"type": "Feature", "properties": {"name": "Riyadh"},
                        "geometry": data[0]["geojson"]}]}
    BOUNDARY_GEOJSON.write_text(json.dumps(fc))
    print(f"  Saved -> {BOUNDARY_GEOJSON}")


# ─────────────────────────── 2. VIIRS ────────────────────────────────────────

def clip_raster_to_bbox(src_path: Path, dst_path: Path, bbox: tuple) -> None:
    import rasterio
    from rasterio.windows import from_bounds
    with rasterio.open(src_path) as src:
        window = from_bounds(*bbox, transform=src.transform)
        data = src.read(1, window=window)
        transform = src.window_transform(window)
        profile = src.profile.copy()
        profile.update(height=data.shape[0], width=data.shape[1], transform=transform)
        with rasterio.open(dst_path, "w", **profile) as dst:
            dst.write(data, 1)
    print(f"  Clipped -> {dst_path}  ({data.shape[1]}x{data.shape[0]} px)")


# Riyadh known bright spots for synthetic VIIRS
_BRIGHT_SPOTS = [
    # King Fahd Road / Olaya — main commercial spine
    (24.6936, 46.6785, 1.0,  0.06),
    (24.7200, 46.6700, 0.90, 0.05),
    (24.7500, 46.6680, 0.85, 0.05),
    (24.7800, 46.6600, 0.75, 0.05),
    # Tahlia Street / Al Sulimaniyah
    (24.7021, 46.6705, 0.85, 0.04),
    # King Khalid International Airport
    (24.9576, 46.6988, 0.95, 0.08),
    # Al Batha / Old downtown
    (24.6311, 46.7148, 0.85, 0.05),
    # Al Malaz district
    (24.6916, 46.7413, 0.75, 0.04),
    # Eastern Ring Road / Industrial
    (24.6200, 46.7900, 0.70, 0.06),
    # Al Rawdah / Al Salam
    (24.7118, 46.7215, 0.65, 0.04),
    # Al Muruj / Al Nakheel northern
    (24.7500, 46.6700, 0.70, 0.04),
    # Al Yasmin / Al Narjis (north Riyadh)
    (24.8100, 46.6600, 0.60, 0.05),
    # Hittin / Al Aqiq (northwest)
    (24.7800, 46.6200, 0.55, 0.04),
    # Al Diriyah
    (24.7321, 46.5712, 0.50, 0.04),
    # Southern industrial area
    (24.5800, 46.7500, 0.65, 0.06),
    # Al Shifa / southern residential
    (24.6015, 46.7238, 0.55, 0.04),
    # Ishbiliyah / eastern residential
    (24.7100, 46.7800, 0.55, 0.04),
    # King Salman Road corridor
    (24.7200, 46.6300, 0.65, 0.05),
    # Al Qirawan / northern suburbs
    (24.8300, 46.6700, 0.50, 0.05),
    # King Saud University area
    (24.7100, 46.6200, 0.45, 0.04),
    # Al Uraija / southwest
    (24.6500, 46.6800, 0.55, 0.04),
    # Al Hamra / central east
    (24.6700, 46.7000, 0.60, 0.04),
]


def generate_synthetic_viirs(resolution_deg: float = 0.003) -> None:
    import rasterio
    from rasterio.transform import from_bounds
    minx, miny, maxx, maxy = BBOX
    cols = int((maxx - minx) / resolution_deg)
    rows = int((maxy - miny) / resolution_deg)
    lons = np.linspace(minx, maxx, cols)
    lats = np.linspace(maxy, miny, rows)
    LON, LAT = np.meshgrid(lons, lats)
    data = np.zeros((rows, cols), dtype="float32")
    for lat, lon, intensity, sigma in _BRIGHT_SPOTS:
        data += intensity * np.exp(-(((LAT - lat) ** 2 + (LON - lon) ** 2) / (2 * sigma ** 2)))
    data = (data / data.max() * 480).astype("float32")
    transform = from_bounds(minx, miny, maxx, maxy, cols, rows)
    profile = {"driver": "GTiff", "dtype": "float32", "width": cols, "height": rows,
               "count": 1, "crs": "EPSG:4326", "transform": transform, "nodata": -9999}
    with rasterio.open(VIIRS_RASTER, "w", **profile) as dst:
        dst.write(data, 1)
    print(f"  Synthetic VIIRS saved -> {VIIRS_RASTER}  ({cols}x{rows} px)")
    print("  NOTE: demo data. Replace with real VNL V2 from eogdata.mines.edu.")


def prepare_viirs() -> None:
    candidates = (list(DATA_DIR.glob("VNL*.tif")) +
                  list(DATA_DIR.glob("VNL_v2*.tif")))
    if not candidates:
        print("  No real VIIRS raster found — generating synthetic demo.")
        generate_synthetic_viirs()
        return
    print(f"Clipping real VIIRS: {candidates[0].name}")
    clip_raster_to_bbox(candidates[0], VIIRS_RASTER, BBOX)


# ─────────────────────────── 3. WorldPop (Saudi Arabia) ──────────────────────

def prepare_worldpop() -> None:
    sau_file = DATA_DIR / "sau_pd_2020_1km.tif"
    if not sau_file.exists():
        url = ("https://data.worldpop.org/GIS/Population_Density/"
               "Global_2000_2020_1km/2020/SAU/sau_pd_2020_1km.tif")
        print(f"Downloading WorldPop Saudi Arabia (~15 MB)...")
        try:
            r = requests.get(url, timeout=300, stream=True)
            r.raise_for_status()
            downloaded = 0
            with open(sau_file, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 17):
                    f.write(chunk)
                    downloaded += len(chunk)
            print(f"  Downloaded {downloaded / 1e6:.1f} MB")
        except Exception as exc:
            print(f"  WorldPop download failed: {exc}")
            return
    print("Clipping WorldPop to Riyadh bbox...")
    clip_raster_to_bbox(sau_file, WORLDPOP_RASTER, BBOX)


# ─────────────────────── 4. Google Places helpers ────────────────────────────

_PLACES_NEARBY_URL = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
_PLACES_TEXT_URL   = "https://maps.googleapis.com/maps/api/place/textsearch/json"


def _places_nearby(lat, lon, radius_m, place_type, keyword=""):
    if not GOOGLE_PLACES_API_KEY:
        return []
    params = {"location": f"{lat},{lon}", "radius": radius_m,
              "type": place_type, "key": GOOGLE_PLACES_API_KEY}
    if keyword:
        params["keyword"] = keyword
    results, page_token = [], None
    for _ in range(3):
        if page_token:
            params["pagetoken"] = page_token
            time.sleep(2)
        r = requests.get(_PLACES_NEARBY_URL, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        results.extend(data.get("results", []))
        page_token = data.get("next_page_token")
        if not page_token:
            break
    return results


def _places_text_search(query):
    if not GOOGLE_PLACES_API_KEY:
        return []
    params = {"query": query, "key": GOOGLE_PLACES_API_KEY}
    results, page_token = [], None
    for _ in range(3):
        if page_token:
            params["pagetoken"] = page_token
            time.sleep(2)
        r = requests.get(_PLACES_TEXT_URL, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        results.extend(data.get("results", []))
        page_token = data.get("next_page_token")
        if not page_token:
            break
    return results


# ─────────────────────── 5. Enrich stores ────────────────────────────────────

def enrich_stores_google() -> None:
    if not GOOGLE_PLACES_API_KEY:
        print("  No GOOGLE_PLACES_API_KEY set. Skipping.")
        return
    import pandas as pd
    df = pd.read_csv(STORES_CSV)
    print(f"Enriching {len(df)} stores with Google Places...")
    for idx, row in df.iterrows():
        query = f"{row['name']} Riyadh Saudi Arabia"
        try:
            results = _places_text_search(query)
        except Exception as exc:
            print(f"  [{idx}] {row['name']}: {exc}")
            continue
        if not results:
            print(f"  [{idx}] {row['name']}: no results")
            continue
        best = results[0]
        loc = best.get("geometry", {}).get("location", {})
        df.at[idx, "reviews"] = best.get("user_ratings_total", row.get("reviews", 0))
        df.at[idx, "rating"]  = best.get("rating", row.get("rating", 0))
        if loc.get("lat") and loc.get("lng"):
            df.at[idx, "lat"] = round(loc["lat"], 6)
            df.at[idx, "lon"] = round(loc["lng"], 6)
        print(f"  [{idx}] {row['name']}: {df.at[idx,'reviews']} reviews")
        time.sleep(0.15)
    df.to_csv(STORES_CSV, index=False)
    print(f"  Updated -> {STORES_CSV}")


# ─────────────────────── 6. Restaurants ──────────────────────────────────────

# 13 search centres covering Riyadh (3x3 grid + dense-area extras)
_RIYADH_SEARCH_CENTRES = [
    (24.58, 46.60), (24.58, 46.70), (24.58, 46.80),
    (24.68, 46.60), (24.68, 46.70), (24.68, 46.80),
    (24.78, 46.60), (24.78, 46.70), (24.78, 46.80),
    (24.70, 46.67),  # Olaya / King Fahd Road
    (24.63, 46.71),  # Al Batha / old city
    (24.75, 46.65),  # King Fahd District
    (24.81, 46.67),  # North Riyadh
]


def fetch_restaurants_google() -> None:
    if not GOOGLE_PLACES_API_KEY:
        print("  No Google API key — use --restaurants for OSM fallback.")
        return
    import pandas as pd
    seen_ids: set[str] = set()
    rows = []
    for i, (lat, lon) in enumerate(_RIYADH_SEARCH_CENTRES, 1):
        print(f"  Searching centre {i}/{len(_RIYADH_SEARCH_CENTRES)}: ({lat}, {lon})...")
        try:
            results = _places_nearby(lat, lon, radius_m=8000, place_type="restaurant")
        except Exception as exc:
            print(f"    Failed: {exc}")
            continue
        for place in results:
            pid = place.get("place_id", "")
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            loc = place.get("geometry", {}).get("location", {})
            rows.append({
                "place_id": pid, "name": place.get("name", ""),
                "lat": loc.get("lat"), "lon": loc.get("lng"),
                "address": place.get("vicinity", ""),
                "rating": place.get("rating", ""),
                "reviews": place.get("user_ratings_total", 0),
                "price_level": place.get("price_level", ""),
                "types": "|".join(place.get("types", [])),
                "source": "google",
            })
        time.sleep(0.3)
    pd.DataFrame(rows).to_csv(RESTAURANTS_CSV, index=False)
    print(f"  {len(rows)} unique restaurants saved -> {RESTAURANTS_CSV}")


def fetch_restaurants_osm() -> None:
    import pandas as pd
    minx, miny, maxx, maxy = BBOX
    s, w, n, e = miny, minx, maxy, maxx
    query = (
        f"[out:json][timeout:90][maxsize:67108864];\n"
        f"(\n"
        f"  node[\"amenity\"~\"restaurant|cafe|fast_food\"]({s},{w},{n},{e});\n"
        f"  way[\"amenity\"~\"restaurant|cafe|fast_food\"]({s},{w},{n},{e});\n"
        f");\n"
        f"out center tags;"
    )
    print("Fetching restaurants from Overpass (~60s)...")
    last_err = None
    for url in OVERPASS_URLS:
        try:
            r = requests.post(url, data={"data": query}, timeout=120)
            r.raise_for_status()
            rows = []
            for el in r.json().get("elements", []):
                if el["type"] == "node":
                    lat, lon = el.get("lat"), el.get("lon")
                else:
                    c = el.get("center", {})
                    lat, lon = c.get("lat"), c.get("lon")
                if lat is None:
                    continue
                tags = el.get("tags", {})
                rows.append({
                    "place_id": f"osm-{el['id']}", "name": tags.get("name", ""),
                    "lat": lat, "lon": lon,
                    "address": tags.get("addr:street", ""),
                    "rating": tags.get("stars", ""), "reviews": 0,
                    "price_level": "",
                    "types": tags.get("amenity", "restaurant"),
                    "source": "osm", "cuisine": tags.get("cuisine", ""),
                })
            pd.DataFrame(rows).to_csv(RESTAURANTS_CSV, index=False)
            print(f"  {len(rows)} restaurants saved -> {RESTAURANTS_CSV}")
            return
        except Exception as exc:
            last_err = exc
            print(f"  Endpoint {url} failed: {exc}")
    print(f"  All endpoints failed: {last_err}")


# ─────────────────────── 7. Pre-cache POIs ───────────────────────────────────

def prefetch_pois() -> None:
    import pandas as pd
    for category_name, osm_filter in POI_CATEGORIES.items():
        csv = poi_csv_path(category_name)
        minx, miny, maxx, maxy = BBOX
        s, w, n, e = miny, minx, maxy, maxx
        tag_str = "".join(f'["{k}"="{v}"]' for k, v in osm_filter.items())
        query = (f"[out:json][timeout:90][maxsize:67108864];\n"
                 f"(\n  node{tag_str}({s},{w},{n},{e});\n"
                 f"  way{tag_str}({s},{w},{n},{e});\n);\nout center tags;")
        print(f"Fetching {category_name}...")
        for url in OVERPASS_URLS:
            try:
                r = requests.post(url, data={"data": query}, timeout=120)
                r.raise_for_status()
                rows = []
                for el in r.json().get("elements", []):
                    if el["type"] == "node":
                        lat, lon = el.get("lat"), el.get("lon")
                    else:
                        c = el.get("center", {})
                        lat, lon = c.get("lat"), c.get("lon")
                    if lat is None:
                        continue
                    tags = el.get("tags", {})
                    rows.append({"lat": lat, "lon": lon, "name": tags.get("name", ""),
                                 "category": category_name, "cuisine": tags.get("cuisine", ""),
                                 "rating": tags.get("stars", "")})
                pd.DataFrame(rows).to_csv(csv, index=False)
                print(f"  {len(rows)} POIs saved -> {csv}")
                break
            except Exception as exc:
                print(f"  {url} failed: {exc}")
        time.sleep(1)


# ─────────────────────────── Entry point ─────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Saudi Retail app data prep")
    parser.add_argument("--demo",          action="store_true", help="Boundary + synthetic VIIRS")
    parser.add_argument("--viirs",         action="store_true", help="Clip/generate VIIRS raster")
    parser.add_argument("--worldpop",      action="store_true", help="Download + clip WorldPop SAU")
    parser.add_argument("--enrich-stores", action="store_true", help="Enrich stores.csv via Google Places")
    parser.add_argument("--restaurants",   action="store_true", help="Fetch restaurants (Google or OSM)")
    parser.add_argument("--pois",          action="store_true", help="Pre-download POI categories")
    parser.add_argument("--all",           action="store_true", help="Run full pipeline")
    args = parser.parse_args()
    run_all = args.all

    fetch_boundary()

    if args.demo or run_all:
        print("\nGenerating synthetic VIIRS (Riyadh)...")
        generate_synthetic_viirs()
    if args.viirs:
        print("\nPreparing VIIRS raster...")
        prepare_viirs()
    if args.worldpop or run_all:
        print("\nPreparing WorldPop raster...")
        prepare_worldpop()
    if args.enrich_stores or run_all:
        print("\nEnriching stores with Google Places...")
        enrich_stores_google()
    if args.restaurants or run_all:
        print("\nFetching restaurants...")
        if GOOGLE_PLACES_API_KEY:
            fetch_restaurants_google()
        else:
            print("  No Google API key — using OSM fallback.")
            fetch_restaurants_osm()
    if args.pois or run_all:
        print("\nPre-caching Overpass POIs...")
        prefetch_pois()

    print(f"\nDone. Now run:  streamlit run {ROOT / 'app.py'}")
