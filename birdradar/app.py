import asyncio
import logging
import math
from dataclasses import replace
from datetime import datetime

import flet as ft

from .basemap import ATTRIBUTION_LICENSE, STATE_BORDER, STATE_SOURCE, WATER_COLOR, WATER_SOURCE
from .data import (
    AUSTRIA,
    BIRD_PHOTOS,
    CITIES,
    MAX_RADIUS,
    MIN_RADIUS,
    PERIODS,
    RED_LIST_URL,
    REFRESH_SECONDS,
    SPECIES,
    STATUSES,
    THREATENED,
    WINDOWS,
    FeedError,
    Settings,
    Species,
    austria_today,
    completed_months,
    monthly_counts,
    parse_coordinate,
    present_species,
    recent_hits,
    status_counts,
    valid_choice,
)
from .ui import (
    AMBER,
    BG,
    LIGHT_MOSS,
    LIME,
    LINE,
    MOSS,
    MUTED,
    PAPER,
    PINE,
    ROUNDING,
    SOFT,
    action,
    distance_label,
    dot,
    empty_state,
    icon_tile,
    metric,
    migration_line,
    panel,
    photo_credit,
    pill,
    radar_plot,
    species_photo_panel,
    status_badge,
    text,
    title,
)

LOG = logging.getLogger(__name__)
PREFS_KEY = "birdradar.preferences.v1"
PAGE_SIZE = 5
NAVIGATION = {
    "radar": ("Field radar", ft.Icons.RADAR, "Recent sightings near your chosen location."),
    "trends": ("Migration trends", ft.Icons.SHOW_CHART, "Monthly sighting reports across Austria."),
    "red-list": ("Austrian Red List", ft.Icons.ECO_OUTLINED, "Photos and conservation status for your watchlist."),
}
THREE_COL = {"xs": 12, "sm": 4}


