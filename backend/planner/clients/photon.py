"""Place search with Photon (OpenStreetMap data, no key, fair use)."""

from django.conf import settings
from django.core.cache import cache

from .http import get_json

NORTH_AMERICA = {"US", "CA", "MX"}
MAINLAND_BOX = "-168,14,-52,72"  # west, south, east, north
CACHE_SECONDS = 24 * 3600


class PhotonClient:
    def search(self, text: str, limit: int = 5) -> list[dict]:
        """Return up to `limit` places as {"label", "lat", "lon"}."""
        key = f"places:{text.lower().encode().hex()}"
        places = cache.get(key)
        if places is None:
            _, body = get_json(
                "place search",
                f"{settings.PHOTON_URL}/api/",
                {"q": text, "limit": 12, "lang": "en", "bbox": MAINLAND_BOX},
                timeout=10,
            )
            places = self._parse(body, text)
            cache.set(key, places, CACHE_SECONDS)
        return places[:limit]

    @staticmethod
    def _parse(body: dict, text: str) -> list[dict]:
        places = {}
        # Photon answers "New York City" with the New York City Ballet, so cities go first.
        features = sorted(
            body.get("features", []),
            key=lambda feature: not _is_city_searched_for(feature["properties"], text),
        )
        for feature in features:
            properties = feature["properties"]
            if properties.get("countrycode") not in NORTH_AMERICA:
                continue
            lon, lat = feature["geometry"]["coordinates"]
            label = _label(properties)
            places.setdefault(label, {"label": label, "lat": lat, "lon": lon})
        return list(places.values())


def _is_city_searched_for(properties: dict, text: str) -> bool:
    """True for a city whose name starts the search, so "10 Main St, Tulsa" stays an address."""
    name = properties.get("name", "").lower()
    return properties.get("osm_value") == "city" and text.strip().lower().startswith(name)


def _label(properties: dict) -> str:
    street = " ".join(
        part for part in (properties.get("housenumber"), properties.get("street")) if part
    )
    city = properties.get("city")
    parts = [
        properties.get("name"),
        street,
        city if city != properties.get("name") else None,
        properties.get("state"),
        properties.get("postcode") if street else None,
        properties.get("countrycode") if properties.get("countrycode") != "US" else None,
    ]
    return ", ".join(part for part in parts if part)
