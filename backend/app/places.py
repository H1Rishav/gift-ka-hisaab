"""Where to donate: hand-checked places plus live Amazon Location search,
with drive time from home worked out by Amazon Location routes.
"""
import math

from . import catalog, config

_geo_cache = {}


def _haversine_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _rough_drive(home, place):
    km = _haversine_km(home, place) * 1.35  # roads are not straight lines
    return {"minutes": max(5, round(km / 22 * 60)), "km": round(km, 1), "source": "estimate"}


def home_point(profile):
    if profile.get("lat") and profile.get("lng"):
        return float(profile["lat"]), float(profile["lng"])
    return catalog.CITY_CENTRES.get(profile.get("city") or "", catalog.CITY_CENTRES["delhi"])


class LocationClient:
    def __init__(self, region):
        import boto3

        self.places = boto3.client("geo-places", region_name=region)
        self.routes = boto3.client("geo-routes", region_name=region)

    def geocode(self, text):
        if text in _geo_cache:
            return _geo_cache[text]
        res = self.places.geocode(QueryText=text, MaxResults=1, Filter={"IncludeCountries": ["IND"]})
        items = res.get("ResultItems") or []
        point = None
        if items and items[0].get("Position"):
            lon, lat = items[0]["Position"]
            point = (lat, lon)
        _geo_cache[text] = point
        return point

    def search(self, query, near, limit=6):
        res = self.places.search_text(
            QueryText=query,
            BiasPosition=[near[1], near[0]],
            MaxResults=limit,
            Filter={"IncludeCountries": ["IND"]},
        )
        out = []
        for item in res.get("ResultItems") or []:
            if not item.get("Position"):
                continue
            lon, lat = item["Position"]
            out.append({
                "id": item.get("PlaceId") or item.get("Title"),
                "name": item.get("Title") or "Place",
                "address": (item.get("Address") or {}).get("Label") or "",
                "lat": lat,
                "lng": lon,
            })
        return out

    def drive(self, home, place):
        res = self.routes.calculate_routes(
            Origin=[home[1], home[0]],
            Destination=[place[1], place[0]],
            TravelMode="Car",
        )
        routes = res.get("Routes") or []
        if not routes:
            return _rough_drive(home, place)
        summary = routes[0].get("Summary") or {}
        seconds, meters = summary.get("Duration"), summary.get("Distance")
        if not seconds:
            legs = routes[0].get("Legs") or []
            seconds = sum(((leg.get("VehicleLegDetails") or {}).get("Summary") or {}).get("Overview", {}).get("Duration", 0) for leg in legs)
        if not seconds:
            return _rough_drive(home, place)
        return {"minutes": max(1, round(seconds / 60)), "km": round((meters or 0) / 1000, 1) or None, "source": "amazon_location"}


_client = None


def _location():
    global _client
    if _client is None and config.settings.is_aws_ai:
        _client = LocationClient(config.settings.region)
    return _client


SEARCH_WORDS = {
    "clothing": "clothes donation NGO",
    "home_linen": "clothes donation NGO",
    "toys": "toys donation NGO",
    "cookware": "NGO donation centre",
    "dinnerware": "NGO donation centre",
    "kitchen_appliance": "NGO donation centre",
}


def donation_options(profile, category="other", live=True):
    """Hand-checked places first, then nearby places from Amazon Location."""
    city = profile.get("city") or ""
    home = home_point(profile)
    client = _location()
    results, errors = [], []

    for place in catalog.DONATION_PLACES:
        if place["city"] not in ("*", city):
            continue
        entry = {k: place.get(k) for k in ("id", "name", "address", "phone", "link", "note", "mode")}
        entry["accepts"] = category in place["accepts"]
        entry["verified"] = True
        if place.get("geocode"):
            point = None
            if client:
                try:
                    point = client.geocode(place["geocode"])
                except Exception as exc:  # keep the list useful even if Location fails
                    errors.append(str(exc)[:120])
            if point:
                try:
                    entry["drive"] = client.drive(home, point) if client else _rough_drive(home, point)
                except Exception as exc:
                    errors.append(str(exc)[:120])
                    entry["drive"] = _rough_drive(home, point)
        results.append(entry)

    if live and client:
        try:
            for place in client.search(SEARCH_WORDS.get(category, "NGO donation centre"), home, limit=5):
                point = (place["lat"], place["lng"])
                try:
                    place["drive"] = client.drive(home, point)
                except Exception:
                    place["drive"] = _rough_drive(home, point)
                place.update({"verified": False, "mode": "drop", "note": "Found on the map. Call before you go.", "accepts": None})
                results.append(place)
        except Exception as exc:
            errors.append(str(exc)[:120])
    elif live and not client:
        sample = [("Community clothes bank (sample)", 0.02, 0.015), ("Neighbourhood NGO drop box (sample)", -0.03, 0.02)]
        for name, dlat, dlng in sample:
            point = (home[0] + dlat, home[1] + dlng)
            results.append({"id": name, "name": name, "address": "Demo result. Connect AWS to see real places.",
                            "verified": False, "mode": "drop", "note": "Mock mode", "accepts": None,
                            "drive": _rough_drive(home, point)})

    results.sort(key=lambda p: (0 if p.get("verified") else 1, (p.get("drive") or {}).get("minutes", 999)))
    return {"places": results, "home": {"lat": home[0], "lng": home[1], "city": city}, "errors": errors[:3]}
