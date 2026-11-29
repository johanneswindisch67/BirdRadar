import csv
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

AUSTRIA = ZoneInfo("Europe/Vienna")
AUSTRIA_PLACE_ID = 8057
API = "https://api.inaturalist.org/v1"
RED_LIST_URL = (
    "https://www.umweltbundesamt.at/umweltthemen/naturschutz/rotelisten/"
    "rote-listen-gefaehrdeter-tierarten/voegel"
)
EARTH_RADIUS_KM = 6371.0088
REFRESH_SECONDS = 300
WINDOWS = (7, 14, 30)
PERIODS = (12, 24, 36)
MIN_RADIUS = 5
MAX_RADIUS = 250

CITIES = {
    "Vienna": (48.2082, 16.3738),
    "Eisenstadt": (47.8457, 16.5233),
    "Graz": (47.0707, 15.4395),
    "Innsbruck": (47.2692, 11.4041),
    "Klagenfurt": (46.6247, 14.3053),
    "Linz": (48.3069, 14.2858),
    "Salzburg": (47.8095, 13.0550),
    "Bregenz": (47.5031, 9.7471),
    "St. Pölten": (48.2047, 15.6256),
}


@dataclass(frozen=True)
class Status:
    name: str
    color: str
    surface: str
    marker: str


# Order Red List categories from highest to lowest conservation concern.
STATUSES = {
    "RE": Status("Regionally extinct", "#574F67", "#ECE8F1", "#C8B6E3"),
    "CR": Status("Critically endangered", "#922748", "#F9E7ED", "#FF8CAC"),
    "EN": Status("Endangered", "#983D30", "#FBEAE4", "#F59B83"),
    "VU": Status("Vulnerable", "#815016", "#FAEEDB", "#F4BB65"),
    "NT": Status("Near threatened", "#476017", "#EBF0D8", "#CADF82"),
    "LC": Status("Least concern", "#20624C", "#E4F2E9", "#79D2AB"),
}
THREATENED = {"CR", "EN", "VU"}


@dataclass(frozen=True)
class Species:
    taxon_id: int
    english: str
    scientific: str
    german: str
    status: str


with Path(__file__).with_name("species.csv").open(encoding="utf-8", newline="") as file:
    SPECIES = {
        int(row["taxon_id"]): Species(
            int(row["taxon_id"]), row["english"], row["scientific"], row["german"], row["status"]
        )
        for row in csv.DictReader(file)
    }


@dataclass(frozen=True)
class BirdPhoto:
    asset: str
    creator: str
    source_url: str
    license_name: str
    license_url: str


with Path(__file__).with_name("photo_credits.json").open(encoding="utf-8") as file:
    BIRD_PHOTOS = {int(taxon_id): BirdPhoto(**photo) for taxon_id, photo in json.load(file).items()}


DEFAULT_WATCHLIST = (4733, 4857, 5267, 6937, 11901)


@dataclass(frozen=True)
class Settings:
    center_name: str = "Vienna"
    latitude: float = CITIES["Vienna"][0]
    longitude: float = CITIES["Vienna"][1]
    radius: int = 80
    days: int = 30
    watchlist: tuple[int, ...] = DEFAULT_WATCHLIST
    demo: bool = False

    def dumps(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def loads(cls, raw: str | None) -> "Settings":
        if not raw:
            return cls()
        try:
            values = json.loads(raw)
            return cls(
                center_name=str(values["center_name"])[:40],
                latitude=parse_coordinate(str(values["latitude"]), 90),
                longitude=parse_coordinate(str(values["longitude"]), 180),
                radius=valid_choice(int(values["radius"]), range(MIN_RADIUS, MAX_RADIUS + 1)),
                days=valid_choice(int(values["days"]), WINDOWS),
                watchlist=tuple(dict.fromkeys(item for item in values["watchlist"] if item in SPECIES)),
                demo=values.get("demo") is True,
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            return cls()


def valid_choice(value: int, allowed) -> int:
    if value not in allowed:
        raise ValueError("Value is out of range.")
    return value


def parse_coordinate(raw: str, bound: int) -> float:
    value = float(raw.strip().replace(",", "."))
    if not -bound <= value <= bound:
        raise ValueError("Coordinate is out of range.")
    return value


@dataclass(frozen=True)
class Observation:
    id: int
    taxon_id: int
    latitude: float
    longitude: float
    observed_on: date
    place: str

    @property
    def species(self) -> Species:
        return SPECIES[self.taxon_id]


@dataclass(frozen=True)
class RadarHit:
    observation: Observation
    distance: float
    bearing: float


def austria_today() -> date:
    return datetime.now(AUSTRIA).date()


def distance_and_bearing(lat1: float, lng1: float, lat2: float, lng2: float) -> tuple[float, float]:
    start, end = math.radians(lat1), math.radians(lat2)
    delta_lng = math.radians(lng2 - lng1)
    haversine = (
        math.sin((end - start) / 2) ** 2
        + math.cos(start) * math.cos(end) * math.sin(delta_lng / 2) ** 2
    )
    distance = 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1, max(0, haversine))))
    east = math.sin(delta_lng) * math.cos(end)
    north = math.cos(start) * math.sin(end) - math.sin(start) * math.cos(end) * math.cos(delta_lng)
    return distance, math.atan2(east, north)


