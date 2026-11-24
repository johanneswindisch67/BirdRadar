import math
from collections.abc import Awaitable, Callable
from datetime import date

import flet as ft
import flet.canvas as cv
import flet_charts as charts

from .basemap import map_labels, map_layers
from .data import BIRD_PHOTOS, STATUSES, BirdPhoto, RadarHit, Settings, Species

BG = "#F3F4EE"
PAPER = "#FFFFFF"
INK = "#1B3029"
MUTED = "#55675E"
LINE = "#DEE5DC"
MOSS = "#306550"
SOFT = "#E7EFE5"
PINE = "#122D26"
LIME = "#D8ED9C"
LIGHT_MOSS = "#ADC4B7"
AMBER = "#80521C"
ROUNDING = 17


def text(value: str, size: int = 14, color: str = INK, *, weight=ft.FontWeight.NORMAL, **kwargs):
    return ft.Text(value, size=size, color=color, weight=weight, **kwargs)


def title(value: str, size: int = 21, color: str = INK, **kwargs):
    return text(value, size, color, weight=ft.FontWeight.W_700, **kwargs)


def panel(content: ft.Control, padding: int | ft.Padding = 22, **kwargs) -> ft.Container:
    return ft.Container(
        content, padding=padding, bgcolor=PAPER, border=ft.Border.all(1, LINE),
        border_radius=ROUNDING, **kwargs,
    )


def pill(value: str, color: str = MOSS, bg: str = SOFT, icon=None, tooltip=None) -> ft.Container:
    controls = [text(value, 12, color, weight=ft.FontWeight.W_600)]
    if icon:
        controls.insert(0, ft.Icon(icon, size=15, color=color))
    return ft.Container(
        ft.Row(controls, tight=True, spacing=6),
        bgcolor=bg,
        border_radius=100,
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        tooltip=tooltip,
    )


def status_badge(code: str) -> ft.Container:
    status = STATUSES[code]
    return pill(code, status.color, status.surface, tooltip=status.name)


def dot(color: str, size: int = 8) -> ft.Container:
    return ft.Container(width=size, height=size, bgcolor=color, border_radius=size)


def icon_tile(icon, color: str = MOSS, bg: str = SOFT, size: int = 38) -> ft.Container:
    return ft.Container(
        ft.Icon(icon, color=color, size=20),
        width=size, height=size, bgcolor=bg, border_radius=10, alignment=ft.Alignment.CENTER,
    )


def action(label: str, icon, handler) -> ft.FilledButton:
    return ft.FilledButton(
        label, icon=icon, on_click=handler, bgcolor=MOSS, color=PAPER, height=42,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
    )


