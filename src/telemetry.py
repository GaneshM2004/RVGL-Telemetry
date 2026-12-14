from __future__ import annotations

import math

import addresses as A

from memory import ProcessMemory

from models import (
    RaceEntry,
    CarTelemetry,
    RaceTelemetry,
)


MAX_CARS_TO_WALK = 64


# ============================================================
# POINTER VALIDATION
# ============================================================

def valid_pointer(
    pointer: int | None
) -> bool:

    if pointer is None:
        return False

    return (
        0x10000
        <= pointer
        <
        0x0000800000000000
    )


# ============================================================
# SAFE MEMORY READ
# ============================================================

def try_read(
    function,
    address,
    default=None
):

    try:

        return function(address)

    except Exception:

        return default


# ============================================================
# LAP SOURCES
# ============================================================

def read_lap_sources(
    mem: ProcessMemory,
    address_adjustment: int = 0
):

    return {

        "session_lap_count":
            try_read(
                mem.read_i32,
                A.SESSION_LAP_COUNT
                +
                address_adjustment
            ),

        "race_entry_laps":
            try_read(
                mem.read_i32,
                A.RACE_ENTRY_LAPS
                +
                address_adjustment
            ),

        "old_total_laps":
            try_read(
                mem.read_i32,
                A.RACE_TOTAL_LAPS
                +
                address_adjustment
            ),

        "old_current_lap":
            try_read(
                mem.read_i32,
                A.RACE_CURRENT_LAP
                +
                address_adjustment
            ),
    }


# ============================================================
# RACE PARTICIPANTS
# ============================================================

def read_race_entries(
    mem: ProcessMemory,
    address_adjustment: int = 0
):

    count = try_read(

        mem.read_i32,

        A.RACE_ENTRY_COUNT
        +
        address_adjustment,

        0
    )

    if count is None:
        count = 0

    if count < 0 or count > 30:
        count = 0

    entries = []

    for index in range(count):

        address = (

            A.RACE_ENTRY_TABLE
            +
            address_adjustment
            +
            index
            *
            A.RACE_ENTRY_STRIDE
        )

        try:

            entry = RaceEntry(

                index=index,

                car_type=
                    mem.read_i32(
                        address + 0x00
                    ),

                spawn_type=
                    mem.read_i32(
                        address + 0x04
                    ),

                car_model=
                    mem.read_i32(
                        address + 0x08
                    ),

                network_id=
                    mem.read_i32(
                        address + 0x18
                    ),

                is_local=
                    mem.read_i32(
                        address + 0x1C
                    ),

                name=
                    mem.read_c_string(
                        address + 0x40,
                        16
                    ),
            )

            if not entry.name:

                entry.name = (
                    f"ENTRY_{index:02d}"
                )

            entries.append(entry)

        except Exception:

            break

    return entries


# ============================================================
# RUNTIME CARS
# ============================================================

