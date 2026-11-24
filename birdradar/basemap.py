import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import flet as ft
import flet.canvas as cv

from .data import distance_and_bearing

STATE_BORDER = "#71937D"
WATER_COLOR = "#72C0D3"
STATE_SOURCE = "https://data.statistik.gv.at/web/meta.jsp?dataset=OGDEXT_REG_SRV_1"
WATER_SOURCE = "https://www.naturalearthdata.com/downloads/10m-physical-vectors/"
ATTRIBUTION_LICENSE = "https://creativecommons.org/licenses/by/4.0/"


@dataclass(frozen=True)
class MapFeature:
    kind: str
    name: str
    paths: list[list[tuple[float, float]]]
    bounds: tuple[float, float, float, float]
    label: tuple[float, float] | None


@lru_cache(maxsize=1)
def _features() -> list[dict]:
    return json.loads(Path(__file__).with_name("austria_basemap.geojson").read_text("utf-8"))["features"]


def _paths(geometry: dict) -> list:
    coordinates = geometry["coordinates"]
    if geometry["type"] == "LineString":
        return [coordinates]
    if geometry["type"] == "MultiPolygon":
        return [ring for polygon in coordinates for ring in polygon]
    return coordinates


@lru_cache(maxsize=8)
def _projected_features(latitude: float, longitude: float) -> list[MapFeature]:
    def project(point):
        lng, lat = point
        distance, bearing = distance_and_bearing(latitude, longitude, lat, lng)
        return distance * math.sin(bearing), -distance * math.cos(bearing)

    features = []
    for feature in _features():
        properties = feature["properties"]
        paths = [[project(point) for point in path] for path in _paths(feature["geometry"])]
        xs, ys = zip(*(point for path in paths for point in path))
        label = project(properties["label"]) if "label" in properties else None
        features.append(MapFeature(
            properties["kind"], properties["name"], paths,
            (min(xs), min(ys), max(xs), max(ys)), label,
        ))
    return features


def _stroke(color: str, width: float) -> ft.Paint:
    return ft.Paint(color=color, stroke_width=width, style=ft.PaintingStyle.STROKE)


def map_layers(
    latitude: float, longitude: float, width: float, height: float, pixels_per_km: float
) -> tuple[list, list]:
    """Project the local basemap with the same bearings and distances as the sightings."""
    cx, cy = width / 2, height / 2
    distance, _ = distance_and_bearing(latitude, longitude, 47.7, 13.3)
    if distance > math.hypot(cx, cy) / pixels_per_km + 500:
        return [], []

    def to_pixel(point):
        x, y = point
        return cx + x * pixels_per_km, cy + y * pixels_per_km

    land, borders, rivers, lakes, labels = [], [], [], [], []
    for feature in _projected_features(latitude, longitude):
        left, top, right, bottom = feature.bounds
        if (left * pixels_per_km > cx or right * pixels_per_km < -cx
                or top * pixels_per_km > cy or bottom * pixels_per_km < -cy):
            continue
        is_river = feature.kind == "river"
        paths = [[to_pixel(point) for point in path] for path in feature.paths]
        elements = []
        for first, *rest in paths:
            elements.append(cv.Path.MoveTo(*first))
            elements.extend(cv.Path.LineTo(*point) for point in rest)
            if not is_river:
                elements.append(cv.Path.Close())

        if feature.kind == "state":
            land.append(cv.Path(elements, ft.Paint(color="#284940", style=ft.PaintingStyle.FILL)))
            borders.append(cv.Path(elements, _stroke(STATE_BORDER, 1)))
        elif is_river:
            rivers.append(cv.Path(elements, _stroke(WATER_COLOR, 1.15)))
        else:
            lakes.extend([
                cv.Path(elements, ft.Paint(color="#286573", style=ft.PaintingStyle.FILL)),
                cv.Path(elements, _stroke(WATER_COLOR, 0.85)),
            ])

        if is_river:
            # Use the visible stretch so a long river can be labeled in different radar views.
            visible = [
                (x, y - 9) for path in paths for x, y in path
                if 20 < x < width - 20 and 15 < y < height - 8
            ]
            if len(visible) > 1:
                labels.append((feature.name, feature.kind, *visible[len(visible) // 2]))
        elif feature.label is not None:
            x, y = to_pixel(feature.label)
            labels.append((feature.name, feature.kind, x, y - 8))
    return land + borders + rivers + lakes, labels


def map_labels(labels: list, width: float, height: float, protected: list) -> list[cv.Text]:
    occupied = [(x - 10, y - 8, x + 10, y + 8) for x, y in protected]
    labeled = set()
    shapes = []
    for name, kind, x, y in labels:
        if name in labeled:
            continue
        half_width = len(name) * 2.8 + 5
        for dx, dy in ((0, 0), (0, -14), (0, 23), (half_width + 10, 8), (-half_width - 10, 8)):
            px, py = x + dx, y + dy
            left, top, right, bottom = px - half_width, py - 7, px + half_width, py + 7
            if not (4 < left < right < width - 4 and 4 < top < bottom < height - 4):
                continue
            if any(left < r and right > l and top < b and bottom > t for l, t, r, b in occupied):
                continue
            occupied.append((left, top, right, bottom))
            labeled.add(name)
            color = "#BED0BE" if kind == "state" else "#A8DCE7"
            shapes.append(cv.Text(
                px, py, name, alignment=ft.Alignment.CENTER,
                style=ft.TextStyle(
                    size=10, color=color, weight=ft.FontWeight.W_600,
                    shadow=ft.BoxShadow(color="#132D28", blur_radius=4),
                ),
            ))
            break
    return shapes
