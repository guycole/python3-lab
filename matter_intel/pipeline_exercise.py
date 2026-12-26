"""Part 1 starter. Python 3.9+, standard library only."""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any


def validate_record(record: dict[str, Any]) -> dict[str, Any] | None:
    """Supplied validation: do not change this helper.

    IDs are preserved verbatim, but whitespace-only IDs are invalid. Timestamps
    are nonnegative ints, excluding bool. Temperatures are finite int/float,
    excluding bool. Extra fields are preserved; a shallow copy is returned.
    """
    sensor = record.get("sensor_id")
    timestamp = record.get("timestamp_ms")
    temperature = record.get("temperature_1")
    if not isinstance(sensor, str) or not sensor.strip():
        return None
    if type(timestamp) is not int or timestamp < 0:
        return None
    if type(temperature) not in (int, float):
        return None
    if isinstance(temperature, float) and not math.isfinite(temperature):
        return None
    return dict(record)


def prepare_batch(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (accepted, rejected) according to INSTRUCTIONS.md."""
    # TODO: Candidate implementation.
    raise NotImplementedError("Implement prepare_batch")


def candidate_tests() -> None:
    """TODO: Add two meaningful tests using assert statements."""
    pass


def run_sanity_check() -> None:
    records = [
        {"sensor_id": "b", "timestamp_ms": 2000, "temperature_1": 46.0},
        {"sensor_id": "a", "timestamp_ms": 1000, "temperature_1": 44.0,
         "firmware": "1.2"},
        {"sensor_id": "a", "timestamp_ms": 1000, "temperature_1": 99.0},
        {"sensor_id": "b", "timestamp_ms": 3000, "temperature_1": "bad"},
    ]
    before = deepcopy(records)
    accepted, rejected = prepare_batch(records)
    assert accepted == [before[1], before[0]], "Accepted rows/order are incorrect"
    assert rejected == [
        {"index": 2, "reason": "duplicate"},
        {"index": 3, "reason": "invalid"},
    ], "Rejection details/order are incorrect"
    assert records == before, "Input was mutated"
    assert all(row is not records[i] for row, i in zip(accepted, (1, 0))), \
        "Return copies of accepted records"
    assert prepare_batch([]) == ([], []), "Empty input is incorrect"
    candidate_tests()
    print("Part 1 sanity check and candidate tests passed.")


if __name__ == "__main__":
    run_sanity_check()