def read_cars(
    mem: ProcessMemory,
    address_adjustment: int = 0
):

    head = mem.read_ptr(

        A.CAR_LIST_HEAD
        +
        address_adjustment
    )

    cars = []

    visited = set()

    current = head

    for _ in range(MAX_CARS_TO_WALK):

        if not valid_pointer(current):
            break

        if current in visited:
            break

        visited.add(current)

        try:

            # ------------------------------------------------
            # Identity
            # ------------------------------------------------

            model_index = mem.read_i32(

                current
                +
                A.CAR_MODEL_INDEX
            )

            car_type = mem.read_i32(

                current
                +
                A.CAR_TYPE
            )

            network_id = mem.read_i32(

                current
                +
                A.CAR_NETWORK_ID
            )

            # ------------------------------------------------
            # Lap / route section
            # ------------------------------------------------

            lap_count_raw = mem.read_i32(
                                    current
                                    + A.CAR_LAP_RAW
            )

            lap_count_int = mem.read_i32(
                                    current
                                    + A.CAR_LAP_COUNT_INT
            )

            route_section_index = mem.read_i32(
                                    current
                                    + A.CAR_ROUTE_SECTION
            )

            # ------------------------------------------------
            # Track progress
            # ------------------------------------------------

            track_t = mem.read_f32(

                current
                +
                A.CAR_TRACK_T
            )

            normalized = mem.read_f32(

                current
                +
                A.CAR_TRACK_NORM
            )

            # ------------------------------------------------
            # Race position
            # ------------------------------------------------

            position_0 = mem.read_i32(

                current
                +
                A.CAR_RACE_POSITION
            )

            if (
                0
                <=
                position_0
                <
                100
            ):

                position_1 = (
                    position_0
                    +
                    1
                )

            else:

                position_1 = None

            # ------------------------------------------------
            # Race score
            # ------------------------------------------------

            race_score = mem.read_i32(

                current
                +
                A.CAR_RACE_POSITION_SCORE
            )

            # ------------------------------------------------
            # Finish result fields
            # ------------------------------------------------

            finish_time_ms = mem.read_i32(

                current
                +
                A.CAR_FINISH_TIME
            )

            final_race_position = mem.read_i32(

                current
                +
                A.CAR_FINAL_RACE_POSITION
            )

            # Confirmed HUD timing fields (integer milliseconds).
            live_lap_timer_ms = max(0, mem.read_i32(current + A.CAR_LIVE_LAP_TIMER_MS))
            last_lap_ms = max(0, mem.read_i32(current + A.CAR_LAST_LAP_MS))
            best_lap_ms = max(0, mem.read_i32(current + A.CAR_BEST_LAP_MS))

            # +0x6A48 is 0 until finished; +0x6A4C is 0-based
            # final position and remains -1 (0xffffffff) until set.
            finished = (
                finish_time_ms is not None
                and finish_time_ms > 0
            )

            # ------------------------------------------------
            # RVGL gap-to-car-ahead candidate
            # ------------------------------------------------

            gap_to_ahead = mem.read_u16(

                current
                +
                A.CAR_GAP_TO_AHEAD
            )

            # ------------------------------------------------
            # NEW:
            # car-just-ahead flag
            # ------------------------------------------------

            car_just_ahead = mem.read_u8(

                current
                +
                0x68C4
            )

            # ------------------------------------------------
            # Speed
            # ------------------------------------------------

            speed_cm_s = mem.read_f32(

                current
                +
                A.CAR_SPEED_CM_S
            )

            speed_kmh = None

            if math.isfinite(
                speed_cm_s
            ):

                speed_kmh = (

                    speed_cm_s
                    *
                    A.SPEED_CM_S_TO_KMH
                )

            # ------------------------------------------------
            # Physics
            # ------------------------------------------------

            physics = mem.read_ptr(

                current
                +
                A.CAR_PHYSICS_DATA_PTR
            )

            x = None
            y = None
            z = None

            if valid_pointer(physics):

                x = mem.read_f32(

                    physics
                    +
                    A.PHYS_X
                )

                y = mem.read_f32(

                    physics
                    +
                    A.PHYS_Y
                )

                z = mem.read_f32(

                    physics
                    +
                    A.PHYS_Z
                )

            # ------------------------------------------------
            # Build car
            # ------------------------------------------------

            car = CarTelemetry(

                address=current,

                model_index=model_index,

                car_type=car_type,

                network_id=network_id,

                raw_lap=lap_count_raw,

                track_t=track_t,

                normalized_progress=
                    normalized,

                race_position_0=
                    position_0,

                race_position_1=
                    position_1,

                race_position_score=
                    race_score,

                internal_lap=lap_count_int,

                race_distance=None,

                speed_cm_s=
                    speed_cm_s,

                speed_kmh=
                    speed_kmh,

                x=x,

                y=y,

                z=z,

                gap_to_car_ahead_raw=
                    gap_to_ahead,

                car_just_ahead_flag=
                    car_just_ahead,
            )

            # Finish fields are attached dynamically so models.py does not need
            # to change for this telemetry phase.
            car.finish_time_ms = finish_time_ms
            car.final_race_position_0 = final_race_position
            car.finished = finished
            car.current_lap_time_ms = live_lap_timer_ms
            car.last_lap_time_ms = last_lap_ms
            car.best_lap_time_ms = best_lap_ms

            cars.append(car)

            # ------------------------------------------------
            # Next car
            # ------------------------------------------------

            current = mem.read_ptr(

                current
                +
                A.CAR_NEXT
            )

        except Exception:

            break

    return cars


# ============================================================
# NAME MAPPING
# ============================================================

