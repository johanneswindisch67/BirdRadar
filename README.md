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

## Data sources

- [iNaturalist API](https://api.inaturalist.org/v1/docs/) supplies research-grade reports. Live mode needs an internet connection and uses the public API without an API key. The radar uses public, unobscured coordinates and filters them with great-circle distance. Trend counts reflect reporting effort as well as seasonal activity.
- The bundled catalog includes frequently reported species from iNaturalist’s research-grade Austrian observations. Conservation status comes from the 2017 Austrian breeding-bird assessment by Dvorak et al. The catalog matches entries by scientific name and accounts for taxonomic synonyms. [Austrian breeding-bird Red List](https://www.umweltbundesamt.at/umweltthemen/naturschutz/rotelisten/rote-listen-gefaehrdeter-tierarten/voegel)
- The basemap uses ÖSTAT NUTS 2 boundaries dated January 2026. BirdRadar simplified the geometries for display. Datenquelle: Statistik Austria – data.statistik.gv.at. [Regional boundaries](https://data.statistik.gv.at/web/meta.jsp?dataset=OGDEXT_REG_SRV_1) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- River and lake geometries are selected and clipped from [Natural Earth's public-domain 1:10m physical vectors](https://www.naturalearthdata.com/downloads/10m-physical-vectors/).
- Bird photos are bundled for offline viewing. Select a bird to see the photo in its original framing, with the photographer, source, and license. The list thumbnails are cropped to fit. [iNaturalist Open Data](https://github.com/inaturalist/inaturalist-open-data) · [Individual photo credits](birdradar/photo_credits.json)
