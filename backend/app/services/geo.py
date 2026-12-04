import math
from typing import Optional

from sqlalchemy.orm import Session

from app.models import GeographicReferenceData

EARTH_RADIUS_M = 6_371_000.0

# Bengaluru approximate bounding box (BBMP Metropolitan Area)
BLR_LAT_MIN, BLR_LAT_MAX = 12.75, 13.20
BLR_LNG_MIN, BLR_LNG_MAX = 77.38, 77.82

# Representative Bengaluru ward centroids for fallback ward labeling when address is omitted
BENGALURU_WARDS = [
    ("Koramangala", 12.9352, 77.6245),
    ("Indiranagar", 12.9784, 77.6408),
    ("Jayanagar", 12.9308, 77.5838),
    ("Whitefield", 12.9698, 77.7500),
    ("Malleshwaram", 13.0068, 77.5692),
    ("MG Road / Shivajinagar", 12.9756, 77.6066),
    ("HSR Layout", 12.9121, 77.6446),
    ("Electronic City", 12.8452, 77.6602),
    ("Hebbal", 13.0354, 77.5971),
    ("Yelahanka", 13.1007, 77.5963),
    ("Rajajinagar", 12.9982, 77.5530),
    ("Banashankari", 12.9255, 77.5468),
    ("Marathahalli", 12.9591, 77.6974),
    ("BTM Layout", 12.9166, 77.6101),
]


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def is_within_bengaluru(lat: float, lng: float) -> bool:
    return BLR_LAT_MIN <= lat <= BLR_LAT_MAX and BLR_LNG_MIN <= lng <= BLR_LNG_MAX


def infer_bengaluru_ward(lat: float, lng: float) -> str:
    if not is_within_bengaluru(lat, lng):
        return "Outside Bengaluru Metro Bounds"
    closest = min(BENGALURU_WARDS, key=lambda w: haversine_meters(lat, lng, w[1], w[2]))
    return closest[0]


def bounding_box(lat: float, lng: float, radius_meters: float) -> tuple[float, float, float, float]:
    lat_delta = (radius_meters / EARTH_RADIUS_M) * (180.0 / math.pi)
    cos_lat = max(0.2, math.cos(math.radians(lat)))
    lng_delta = lat_delta / cos_lat
    return lat - lat_delta, lat + lat_delta, lng - lng_delta, lng + lng_delta


def find_nearby_amenities(
    db: Session,
    lat: float,
    lng: float,
    radius_meters: float = 600.0,
) -> list[dict]:
    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_meters)
    candidates = (
        db.query(GeographicReferenceData)
        .filter(
            GeographicReferenceData.latitude >= min_lat,
            GeographicReferenceData.latitude <= max_lat,
            GeographicReferenceData.longitude >= min_lng,
            GeographicReferenceData.longitude <= max_lng,
        )
        .all()
    )
    results = []
    for item in candidates:
        dist = haversine_meters(lat, lng, item.latitude, item.longitude)
        if dist <= radius_meters:
            results.append(
                {
                    "id": item.id,
                    "name": item.name,
                    "amenity_type": item.amenity_type,
                    "distance_meters": round(dist, 1),
                    "road_importance": item.road_importance,
                    "source_tier": item.source_tier,
                    "source_name": item.source_name,
                    "latitude": item.latitude,
                    "longitude": item.longitude,
                }
            )
    results.sort(key=lambda x: x["distance_meters"])
    return results


def has_any_geo_reference_coverage(
    db: Session, lat: float, lng: float, radius_meters: float = 3000.0
) -> bool:
    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_meters)
    count = (
        db.query(GeographicReferenceData)
        .filter(
            GeographicReferenceData.latitude >= min_lat,
            GeographicReferenceData.latitude <= max_lat,
            GeographicReferenceData.longitude >= min_lng,
            GeographicReferenceData.longitude <= max_lng,
        )
        .count()
    )
    return count > 0


def build_navigation_url(lat: float, lng: float) -> str:
    return f"https://www.openstreetmap.org/directions?to={lat:.6f}%2C{lng:.6f}"