def map_car_names(
    cars,
    entries
):

    used = set()

    # --------------------------------------------------------
    # Network ID
    # --------------------------------------------------------

    for car in cars:

        if (
            car.network_id is None
            or
            car.network_id == 0
        ):

            continue

        matches = [

            entry

            for entry in entries

            if (
                entry.index
                not in used

                and
                entry.network_id
                ==
                car.network_id
            )
        ]

        if len(matches) == 1:

            entry = matches[0]

            car.name = (
                entry.name
            )

            car.race_entry_index = (
                entry.index
            )

            used.add(
                entry.index
            )

    # --------------------------------------------------------
    # Model fallback
    # --------------------------------------------------------

    for car in cars:

        if (
            car.race_entry_index
            is not None
        ):

            continue

        matches = [

            entry

            for entry in entries

            if (
                entry.index
                not in used

                and
                entry.car_model
                ==
                car.model_index
            )
        ]

        if len(matches) == 1:

            entry = matches[0]

            car.name = (
                entry.name
            )

            car.race_entry_index = (
                entry.index
            )

            used.add(
                entry.index
            )


# ============================================================
# RACE DISTANCE
# ============================================================

def calculate_race_distance(cars, route_length):
    """Continuous forward race distance from the validated race score."""
    if route_length is None or route_length <= 0:
        for car in cars:
            car.race_distance = None
        return

    for car in cars:
        if car.race_position_score is None:
            car.race_distance = None
            continue
        try:
            car.race_distance = float(route_length) + float(car.race_position_score)
        except Exception:
            car.race_distance = None


def _wrap_route_delta(delta, route_length):
    half = route_length / 2.0
    while delta > half:
        delta -= route_length
    while delta < -half:
        delta += route_length
    return delta


# ============================================================
# GAP PROBE
# ============================================================

def calculate_candidate_gaps(
    cars,
    player_address,
    route_length
):
    """HUD-style nearby gap: negative ahead, positive behind."""
    player = next(
        (car for car in cars if car.address == player_address),
        None
    )
    if player is None or player.track_t is None or player.race_position_0 is None:
        return
    if route_length is None or route_length <= 0:
        return

    ahead = next(
        (car for car in cars if car.race_position_0 == player.race_position_0 - 1),
        None
    )
    behind = next(
        (car for car in cars if car.race_position_0 == player.race_position_0 + 1),
        None
    )

    if ahead is not None and ahead.race_distance is not None and player.race_distance is not None:
        # HUD convention: car ahead is shown as a negative gap.
        player.gap_ahead_m = (
            float(player.race_distance) - float(ahead.race_distance)
        ) / 200.0

    if behind is not None and behind.race_distance is not None and player.race_distance is not None:
        # HUD convention: car behind is shown as a positive gap.
        player.gap_behind_m = (
            float(player.race_distance) - float(behind.race_distance)
        ) / 200.0


# ============================================================
# GAP TO LEADER
# ============================================================

def calculate_leader_gaps(
    cars
):
    """Calculate non-negative gap-to-leader in HUD meters.

    RVGL race-position order is already exposed by car+0x69c0.
    The car at position 1 is treated as the leader.
    """
    for car in cars:
        # Dynamic field so no models.py change is required yet.
        car.gap_to_leader_m = None

    eligible = [
        car
        for car in cars
        if (
            car.race_position_0 is not None
            and car.race_distance is not None
        )
    ]

    if not eligible:
        return

    leader = min(
        eligible,
        key=lambda car: car.race_position_0
    )

    for car in eligible:
        try:
            gap = (
                float(leader.race_distance)
                - float(car.race_distance)
            ) / 200.0

            # Position 1 itself must be exactly 0.
            car.gap_to_leader_m = max(0.0, gap)
        except Exception:
            car.gap_to_leader_m = None


# ============================================================
# SPECTATOR / VIEW TARGET
# ============================================================

def resolve_camera_target(
    mem: ProcessMemory,
    cars,
    address_adjustment: int = 0
):
    """Resolve the CarEntity currently attached to the primary camera.

    Verified chain:
        *(0x016F8E60)        -> primary CameraEntity
        camera + 0xC8        -> attached PhysicsBody
        body + 0x2A0         -> owning CarEntity
    """
    primary_camera = try_read(
        mem.read_ptr,
        A.PRIMARY_CAMERA + address_adjustment
    )
    if not valid_pointer(primary_camera):
        return None

    attached_body = try_read(
        mem.read_ptr,
        primary_camera + A.CAMERA_ATTACHED_BODY
    )
    if not valid_pointer(attached_body):
        return None

    car_ptr = try_read(
        mem.read_ptr,
        attached_body + A.PHYSICS_BODY_CAR
    )
    if not valid_pointer(car_ptr):
        return None

    return next(
        (car for car in cars if car.address == car_ptr),
        None
    )


