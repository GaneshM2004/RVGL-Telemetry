"""Overlay state formatting, leaderboards, best-lap tracking, and gap smoothing."""

from __future__ import annotations

import math
import time
from typing import Any

from diagnostics import log_info

# RVGL initializes car best_lap_ms to 300000 ms until a real lap is completed.
BEST_LAP_UNSET_MS = 300000
BEST_MAX_ROWS = 5

BEST_LAP_POPUP_DURATION = 4.5
BEST_LAP_POPUP_IN = 0.38
BEST_LAP_POPUP_OUT = 0.65

# Telemetry samples at 10 Hz, while numeric gap readouts refresh at 2 Hz for readability.
GAP_DISPLAY_INTERVAL = 0.5


def format_rvgl_time_ms(total_ms: Any) -> str:
    """Format millisecond lap time as MM:SS:mmm."""
    if total_ms is None:
        return "--:--:---"
    try:
        ms = int(total_ms)
    except (TypeError, ValueError):
        return "--:--:---"
    if ms <= 0:
        return "00:00:000"
    minutes, remainder = divmod(ms, 60_000)
    seconds, milliseconds = divmod(remainder, 1_000)
    return f"{minutes:02d}:{seconds:02d}:{milliseconds:03d}"


def racing_cars(cars: list[Any]) -> list[Any]:
    """Filter active cars participating in the race (excluding spectator/ghost types)."""
    return [
        car
        for car in cars
        if getattr(car, "car_type", None) in (1, 2, 3)
        and getattr(car, "race_position_0", None) is not None
        and 0 <= car.race_position_0 < 100
    ]


def clip_name(name: str | None, max_chars: int = 16) -> str:
    cleaned = (name or "UNKNOWN").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1] + "…"


def _to_finite_float(value: Any) -> float | None:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def build_race_leaderboard(
    cars: list[Any], show_live_gaps: bool = True
) -> list[dict[str, Any]]:
    """Build race order with gap to the immediately preceding position."""
    car_rows: list[dict[str, Any]] = []

    for car in cars:
        position_0 = getattr(car, "race_position_0", None)
        if position_0 is None or not (0 <= position_0 < 100):
            continue
        try:
            position = int(position_0) + 1
        except (TypeError, ValueError):
            continue

        finished = bool(getattr(car, "finished", False))
        if finished:
            final_pos = getattr(car, "final_race_position_0", -1)
            if isinstance(final_pos, int) and 0 <= final_pos < 100:
                position = final_pos + 1

        car_rows.append(
            {
                "position": position,
                "name": clip_name(getattr(car, "name", "") or "UNKNOWN", max_chars=15),
                "car": car,
                "gap_m": None,
                "finished": finished,
                "is_player": bool(getattr(car, "is_player", False)),
                "address": getattr(car, "address", None),
            }
        )

    car_rows.sort(key=lambda row: (row["position"], str(row["name"]).lower()))

    if show_live_gaps:
        previous_distance: float | None = None
        previous_leader_gap: float | None = None

        for row in car_rows:
            car = row["car"]
            current_distance = _to_finite_float(getattr(car, "race_distance", None))
            current_leader_gap = _to_finite_float(getattr(car, "gap_to_leader_m", None))

            if row["position"] == 1:
                row["gap_m"] = 0.0
            else:
                if current_distance is not None and previous_distance is not None:
                    gap = (previous_distance - current_distance) / 200.0
                    if math.isfinite(gap) and gap >= 0.0:
                        row["gap_m"] = gap

                if (
                    row["gap_m"] is None
                    and current_leader_gap is not None
                    and previous_leader_gap is not None
                ):
                    gap = current_leader_gap - previous_leader_gap
                    if math.isfinite(gap) and gap >= 0.0:
                        row["gap_m"] = gap

            if current_distance is not None:
                previous_distance = current_distance
            if current_leader_gap is not None:
                previous_leader_gap = current_leader_gap

    return [
        {
            "position": row["position"],
            "name": row["name"],
            "gap_m": row["gap_m"] if show_live_gaps else None,
            "finished": row["finished"],
            "is_player": row["is_player"],
            "address": row["address"],
        }
        for row in car_rows
    ]


