#!/usr/bin/env python3
"""Reusable data-quality checker for the Aeron weather-pack format."""

from __future__ import annotations

import csv
import math
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path


OUTPUT_COLUMNS = [
    "station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"
]
WEATHER_COLUMNS = [
    "timestamp_utc", "temp_c", "rh_pct", "pressure_hpa", "wind_kmh",
    "wind_dir_deg", "rain_mm", "ghi_wm2",
]
NUMERIC_COLUMNS = WEATHER_COLUMNS[1:]
CHECK_COLUMNS = WEATHER_COLUMNS[1:]
FLATLINE_LIMIT = 100


class InputError(Exception):
    """A user-facing input validation error."""


def parse_time(value: str, context: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise InputError(f"{context}: timestamp {value!r} is not YYYY-MM-DD HH:MM") from exc


def fmt(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M")


def read_csv(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if path.name != "stations.csv" and reader.fieldnames != WEATHER_COLUMNS:
                raise InputError(f"{path}: expected headers {WEATHER_COLUMNS}, got {reader.fieldnames}")
            return list(reader)
    except OSError as exc:
        raise InputError(f"Cannot read {path}: {exc}") from exc


def read_stations(path: Path) -> dict[str, dict[str, str]]:
    expected = {"station_id", "lat", "lon", "elevation_m"}
    try:
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not expected.issubset(reader.fieldnames):
                raise InputError(f"{path}: missing station metadata columns {sorted(expected)}")
            rows = list(reader)
    except OSError as exc:
        raise InputError(f"Cannot read {path}: {exc}") from exc
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        station = row.get("station_id", "")
        if not station or station in result:
            raise InputError(f"{path}: station_id values must be present and unique")
        for column in ("lat", "lon", "elevation_m"):
            try:
                value = float(row[column])
            except (TypeError, ValueError) as exc:
                raise InputError(f"{path}: {station} {column} is not numeric") from exc
            if not math.isfinite(value):
                raise InputError(f"{path}: {station} {column} is not finite")
        result[station] = row
    if not result:
        raise InputError(f"{path}: no station rows found")
    return result


def validate_weather(station: str, rows: list[dict[str, str]]) -> list[datetime]:
    if not rows:
        raise InputError(f"data/{station}.csv: no weather rows found")
    times: list[datetime] = []
    for number, row in enumerate(rows, start=2):
        for column in WEATHER_COLUMNS:
            if column not in row or row[column] == "":
                raise InputError(f"data/{station}.csv line {number}: missing {column}")
        times.append(parse_time(row["timestamp_utc"], f"data/{station}.csv line {number}"))
        for column in NUMERIC_COLUMNS:
            try:
                value = float(row[column])
            except ValueError as exc:
                raise InputError(f"data/{station}.csv line {number}: {column} is not numeric") from exc
            if not math.isfinite(value):
                raise InputError(f"data/{station}.csv line {number}: {column} is not finite")
    return times


def median(values: list[float]) -> float:
    if not values:
        raise ValueError("median of empty values")
    values = sorted(values)
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def add_flag(flags: list[dict[str, str]], station: str, channel: str,
             start: datetime, end: datetime, issue: str, action: str, note: str) -> None:
    flags.append({
        "station_id": station, "channel": channel, "start_utc": fmt(start),
        "end_utc": fmt(end), "issue": issue, "action": action, "note": note,
    })


def parse_maintenance(path: Path) -> list[tuple[datetime, str, str]]:
    if not path.is_file():
        return []
    events: list[tuple[datetime, str, str]] = []
    line_pattern = re.compile(r"^(\d{4}-\d{2}-\d{2})\s+(\S+)\s+(.*)$")
    time_pattern = re.compile(r"around\s+(\d{1,2})\s*(am|pm)", re.I)
    for line in path.read_text(encoding="utf-8").splitlines():
        match = line_pattern.match(line.strip())
        if not match:
            continue
        day, station, note = match.groups()
        event = datetime.strptime(day, "%Y-%m-%d")
        time_match = time_pattern.search(note)
        if time_match:
            hour = int(time_match.group(1)) % 12
            if time_match.group(2).lower() == "pm":
                hour += 12
            event = event.replace(hour=hour)
        events.append((event, station, note))
    return events


def gps_summary(path: Path) -> tuple[float, float, float] | None:
    lats: list[float] = []
    lons: list[float] = []
    elevations: list[float] = []

    def coord(value: str, hemisphere: str) -> float:
        degrees = int(float(value) // 100)
        minutes = float(value) - degrees * 100
        result = degrees + minutes / 60
        return -result if hemisphere in {"S", "W"} else result

    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split(",")
        if len(fields) <= 10 or fields[1] != "$GPGGA":
            continue
        try:
            lats.append(coord(fields[3], fields[4]))
            lons.append(coord(fields[5], fields[6]))
            elevations.append(float(fields[10]))
        except (IndexError, ValueError):
            continue
    if not lats or not lons or not elevations:
        return None
    return median(lats), median(lons), median(elevations)


def in_window(timestamp: datetime, start: datetime, end: datetime) -> bool:
    return start <= timestamp < end


def values_for(rows: list[dict[str, str]], times: list[datetime], column: str,
               start: datetime, end: datetime) -> list[float]:
    return [float(row[column]) for row, timestamp in zip(rows, times) if in_window(timestamp, start, end)]


def group_times(values: list[datetime], max_gap: timedelta = timedelta(hours=6)) -> list[list[datetime]]:
    groups: list[list[datetime]] = []
    for value in sorted(values):
        if not groups or value - groups[-1][-1] > max_gap:
            groups.append([value])
        else:
            groups[-1].append(value)
    return groups


def gps_outer_times(path: Path) -> list[datetime]:
    result: list[datetime] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            result.append(datetime.strptime(line.split(",", 1)[0], "%Y-%m-%d %H:%M:%S"))
        except (IndexError, ValueError):
            continue
    return result


def maintenance_flags(flags: list[dict[str, str]], events: list[tuple[datetime, str, str]],
                      weather: dict[str, list[dict[str, str]]],
                      times: dict[str, list[datetime]],
                      stations: dict[str, dict[str, str]]) -> None:
    for event, station, note in events:
        if station not in weather:
            continue
        text = note.lower()
        rows, station_times = weather[station], times[station]
        station_end = max(station_times)

        if "pressure" in text and ("swap" in text or "board" in text):
            peers = [other for other in weather if other != station and other in stations]
            before_start, before_end = event - timedelta(days=2), event
            after_start, after_end = event, event + timedelta(days=2)
            residuals = {"before": [], "after": []}
            elevation = float(stations[station]["elevation_m"])
            peer_maps = {peer: {r["timestamp_utc"]: r for r in weather[peer]} for peer in peers}
            peer_elevations = {peer: float(stations[peer]["elevation_m"]) for peer in peers}
            for row, timestamp in zip(rows, station_times):
                if not (in_window(timestamp, before_start, before_end) or in_window(timestamp, after_start, after_end)):
                    continue
                peer_values = [
                    float(peer_maps[peer][row["timestamp_utc"]]["pressure_hpa"]) + 0.12 * peer_elevations[peer]
                    for peer in peers if row["timestamp_utc"] in peer_maps[peer]
                ]
                if len(peer_values) < 2:
                    continue
                adjusted = float(row["pressure_hpa"]) + 0.12 * elevation
                residuals["before" if timestamp < event else "after"].append(adjusted - median(peer_values))
            if residuals["before"] and residuals["after"]:
                before, after = median(residuals["before"]), median(residuals["after"])
                if abs(after - before) >= 4:
                    add_flag(flags, station, "pressure_hpa", event, station_end, "post-swap pressure offset", "exclude", f"Pressure residual changes from about {before:.0f} hPa before maintenance to about {after:.0f} hPa afterward and persists.")

        if "anemometer" in text and any(word in text for word in ("fitted", "new", "replace")):
            peers = [other for other in weather if other != station]
            before_start, before_end = event - timedelta(days=2), event
            after_start, after_end = event, event + timedelta(days=2)
            target_before = values_for(rows, station_times, "wind_kmh", before_start, before_end)
            target_after = values_for(rows, station_times, "wind_kmh", after_start, after_end)
            peer_maps = {peer: {r["timestamp_utc"]: r for r in weather[peer]} for peer in peers}
            peer_before, peer_after = [], []
            for row, timestamp in zip(rows, station_times):
                peer_values = [float(peer_maps[peer][row["timestamp_utc"]]["wind_kmh"]) for peer in peers if row["timestamp_utc"] in peer_maps[peer]]
                if peer_values:
                    (peer_before if in_window(timestamp, before_start, before_end) else peer_after if in_window(timestamp, after_start, after_end) else []).append(median(peer_values))
            if target_before and target_after and peer_before and peer_after:
                if median(target_after) / median(target_before) < 0.6 and median(peer_after) / median(peer_before) > 0.7:
                    add_flag(flags, station, "wind_kmh", event, station_end, "post-replacement wind-speed shift", "exclude", "Wind speed falls sharply after the anemometer replacement and becomes much lower than time-matched neighboring stations.")

        if "rain gauge" in text and any(word in text for word in ("clean", "funnel")):
            peers = [other for other in weather if other != station]
            peer_maps = {peer: {r["timestamp_utc"]: r for r in weather[peer]} for peer in peers}
            spike_times = []
            for row, timestamp in zip(rows, station_times):
                if not in_window(timestamp, event, event + timedelta(days=1)) or float(row["rain_mm"]) < 5:
                    continue
                peer_values = [float(peer_maps[peer][row["timestamp_utc"]]["rain_mm"]) for peer in peers if row["timestamp_utc"] in peer_maps[peer]]
                if peer_values and max(peer_values) <= 0.2:
                    spike_times.append(timestamp)
            if spike_times:
                add_flag(flags, station, "rain_mm", min(spike_times), max(spike_times), "isolated post-cleaning rain burst", "exclude", "Rain spikes after gauge cleaning while comparison stations record no rain at the same times.")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python checker.py <data-pack-folder>", file=sys.stderr)
        return 2
    pack = Path(sys.argv[1]).expanduser().resolve()
    if not pack.is_dir():
        print(f"Input error: data-pack folder does not exist: {pack}", file=sys.stderr)
        return 2
    try:
        stations_path, data_dir, gps_dir = pack / "stations.csv", pack / "data", pack / "gps"
        if not stations_path.is_file() or not data_dir.is_dir() or not gps_dir.is_dir():
            raise InputError("pack must contain stations.csv, data/, and gps/")
        stations = read_stations(stations_path)
        data_files = {path.stem: path for path in data_dir.glob("*.csv")}
        gps_files = {path.stem: path for path in gps_dir.glob("*.nmea")}
        station_ids = set(stations)
        if set(data_files) != station_ids or set(gps_files) != station_ids:
            raise InputError("stations.csv, data/*.csv, and gps/*.nmea must contain the same station IDs")

        weather, times = {}, {}
        for station in sorted(station_ids):
            weather[station] = read_csv(data_files[station])
            times[station] = validate_weather(station, weather[station])
        network_start = min(min(values) for values in times.values())
        network_end = max(max(values) for values in times.values())
        flags: list[dict[str, str]] = []

        maintenance_flags(flags, parse_maintenance(pack / "maintenance_log.md"), weather, times, stations)

        for station in sorted(station_ids):
            rows, station_times = weather[station], times[station]
            temp_hits = [timestamp for row, timestamp in zip(rows, station_times) if float(row["temp_c"]) <= -40 or float(row["temp_c"]) >= 60]
            rh_hits = [timestamp for row, timestamp in zip(rows, station_times) if float(row["rh_pct"]) > 100]
            for group in group_times(temp_hits):
                value = next(float(row["temp_c"]) for row, timestamp in zip(rows, station_times) if timestamp == group[0])
                wording = f"The isolated {value:.1f} C reading is outside the supported physical range." if len(group) == 1 else f"{len(group)} temperature readings are outside the supported physical range."
                add_flag(flags, station, "temp_c", min(group), max(group), "impossible temperature reading", "exclude", wording)
            for group in group_times(rh_hits):
                add_flag(flags, station, "rh_pct", min(group), max(group), "relative humidity above physical limit", "exclude", f"{len(group)} readings exceed the physical 100 percent limit.")
            for column in ("temp_c", "rh_pct", "pressure_hpa", "wind_kmh", "wind_dir_deg"):
                run_start = 0
                for index in range(1, len(rows) + 1):
                    if index == len(rows) or rows[index][column] != rows[run_start][column]:
                        if index - run_start >= FLATLINE_LIMIT:
                            issue = "temperature flatline" if column == "temp_c" else f"{column} flatline"
                            add_flag(flags, station, column, station_times[run_start], station_times[index - 1], issue, "exclude", f"{column} remains exactly {rows[run_start][column]} for {index - run_start} consecutive records.")
                        run_start = index

        for station in sorted(station_ids):
            rows, station_times = weather[station], times[station]
            first_index, duplicate_indices, exact_duplicate_indices = {}, [], []
            for index, row in enumerate(rows):
                key = row["timestamp_utc"]
                if key in first_index:
                    duplicate_indices.append(index)
                    first = rows[first_index[key]]
                    if all(row[column] == first[column] for column in CHECK_COLUMNS):
                        exact_duplicate_indices.append(index)
                else:
                    first_index[key] = index
            rewinds = [index for index in range(1, len(station_times)) if station_times[index] < station_times[index - 1]]
            if exact_duplicate_indices and rewinds:
                add_flag(flags, station, "all", min(station_times[i] for i in exact_duplicate_indices), max(station_times[i] for i in exact_duplicate_indices), "appended exact duplicate block", "correct", "Remove the later exact-duplicate block because it repeats earlier rows after a later timestamp.")
            elif duplicate_indices and rewinds:
                add_flag(flags, station, "all", min(station_times[i] for i in duplicate_indices), max(station_times[i] for i in duplicate_indices), "rewound non-identical duplicate timestamps", "exclude", "Exclude only the second occurrence of each rewound timestamp because the repeated rows follow a logger-time rewind.")
            for previous, current in zip(station_times, station_times[1:]):
                if current - previous > timedelta(minutes=10):
                    gap_start = previous + timedelta(minutes=10)
                    gap_end = current - timedelta(minutes=10)
                    gps_times = gps_outer_times(gps_files[station])
                    gps_gap = any(
                        gps_current - gps_previous > timedelta(hours=1)
                        and gps_previous <= gap_end and gps_current >= gap_start
                        for gps_previous, gps_current in zip(gps_times, gps_times[1:])
                    )
                    if gps_gap:
                        issue = "weather and GPS coverage gap"
                        note = "Weather and GPS records are both absent across the expected 10-minute intervals."
                    else:
                        issue = "missing weather records"
                        note = "Expected 10-minute weather records are absent across this interval."
                    add_flag(flags, station, "all", gap_start, gap_end, issue, "exclude", note)
            station_end = max(station_times)
            if network_end - station_end >= timedelta(hours=1):
                add_flag(flags, station, "all", station_end + timedelta(minutes=10), network_end, "missing final coverage", "exclude", "This station ends before the network's latest weather timestamp.")

        for station in sorted(station_ids):
            summary = gps_summary(gps_files[station])
            if summary is None:
                raise InputError(f"gps/{station}.nmea: no usable GPGGA coordinate/elevation records")
            gps_lat, gps_lon, gps_elevation = summary
            metadata = stations[station]
            if abs(gps_lat - float(metadata["lat"])) > 0.01 or abs(gps_lon - float(metadata["lon"])) > 0.01 or abs(gps_elevation - float(metadata["elevation_m"])) > 20:
                issue = "GPS latitude disagrees with station metadata" if abs(gps_lat - float(metadata["lat"])) > 0.01 else "GPS elevation mismatch"
                add_flag(flags, station, "metadata", network_start, network_end, issue, "keep", "GPS metadata disagrees with stations.csv, but the weather measurements are retained pending identity verification.")

        output = Path.cwd() / "flags.csv"
        with output.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(flags)
        print(f"Wrote {len(flags)} flags to {output}")
        return 0
    except InputError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    except (KeyError, OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