def resolve_view_car(
    mem: ProcessMemory,
    cars,
    local_player_ptr: int | None,
    address_adjustment: int = 0
):
    """Return (viewed_car, spectator_mode).

    While the local runtime car is a normal player car (type 1), keep
    telemetry focused on it. Once it becomes the spectator/disabled slot
    (type 9), follow the car attached to the primary spectator camera.
    """
    local_car = next(
        (car for car in cars if car.address == local_player_ptr),
        None
    )

    camera_car = resolve_camera_target(
        mem, cars, address_adjustment
    )

    # The camera target is the viewed car when it differs from the local
    # player. This covers multiplayer spectator mode even when the local
    # player's own runtime car has become type 9 or is absent from the active
    # racing subset.
    if camera_car is not None:
        if local_player_ptr is None or camera_car.address != local_player_ptr:
            return camera_car, True

        return camera_car, False

    if local_car is not None and getattr(local_car, "car_type", None) == 1:
        return local_car, False

    return local_car, False


# ============================================================
# MAIN COLLECTOR
# ============================================================

def collect(
    mem: ProcessMemory,
    address_adjustment: int = 0
):

    game_mode = try_read(

        mem.read_i32,

        A.GAME_MODE
        +
        address_adjustment
    )

    race_state = try_read(

        mem.read_i32,

        A.RACE_STATE_MACHINE
        +
        address_adjustment
    )

    race_finished = try_read(

        mem.read_u8,

        A.RACE_FINISHED_FLAG
        +
        address_adjustment
    )

    lap_timer = try_read(

        mem.read_f32,

        A.RACE_LAP_TIMER
        +
        address_adjustment
    )

    active_cars = try_read(

        mem.read_i32,

        A.ACTIVE_CAR_COUNT
        +
        address_adjustment
    )

    route_length = try_read(

        mem.read_f32,

        A.TOTAL_ROUTE_LENGTH
        +
        address_adjustment
    )

    player_ptr = try_read(

        mem.read_ptr,

        A.PLAYER_CAR_PTR
        +
        address_adjustment
    )

    track_id = try_read(

        mem.read_i32,

        0x006E34D8
        +
        address_adjustment
    )

    entries = read_race_entries(

        mem,

        address_adjustment
    )

    cars = read_cars(

        mem,

        address_adjustment
    )

    map_car_names(

        cars,

        entries
    )

    # --------------------------------------------------------
    # Local player vs. viewed/spectated car
    # --------------------------------------------------------

    local_player_ptr = player_ptr

    viewed_car, spectator_mode = resolve_view_car(
        mem,
        cars,
        local_player_ptr,
        address_adjustment
    )

    viewed_ptr = (
        viewed_car.address
        if viewed_car is not None
        else local_player_ptr
    )

    for car in cars:
        car.is_player = (car.address == local_player_ptr)
        car.is_viewed = (car.address == viewed_ptr)

    # --------------------------------------------------------
    # Race distance
    # --------------------------------------------------------

    calculate_race_distance(

        cars,

        route_length
    )

    # --------------------------------------------------------
    # Candidate HUD gaps
    # --------------------------------------------------------

    calculate_candidate_gaps(

        cars,

        viewed_ptr,

        route_length
    )

    # --------------------------------------------------------
    # Gap to leader
    # --------------------------------------------------------

    calculate_leader_gaps(

        cars
    )

    result = RaceTelemetry(

        game_mode=game_mode,

        race_state=race_state,

        race_finished=race_finished,

        lap_timer=lap_timer,

        active_car_count=active_cars,

        total_route_length=route_length,

        player_car_address=viewed_ptr,

        track_id=track_id,

        race_entries=entries,

        cars=cars,
    )

    # RaceTelemetry currently allows these dynamic fields; they keep local
    # identity separate from the currently viewed car.
    result.local_player_car_address = local_player_ptr
    result.viewed_car_address = viewed_ptr
    result.viewed_by_spectator = spectator_mode

    result.lap_sources = (
        read_lap_sources(
            mem,
            address_adjustment
        )
    )

    return result