def build_best_lap_top5(cars: list[Any]) -> list[dict[str, Any]]:
    """Return up to 5 fastest valid best laps recorded in the current race."""
    candidates: list[tuple[int, str, Any]] = []

    for car in cars:
        best_ms = getattr(car, "best_lap_time_ms", 0)
        try:
            best_ms = int(best_ms)
        except (TypeError, ValueError):
            continue

        if best_ms <= 0 or best_ms == BEST_LAP_UNSET_MS:
            continue

        name = clip_name(getattr(car, "name", "") or "UNKNOWN")
        if not name or name.upper().startswith("ENTRY_"):
            continue

        candidates.append((best_ms, name.lower(), car))

    candidates.sort(key=lambda item: (item[0], item[1]))

    return [
        {
            "rank": rank,
            "name": clip_name(getattr(car, "name", "") or "UNKNOWN"),
            "best_lap": format_rvgl_time_ms(best_ms),
            "best_lap_ms": best_ms,
            "address": getattr(car, "address", None),
        }
        for rank, (best_ms, _name, car) in enumerate(
            candidates[:BEST_MAX_ROWS], start=1
        )
    ]


def _build_spectator_fallback_gaps(
    cars: list[Any], route_length: float | None
) -> dict[int, float]:
    """Compute display-only adjacent gaps from lap + track_t for spectator transitions."""
    if route_length is None or route_length <= 0:
        return {}

    entries: list[tuple[int, int, float, Any]] = []
    for car in cars:
        try:
            position = int(getattr(car, "race_position_0", None))
            lap = int(getattr(car, "internal_lap", None))
            track_t = float(getattr(car, "track_t", None))
        except (TypeError, ValueError):
            continue

        if not (0 <= position < 100) or not math.isfinite(track_t):
            continue

        distance = (lap + 1) * float(route_length) - track_t
        if math.isfinite(distance):
            entries.append((position, lap, distance, car))

    if len(entries) < 2:
        return {}

    entries.sort(key=lambda item: item[0])
    result: dict[int, float] = {}
    previous: tuple[int, int, float, Any] | None = None

    for position, lap, distance, car in entries:
        if previous is not None:
            _prev_pos, prev_lap, prev_distance, _prev_car = previous
            gap = (prev_distance - distance) / 200.0
            lap_delta = abs(prev_lap - lap)
            max_reasonable = ((lap_delta + 1.15) * float(route_length)) / 200.0
            if math.isfinite(gap) and 0.0 <= gap <= max_reasonable:
                result[car.address] = gap
        previous = (position, lap, distance, car)

    return result


class SpectatorGapCache:
    """Short-lived gap snapshot preserving usable gaps across spectator transitions."""

    def __init__(self, ttl_seconds: float = 90.0):
        self._ttl_seconds = ttl_seconds
        self._gaps: dict[int, float] = {}
        self._updated_at: float = 0.0
        self._track_id: int | None = None

    def clear(self) -> None:
        self._gaps.clear()
        self._updated_at = 0.0
        self._track_id = None

    def update(self, cars: list[Any], track_id: int | None, now: float) -> None:
        if track_id != self._track_id:
            self._gaps.clear()
            self._track_id = track_id

        ordered: list[tuple[int, Any]] = []
        for car in cars:
            position = getattr(car, "race_position_0", None)
            if position is None:
                continue
            try:
                ordered.append((int(position), car))
            except (TypeError, ValueError):
                continue

        ordered.sort(key=lambda item: item[0])

        snapshot: dict[int, float] = {}
        previous_distance: float | None = None
        for _position, car in ordered:
            address = getattr(car, "address", None)
            distance = _to_finite_float(getattr(car, "race_distance", None))
            if address is None or distance is None:
                continue
            if previous_distance is not None:
                gap = (previous_distance - distance) / 200.0
                if math.isfinite(gap) and 0.0 <= gap < 100000.0:
                    snapshot[address] = gap
            previous_distance = distance

        if snapshot:
            self._gaps = snapshot
            self._updated_at = now

    def get(self, address: int | None, now: float | None = None) -> float | None:
        if address is None or not self._gaps:
            return None
        current_time = time.perf_counter() if now is None else now
        if current_time - self._updated_at > self._ttl_seconds:
            return None
        return self._gaps.get(address)


_DEFAULT_GAP_CACHE = SpectatorGapCache()


