from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class RaceEntry:

    index: int
    car_type: int
    spawn_type: int
    car_model: int
    network_id: int
    is_local: int
    name: str


@dataclass
class CarTelemetry:

    address: int

    model_index: Optional[int]
    car_type: Optional[int]
    network_id: Optional[int]

    raw_lap: Optional[int]

    track_t: Optional[float]

    normalized_progress: Optional[float]

    race_position_0: Optional[int]
    race_position_1: Optional[int]

    race_position_score: Optional[int]

    internal_lap: Optional[int]

    race_distance: Optional[float]

    speed_cm_s: Optional[float]
    speed_kmh: Optional[float]

    x: Optional[float]
    y: Optional[float]
    z: Optional[float]

    # ----------------------------------------
    # New candidate for RVGL HUD gap
    # ----------------------------------------

    gap_to_car_ahead_raw: Optional[int]

    car_just_ahead_flag: Optional[int]

    # ----------------------------------------
    # Derived values
    # ----------------------------------------

    gap_to_leader_m: Optional[float] = None

    gap_ahead_m: Optional[float] = None

    gap_behind_m: Optional[float] = None

    race_entry_index: Optional[int] = None

    name: str = "UNKNOWN"


@dataclass
class RaceTelemetry:

    game_mode: Optional[int]

    race_state: Optional[int]

    race_finished: Optional[int]

    lap_timer: Optional[float]

    active_car_count: Optional[int]

    total_route_length: Optional[float]

    player_car_address: Optional[int]

    track_id: Optional[int]

    race_entries: list

    cars: list