class BirdRadar:
    def __init__(self, page: ft.Page):
        self.page = page
        self.preferences = ft.SharedPreferences()
        self.settings = Settings()
        self.screen = "radar"
        self.wide = (page.width or 1200) >= 1000
        self.connected = True
        self.poll_task = None
        self.pending_radar = set()
        self.radar_error = None
        self.last_update = None
        self.hits = None
        self.sighting_page = 0
        self.sighting_sort = "nearest"
        self.active_id = None
        self.status_filter = None
        self.red_list_in_range = False
        self.month_count = 12
        self.trend_species = None
        self.history_cache = {}
        self.history_errors = {}
        self.pending_history = set()

        self.sidebar = ft.Container(width=220, bgcolor=PINE)
        self.topbar = ft.Container(bgcolor=PINE)
        self.body = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=0)
        self.page.title = "BirdRadar"
        self.page.bgcolor = BG
        self.page.padding = 0
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.theme = ft.Theme(color_scheme_seed=MOSS, use_material3=True)
        self.page.services.append(self.preferences)
        self.page.on_resize = self.resize
        self.page.on_disconnect = self.disconnect
        self.page.on_connect = self.reconnect
        self.page.on_close = self.disconnect
        self.page.add(
            ft.Row(
                [self.sidebar, ft.Column([self.topbar, self.body], expand=True, spacing=0)],
                expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    async def start(self, demo: bool):
        try:
            raw = await self.preferences.get(PREFS_KEY)
            self.settings = Settings.loads(raw if isinstance(raw, str) else None)
        except (RuntimeError, TimeoutError):
            LOG.warning("Could not read BirdRadar settings", exc_info=True)
        if demo:
            self.settings = replace(self.settings, demo=True)
        self.render()
        self.poll_task = asyncio.create_task(self.poll())
        await self.refresh_radar()

    async def resize(self, event):
        wide = event.width >= 1000
        if wide != self.wide:
            self.wide = wide
            self.render()

    async def disconnect(self, _):
        self.connected = False
        if self.poll_task:
            self.poll_task.cancel()
            self.poll_task = None

    async def reconnect(self, _):
        self.connected = True
        self.render()
        if self.poll_task is None:
            self.poll_task = asyncio.create_task(self.poll())
        await self.refresh_radar()

    async def poll(self):
        while True:
            await asyncio.sleep(REFRESH_SECONDS)
            if not self.settings.demo:
                await self.refresh_radar()

    async def update_settings(self, settings: Settings):
        if settings == self.settings:
            return
        self.settings = settings
        self.hits = self.radar_error = self.last_update = self.active_id = self.status_filter = None
        self.sighting_page = 0
        if self.trend_species not in settings.watchlist:
            self.trend_species = None
        self.render()
        try:
            await self.preferences.set(PREFS_KEY, settings.dumps())
        except (RuntimeError, TimeoutError):
            LOG.warning("Could not save BirdRadar settings", exc_info=True)
        if self.screen == "trends":
            await asyncio.gather(self.refresh_radar(), self.load_history())
        else:
            await self.refresh_radar()

    async def refresh_radar(self):
        settings = self.settings
        if settings in self.pending_radar:
            return
        self.pending_radar.add(settings)
        self.radar_error = None
        if self.screen != "trends":
            self.render()
        try:
            hits = await asyncio.to_thread(recent_hits, settings, austria_today())
            if settings == self.settings:
                self.hits = hits
                self.last_update = datetime.now(AUSTRIA)
                if not any(hit.observation.id == self.active_id for hit in hits):
                    self.active_id = None
        except FeedError as error:
            if settings == self.settings:
                self.radar_error = str(error)
        finally:
            self.pending_radar.discard(settings)
            if settings == self.settings and self.screen != "trends":
                self.render()

    def history_key(self, today):
        ids = (self.trend_species,) if self.trend_species else tuple(sorted(self.settings.watchlist))
        months = tuple(completed_months(today, self.month_count))
        return ids, months, self.settings.demo

    async def load_history(self, force=False):
        today = austria_today()
        key = self.history_key(today)
        if key in self.pending_history or (key in self.history_cache and not force):
            return
        self.pending_history.add(key)
        self.history_errors.pop(key, None)
        self.render()
        ids, months, demo = key
        try:
            self.history_cache[key] = await asyncio.to_thread(monthly_counts, ids, list(months), today, demo)
        except FeedError as error:
            self.history_errors[key] = str(error)
        finally:
            self.pending_history.discard(key)
            if self.screen == "trends" and key == self.history_key(austria_today()):
                self.render()

    async def navigate(self, screen):
        if screen == self.screen:
            return
        self.screen = screen
        self.render()
        await self.body.scroll_to(offset=0, duration=0)
        if screen == "trends":
            await self.load_history()

    async def toggle_mode(self, _):
        await self.update_settings(replace(self.settings, demo=not self.settings.demo))

    async def refresh(self, _):
        if self.screen == "trends":
            await self.load_history(force=True)
        else:
            await self.refresh_radar()

    def render(self):
        if not self.connected:
            return
        self.sidebar.visible = self.wide
        self.topbar.visible = not self.wide
        if self.wide:
            self.sidebar.content = self.desktop_navigation()
        else:
            self.topbar.content = self.compact_navigation()

        name, _, description = NAVIGATION[self.screen]
        busy = (
            self.history_key(austria_today()) in self.pending_history if self.screen == "trends"
            else self.settings in self.pending_radar
        )
        if self.screen == "radar":
            content = self.radar_view()
        elif self.screen == "trends":
            content = self.trends_view()
        else:
            content = self.red_list_view()
        self.body.controls = [
            ft.Container(
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Column([title(name, 34), text(description, 14, MUTED)], spacing=4, expand=True),
                                ft.IconButton(
                                    ft.Icons.REFRESH, icon_color=MOSS, tooltip="Refresh data",
                                    style=ft.ButtonStyle(bgcolor=PAPER, side=ft.BorderSide(1, LINE)),
                                    disabled=busy, on_click=self.refresh,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        *content,
                    ],
                    spacing=16,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                padding=ft.Padding.symmetric(horizontal=30 if self.wide else 16, vertical=25),
            )
        ]
        self.page.update()

    def brand(self):
        return ft.Row(
            [
                icon_tile(ft.Icons.RADAR, PINE, LIME),
                ft.Column([title("BirdRadar", 20, PAPER), text("Austria", 12, LIGHT_MOSS)], spacing=0),
            ],
            spacing=10,
        )

    def nav_item(self, key, compact=False):
        label, icon, _ = NAVIGATION[key]
        active = self.screen == key

        async def select(_):
            await self.navigate(key)

        if compact:
            return ft.IconButton(
                icon, tooltip=label, icon_color=LIME if active else LIGHT_MOSS,
                selected=active, on_click=select,
            )
        return ft.TextButton(
            label, icon=icon, on_click=select, height=45,
            style=ft.ButtonStyle(
                color=LIME if active else "#D3E3DA", bgcolor="#28463A" if active else None,
                alignment=ft.Alignment.CENTER_LEFT, shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(horizontal=12),
            ),
        )

    def desktop_navigation(self):
        return ft.Container(
            ft.Column(
                [
                    self.brand(),
                    ft.Container(height=19),
                    *[self.nav_item(key) for key in NAVIGATION],
                    ft.Container(expand=True),
                    ft.Container(
                        ft.Column(
                            [
                                ft.Row([dot(LIME if not self.settings.demo else "#EFC67C"),
                                        text("Demo data" if self.settings.demo else "Live data", 13, PAPER)], spacing=8),
                                text("Sample sightings" if self.settings.demo else "iNaturalist · refreshes every 5 min",
                                     11, LIGHT_MOSS),
                                ft.TextButton(
                                    "Switch to live" if self.settings.demo else "Try offline demo",
                                    icon=ft.Icons.SWAP_HORIZ, on_click=self.toggle_mode,
                                    style=ft.ButtonStyle(color=LIME, padding=0, alignment=ft.Alignment.CENTER_LEFT),
                                ),
                            ],
                            spacing=4,
                        ),
                        padding=12, border_radius=12, bgcolor="#203C32",
                    ),
                ],
                spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=ft.Padding(16, 24, 16, 20),
        )

    def compact_navigation(self):
        return ft.Container(
            ft.Row(
                [
                    self.brand(),
                    ft.Row(
                        [
                            *[self.nav_item(key, compact=True) for key in NAVIGATION],
                            ft.IconButton(
                                ft.Icons.SWAP_HORIZ, icon_color=LIME if self.settings.demo else LIGHT_MOSS,
                                tooltip="Switch to live data" if self.settings.demo else "Try offline demo",
                                on_click=self.toggle_mode,
                            ),
                        ],
                        spacing=0,
                    ),
                ],
                wrap=True, spacing=8, alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        )

    def banner(self, *, history=False):
        key = self.history_key(austria_today()) if history else None
        error = self.history_errors.get(key) if history else self.radar_error
        if error:
            cached = key in self.history_cache if history else self.hits is not None
            message = f"{error} Showing the last successful result." if cached else error
            return ft.Container(
                ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, color=AMBER, size=19),
                        text(message, 13, AMBER, expand=True)], spacing=9),
                padding=12, border_radius=10, bgcolor="#FFF0DC",
            )
        if self.settings.demo:
            message = (
                "Demo mode · Illustrative monthly counts."
                if history else "Demo mode · Illustrative sightings around Vienna."
            )
            return ft.Container(
                ft.Row([ft.Icon(ft.Icons.SCIENCE_OUTLINED, color=AMBER, size=18),
                        text(message, 13, AMBER, expand=True)], spacing=8),
                padding=11, border_radius=10, bgcolor="#FFF0DC",
            )
        return ft.Container(visible=False)

    def radar_scope(self):
        s = self.settings
        return panel(
            ft.Row(
                [
                    ft.TextButton(s.center_name, icon=ft.Icons.PLACE_OUTLINED, on_click=self.open_location),
                    pill(f"{s.radius} km radius", icon=ft.Icons.ADJUST),
                    pill(f"Last {s.days} days", icon=ft.Icons.CALENDAR_TODAY_OUTLINED),
                    ft.IconButton(ft.Icons.TUNE, tooltip="Edit location, radius and date range",
                                  on_click=self.open_location, icon_color=MOSS),
                    action("Edit watchlist", ft.Icons.BOOKMARK_BORDER, self.open_watchlist),
                ],
                wrap=True, spacing=10, run_spacing=8,
            ),
            padding=9,
        )

    def radar_view(self):
        hits = self.hits or []
        value = lambda n: f"{n:,}" if self.hits is not None else "–"
        return [
            self.radar_scope(),
            self.banner(),
            ft.ResponsiveRow(
                [
                    metric("Sightings in range", value(len(hits)), ft.Icons.TRAVEL_EXPLORE, THREE_COL),
                    metric("Species detected", value(len(present_species(hits))), ft.Icons.ECO_OUTLINED, THREE_COL),
                    metric("Species on watchlist", str(len(self.settings.watchlist)), ft.Icons.BOOKMARK_BORDER, THREE_COL),
                ],
                spacing=14, run_spacing=12,
            ),
            ft.ResponsiveRow(
                [self.radar_card(hits), self.sightings_card(hits)], spacing=14, run_spacing=14,
            ),
        ]

    def radar_card(self, hits):
        categories = status_counts(present_species(hits))
        map_legend = ft.Row(
            [
                ft.Row([dot(LIME), text("Your location", 12, LIGHT_MOSS)], tight=True, spacing=7),
                ft.Row(
                    [ft.Container(width=12, height=2, bgcolor=STATE_BORDER), text("State borders", 12, LIGHT_MOSS)],
                    tight=True, spacing=5,
                ),
                ft.Row(
                    [ft.Container(width=12, height=2, bgcolor=WATER_COLOR), text("Rivers & lakes", 12, LIGHT_MOSS)],
                    tight=True, spacing=5,
                ),
            ],
            wrap=True, spacing=12, run_spacing=8,
        )
        sighting_legend = ft.Row(
            [
                ft.Row(
                    [dot(status.marker), text(code, 12, LIGHT_MOSS)],
                    tight=True, spacing=5, tooltip=status.name,
                )
                for code, status in STATUSES.items() if code in categories
            ],
            wrap=True, spacing=12, run_spacing=8, visible=bool(categories),
        )
        return ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [title("Radar map", 20, PAPER, expand=True),
                         pill(f"{self.settings.radius} KM", LIME, "#2E4B3D")],
                    ),
                    radar_plot(hits, self.settings, self.active_id, self.pick_sighting),
                    ft.Column([map_legend, sighting_legend], spacing=5),
                    text(
                        f"Showing the nearest 250 of {len(hits):,} sightings" if len(hits) > 250
                        else "Select a point for sighting details" if hits
                        else "Public observations appear here",
                        11, LIGHT_MOSS,
                    ),
                    ft.Text(
                        spans=[
                            ft.TextSpan("© Statistik Austria", url=STATE_SOURCE),
                            ft.TextSpan(" (CC BY 4.0)", url=ATTRIBUTION_LICENSE),
                            ft.TextSpan(" · Waterways "),
                            ft.TextSpan("Natural Earth", url=WATER_SOURCE),
                        ],
                        color=LIGHT_MOSS, size=10,
                    ),
                ],
                spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=20,
            border_radius=ROUNDING,
            bgcolor=PINE,
            gradient=ft.RadialGradient(colors=["#254D3C", "#122D26"], center=ft.Alignment.CENTER, radius=0.73),
            col={"xs": 12, "md": 6},
        )

    def sightings_card(self, hits):
        async def change_sort(event):
            self.sighting_sort = event.control.value
            self.sighting_page = 0
            self.render()

        order = ft.Dropdown(
            value=self.sighting_sort, width=125, dense=True, text_size=12,
            options=[ft.DropdownOption("nearest", "Nearest"), ft.DropdownOption("newest", "Newest")],
            on_select=change_sort, visible=bool(hits),
        )
        rows = [ft.Row([title("Nearby sightings", 20, expand=True), order])]
        if hits:
            selected_hit = next((hit for hit in hits if hit.observation.id == self.active_id), None)
            if selected_hit:
                rows.append(species_photo_panel(
                    selected_hit.observation.species, "Selected sighting", self.show_bird_photo,
                ))
            ordered = (
                sorted(hits, key=lambda hit: (hit.observation.observed_on, -hit.distance), reverse=True)
                if self.sighting_sort == "newest" else hits
            )
            pages = math.ceil(len(ordered) / PAGE_SIZE)
            self.sighting_page = min(self.sighting_page, pages - 1)
            offset = self.sighting_page * PAGE_SIZE
            rows.extend(self.sighting_row(hit) for hit in ordered[offset:offset + PAGE_SIZE])
            rows.append(self.sighting_pager(offset, len(ordered), pages))
        else:
            if not self.settings.watchlist:
                heading, message = "Your watchlist is empty", "Choose the birds you want on your radar."
            elif self.radar_error:
                heading, message = "Sightings unavailable", "Refresh to try again or switch to the demo."
            elif self.hits is None:
                heading, message = "Checking the radar", "Loading recent sightings for your watchlist."
            else:
                heading, message = "No sightings in range", "Adjust the radius, time window or watchlist."
            rows.append(ft.Container(empty_state(ft.Icons.RADAR, heading, message), height=248))

        if self.last_update and not self.settings.demo:
            rows.append(text(f"iNaturalist · updated {self.last_update:%d %b, %H:%M} (Austria)", 11, MUTED))
        return panel(
            ft.Column(rows, spacing=5, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            padding=19, col={"xs": 12, "md": 6},
        )

    def sighting_row(self, hit):
        item = hit.observation

        async def select(_):
            await self.pick_sighting(item.id)

        return ft.Container(
            ft.Row(
                [
                    dot(STATUSES[item.species.status].marker, 10),
                    ft.Column(
                        [
                            text(item.species.english, 14, weight=ft.FontWeight.W_700,
                                 max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            text(f"{item.place} · {item.observed_on:%d %b}", 12, MUTED,
                                 max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ],
                        spacing=2, expand=True,
                    ),
                    status_badge(item.species.status),
                    text(distance_label(hit.distance), 12, MOSS, weight=ft.FontWeight.W_600),
                ],
                spacing=9,
            ),
            padding=ft.Padding.symmetric(horizontal=9, vertical=10),
            bgcolor=SOFT if self.active_id == item.id else "#F6F8F3",
            border_radius=9, on_click=select, ink=True,
        )

    def sighting_pager(self, offset, total, pages):
        async def prev(_):
            self.sighting_page -= 1
            self.render()

        async def next_page(_):
            self.sighting_page += 1
            self.render()

        return ft.Row(
            [
                text(f"{offset + 1}–{min(total, offset + PAGE_SIZE)} of {total:,}", 12, MUTED, expand=True),
                ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Previous sightings", icon_size=19,
                              disabled=self.sighting_page == 0, on_click=prev),
                ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Next sightings", icon_size=19,
                              disabled=self.sighting_page + 1 >= pages, on_click=next_page),
            ],
            spacing=0,
        )

    async def pick_sighting(self, record_id):
        hit = next((hit for hit in self.hits or [] if hit.observation.id == record_id), None)
        if not hit:
            return
        self.active_id = record_id
        self.render()
        item = hit.observation
        species = item.species
        photo = BIRD_PHOTOS[species.taxon_id]
        controls = [
            ft.Image(
                src=photo.asset, height=180, fit=ft.BoxFit.CONTAIN,
                border_radius=8, semantics_label=f"Species photo of {species.english}",
                error_content=text("Photo unavailable", 13, MUTED),
            ),
            photo_credit(photo, label="Species photo by", size=11),
            text(f"{species.scientific} · {species.german}", 13, MUTED, italic=True),
            text(f"{item.observed_on:%d %B %Y} · {item.place}"),
            text(f"{distance_label(hit.distance)} from {self.settings.center_name}"),
            ft.Row([status_badge(species.status), text(STATUSES[species.status].name, 13)]),
        ]
        actions = [ft.TextButton("Close", on_click=self.close_dialog)]
        if self.settings.demo:
            controls.append(text("Illustrative sighting", 12, AMBER))
        else:
            actions.append(ft.TextButton("View on iNaturalist", icon=ft.Icons.OPEN_IN_NEW,
                                         url=f"https://www.inaturalist.org/observations/{item.id}"))
        self.page.show_dialog(
            ft.AlertDialog(
                title=title(species.english, 25),
                content=ft.Column(
                    controls, spacing=11, tight=True, width=350,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                actions=actions,
                scrollable=True,
            )
        )

    async def close_dialog(self, _):
        self.page.pop_dialog()

    async def open_location(self, _):
        s = self.settings
        custom_key = "custom"
        is_custom = s.center_name not in CITIES
        latitude = ft.TextField(label="Latitude", value=str(s.latitude), dense=True, expand=True)
        longitude = ft.TextField(label="Longitude", value=str(s.longitude), dense=True, expand=True)
        coordinates = ft.Row([latitude, longitude], visible=is_custom, spacing=10)

        async def choose_city(event):
            coordinates.visible = event.control.value == custom_key
            self.page.update()

        city = ft.Dropdown(
            label="Radar center",
            value=custom_key if is_custom else s.center_name,
            options=[*(ft.DropdownOption(name, name) for name in CITIES),
                     ft.DropdownOption(custom_key, "Custom coordinates")],
            on_select=choose_city,
        )
        radius_value = text(f"{s.radius} km", 14, MOSS, weight=ft.FontWeight.W_700)

        async def change_radius(event):
            radius_value.value = f"{round(event.control.value)} km"
            radius_value.update()

        radius = ft.Slider(
            min=MIN_RADIUS, max=MAX_RADIUS, divisions=(MAX_RADIUS - MIN_RADIUS) // 5,
            value=s.radius, label="{value} km", on_change=change_radius,
        )
        window = ft.Dropdown(
            label="Sighting window", value=str(s.days),
            options=[ft.DropdownOption(str(days), f"Last {days} days") for days in WINDOWS],
        )
        error = text("", 12, "#922748", visible=False)

        async def save(_):
            try:
                if city.value == custom_key:
                    lat = parse_coordinate(latitude.value or "", 90)
                    lng = parse_coordinate(longitude.value or "", 180)
                    label = "Custom location"
                else:
                    label = city.value
                    lat, lng = CITIES[label]
                settings = replace(
                    s, center_name=label, latitude=lat, longitude=lng,
                    radius=round(radius.value), days=valid_choice(int(window.value), WINDOWS),
                )
            except (KeyError, TypeError, ValueError):
                error.value = "Enter a latitude from −90 to 90 and a longitude from −180 to 180."
                error.visible = True
                error.update()
                return
            self.page.pop_dialog()
            await self.update_settings(settings)

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=title("Radar settings", 24),
                content=ft.Column(
                    [
                        city,
                        coordinates,
                        ft.Row([text("Search radius", 14, expand=True), radius_value]),
                        radius,
                        window,
                        error,
                    ],
                    width=410, spacing=14, tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                actions=[ft.TextButton("Cancel", on_click=self.close_dialog),
                         action("Apply settings", ft.Icons.CHECK, save)],
            )
        )

    async def open_watchlist(self, _):
        selected = set(self.settings.watchlist)
        tally = text("", 13, MOSS, weight=ft.FontWeight.W_700)
        catalog = ft.ListView(height=290, spacing=0)
        by_name = sorted(SPECIES.values(), key=lambda species: species.english.casefold())
        status_rank = {code: rank for rank, code in enumerate(STATUSES)}
        by_endangerment = sorted(by_name, key=lambda species: status_rank[species.status])

        def update_tally():
            tally.value = f"{len(selected)} selected"

        async def change_selection(event):
            taxon_id = event.control.data
            if event.control.value:
                selected.add(taxon_id)
            else:
                selected.discard(taxon_id)
            update_tally()
            tally.update()

        def filter_catalog():
            tokens = (search_field.value or "").casefold().split()
            ordered_species = by_endangerment if sort_order.value == "endangerment" else by_name
            catalog.controls = []
            for species in ordered_species:
                searchable = f"{species.english} {species.german} {species.scientific}".casefold()
                if all(token in searchable for token in tokens):
                    catalog.controls.append(
                        ft.Row(
                            [
                                ft.Checkbox(
                                    label=species.english, value=species.taxon_id in selected,
                                    data=species.taxon_id, tooltip=f"{species.german} · {species.scientific}",
                                    on_change=change_selection, expand=True,
                                ),
                                status_badge(species.status),
                            ],
                            spacing=4,
                        )
                    )
            if not catalog.controls:
                catalog.controls.append(text("No birds match your search.", 13, MUTED))

        async def update_catalog(_):
            filter_catalog()
            catalog.update()
            await catalog.scroll_to(offset=0)

        def refresh_selection():
            update_tally()
            filter_catalog()
            self.page.update()

        async def select_all(_):
            selected.update(SPECIES)
            refresh_selection()

        async def deselect_all(_):
            selected.clear()
            refresh_selection()

        async def save(_):
            self.page.pop_dialog()
            await self.update_settings(replace(
                self.settings, watchlist=tuple(taxon_id for taxon_id in SPECIES if taxon_id in selected),
            ))

        search_field = ft.TextField(
            hint_text="Search", expand=True,
            prefix_icon=ft.Icons.SEARCH, on_change=update_catalog, dense=True,
        )
        sort_order = ft.Dropdown(
            label="Sort by", tooltip="Sort birds", value="name", width=165,
            dense=True, text_size=13, content_padding=10,
            options=[
                ft.DropdownOption("name", "Name (A–Z)"),
                ft.DropdownOption("endangerment", "Endangerment"),
            ],
            on_select=update_catalog,
        )
        update_tally()
        filter_catalog()
        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=title("Edit watchlist", 24),
                content=ft.Column(
                    [
                        ft.Row([search_field, sort_order], spacing=8),
                        ft.Row(
                            [
                                tally,
                                ft.TextButton(
                                    "Select all", on_click=select_all,
                                    tooltip="Select every bird in the catalog",
                                ),
                                ft.TextButton(
                                    "Deselect all", on_click=deselect_all,
                                    tooltip="Clear every bird from the watchlist",
                                ),
                            ],
                            spacing=4, wrap=True,
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        catalog,
                    ],
                    width=450, spacing=11, tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                actions=[ft.TextButton("Cancel", on_click=self.close_dialog),
                         action("Save watchlist", ft.Icons.CHECK, save)],
            )
        )

    def trends_view(self):
        key = self.history_key(austria_today())
        ids, months, _ = key
        counts = self.history_cache.get(key)

        async def change_period(event):
            self.month_count = int(event.control.value)
            self.render()
            await self.load_history()

        async def change_species(event):
            value = event.control.value
            self.trend_species = int(value) if value != "all" else None
            self.render()
            await self.load_history()

        filters = panel(
            ft.Row(
                [
                    ft.Dropdown(
                        label="Species", value=str(self.trend_species) if self.trend_species else "all",
                        options=[
                            ft.DropdownOption("all", "Entire watchlist"),
                            *(ft.DropdownOption(str(item), SPECIES[item].english) for item in self.settings.watchlist),
                        ],
                        on_select=change_species, width=222, dense=True,
                    ),
                    ft.Dropdown(
                        label="Time period", value=str(self.month_count),
                        options=[ft.DropdownOption(str(period), f"{period} months") for period in PERIODS],
                        on_select=change_period, width=153, dense=True,
                    ),
                    ft.TextButton("Edit watchlist", icon=ft.Icons.BOOKMARK_BORDER, on_click=self.open_watchlist),
                ],
                wrap=True, spacing=12, run_spacing=8,
            ),
            padding=12,
        )
        total = sum(counts) if counts else 0
        peak = months[counts.index(max(counts))].strftime("%b %Y") if counts and total else "–"
        species_metric = (
            species_photo_panel(SPECIES[ids[0]], "Species in view", self.show_bird_photo, col=THREE_COL)
            if len(ids) == 1
            else metric("Species in view", str(len(ids)), ft.Icons.ECO_OUTLINED, THREE_COL)
        )
        metrics = ft.ResponsiveRow(
            [
                metric("Reports in period", f"{total:,}" if counts is not None else "–",
                       ft.Icons.FORMAT_LIST_BULLETED, THREE_COL),
                metric("Peak month", peak, ft.Icons.TRENDING_UP, THREE_COL),
                species_metric,
            ],
            spacing=14, run_spacing=12,
        )
        if not ids:
            chart = empty_state(ft.Icons.BOOKMARK_BORDER, "Your watchlist is empty",
                                "Add species to see how their reports vary by month.")
        elif counts is not None:
            chart = migration_line(list(months), counts)
        elif key in self.history_errors:
            chart = empty_state(ft.Icons.SHOW_CHART, "Monthly counts unavailable", "Refresh to try again.")
        else:
            chart = empty_state(ft.Icons.SHOW_CHART, "Loading monthly counts", "Fetching reports across Austria.")
        chart_card = panel(
            ft.Column(
                [
                    ft.Row(
                        [title("Sighting reports by month", 20, expand=True),
                         pill("Austria", icon=ft.Icons.PUBLIC)],
                    ),
                    text(f"{months[0]:%b %Y} to {months[-1]:%b %Y} · Completed months", 13, MUTED),
                    ft.Container(chart, height=300),
                    text(
                        "Observation counts reflect reporting effort and seasonal activity. "
                        "Live mode uses iNaturalist research-grade observations.",
                        12, MUTED,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=12,
            )
        )
        return [filters, self.banner(history=True), metrics, chart_card]

    def red_list_view(self):
        present = present_species(self.hits or [])
        scoped_birds = present if self.red_list_in_range else [
            item for item in SPECIES.values() if item.taxon_id in self.settings.watchlist
        ]
        counts = status_counts(scoped_birds)
        total = len(scoped_birds)
        threatened = sum(counts[code] for code in THREATENED)
        scope_available = not self.red_list_in_range or self.hits is not None
        if self.status_filter not in counts:
            self.status_filter = None

        async def change_view(event):
            self.red_list_in_range = "in-range" in event.control.selected
            self.status_filter = None
            self.render()

        scope = ft.Row([
            ft.SegmentedButton(
                segments=[ft.Segment("watchlist", label="Watchlist"), ft.Segment("in-range", label="In range")],
                selected=["in-range" if self.red_list_in_range else "watchlist"],
                show_selected_icon=False,
                on_change=change_view,
            ),
        ])
        metrics = ft.ResponsiveRow(
            [
                metric("Species detected" if self.red_list_in_range else "Species on watchlist",
                       str(total) if scope_available else "–",
                       ft.Icons.ECO_OUTLINED, THREE_COL),
                metric("Threatened species", str(threatened) if scope_available else "–",
                       ft.Icons.MONITOR_HEART_OUTLINED, THREE_COL),
                metric("Categories represented", str(len(counts)) if scope_available else "–",
                       ft.Icons.BAR_CHART, THREE_COL),
            ],
            spacing=14, run_spacing=12,
        )

        async def filter_category(code):
            self.status_filter = code if self.status_filter != code else None
            self.render()

        async def clear_filter(_):
            await filter_category(None)

        distribution = [
            title("Status distribution", 20),
            text("Select a conservation category to filter the photos.", 13, MUTED),
        ]
        if total:
            distribution.extend(
                self.status_bar(code, counts[code], total, filter_category)
                for code in STATUSES if counts[code]
            )
        else:
            if not self.red_list_in_range:
                message = "Use Edit watchlist to choose birds to summarize."
            elif not scope_available:
                message = "Refresh to check the radar." if self.radar_error else "Waiting for radar data."
            else:
                message = "Species appear when your radar finds sightings in range."
            distribution.append(empty_state(ft.Icons.ECO_OUTLINED, "No species to summarize", message))
        distribution.append(
            ft.TextButton("Austrian breeding-bird Red List (2017)",
                          icon=ft.Icons.OPEN_IN_NEW, url=RED_LIST_URL)
        )

        birds = scoped_birds
        if self.status_filter:
            birds = [item for item in birds if item.status == self.status_filter]
        present_ids = {item.taxon_id for item in present}

        species_rows = [
            ft.Row(
                [
                    title("Birds in range" if self.red_list_in_range else "Birds on your list", 20, expand=True),
                    pill(f"{len(birds)} species" if scope_available else "–"),
                ]
            ),
        ]
        if self.status_filter:
            species_rows.append(
                ft.Row(
                    [text(STATUSES[self.status_filter].name, 13, MUTED, expand=True),
                     ft.TextButton("Clear filter", on_click=clear_filter)],
                )
            )
        if birds:
            species_rows.append(text("Select a bird to view its photo and credits.", 12, MUTED))
            species_rows.extend(
                self.red_list_bird(item, not self.red_list_in_range and item.taxon_id in present_ids)
                for item in birds
            )
        else:
            if not self.red_list_in_range:
                message = "Use Edit watchlist to choose birds to display."
            elif scope_available:
                message = "No matching observations to list."
            else:
                message = "Radar results are unavailable." if self.radar_error else "Waiting for radar data."
            species_rows.append(text(message, 13, MUTED))
        columns = ft.ResponsiveRow(
            [
                panel(ft.Column(distribution, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                      col={"xs": 12, "md": 6}),
                panel(ft.Column(species_rows, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                      col={"xs": 12, "md": 6}),
            ],
            spacing=14, run_spacing=14,
        )
        return [self.radar_scope(), self.banner(), scope, metrics, columns]

    async def show_bird_photo(self, event):
        item = SPECIES[event.control.data]
        photo = BIRD_PHOTOS[item.taxon_id]
        self.page.show_dialog(
            ft.AlertDialog(
                title=title(item.english, 24),
                content=ft.Column(
                    [
                        ft.Image(
                            src=photo.asset, height=235, fit=ft.BoxFit.CONTAIN,
                            semantics_label=f"Photo of {item.english}",
                            error_content=text("Photo unavailable", 13, MUTED),
                        ),
                        text(f"{item.scientific} · {item.german}", 13, MUTED, italic=True),
                        text(f"Photo by {photo.creator}", 13),
                        ft.Text(
                            spans=[ft.TextSpan(photo.license_name, url=photo.license_url)],
                            color=MOSS, size=12,
                        ),
                    ],
                    width=410, spacing=10, tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                actions=[
                    ft.TextButton("Original photo", icon=ft.Icons.OPEN_IN_NEW, url=photo.source_url),
                    ft.TextButton("Close", on_click=self.close_dialog),
                ],
            )
        )

    def red_list_bird(self, item: Species, detected: bool) -> ft.Container:
        photo = BIRD_PHOTOS[item.taxon_id]
        return ft.Container(
            ft.Row(
                [
                    ft.Image(
                        src=photo.asset, width=114, height=84, fit=ft.BoxFit.COVER,
                        border_radius=8, exclude_from_semantics=True,
                        error_content=ft.Icon(ft.Icons.PHOTO_OUTLINED, color=MUTED),
                    ),
                    ft.Column(
                        [
                            title(item.english, 15),
                            text(item.scientific, 12, MUTED, italic=True),
                            ft.Row(
                                [status_badge(item.status), text("In range", 11, MOSS, visible=detected)],
                                wrap=True, spacing=7, run_spacing=4,
                            ),
                        ],
                        spacing=4, expand=True,
                    ),
                ],
                spacing=11,
            ),
            padding=8, bgcolor="#F6F8F3", border_radius=10,
            tooltip=f"View photo of {item.english}", data=item.taxon_id,
            on_click=self.show_bird_photo, ink=True,
        )

    def status_bar(self, code, count, total, on_select):
        status = STATUSES[code]

        async def click(_):
            await on_select(code)

        return ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [status_badge(code), text(status.name, 13, expand=True),
                         text(str(count), 14, status.color, weight=ft.FontWeight.W_700)],
                        spacing=8,
                    ),
                    ft.ProgressBar(value=count / total, color=status.color, bgcolor=status.surface, height=8),
                ],
                spacing=7, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=9, border_radius=8, bgcolor=status.surface if self.status_filter == code else "#F6F8F3",
            tooltip=f"Filter {status.name}: {count} of {total} species",
            on_click=click, ink=True,
        )
