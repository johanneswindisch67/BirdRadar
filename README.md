# BirdRadar

BirdRadar is a Python and Flet app for following bird sightings and seasonal migration in Austria.

## Run locally

Use Python 3.10 or later and run these commands from this directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Pass `--demo` to use sample data or `--web` to open the app in a local browser. The first desktop launch may download the Flet client. Once the Python dependencies are installed, `--web --demo` works offline. On macOS and Linux, use `.venv/bin/python` after creating the virtual environment.

## Features

- **Field radar.** Build a watchlist from 104 bird species. Set a center using an Austrian city or custom coordinates, choose a radius from 5 to 250 km, and show sightings from the past 7, 14, or 30 days. The offline radar map shows Austrian state borders, major rivers, and lakes. Select a sighting or a point on the map to see its details and a photo of the species. The selected bird’s photo also appears under **Nearby sightings**. The app refreshes every five minutes in live mode.
- **Migration trends.** Explore monthly report totals for one species or the entire watchlist across Austria. When one species is in view, select its photo in the **Species in view** card to enlarge it. Choose 12, 24, or 36 completed months. Hover over or tap the line to see a month's count.
- **Austrian Red List.** Browse photos, common names, scientific names, and conservation status for birds on your watchlist or in range. The bar chart counts each species once in the selected view. Select a bar to filter the photos by conservation category. Categories describe breeding populations in Austria, so a migrant can still be observed even if its Austrian breeding population is classified as regionally extinct.

The watchlist, radar settings, and data mode are saved locally on the device or in the browser. The offline demo uses illustrative sightings around Vienna and illustrative monthly counts.

## How the radar map works

The radar loads sightings when the app starts, when radar settings change, and when you refresh the radar. Live mode also refreshes every five minutes. The basemap is bundled with the app and works offline in both modes.

```mermaid
flowchart TD
    Settings["Use the selected center, radius, date window, and watchlist"] --> Watchlist{"Watchlist empty?"}
    Watchlist -->|Yes| Empty["Use an empty sightings list"]
    Watchlist -->|No| Mode{"Data mode?"}
    Mode -->|Live| Fetch["Fetch research-grade iNaturalist observations in Austria"]
    Fetch --> Public["Keep observations with public, unobscured coordinates"]
    Mode -->|Demo| Demo["Load illustrative sightings around Vienna"]
    Public --> Filter["Keep sightings that match the watchlist, date window, and radius"]
    Demo --> Filter
    Filter --> Hits["Sort in-range sightings by distance"]
    Empty --> Map
    Empty --> Nearby
    Hits --> Map["Draw radar rings and color markers by Red List status"]
    Hits --> Nearby["Update counts and the Nearby sightings list"]
    Basemap["Project bundled state borders, major rivers, and lakes"] --> Map
    Map -->|Select a marker| Details["Highlight the sighting and show its details and species photo"]
    Nearby -->|Select a row| Details
```

Map features and sightings use the same distance-and-bearing calculation and the same map scale, so markers align with the basemap. The map shows up to 250 sightings, prioritizing the nearest and keeping the selected sighting visible. **Nearby sightings** still includes every result. When a live refresh fails, the radar displays an error and keeps the last successful results if available.

## Data sources

- [iNaturalist API](https://api.inaturalist.org/v1/docs/) supplies research-grade reports. Live mode needs an internet connection and uses the public API without an API key. The radar uses public, unobscured coordinates and filters them with great-circle distance. Trend counts reflect reporting effort as well as seasonal activity.
- The bundled catalog includes frequently reported species from iNaturalist’s research-grade Austrian observations. Conservation status comes from the 2017 Austrian breeding-bird assessment by Dvorak et al. The catalog matches entries by scientific name and accounts for taxonomic synonyms. [Austrian breeding-bird Red List](https://www.umweltbundesamt.at/umweltthemen/naturschutz/rotelisten/rote-listen-gefaehrdeter-tierarten/voegel)
- The basemap uses ÖSTAT NUTS 2 boundaries dated January 2026. BirdRadar simplified the geometries for display. Datenquelle: Statistik Austria – data.statistik.gv.at. [Regional boundaries](https://data.statistik.gv.at/web/meta.jsp?dataset=OGDEXT_REG_SRV_1) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- River and lake geometries are selected and clipped from [Natural Earth's public-domain 1:10m physical vectors](https://www.naturalearthdata.com/downloads/10m-physical-vectors/).
- Bird photos are bundled for offline viewing. Select a bird to see the photo in its original framing, with the photographer, source, and license. The list thumbnails are cropped to fit. [iNaturalist Open Data](https://github.com/inaturalist/inaturalist-open-data) · [Individual photo credits](birdradar/photo_credits.json)

## Development prompts

The initial build request referred to the requirements in `BirdRadar_Windisch_Eller.pdf`. These are the prompts that shaped the app, in the order they were asked.

1. “build a python application with flet that meets the given requirements”
2. “can you add a select all and deselect all to the list of birds”
3. “can you add a map to the radar with state borders, big rivers and lakes”
4. “is it possible to add pictures of the different bird species and add them to the austrian red list feature. display pictures of the selected birds on the list and their names”
5. “modify the status distribution in the red list feature so that it switches between the watchlist and birds in range like the images next to it”
6. “modify migration trends: if only one bird is selected, show its picture above the graph”
7. “put the picture where the species in view is if only one is selected”
8. “if i click on the picture, enlarge it like in the red list feature”
9. “on the field radar, if a sighting is selected, also display the picture of the bird in the overview”
10. “are there any additional apis that feature more species that we can use”
11. “extend the list of species to around 100 with the inaturalist api and add pictures of those too”
12. “add a feature to the selection list to sort by degree of endangerment”
13. “add a few owls and the eagle owl”
