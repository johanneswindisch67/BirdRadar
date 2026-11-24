import argparse
from pathlib import Path

import flet as ft

from birdradar.app import BirdRadar


def main():
    parser = argparse.ArgumentParser(description="Track Austrian bird sightings and migration.")
    parser.add_argument("--demo", action="store_true", help="Start with offline sample data.")
    parser.add_argument("--web", action="store_true", help="Open the local app in a web browser.")
    args = parser.parse_args()

    async def build(page: ft.Page):
        if not args.web:
            page.window.width = 1250
            page.window.height = 820
            page.window.min_width = 420
            page.window.min_height = 550
        await BirdRadar(page).start(args.demo)

    ft.run(
        build,
        name="birdradar",
        host="127.0.0.1" if args.web else None,
        view=ft.AppView.WEB_BROWSER if args.web else ft.AppView.FLET_APP,
        assets_dir=str(Path(__file__).resolve().with_name("assets")),
        no_cdn=True,
    )


if __name__ == "__main__":
    main()