def filter_radar(
    observations: list[Observation], settings: Settings, today: date
) -> list[RadarHit]:
    earliest = today - timedelta(days=settings.days - 1)
    watchlist = set(settings.watchlist)
    hits = []
    for item in observations:
        if item.taxon_id not in watchlist or not earliest <= item.observed_on <= today:
            continue
        distance, bearing = distance_and_bearing(
            settings.latitude, settings.longitude, item.latitude, item.longitude
        )
        if distance <= settings.radius:
            hits.append(RadarHit(item, distance, bearing))
    return sorted(hits, key=lambda hit: (hit.distance, -hit.observation.observed_on.toordinal()))


def present_species(hits: list[RadarHit]) -> list[Species]:
    ids = {hit.observation.taxon_id for hit in hits}
    return [species for species in SPECIES.values() if species.taxon_id in ids]


def status_counts(species: list[Species]) -> Counter:
    return Counter(item.status for item in species)


def completed_months(today: date, count: int) -> list[date]:
    current = today.year * 12 + today.month - 1
    return [date(month // 12, month % 12 + 1, 1) for month in range(current - count, current)]


class FeedError(Exception):
    """The observation provider could not supply usable data."""


def fetch_json(endpoint: str, params: dict) -> dict:
    request = Request(
        f"{API}/{endpoint}?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": "BirdRadar/1.0 (desktop bird sightings)"},
    )
    try:
        with urlopen(request, timeout=12) as response:
            data = json.load(response)
    except HTTPError as error:
        if error.code == 429:
            raise FeedError("iNaturalist is limiting requests. Try again in a few minutes.") from error
        raise FeedError(f"iNaturalist returned HTTP {error.code}.") from error
    except (URLError, OSError, ValueError) as error:
        raise FeedError("Could not reach iNaturalist or read its response. Try again shortly.") from error
    if not isinstance(data, dict) or "results" not in data:
        raise FeedError("iNaturalist returned an unexpected response.")
    return data


def public_observation(row: dict, selected: set[int]) -> Observation | None:
    if row.get("obscured") or row.get("geoprivacy") not in (None, "open"):
        return None
    if row.get("taxon_geoprivacy") not in (None, "open"):
        return None
    try:
        taxon = row["taxon"]
        taxon_id = next(
            (item for item in [taxon["id"], *(taxon.get("ancestor_ids") or [])] if item in selected),
            None,
        )
        if taxon_id is None:
            return None
        longitude, latitude = row["geojson"]["coordinates"]
        return Observation(
            id=int(row["id"]),
            taxon_id=taxon_id,
            latitude=parse_coordinate(str(latitude), 90),
            longitude=parse_coordinate(str(longitude), 180),
            observed_on=date.fromisoformat(row["observed_on"]),
            place=row.get("place_guess") or "Austria",
        )
    except (KeyError, TypeError, ValueError):
        return None


def recent_hits(settings: Settings, today: date) -> list[RadarHit]:
    if not settings.watchlist:
        return []
    if settings.demo:
        return filter_radar(demo_observations(today), settings, today)
    params = {
        "place_id": AUSTRIA_PLACE_ID,
        "taxon_id": ",".join(map(str, settings.watchlist)),
        "quality_grade": "research",
        "mappable": "true",
        "lat": settings.latitude,
        "lng": settings.longitude,
        "radius": settings.radius + 1,
        "d1": (today - timedelta(days=settings.days - 1)).isoformat(),
        "d2": today.isoformat(),
        "order_by": "id",
        "order": "desc",
        "per_page": 100,
    }
    selected = set(settings.watchlist)
    observations = []
    while True:
        batch = fetch_json("observations", params)["results"]
        if not isinstance(batch, list):
            raise FeedError("iNaturalist returned an unexpected list of sightings.")
        for row in batch:
            observation = public_observation(row, selected)
            if observation:
                observations.append(observation)
        if len(batch) < params["per_page"]:
            break
        try:
            cursor = int(batch[-1]["id"])
        except (KeyError, TypeError, ValueError) as error:
            raise FeedError("iNaturalist returned an invalid page of sightings.") from error
        if cursor >= params.get("id_below", math.inf):
            raise FeedError("iNaturalist returned a duplicate page of sightings.")
        params["id_below"] = cursor
    return filter_radar(observations, settings, today)


def monthly_counts(
    taxon_ids: tuple[int, ...], months: list[date], today: date, demo: bool
) -> list[int]:
    if not taxon_ids:
        return [0] * len(months)
    if demo:
        return [sum(demo_month(taxon_id, month) for taxon_id in taxon_ids) for month in months]
    data = fetch_json(
        "observations/histogram",
        {
            "place_id": AUSTRIA_PLACE_ID,
            "taxon_id": ",".join(map(str, taxon_ids)),
            "quality_grade": "research",
            "interval": "month",
            "date_field": "observed",
            "d1": months[0].isoformat(),
            "d2": (today.replace(day=1) - timedelta(days=1)).isoformat(),
        },
    )
    try:
        buckets = data["results"]["month"]
        return [int(buckets.get(month.isoformat(), 0)) for month in months]
    except (KeyError, AttributeError, TypeError, ValueError) as error:
        raise FeedError("iNaturalist returned unexpected monthly counts.") from error


def demo_observations(today: date) -> list[Observation]:
    samples = [
        (5267, 48.241, 16.572, 1, "Danube floodplain"),
        (4857, 48.102, 16.573, 1, "Danube meadows"),
        (6937, 48.270, 16.144, 2, "Western wetlands"),
        (4733, 48.357, 16.642, 3, "Marchfeld fields"),
        (5267, 48.057, 16.196, 5, "Southern foothills"),
        (4857, 48.221, 16.739, 6, "Eastern grasslands"),
        (6937, 47.997, 16.571, 8, "Lowland pools"),
        (11901, 48.603, 16.357, 11, "Northern farmland"),
        (5267, 48.131, 15.782, 12, "Western meadows"),
        (4857, 47.816, 16.846, 16, "Lakeside pastures"),
        (4733, 48.278, 16.975, 19, "March floodplain"),
        (2191, 48.306, 16.755, 2, "Sandy riverbank"),
        (6933, 47.955, 16.942, 6, "Eastern wetlands"),
        (5268, 48.425, 16.186, 8, "Northern foothills"),
        (20969, 48.351, 16.614, 10, "Marchfeld orchards"),
    ]
    return [
        Observation(i, taxon_id, latitude, longitude, today - timedelta(days=age), place)
        for i, (taxon_id, latitude, longitude, age, place) in enumerate(samples, 1)
    ]


def demo_month(taxon_id: int, month: date) -> int:
    peak = 3 + taxon_id % 4
    spring = 0.70 * math.exp(-((month.month - peak) / 1.7) ** 2)
    autumn = 0.45 * math.exp(-((month.month - 9) / 1.4) ** 2)
    return round((spring + autumn) * (25 + taxon_id % 30) + (month.year + taxon_id) % 6)
