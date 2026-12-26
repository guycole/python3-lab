"""Local telemetry ingestion service for telemetry.v1.TelemetryBatch files.

Features:
- Polls a raw directory for .bin protobuf files.
- Parses each file as one TelemetryBatch.
- Stores deduplicated points and exceedances in SQLite.
- Writes parsed JSON artifacts to a cooked directory.
- Exposes machine-readable query endpoints and a simple local UI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from flask import Flask, Response, jsonify, request
from google.protobuf.message import DecodeError

import telemetry_pb2


LOGGER = logging.getLogger("telemetry_system")

ALL_FIELDS = ("timestamp", "latitude", "longitude", "altitude", "temperature_1")
DEFAULT_QUERY_FIELDS = ("timestamp", "latitude", "longitude", "temperature_1")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def timestamp_to_iso(seconds: int, nanos: int) -> str:
    base = datetime.fromtimestamp(seconds, tz=timezone.utc)
    if nanos == 0:
        return base.isoformat().replace("+00:00", "Z")
    whole = base.strftime("%Y-%m-%dT%H:%M:%S")
    frac = f"{nanos:09d}".rstrip("0")
    return f"{whole}.{frac}Z"


def parse_iso_utc(value: str) -> tuple[int, int]:
    normalized = value.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        raise ValueError("timestamp must include timezone, for example 2026-08-31T04:55:10Z")
    dt_utc = dt.astimezone(timezone.utc)
    seconds = int(dt_utc.timestamp())
    nanos = dt_utc.microsecond * 1000
    return seconds, nanos


@dataclass(frozen=True)
class PointRow:
    timestamp_seconds: int
    timestamp_nanos: int
    timestamp_iso: str
    latitude: float
    longitude: float
    altitude: float
    temperature_1: float


class TelemetryStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = FULL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry_points (
                    timestamp_seconds INTEGER NOT NULL,
                    timestamp_nanos INTEGER NOT NULL,
                    timestamp_iso TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    altitude REAL NOT NULL,
                    temperature_1 REAL NOT NULL,
                    source_file TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    PRIMARY KEY (timestamp_seconds, timestamp_nanos)
                );

                CREATE TABLE IF NOT EXISTS exceedances (
                    timestamp_seconds INTEGER NOT NULL,
                    timestamp_nanos INTEGER NOT NULL,
                    timestamp_iso TEXT NOT NULL,
                    temperature_1 REAL NOT NULL,
                    source_file TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (timestamp_seconds, timestamp_nanos),
                    FOREIGN KEY (timestamp_seconds, timestamp_nanos)
                        REFERENCES telemetry_points (timestamp_seconds, timestamp_nanos)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS file_ingestion (
                    file_path TEXT PRIMARY KEY,
                    content_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
                    error_message TEXT,
                    processed_at TEXT NOT NULL
                );
                """
            )

    def is_file_recorded(self, file_path: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM file_ingestion WHERE file_path = ? LIMIT 1", (file_path,)
            ).fetchone()
            return row is not None

    def mark_file_failed(self, file_path: str, digest: str, error_message: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO file_ingestion (file_path, content_sha256, status, error_message, processed_at)
                VALUES (?, ?, 'failed', ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    content_sha256 = excluded.content_sha256,
                    status = excluded.status,
                    error_message = excluded.error_message,
                    processed_at = excluded.processed_at
                """,
                (file_path, digest, error_message[:500], utc_now_iso()),
            )

    def ingest_points(self, file_path: str, digest: str, points: Iterable[PointRow]) -> int:
        accepted = 0
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            try:
                for point in points:
                    cur.execute(
                        """
                        INSERT INTO telemetry_points (
                            timestamp_seconds,
                            timestamp_nanos,
                            timestamp_iso,
                            latitude,
                            longitude,
                            altitude,
                            temperature_1,
                            source_file,
                            ingested_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(timestamp_seconds, timestamp_nanos) DO NOTHING
                        """,
                        (
                            point.timestamp_seconds,
                            point.timestamp_nanos,
                            point.timestamp_iso,
                            point.latitude,
                            point.longitude,
                            point.altitude,
                            point.temperature_1,
                            file_path,
                            utc_now_iso(),
                        ),
                    )
                    inserted = cur.rowcount == 1
                    if inserted:
                        accepted += 1
                        if point.temperature_1 > 45.0:
                            cur.execute(
                                """
                                INSERT INTO exceedances (
                                    timestamp_seconds,
                                    timestamp_nanos,
                                    timestamp_iso,
                                    temperature_1,
                                    source_file,
                                    created_at
                                ) VALUES (?, ?, ?, ?, ?, ?)
                                ON CONFLICT(timestamp_seconds, timestamp_nanos) DO NOTHING
                                """,
                                (
                                    point.timestamp_seconds,
                                    point.timestamp_nanos,
                                    point.timestamp_iso,
                                    point.temperature_1,
                                    file_path,
                                    utc_now_iso(),
                                ),
                            )

                cur.execute(
                    """
                    INSERT INTO file_ingestion (file_path, content_sha256, status, error_message, processed_at)
                    VALUES (?, ?, 'ok', NULL, ?)
                    ON CONFLICT(file_path) DO UPDATE SET
                        content_sha256 = excluded.content_sha256,
                        status = excluded.status,
                        error_message = excluded.error_message,
                        processed_at = excluded.processed_at
                    """,
                    (file_path, digest, utc_now_iso()),
                )
                conn.commit()
                return accepted
            except Exception:
                conn.rollback()
                raise

    def query_points(self, fields: list[str], start: tuple[int, int], end: tuple[int, int]) -> list[dict[str, Any]]:
        sql_columns = ["timestamp_iso AS timestamp" if field == "timestamp" else field for field in fields]
        where = """
            (
              timestamp_seconds > ?
              OR (timestamp_seconds = ? AND timestamp_nanos >= ?)
            )
            AND
            (
              timestamp_seconds < ?
              OR (timestamp_seconds = ? AND timestamp_nanos < ?)
            )
        """
        params = (start[0], start[0], start[1], end[0], end[0], end[1])
        sql = (
            f"SELECT {', '.join(sql_columns)} FROM telemetry_points "
            f"WHERE {where} ORDER BY timestamp_seconds ASC, timestamp_nanos ASC"
        )
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def query_exceedances(self, start: tuple[int, int], end: tuple[int, int]) -> list[dict[str, Any]]:
        sql = """
            SELECT timestamp_iso AS timestamp, temperature_1
            FROM exceedances
            WHERE (
              timestamp_seconds > ?
              OR (timestamp_seconds = ? AND timestamp_nanos >= ?)
            )
            AND (
              timestamp_seconds < ?
              OR (timestamp_seconds = ? AND timestamp_nanos < ?)
            )
            ORDER BY timestamp_seconds ASC, timestamp_nanos ASC
        """
        params = (start[0], start[0], start[1], end[0], end[0], end[1])
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            telemetry_count = conn.execute("SELECT COUNT(*) FROM telemetry_points").fetchone()[0]
            exceedance_count = conn.execute("SELECT COUNT(*) FROM exceedances").fetchone()[0]
            ok_count = conn.execute("SELECT COUNT(*) FROM file_ingestion WHERE status = 'ok'").fetchone()[0]
            failed_count = conn.execute(
                "SELECT COUNT(*) FROM file_ingestion WHERE status = 'failed'"
            ).fetchone()[0]
        return {
            "telemetry_points": telemetry_count,
            "exceedances": exceedance_count,
            "files_ok": ok_count,
            "files_failed": failed_count,
        }


class TelemetryIngestor:
    def __init__(
        self,
        store: TelemetryStore,
        raw_dir: Path,
        cooked_dir: Path,
        quarantine_dir: Path,
        poll_interval_seconds: float,
    ) -> None:
        self.store = store
        self.raw_dir = raw_dir
        self.cooked_dir = cooked_dir
        self.quarantine_dir = quarantine_dir
        self.poll_interval_seconds = poll_interval_seconds

        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.cooked_dir.mkdir(parents=True, exist_ok=True)
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="telemetry-ingestor")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def ingest_once(self) -> None:
        self._scan_and_ingest()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._scan_and_ingest()
            except Exception:
                LOGGER.exception("Unexpected scan error")
            self._stop_event.wait(self.poll_interval_seconds)

    def _scan_and_ingest(self) -> None:
        for path in sorted(self.raw_dir.iterdir()):
            if not path.is_file():
                continue
            if path.suffix != ".bin":
                continue
            abs_path = str(path.resolve())
            if self.store.is_file_recorded(abs_path):
                continue
            self._process_file(path)

    def _process_file(self, path: Path) -> None:
        abs_path = str(path.resolve())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()

        batch = telemetry_pb2.TelemetryBatch()
        try:
            batch.ParseFromString(path.read_bytes())
        except DecodeError as exc:
            msg = f"DecodeError: {exc}"
            LOGGER.error("Malformed protobuf file rejected: %s (%s)", abs_path, msg)
            self.store.mark_file_failed(abs_path, digest, msg)
            self._quarantine(path)
            return

        points: list[PointRow] = []
        for point in batch.points:
            seconds = int(point.timestamp.seconds)
            nanos = int(point.timestamp.nanos)
            points.append(
                PointRow(
                    timestamp_seconds=seconds,
                    timestamp_nanos=nanos,
                    timestamp_iso=timestamp_to_iso(seconds, nanos),
                    latitude=float(point.latitude),
                    longitude=float(point.longitude),
                    altitude=float(point.altitude),
                    temperature_1=float(point.temperature_1),
                )
            )

        accepted = self.store.ingest_points(abs_path, digest, points)
        self._write_cooked_json(path.name, abs_path, points, accepted)
        LOGGER.info("Ingested %s: %d points accepted (%d total in batch)", abs_path, accepted, len(points))

    def _write_cooked_json(
        self,
        file_name: str,
        source_file: str,
        points: list[PointRow],
        accepted_count: int,
    ) -> None:
        cooked_payload = {
            "source_file": source_file,
            "processed_at": utc_now_iso(),
            "batch_point_count": len(points),
            "accepted_point_count": accepted_count,
            "points": [
                {
                    "timestamp": point.timestamp_iso,
                    "latitude": point.latitude,
                    "longitude": point.longitude,
                    "altitude": point.altitude,
                    "temperature_1": point.temperature_1,
                }
                for point in points
            ],
        }
        out_path = self.cooked_dir / f"{Path(file_name).stem}.json"
        temp_path = self.cooked_dir / f".{Path(file_name).stem}.{os.getpid()}.tmp"
        temp_path.write_text(json.dumps(cooked_payload, indent=2), encoding="utf-8")
        temp_path.replace(out_path)

    def _quarantine(self, path: Path) -> None:
        target = self.quarantine_dir / path.name
        if target.exists():
            target = self.quarantine_dir / f"{path.stem}_{int(time.time())}{path.suffix}"
        shutil.move(str(path), str(target))


def parse_fields(raw_fields: str | None) -> list[str]:
    if not raw_fields:
        return list(DEFAULT_QUERY_FIELDS)
    fields = [part.strip() for part in raw_fields.split(",") if part.strip()]
    unknown = sorted(set(fields) - set(ALL_FIELDS))
    if unknown:
        allowed = ", ".join(ALL_FIELDS)
        raise ValueError(f"Unknown fields: {', '.join(unknown)}. Allowed fields: {allowed}")
    return fields


def create_app(store: TelemetryStore, ingestor: TelemetryIngestor, poll_interval_seconds: float) -> Flask:
    app = Flask(__name__)

    @app.get("/health")
    def health() -> Response:
        payload = {
            "status": "ok",
            "now": utc_now_iso(),
            "poll_interval_seconds": poll_interval_seconds,
            "stats": store.get_stats(),
        }
        return jsonify(payload)

    @app.get("/api/query")
    def query_points() -> Response:
        start_raw = request.args.get("start")
        end_raw = request.args.get("end")
        fields_raw = request.args.get("fields")
        if not start_raw or not end_raw:
            return jsonify({"error": "Both start and end query parameters are required."}), 400
        try:
            fields = parse_fields(fields_raw)
            start = parse_iso_utc(start_raw)
            end = parse_iso_utc(end_raw)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if start >= end:
            return jsonify({"error": "Interval must satisfy start < end for [start, end)."}), 400

        rows = store.query_points(fields=fields, start=start, end=end)
        return jsonify(rows)

    @app.get("/api/exceedances")
    def query_exceedances() -> Response:
        start_raw = request.args.get("start")
        end_raw = request.args.get("end")
        if not start_raw or not end_raw:
            return jsonify({"error": "Both start and end query parameters are required."}), 400
        try:
            start = parse_iso_utc(start_raw)
            end = parse_iso_utc(end_raw)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if start >= end:
            return jsonify({"error": "Interval must satisfy start < end for [start, end)."}), 400

        rows = store.query_exceedances(start=start, end=end)
        return jsonify(rows)

    @app.post("/admin/scan")
    def scan_now() -> Response:
        ingestor.ingest_once()
        return jsonify({"status": "ok", "stats": store.get_stats()})

    @app.get("/")
    def index() -> str:
        return f"""<!doctype html>
<html lang=\"en\">
  <head>
    <meta charset=\"utf-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
    <title>Telemetry UI</title>
    <style>
      :root {{
        --bg: #f4efe7;
        --ink: #1f2933;
        --accent: #d1495b;
        --panel: #fffaf2;
        --line: #2b6cb0;
        --grid: #d7c8b5;
      }}
      body {{
        margin: 0;
        font-family: Georgia, \"Times New Roman\", serif;
        color: var(--ink);
        background: radial-gradient(circle at top right, #ffe7cf 0%, var(--bg) 60%);
      }}
      .wrap {{ max-width: 1100px; margin: 0 auto; padding: 20px; }}
      h1 {{ margin: 0 0 12px; letter-spacing: 0.3px; }}
      .sub {{ margin: 0 0 20px; font-size: 14px; }}
      .panel {{
        background: var(--panel);
        border: 1px solid #e4d5c2;
        border-radius: 12px;
        padding: 14px;
        margin-bottom: 16px;
        box-shadow: 0 8px 20px rgba(40, 32, 16, 0.06);
      }}
      .controls {{ display: grid; gap: 10px; grid-template-columns: repeat(3, minmax(220px, 1fr)); }}
      label {{ display: grid; gap: 6px; font-size: 13px; }}
      input {{ padding: 8px; border-radius: 8px; border: 1px solid #ccb79e; }}
      button {{
        padding: 10px 14px;
        border: 0;
        border-radius: 10px;
        background: var(--accent);
        color: white;
        font-weight: 700;
        cursor: pointer;
      }}
      button:hover {{ filter: brightness(0.93); }}
      .layout {{ display: grid; gap: 16px; grid-template-columns: 2fr 1fr; }}
      @media (max-width: 900px) {{
        .controls, .layout {{ grid-template-columns: 1fr; }}
      }}
      svg {{ width: 100%; height: 320px; background: #fff; border: 1px solid #e0d1be; border-radius: 8px; }}
      .muted {{ color: #5f6b77; font-size: 13px; }}
      table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
      th, td {{ border-bottom: 1px solid #e7dac8; text-align: left; padding: 6px; }}
      .kpi {{ display: flex; gap: 8px; flex-wrap: wrap; }}
      .chip {{ background: #fbe7d0; border: 1px solid #e7c9a6; padding: 6px 10px; border-radius: 999px; font-size: 12px; }}
    </style>
  </head>
  <body>
    <div class=\"wrap\">
      <h1>Local Telemetry UI</h1>
      <p class=\"sub\">Polling every {poll_interval_seconds:.2f}s. Query interval is UTC and interpreted as [start, end).</p>

      <div class=\"panel controls\">
        <label>Start UTC
          <input id=\"start\" value=\"2026-08-31T04:55:10Z\" />
        </label>
        <label>End UTC
          <input id=\"end\" value=\"2026-08-31T04:57:10Z\" />
        </label>
        <label>Fields
          <input id=\"fields\" value=\"timestamp,latitude,longitude,temperature_1\" />
        </label>
        <button id=\"load\">Load Interval</button>
        <button id=\"scan\">Scan Now</button>
      </div>

      <div class=\"panel\">
        <div class=\"kpi\" id=\"kpis\"></div>
      </div>

      <div class=\"layout\">
        <div class=\"panel\">
          <h3>temperature_1 vs timestamp</h3>
          <svg id=\"chart\" viewBox=\"0 0 900 320\" preserveAspectRatio=\"none\"></svg>
          <p class=\"muted\">Chart shows queried points sorted by timestamp.</p>
        </div>
        <div class=\"panel\">
          <h3>Exceedances (>45C)</h3>
          <pre id=\"exceedances\" class=\"muted\"></pre>
        </div>
      </div>

      <div class=\"panel\">
        <h3>Latitude/Longitude Inspection</h3>
        <table>
          <thead>
            <tr>
              <th>timestamp</th>
              <th>latitude</th>
              <th>longitude</th>
              <th>temperature_1</th>
            </tr>
          </thead>
          <tbody id=\"rows\"></tbody>
        </table>
      </div>
    </div>

    <script>
      function renderChart(rows) {{
        const svg = document.getElementById('chart');
        const w = 900;
        const h = 320;
        const pad = 32;
        svg.innerHTML = '';
        if (!rows.length) {{
          svg.innerHTML = '<text x="20" y="30" fill="#666">No points in interval.</text>';
          return;
        }}
        const temps = rows.map(r => Number(r.temperature_1));
        const minT = Math.min(...temps);
        const maxT = Math.max(...temps);
        const span = maxT - minT || 1;

        const x = i => pad + (i * (w - 2 * pad) / Math.max(rows.length - 1, 1));
        const y = t => h - pad - ((t - minT) / span) * (h - 2 * pad);

        for (let i = 0; i <= 4; i++) {{
          const gy = pad + i * ((h - 2 * pad) / 4);
          const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
          line.setAttribute('x1', '0'); line.setAttribute('x2', String(w));
          line.setAttribute('y1', String(gy)); line.setAttribute('y2', String(gy));
          line.setAttribute('stroke', '#d7c8b5'); line.setAttribute('stroke-width', '1');
          svg.appendChild(line);
        }}

        const pts = rows.map((r, i) => `${{x(i)}},${{y(Number(r.temperature_1))}}`).join(' ');
        const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
        poly.setAttribute('points', pts);
        poly.setAttribute('fill', 'none');
        poly.setAttribute('stroke', '#2b6cb0');
        poly.setAttribute('stroke-width', '2.5');
        svg.appendChild(poly);

        rows.forEach((r, i) => {{
          const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
          c.setAttribute('cx', String(x(i)));
          c.setAttribute('cy', String(y(Number(r.temperature_1))));
          c.setAttribute('r', '3');
          c.setAttribute('fill', '#d1495b');
          c.appendChild(document.createElementNS('http://www.w3.org/2000/svg', 'title'));
          c.querySelector('title').textContent = `${{r.timestamp}} temp=${{r.temperature_1}}`;
          svg.appendChild(c);
        }});
      }}

      function renderRows(rows) {{
        const tbody = document.getElementById('rows');
        tbody.innerHTML = '';
        for (const row of rows) {{
          const tr = document.createElement('tr');
          tr.innerHTML = `<td>${{row.timestamp ?? ''}}</td><td>${{row.latitude ?? ''}}</td><td>${{row.longitude ?? ''}}</td><td>${{row.temperature_1 ?? ''}}</td>`;
          tbody.appendChild(tr);
        }}
      }}

      async function refreshKpis() {{
        const r = await fetch('/health');
        const body = await r.json();
        const kpis = body.stats;
        document.getElementById('kpis').innerHTML = `
          <span class="chip">points: ${{kpis.telemetry_points}}</span>
          <span class="chip">exceedances: ${{kpis.exceedances}}</span>
          <span class="chip">files ok: ${{kpis.files_ok}}</span>
          <span class="chip">files failed: ${{kpis.files_failed}}</span>
        `;
      }}

      async function loadInterval() {{
        const start = document.getElementById('start').value.trim();
        const end = document.getElementById('end').value.trim();
        const fields = document.getElementById('fields').value.trim();

        const q = new URLSearchParams({{ start, end, fields }});
        const r = await fetch('/api/query?' + q.toString());
        const rows = await r.json();
        if (!r.ok) {{
          alert(rows.error || 'query failed');
          return;
        }}

        renderChart(rows.filter(x => x.temperature_1 !== undefined));
        renderRows(rows);

        const exQ = new URLSearchParams({{ start, end }});
        const exResp = await fetch('/api/exceedances?' + exQ.toString());
        const exRows = await exResp.json();
        document.getElementById('exceedances').textContent = JSON.stringify(exRows, null, 2);
        await refreshKpis();
      }}

      async function scanNow() {{
        await fetch('/admin/scan', {{ method: 'POST' }});
        await loadInterval();
      }}

      document.getElementById('load').addEventListener('click', loadInterval);
      document.getElementById('scan').addEventListener('click', scanNow);
      refreshKpis().then(loadInterval);
    </script>
  </body>
</html>"""

    return app


def reset_state(db_path: Path, cooked_dir: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    if cooked_dir.exists():
        shutil.rmtree(cooked_dir)
    cooked_dir.mkdir(parents=True, exist_ok=True)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run local telemetry ingestion service.")
    parser.add_argument("--raw-dir", default="./raw_telemetry", help="Directory to watch for .bin files.")
    parser.add_argument(
        "--cooked-dir",
        default="./cooked_telemetry",
        help="Directory where parsed JSON outputs are written.",
    )
    parser.add_argument(
        "--db-path",
        default="./cooked_telemetry/telemetry.db",
        help="SQLite database path for durable telemetry and exceedance records.",
    )
    parser.add_argument("--poll-seconds", type=float, default=1.0, help="Polling interval in seconds.")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP host to bind.")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port to bind.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset persisted data and ingestion bookkeeping, then exit.",
    )
    parser.add_argument(
        "--scan-once",
        action="store_true",
        help="Process current files once and exit, without running the web server.",
    )
    return parser


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
    )
    args = build_arg_parser().parse_args()

    raw_dir = Path(args.raw_dir).resolve()
    cooked_dir = Path(args.cooked_dir).resolve()
    db_path = Path(args.db_path).resolve()
    quarantine_dir = cooked_dir / "quarantine"

    if args.reset:
        reset_state(db_path=db_path, cooked_dir=cooked_dir)
        LOGGER.info("Reset complete. DB and cooked telemetry artifacts cleared.")
        return

    store = TelemetryStore(db_path=db_path)
    ingestor = TelemetryIngestor(
        store=store,
        raw_dir=raw_dir,
        cooked_dir=cooked_dir,
        quarantine_dir=quarantine_dir,
        poll_interval_seconds=args.poll_seconds,
    )

    if args.scan_once:
        ingestor.ingest_once()
        LOGGER.info("One-shot scan complete.")
        return

    ingestor.start()
    app = create_app(store=store, ingestor=ingestor, poll_interval_seconds=args.poll_seconds)
    try:
        app.run(host=args.host, port=args.port, debug=False, use_reloader=False)
    finally:
        ingestor.stop()


if __name__ == "__main__":
    main()