"""Central configuration for the Saudi Retail Intelligence app — Riyadh focus."""
import os
from pathlib import Path

# Paths
ROOT     = Path(__file__).parent
DATA_DIR = ROOT / "data"
STORES_CSV        = DATA_DIR / "stores.csv"
BOUNDARY_GEOJSON  = DATA_DIR / "riyadh_boundary.geojson"
VIIRS_RASTER      = DATA_DIR / "viirs_riyadh.tif"
WORLDPOP_RASTER   = DATA_DIR / "worldpop_riyadh.tif"
RESTAURANTS_CSV   = DATA_DIR / "restaurants.csv"

def poi_csv_path(category_name: str) -> Path:
    return DATA_DIR / f"pois_{category_name}.csv"

# Riyadh bounding box (minx, miny, maxx, maxy) WGS84
RIYADH_BBOX   = (46.40, 24.40, 47.20, 25.10)
RIYADH_CENTER = [24.7136, 46.6753]
DEFAULT_ZOOM  = 11

# Keep generic alias so src/ files can use either name
DUBAI_BBOX   = RIYADH_BBOX    # osm_fetcher imports this name
DUBAI_CENTER = RIYADH_CENTER  # map_builder imports this name

# ── Brand styling ──────────────────────────────────────────────────────────
# Lulu = Orange  |  Panda = Green  |  Danube = Red  |  Al Othaim = Blue
BRAND_STYLES = {
    "Lulu":      {"color": "#E65100", "initial": "L"},
    "Panda":     {"color": "#2E7D32", "initial": "P"},
    "Danube":    {"color": "#e53935", "initial": "D"},
    "Al Othaim": {"color": "#1565C0", "initial": "O"},
}

# ── POI categories ─────────────────────────────────────────────────────────
POI_CATEGORIES = {
    "Restaurants":  {"amenity": "restaurant"},
    "Cafes":        {"amenity": "cafe"},
    "ATMs":         {"amenity": "atm"},
    "Fast food":    {"amenity": "fast_food"},
    "Supermarkets": {"shop": "supermarket"},
}

# ── Overpass endpoints ─────────────────────────────────────────────────────
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]

# ── Google Places API ──────────────────────────────────────────────────────
GOOGLE_PLACES_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY", "")

OSM_CACHE_HOURS = 24