def metric(label: str, value: str, icon, col) -> ft.Container:
    return panel(
        ft.Row(
            [
                ft.Column([text(label, 13, MUTED), title(value, 30)], spacing=3, expand=True),
                icon_tile(icon),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=16,
        col=col,
    )


def empty_state(icon, heading: str, message: str, button: ft.Control | None = None):
    controls = [
        icon_tile(icon, size=44),
        title(heading, 17, text_align=ft.TextAlign.CENTER),
        text(message, 13, MUTED, text_align=ft.TextAlign.CENTER),
    ]
    if button:
        controls.append(button)
    return ft.Container(
        ft.Column(controls, spacing=9, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding.symmetric(horizontal=12, vertical=24),
        alignment=ft.Alignment.CENTER,
        expand=True,
    )


def distance_label(km: float) -> str:
    return f"{km:.1f} km" if km >= 1 else f"{round(km * 1000):,} m"


def radar_plot(
    hits: list[RadarHit],
    settings: Settings,
    active_id: int | None,
    on_pick: Callable[[int], Awaitable[None]],
) -> ft.Control:
    plot_hits = hits[:250]
    if active_id is not None and all(hit.observation.id != active_id for hit in plot_hits):
        plot_hits = plot_hits[:249] + [hit for hit in hits if hit.observation.id == active_id]

    positions: list[tuple[float, float, int]] = []
    grid = ft.Paint(color="#58786B", style=ft.PaintingStyle.STROKE, stroke_width=1)
    grid_subtle = ft.Paint(color="#446356", style=ft.PaintingStyle.STROKE, stroke_width=1)
    marks = ft.TextStyle(size=10, color="#C8D9C9", weight=ft.FontWeight.W_600)

    def draw(width: float, height: float) -> list:
        cx, cy = width / 2, height / 2
        radius = max(1, min(cx, cy) - 22)
        pixels_per_km = radius / settings.radius
        shapes, labels = map_layers(settings.latitude, settings.longitude, width, height, pixels_per_km)
        protected = [(cx, cy)]
        for fraction in (0.25, 0.5, 0.75, 1):
            shapes.append(cv.Circle(cx, cy, radius * fraction, grid))
        for angle in range(0, 180, 45):
            radians = math.radians(angle)
            x, y = math.sin(radians) * radius, math.cos(radians) * radius
            shapes.append(cv.Line(cx - x, cy - y, cx + x, cy + y, grid_subtle))
        for label, x, y in (
            ("N", cx, cy - radius - 12),
            ("S", cx, cy + radius + 12),
            ("W", cx - radius - 12, cy),
            ("E", cx + radius + 12, cy),
        ):
            shapes.append(cv.Text(x, y, label, style=marks, alignment=ft.Alignment.CENTER))
            protected.append((x, y))
        for fraction in (0.5, 1):
            x, y = cx + 6, cy + fraction * radius - 14
            shapes.append(cv.Text(x, y, f"{fraction * settings.radius:g} km", style=marks))
            protected.append((x + 14, y + 5))

        positions.clear()
        markers = []
        for hit in sorted(plot_hits, key=lambda item: item.observation.id == active_id):
            distance = pixels_per_km * hit.distance
            x = cx + math.sin(hit.bearing) * distance
            y = cy - math.cos(hit.bearing) * distance
            observation = hit.observation
            positions.append((x, y, observation.id))
            protected.append((x, y))
            color = STATUSES[observation.species.status].marker
            active = observation.id == active_id
            markers.extend(
                [
                    cv.Circle(x, y, 11 if active else 7, ft.Paint(color=ft.Colors.with_opacity(0.22, color))),
                    cv.Circle(x, y, 5.5 if active else 3.5, ft.Paint(color=color)),
                ]
            )
        markers.append(cv.Circle(cx, cy, 7, ft.Paint(color=ft.Colors.with_opacity(0.23, LIME))))
        markers.append(cv.Circle(cx, cy, 3, ft.Paint(color=LIME)))
        return shapes + map_labels(labels, width, height, protected) + markers

    async def resized(event: cv.CanvasResizeEvent):
        event.control.shapes = draw(event.width, event.height)
        event.control.update()

    async def tapped(event: ft.TapEvent):
        if positions and event.local_position:
            x, y = event.local_position.x, event.local_position.y
            px, py, record_id = min(positions, key=lambda point: math.hypot(x - point[0], y - point[1]))
            if math.hypot(x - px, y - py) <= 12:
                await on_pick(record_id)

    return ft.Container(
        ft.GestureDetector(
            content=cv.Canvas(height=315, on_resize=resized, resize_interval=75),
            mouse_cursor=ft.MouseCursor.CLICK if hits else ft.MouseCursor.BASIC,
            exclude_from_semantics=True,
            on_tap_down=tapped,
        ),
        bgcolor="#19382F",
        border_radius=10,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )


def photo_credit(photo: BirdPhoto, *, label: str = "Photo by", size: int = 10) -> ft.Text:
    return ft.Text(
        spans=[
            ft.TextSpan(f"{label} {photo.creator}", url=photo.source_url),
            ft.TextSpan(" · "),
            ft.TextSpan(photo.license_name, url=photo.license_url),
        ],
        color=MUTED, size=size,
    )


def species_photo_panel(species: Species, label: str, on_photo_click, *, col=12) -> ft.Container:
    photo = BIRD_PHOTOS[species.taxon_id]
    return panel(
        ft.Row(
            [
                ft.Column(
                    [
                        text(label, 13, MUTED),
                        title(species.english, 16),
                        text(species.scientific, 11, MUTED, italic=True),
                        photo_credit(photo),
                    ],
                    spacing=2, expand=True,
                ),
                ft.TextButton(
                    ft.Image(
                        src=photo.asset, width=90, height=64, fit=ft.BoxFit.CONTAIN,
                        border_radius=8, semantics_label=f"Enlarge photo of {species.english}",
                        error_content=ft.Icon(ft.Icons.PHOTO_OUTLINED, color=MUTED),
                    ),
                    width=90, height=64,
                    style=ft.ButtonStyle(padding=0, shape=ft.RoundedRectangleBorder(radius=8)),
                    data=species.taxon_id, tooltip=f"Enlarge photo of {species.english}",
                    on_click=on_photo_click,
                ),
            ],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=16, vertical=10), col=col,
    )


def migration_line(months: list[date], counts: list[int]) -> charts.LineChart:
    raw_step = max(1, max(counts) / 4)
    scale = 10 ** math.floor(math.log10(raw_step))
    step = next(unit * scale for unit in (1, 2, 5, 10) if unit * scale >= raw_step)
    upper = max(step * 2, math.ceil(max(counts) / step) * step)
    label_every = len(months) // 6
    bottom_labels = [
        charts.ChartAxisLabel(index, text(month.strftime("%b %y"), 10, MUTED))
        for index, month in enumerate(months) if index % label_every == 0
    ]
    return charts.LineChart(
        data_series=[
            charts.LineChartData(
                color=MOSS, stroke_width=3, rounded_stroke_cap=True,
                below_line_gradient=ft.LinearGradient(
                    begin=ft.Alignment.TOP_CENTER, end=ft.Alignment.BOTTOM_CENTER,
                    colors=["#DCECDD", "#F9FCF8"],
                ),
                points=[
                    charts.LineChartDataPoint(
                        index, count, tooltip=charts.LineChartDataPointTooltip(
                            text=f"{month:%B %Y} · {count:,} reports",
                            text_style=ft.TextStyle(color=PAPER, size=13),
                        ),
                    )
                    for index, (month, count) in enumerate(zip(months, counts))
                ],
            )
        ],
        height=286,
        min_x=0, max_x=len(months) - 1, min_y=0, max_y=upper,
        left_axis=charts.ChartAxis(
            label_size=46,
            label_spacing=step,
            labels=[
                charts.ChartAxisLabel(value, text(f"{value:,}", 10, MUTED))
                for value in range(0, upper + 1, step)
            ],
        ),
        bottom_axis=charts.ChartAxis(label_size=31, label_spacing=label_every, labels=bottom_labels),
        horizontal_grid_lines=charts.ChartGridLines(interval=step, color=LINE, width=1),
        tooltip=charts.LineChartTooltip(bgcolor=PINE, fit_inside_horizontally=True, fit_inside_vertically=True),
        interactive=True,
    )
