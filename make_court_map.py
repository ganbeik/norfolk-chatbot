"""Build data/court_map.json from the Norfolk District Court service-area GeoJSON.

Source: https://github.com/eledroos/norfolk-district-court-service-areas
(MassGIS town boundaries grouped by the District Court that serves each town, verified 2026-11-30).

Usage:
    python make_court_map.py <norfolk_district_court_service_areas.geojson> <norfolk_town_court_crosswalk.csv>

The outlines are simplified (about 40 m tolerance) so the map loads fast in the browser;
they are for display only, not for spatial analysis.
"""
import csv
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent
TOLERANCE = 0.0004      # degrees, about 40 m
MIN_RING_AREA = 2e-6    # square degrees: drops tiny islands that would not show at this scale


def perp_dist(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    dx, dy = x2 - x1, y2 - y1
    if dx == dy == 0:
        return math.hypot(x - x1, y - y1)
    t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def simplify(points, tol):
    """Douglas-Peucker, iterative."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        s, e = stack.pop()
        best, idx = 0.0, None
        for i in range(s + 1, e):
            d = perp_dist(points[i], points[s], points[e])
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(s, idx), (idx, e)]
    return [p for p, k in zip(points, keep) if k]


def ring_area(r):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]))) / 2


def clean_polygon(poly):
    out = []
    for i, ring in enumerate(poly):
        r = simplify([tuple(pt[:2]) for pt in ring], TOLERANCE)
        if len(r) < 4 or ring_area(r) < MIN_RING_AREA:
            if i == 0:
                return None          # outer ring too small: drop the whole piece
            continue
        out.append([[round(x, 5), round(y, 5)] for x, y in r])
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    gj = json.loads(Path(sys.argv[1]).read_text())
    towns = {}
    with open(sys.argv[2], newline="") as f:
        for row in csv.DictReader(f):
            towns.setdefault(row["court_name"], []).append(row["town"])
    courts = []
    for feat in gj["features"]:
        p, geom = feat["properties"], feat["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        polys = [c for c in (clean_polygon(pl) for pl in polys) if c]
        name = p["court_name"]
        courts.append({
            "court": name.replace(" District Court", ""),
            "court_name": name,
            "partial": bool(p.get("partial")),
            "scope": p.get("geo_scope", ""),
            "towns": sorted(towns.get(name, [])),
            "polygons": polys,
        })
    out = {"source": "eledroos/norfolk-district-court-service-areas (MassGIS boundaries, verified 2026-11-30)",
           "courts": courts}
    dest = HERE / "data" / "court_map.json"
    dest.write_text(json.dumps(out, separators=(",", ":")))
    print(f"Wrote {dest} ({dest.stat().st_size / 1024:.0f} KB, {len(courts)} service areas)")


if __name__ == "__main__":
    main()
