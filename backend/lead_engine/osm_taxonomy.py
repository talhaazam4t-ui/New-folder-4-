"""Curated OpenStreetMap tag taxonomy mapping business niches to Overpass key=value pairs."""

import re
from typing import Dict, List, Tuple

NICHE_TO_OSM_TAGS: Dict[str, List[Tuple[str, str]]] = {
    "hvac": [("craft", "hvac"), ("shop", "hvac")],
    "plumber": [("craft", "plumber"), ("shop", "plumbing")],
    "roofing": [("craft", "roofer")],
    "dentist": [("amenity", "dentist"), ("healthcare", "dentist")],
    "medical clinic": [("amenity", "clinic"), ("amenity", "doctors"), ("healthcare", "clinic")],
    "real estate": [("office", "estate_agent")],
    "auto repair": [("shop", "car_repair")],
    "lawyer": [("office", "lawyer"), ("amenity", "lawyers")],
    "restaurant": [("amenity", "restaurant")],
    "gym": [("leisure", "fitness_centre")],
    "salon": [("shop", "hairdresser"), ("shop", "beauty")],
    "pharmacy": [("amenity", "pharmacy"), ("healthcare", "pharmacy")],
}

_SYNONYMS: List[Tuple[str, str]] = [
    (r"(hvac|heating|air conditioning|cooling|furnace)", "hvac"),
    (r"(plumb|drain|pipe|sewer)", "plumber"),
    (r"(roof|roofer|shingle|gutter)", "roofing"),
    (r"(dent|orthodont|dental)", "dentist"),
    (r"(clinic|medical|doctor|urgent care|physician)", "medical clinic"),
    (r"(real estate|realtor|property|brokerage)", "real estate"),
    (r"(auto|mechanic|car repair|brake|tire)", "auto repair"),
    (r"(law|attorney|legal)", "lawyer"),
    (r"(restaurant|bistro|diner|eatery)", "restaurant"),
    (r"(gym|fitness|crossfit|pilates)", "gym"),
    (r"(salon|barber|spa|hair|beauty)", "salon"),
    (r"(pharmacy|chemist|drugstore)", "pharmacy"),
]


def resolve_osm_tags(niche_keyword: str) -> List[Dict[str, str]]:
    """Map a free-text business niche to curated OpenStreetMap key/value tag dicts."""
    normalized = (niche_keyword or "").strip().lower()
    if normalized in NICHE_TO_OSM_TAGS:
        return [{"key": k, "value": v} for k, v in NICHE_TO_OSM_TAGS[normalized]]

    for pattern, canonical_key in _SYNONYMS:
        if re.search(pattern, normalized):
            return [{"key": k, "value": v} for k, v in NICHE_TO_OSM_TAGS[canonical_key]]

    sanitized = re.sub(r"[^a-z0-9_]", "_", normalized).strip("_") or "services"
    return [
        {"key": "shop", "value": sanitized},
        {"key": "office", "value": sanitized},
        {"key": "craft", "value": sanitized},
    ]
