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

- **Field radar.** Build a watchlist from 39 birds. Set a center using an Austrian city or custom coordinates, choose a radius from 5 to 250 km, and show sightings from the past 7, 14, or 30 days. The app refreshes every five minutes in live mode. Select a sighting or a point on the range plot to view its details.
- **Migration trends.** Explore monthly report totals for one species or the entire watchlist across Austria. Choose 12, 24, or 36 completed months. Hover over or tap the line to see a month's count.
- **Austrian Red List.** The bar chart counts each detected species once. Select a bar to filter the species list. Categories describe breeding populations in Austria, so a migrant can still be observed even if its Austrian breeding population is classified as regionally extinct.

The watchlist, radar settings, and data mode are saved locally on the device or in the browser. The offline demo uses illustrative sightings around Vienna and illustrative monthly counts.

## Data sources

- [iNaturalist API](https://api.inaturalist.org/v1/docs/) supplies research-grade reports. Live mode needs an internet connection and uses the public API without an API key. The radar uses public, unobscured coordinates and filters them with great-circle distance. Trend counts reflect reporting effort as well as seasonal activity.
- The bundled catalog uses the [Austrian Environment Agency's 2017 breeding-bird Red List](https://www.umweltbundesamt.at/umweltthemen/naturschutz/rotelisten/rote-listen-gefaehrdeter-tierarten/voegel), based on the assessment by Dvorak et al. The catalog matches assessment entries to iNaturalist taxa by scientific name, including the synonym `Anas querquedula` for `Spatula querquedula`.