def _refresh_spectator_display_gaps(
    leaderboard: list[dict[str, Any]],
    cars: list[Any],
    telemetry: Any,
    gap_cache: SpectatorGapCache,
) -> None:
    if len(leaderboard) < 2:
        return

    route_length = getattr(telemetry, "total_route_length", None)
    fallback = _build_spectator_fallback_gaps(cars, route_length)
    car_by_address = {getattr(car, "address", None): car for car in cars}

    previous_distance: float | None = None
    previous_leader_gap: float | None = None
    now = time.perf_counter()

    for row in leaderboard:
        address = row.get("address")
        car = car_by_address.get(address)
        live_gap: float | None = None

        if car is not None:
            distance = _to_finite_float(getattr(car, "race_distance", None))
            if distance is not None and previous_distance is not None:
                candidate = (previous_distance - distance) / 200.0
                if math.isfinite(candidate) and candidate >= 0.0:
                    live_gap = candidate
            if distance is not None:
                previous_distance = distance

            leader_gap = _to_finite_float(getattr(car, "gap_to_leader_m", None))
            if (
                live_gap is None
                and leader_gap is not None
                and previous_leader_gap is not None
            ):
                candidate = leader_gap - previous_leader_gap
                if math.isfinite(candidate) and candidate >= 0.0:
                    live_gap = candidate
            if leader_gap is not None:
                previous_leader_gap = leader_gap

        cached_gap = gap_cache.get(address, now=now)
        fallback_gap = fallback.get(address)

        chosen: float | None = None
        if live_gap is not None and live_gap > 0.05:
            chosen = live_gap
        elif live_gap is not None:
            chosen = (
                fallback_gap
                if fallback_gap is not None and fallback_gap > 0.05
                else live_gap
            )

        if chosen is None and cached_gap is not None:
            chosen = cached_gap
        if chosen is None and fallback_gap is not None:
            chosen = fallback_gap

        row["gap_m"] = max(0.0, chosen) if chosen is not None else None

    if leaderboard:
        leaderboard[0]["gap_m"] = 0.0


def build_overlay_state(
    telemetry: Any,
    gap_cache: SpectatorGapCache | None = None,
) -> dict[str, Any]:
    """Convert raw RaceTelemetry into a thread-safe snapshot for rendering."""
    cache = gap_cache or _DEFAULT_GAP_CACHE
    cars = racing_cars(telemetry.cars)

    local_ptr = getattr(
        telemetry, "local_player_car_address", telemetry.player_car_address
    )
    viewed_ptr = getattr(telemetry, "viewed_car_address", local_ptr)
    spectator_mode = bool(getattr(telemetry, "viewed_by_spectator", False))

    viewed = next((car for car in cars if car.address == viewed_ptr), None)
    if not spectator_mode:
        viewed = next((car for car in cars if car.address == local_ptr), viewed)

    race_finished = bool(getattr(telemetry, "race_finished", False))
    results_mode = bool(cars) and all(
        bool(getattr(car, "finished", False))
        and getattr(car, "final_race_position_0", -1) >= 0
        for car in cars
    )

    track_id = getattr(telemetry, "track_id", None)
    now = time.perf_counter()

    if not spectator_mode and not results_mode:
        cache.update(cars, track_id, now)

    leaderboard = build_race_leaderboard(cars, show_live_gaps=not results_mode)

    if spectator_mode and not results_mode:
        _refresh_spectator_display_gaps(leaderboard, cars, telemetry, cache)

    top5 = build_best_lap_top5(cars)

    viewed_name = ""
    viewed_position = None
    if viewed is not None:
        viewed_name = clip_name(getattr(viewed, "name", "") or "UNKNOWN")
        viewed_position = getattr(viewed, "race_position_1", None)
        if getattr(viewed, "finished", False):
            final_pos = getattr(viewed, "final_race_position_0", -1)
            if isinstance(final_pos, int) and 0 <= final_pos < 100:
                viewed_position = final_pos + 1

    return {
        "ok": True,
        "mode": "SPECTATOR" if spectator_mode else "PLAYER",
        "viewed_name": viewed_name,
        "viewed_position": viewed_position,
        "leaderboard": leaderboard,
        "top5": top5,
        "race_finished": bool(race_finished or results_mode),
    }


def popup_alpha_and_offset(elapsed: float) -> tuple[float, int]:
    """Return normalized opacity [0..1] and vertical slide offset for the best-lap banner."""
    if elapsed < 0.0 or elapsed >= BEST_LAP_POPUP_DURATION:
        return 0.0, -22

    if elapsed < BEST_LAP_POPUP_IN:
        t = max(0.0, min(1.0, elapsed / BEST_LAP_POPUP_IN))
        eased = 1.0 - (1.0 - t) ** 3
        return eased, int(round(-22 * (1.0 - eased)))

    fade_start = BEST_LAP_POPUP_DURATION - BEST_LAP_POPUP_OUT
    if elapsed >= fade_start:
        t = max(0.0, min(1.0, (elapsed - fade_start) / BEST_LAP_POPUP_OUT))
        eased = t * t * (3.0 - 2.0 * t)
        return 1.0 - eased, int(round(-8 * eased))

    return 1.0, 0


