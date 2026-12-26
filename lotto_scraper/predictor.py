import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUTPUT_FIELDS = [
    "play_date",
    "n1",
    "n2",
    "n3",
    "n4",
    "n5",
    "mega_ball",
    "r1",
    "r2",
    "r3",
    "r4",
    "r5",
    "rball",
    "rscore",
    "a1",
    "a2",
    "a3",
    "a4",
    "a5",
    "aball",
    "ascore",
]

DRAW_DAYS = {1, 4}  # Tuesday, Friday
R_FIELDS = ["r1", "r2", "r3", "r4", "r5", "rball"]
A_FIELDS = ["a1", "a2", "a3", "a4", "a5", "aball"]
N_FIELDS = ["n1", "n2", "n3", "n4", "n5"]
R_WHITE_FIELDS = ["r1", "r2", "r3", "r4", "r5"]
A_WHITE_FIELDS = ["a1", "a2", "a3", "a4", "a5"]


class Predictor:
    def parse_args(self) -> argparse.Namespace:
        parser = argparse.ArgumentParser(
            description="Build mega_millions_scores.csv from mega_millions_winning_numbers.csv and warn on missing Tue/Fri draws."
        )
        parser.add_argument(
            "--input",
            default=str(Path(__file__).with_name("mega_millions_winning_numbers.csv")),
            help="Path to source winning numbers CSV.",
        )
        parser.add_argument(
            "--output",
            default=str(Path(__file__).with_name("mega_millions_scores.csv")),
            help="Path to output scores CSV.",
        )
        return parser.parse_args()

    def parse_play_date(self, raw_value: str) -> date:
        if not raw_value:
            raise ValueError("play_date is empty")

        value = raw_value.strip()
        if "T" in value:
            value = value.split("T", 1)[0]

        return date.fromisoformat(value)

    def expected_draw_dates(self, start_date: date, end_date: date) -> list[date]:
        expected: list[date] = []
        current = start_date
        while current <= end_date:
            if current.weekday() in DRAW_DAYS:
                expected.append(current)
            current += timedelta(days=1)
        return expected

    def next_draw_date(self, from_date: date) -> date:
        current = from_date + timedelta(days=1)
        while current.weekday() not in DRAW_DAYS:
            current += timedelta(days=1)
        return current

    def warn_missing_draw_dates(self, draw_dates: set[date]) -> None:
        if not draw_dates:
            return

        min_date = min(draw_dates)
        max_date = max(draw_dates)
        expected = self.expected_draw_dates(min_date, max_date)
        missing = [dt for dt in expected if dt not in draw_dates]

        if not missing:
            return

        print(f"WARNING: Missing {len(missing)} expected Tue/Fri drawing date(s):")
        for missing_date in missing:
            print(f"  {missing_date.isoformat()}")

    def generate_random_pick(self) -> dict[str, str]:
        white_balls = sorted(random.sample(range(1, 71), 5))
        return {
            "r1": str(white_balls[0]),
            "r2": str(white_balls[1]),
            "r3": str(white_balls[2]),
            "r4": str(white_balls[3]),
            "r5": str(white_balls[4]),
            "rball": str(random.randint(1, 24)),
        }

    def ensure_random_pick(self, row: dict[str, str]) -> None:
        if all(str(row.get(field, "")).strip() for field in R_FIELDS):
            return
        row.update(self.generate_random_pick())

    def predictor1(self, _row: dict[str, str]) -> dict[str, str]:
        return {
            "a1": "1",
            "a2": "2",
            "a3": "3",
            "a4": "4",
            "a5": "5",
            "aball": "6",
        }

    def ensure_predictor1_pick(self, row: dict[str, str]) -> None:
        if all(str(row.get(field, "")).strip() for field in A_FIELDS):
            return
        row.update(self.predictor1(row))

    def calculate_score(self, row: dict[str, str], white_fields: list[str], ball_field: str) -> str:
        n_values = [str(row.get(field, "")).strip() for field in N_FIELDS]
        mega_value = str(row.get("mega_ball", "")).strip()
        if any(not value for value in n_values) or not mega_value:
            return ""

        pick_white_values = {str(row.get(field, "")).strip() for field in white_fields}
        pick_ball_value = str(row.get(ball_field, "")).strip()
        if any(not value for value in pick_white_values) or not pick_ball_value:
            return ""

        white_matches = sum(1 for value in set(n_values) if value in pick_white_values)
        ball_match = 1 if mega_value == pick_ball_value else 0
        return str(white_matches + ball_match)

    def calculate_rscore(self, row: dict[str, str]) -> str:
        return self.calculate_score(row, R_WHITE_FIELDS, "rball")

    def calculate_ascore(self, row: dict[str, str]) -> str:
        return self.calculate_score(row, A_WHITE_FIELDS, "aball")

    def read_input_rows(self, input_path: Path) -> tuple[dict[str, dict[str, str]], list[date]]:
        if not input_path.exists():
            raise FileNotFoundError(f"Input file not found: {input_path}")

        drawings_by_date: dict[str, dict[str, str]] = {}
        draw_dates: set[date] = set()

        with input_path.open("r", newline="", encoding="utf-8") as csv_file:
            reader = csv.DictReader(csv_file)
            for row in reader:
                play_date_obj = self.parse_play_date(row.get("play_date", ""))
                draw_dates.add(play_date_obj)
                date_key = play_date_obj.isoformat()
                drawings_by_date[date_key] = {
                    "play_date": date_key,
                    "n1": str(row.get("n1", "")).strip(),
                    "n2": str(row.get("n2", "")).strip(),
                    "n3": str(row.get("n3", "")).strip(),
                    "n4": str(row.get("n4", "")).strip(),
                    "n5": str(row.get("n5", "")).strip(),
                    "mega_ball": str(row.get("mega_ball", "")).strip(),
                }

        self.warn_missing_draw_dates(draw_dates)
        return drawings_by_date, sorted(draw_dates)

    def read_existing_output_rows(self, output_path: Path) -> dict[str, dict[str, str]]:
        if not output_path.exists() or output_path.stat().st_size == 0:
            return {}

        rows_by_date: dict[str, dict[str, str]] = {}
        with output_path.open("r", newline="", encoding="utf-8") as csv_file:
            reader = csv.DictReader(csv_file)
            for row in reader:
                play_date = str(row.get("play_date", "")).strip()
                if not play_date:
                    continue

                stored_row = {field: str(row.get(field, "")).strip() for field in OUTPUT_FIELDS}
                rows_by_date[play_date] = stored_row

        return rows_by_date

    def build_output_rows(self, input_path: Path, output_path: Path) -> list[dict[str, str]]:
        drawings_by_date, draw_dates_sorted = self.read_input_rows(input_path)
        rows_by_date = self.read_existing_output_rows(output_path)

        for play_date, drawing_row in drawings_by_date.items():
            if play_date not in rows_by_date:
                rows_by_date[play_date] = {field: "" for field in OUTPUT_FIELDS}
                rows_by_date[play_date]["play_date"] = play_date

            target_row = rows_by_date[play_date]
            target_row["play_date"] = play_date
            target_row["n1"] = drawing_row["n1"]
            target_row["n2"] = drawing_row["n2"]
            target_row["n3"] = drawing_row["n3"]
            target_row["n4"] = drawing_row["n4"]
            target_row["n5"] = drawing_row["n5"]
            target_row["mega_ball"] = drawing_row["mega_ball"]
            self.ensure_random_pick(target_row)
            self.ensure_predictor1_pick(target_row)
            target_row["rscore"] = self.calculate_rscore(target_row)
            target_row["ascore"] = self.calculate_ascore(target_row)

        for row in rows_by_date.values():
            self.ensure_random_pick(row)
            self.ensure_predictor1_pick(row)
            row["rscore"] = self.calculate_rscore(row)
            row["ascore"] = self.calculate_ascore(row)

        if draw_dates_sorted:
            next_prediction_date = self.next_draw_date(draw_dates_sorted[-1]).isoformat()
            if next_prediction_date not in rows_by_date:
                prediction_row = {field: "" for field in OUTPUT_FIELDS}
                prediction_row["play_date"] = next_prediction_date
                self.ensure_random_pick(prediction_row)
                self.ensure_predictor1_pick(prediction_row)
                prediction_row["rscore"] = ""
                prediction_row["ascore"] = ""
                rows_by_date[next_prediction_date] = prediction_row

        return [rows_by_date[key] for key in sorted(rows_by_date.keys(), reverse=True)]

    def write_output_rows(self, output_path: Path, rows: list[dict[str, str]]) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=OUTPUT_FIELDS)
            writer.writeheader()
            writer.writerows(rows)

    def execute(self) -> int:
        args = self.parse_args()
        input_path = Path(args.input)
        output_path = Path(args.output)

        rows = self.build_output_rows(input_path, output_path)
        self.write_output_rows(output_path, rows)

        print(f"Read {len(rows)} row(s) from {input_path}")
        print(f"Wrote {len(rows)} row(s) to {output_path}")
        return 0

if __name__ == '__main__':
    predictor = Predictor()
    raise SystemExit(predictor.execute())

#;;; Local Variables: ***
#;;; mode:python ***
#;;; End: ***
