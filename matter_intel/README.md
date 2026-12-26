## Telemetry Local System

This implementation ingests protobuf telemetry files, persists deduplicated points,
tracks exceedances, exposes machine-readable JSON queries, and serves a local UI.

### What It Does

1. Watches a configurable raw directory for `.bin` files (default: `./raw_telemetry`).
2. Parses each file as exactly one `telemetry.v1.TelemetryBatch`.
3. Persists points durably in SQLite with dedupe by full protobuf timestamp
	 (`seconds` + `nanos`), keeping the first persisted occurrence.
4. Persists exceedances (`temperature_1 > 45`) in a distinct durable table.
5. Writes parsed JSON artifacts per source file into `./cooked_telemetry`.
6. Rejects malformed protobuf files as a whole and moves them to quarantine to
	 avoid retry loops.
7. Serves query APIs and a basic web UI.

### Directory Defaults

- Raw telemetry input: `./raw_telemetry`
- Cooked JSON + DB output: `./cooked_telemetry`
- Malformed file quarantine: `./cooked_telemetry/quarantine`

### Setup

From `interview2`:

```bash
pip install -r requirements.txt
```

### One Command To Run The Full System

```bash
python telemetry_system.py
```

The service starts:

- Polling ingestor (default interval: `1.0` seconds)
- HTTP server at `http://127.0.0.1:8000`

### Demo With Provided Fixture

```bash
mkdir -p raw_telemetry
cp sample.bin raw_telemetry/
python telemetry_system.py
```

Wait at least one polling interval (1 second default), then query:

```bash
curl "http://127.0.0.1:8000/api/query?start=2026-08-31T04:55:10Z&end=2026-08-31T04:57:10Z&fields=timestamp,latitude,longitude,temperature_1"
```

Expected: JSON array sorted ascending by timestamp.

### Exceedance Query (Independent Durable Store)

```bash
curl "http://127.0.0.1:8000/api/exceedances?start=2026-08-31T04:55:10Z&end=2026-08-31T04:57:10Z"
```

Expected with fixture: 2 rows where `temperature_1` is strictly greater than 45.

### UI

Open:

```text
http://127.0.0.1:8000/
```

The UI provides:

- `temperature_1` vs timestamp plot for requested interval
- table including latitude/longitude over the same interval
- exceedance output panel

### JSON Export

Two options:

1. API response is already a JSON array of rows, suitable for export.
2. Parsed per-file JSON artifacts are written to `./cooked_telemetry/*.json`.

### API Contract

- `GET /api/query`
	- Required: `start`, `end` (UTC ISO-8601 with timezone, interval `[start, end)`).
	- Optional: `fields=comma,separated,list` from:
		- `timestamp, latitude, longitude, altitude, temperature_1`
	- Unknown fields are rejected with clear `400` error.
- `GET /api/exceedances`
	- Required: `start`, `end`.
	- Returns JSON array containing exceedance timestamp and temperature.
- `GET /health`
	- Service health and ingestion stats.
- `POST /admin/scan`
	- Trigger immediate scan outside normal polling cadence.

### Reset Procedure

Reset persisted telemetry, exceedances, file bookkeeping, and cooked artifacts:

```bash
python telemetry_system.py --reset
```

### Notes And Tradeoffs

- Polling was chosen over filesystem events for simplicity and portability.
- SQLite with WAL + transactions gives local durability and consistency.
- Dedupe key is full protobuf timestamp (`seconds`, `nanos`) per requirements.
- Malformed files are quarantined and recorded as failed to avoid endless retries.
- Replayed files, renamed copies, overlapping batches, and restarts do not create
	duplicate points or exceedances because of database primary keys.