class BestLapPopupTracker:
    """Detect outright race-best lap improvements and drive banner animation."""

    def __init__(self) -> None:
        self._race_best_lap_ms: int | None = None
        self._popup_started: float | None = None
        self._popup_driver: str = ""
        self._popup_lap_ms: int = 0
        self._race_finished_latched: bool = False

    def reset(self) -> None:
        self._race_best_lap_ms = None
        self._popup_started = None
        self._popup_driver = ""
        self._popup_lap_ms = 0
        self._race_finished_latched = False

    def trigger_test(self, now: float, driver: str = "TEST DRIVER", lap_ms: int = 25702) -> None:
        self._popup_started = now
        self._popup_driver = driver
        self._popup_lap_ms = lap_ms

    def update(self, state: dict[str, Any], now: float) -> dict[str, Any] | None:
        top5 = state.get("top5", []) or []
        race_finished = bool(state.get("race_finished", False))

        records: list[tuple[int, str, Any]] = []
        for row in top5:
            try:
                best_ms = int(row.get("best_lap_ms", 0))
            except (TypeError, ValueError):
                continue
            if best_ms <= 0 or best_ms == BEST_LAP_UNSET_MS:
                continue
            name = str(row.get("name", "UNKNOWN") or "UNKNOWN")
            address = row.get("address")
            key = address if address is not None else name.lower()
            records.append((best_ms, name, key))

        # Run detection before latching finished state so a record on the final
        # lap still triggers its banner.
        if records and not self._race_finished_latched:
            current_best, current_driver, _ = min(
                records, key=lambda item: (item[0], item[1].lower())
            )
            if self._race_best_lap_ms is None or current_best > self._race_best_lap_ms:
                # Baseline on initial mid-race attach or unflagged race restart.
                self._race_best_lap_ms = current_best
            elif current_best < self._race_best_lap_ms:
                self._race_best_lap_ms = current_best
                self._popup_started = now
                self._popup_driver = clip_name(current_driver, 18)
                self._popup_lap_ms = current_best
                log_info(
                    "BEST LAP",
                    f"New race record: {self._popup_driver} "
                    f"{format_rvgl_time_ms(current_best)}",
                )

        if race_finished:
            if not self._race_finished_latched:
                self._race_finished_latched = True
                self._race_best_lap_ms = None
        elif self._race_finished_latched:
            self._race_finished_latched = False
            self._race_best_lap_ms = None

        return self.active_popup(now)

    def active_popup(self, now: float) -> dict[str, Any] | None:
        """Return the current popup animation frame, or None when inactive."""
        if self._popup_started is None:
            return None

        elapsed = now - self._popup_started
        if elapsed >= BEST_LAP_POPUP_DURATION:
            self._popup_started = None
            return None

        alpha, slide_y = popup_alpha_and_offset(elapsed)
        return {
            "alpha": alpha,
            "slide_y": slide_y,
            "driver": self._popup_driver,
            "lap_ms": self._popup_lap_ms,
        }


class GapDisplayLimiter:
    """Hold numeric gap strings steady for 0.5 s between visual refreshes."""

    def __init__(self, interval_seconds: float = GAP_DISPLAY_INTERVAL) -> None:
        self._interval = interval_seconds
        self._display_gaps: dict[Any, float] = {}
        self._last_update: float | None = None

    def reset(self) -> None:
        self._display_gaps.clear()
        self._last_update = None

    def apply(self, state: dict[str, Any], now: float) -> dict[str, Any]:
        rows = state.get("leaderboard", []) or []
        refresh = (
            self._last_update is None
            or (now - self._last_update) >= self._interval
        )

        if refresh or not self._display_gaps:
            snapshot: dict[Any, float] = {}
            for row in rows:
                if row.get("position") == 1 or row.get("finished"):
                    continue
                address = row.get("address")
                gap = _to_finite_float(row.get("gap_m"))
                if address is not None and gap is not None:
                    snapshot[address] = max(0.0, gap)
            if snapshot:
                self._display_gaps = snapshot
            self._last_update = now

        rendered = dict(state)
        rendered_rows: list[dict[str, Any]] = []
        for row in rows:
            row_copy = dict(row)
            if row_copy.get("position") != 1 and not row_copy.get("finished"):
                address = row_copy.get("address")
                if address in self._display_gaps:
                    row_copy["gap_m"] = self._display_gaps[address]
            rendered_rows.append(row_copy)

        rendered["leaderboard"] = rendered_rows
        return rendered
