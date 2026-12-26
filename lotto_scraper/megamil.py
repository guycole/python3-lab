"""Scrape Mega Millions winning numbers and store them in a flat CSV file."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Dict, List
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DRAWING_ENDPOINT = (
    "https://www.megamillions.com/cmspages/utilservice.asmx/GetDrawingPagingData"
)

CSV_FIELDS = [
    "play_date",
    "n1",
    "n2",
    "n3",
    "n4",
    "n5",
    "mega_ball",
    "megaplier",
    "play_date_ticks",
    "updated_time",
]


def fetch_drawings(page_number: int, page_size: int, start_date: str, end_date: str) -> List[Dict]:
    payload = {
        "pageNumber": page_number,
        "pageSize": page_size,
        "startDate": start_date,
        "endDate": end_date,
    }
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        DRAWING_ENDPOINT,
        data=body,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Origin": "https://www.megamillions.com",
            "Referer": "https://www.megamillions.com/Winning-Numbers/Previous-Drawings.aspx",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/127.0.0.0 Safari/537.36"
            ),
            "X-Requested-With": "XMLHttpRequest",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=30) as response:
            outer = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"HTTP error from Mega Millions service: {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error while reaching Mega Millions service: {exc.reason}") from exc

    if "d" not in outer:
        raise RuntimeError("Unexpected response shape: missing 'd' field")

    inner = json.loads(outer["d"])
    return inner.get("DrawingData", [])


def load_existing_ticks(csv_path: Path) -> set[str]:
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return set()

    ticks = set()
    with csv_path.open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            tick = row.get("play_date_ticks")
            if tick:
                ticks.add(tick)
    return ticks


def normalize_row(item: Dict) -> Dict[str, str]:
    return {
        "play_date": item.get("PlayDate", ""),
        "n1": str(item.get("N1", "")),
        "n2": str(item.get("N2", "")),
        "n3": str(item.get("N3", "")),
        "n4": str(item.get("N4", "")),
        "n5": str(item.get("N5", "")),
        "mega_ball": str(item.get("MBall", "")),
        "megaplier": str(item.get("Megaplier", "")),
        "play_date_ticks": str(item.get("PlayDateTicks", "")),
        "updated_time": item.get("UpdatedTime", ""),
    }


def append_new_rows(csv_path: Path, rows: List[Dict[str, str]]) -> int:
    existing_ticks = load_existing_ticks(csv_path)
    new_rows = [row for row in rows if row["play_date_ticks"] not in existing_ticks]

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    should_write_header = (not csv_path.exists()) or csv_path.stat().st_size == 0

    with csv_path.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        if should_write_header:
            writer.writeheader()
        writer.writerows(new_rows)

    return len(new_rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape Mega Millions winning numbers and store them in a CSV flat file."
    )
    parser.add_argument(
        "--output",
        default=str(Path(__file__).with_name("mega_millions_winning_numbers.csv")),
        help="Path to output CSV file.",
    )
    parser.add_argument("--page-number", type=int, default=1, help="Result page number.")
    parser.add_argument(
        "--page-size",
        type=int,
        default=5,
        help="How many drawings to fetch from the winning page service.",
    )
    parser.add_argument(
        "--start-date",
        default="",
        help="Optional start date filter (format used by Mega Millions site, e.g. 08/01/2026).",
    )
    parser.add_argument(
        "--end-date",
        default="",
        help="Optional end date filter (format used by Mega Millions site, e.g. 08/31/2026).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    drawings = fetch_drawings(args.page_number, args.page_size, args.start_date, args.end_date)
    rows = [normalize_row(item) for item in drawings]
    written = append_new_rows(Path(args.output), rows)

    print(f"Fetched {len(rows)} drawing(s); wrote {written} new row(s) to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


#;;; Local Variables: ***
#;;; mode:python ***
#;;; End: ***

