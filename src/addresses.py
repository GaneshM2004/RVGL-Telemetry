# ============================================================
# RVGL TELEMETRY - MEMORY ADDRESSES
# ============================================================

# -------------------------
# General race state
# -------------------------

GAME_MODE = 0x006E34C0

RACE_STATE_MACHINE = 0x016942DC
RACE_FINISHED_FLAG = 0x016F7901

# -------------------------
# Lap-related values
# -------------------------

# Older racing-loop values.
RACE_TOTAL_LAPS = 0x016F7904
RACE_CURRENT_LAP = 0x016F7908
RACE_LAP_TIMER = 0x016F790C

# Confirmed useful session value from our test.
SESSION_LAP_COUNT = 0x0AE8E92C

# Another confirmed race-instance lap source.
RACE_ENTRY_LAPS = 0x00F3EB10

# Other documented lap-related candidates.
LAPS_CONFIG = 0x006E34D4
NUM_LAPS_BYTE = 0x006E34F2
NUM_LAPS2_BYTE = 0x0AE8E9BE
LAPS_CONFIG2 = 0x0AE8E9C0


# -------------------------
# Race participant table
# -------------------------

RACE_PLAYER_SLOT = 0x00F3EB00
RACE_ENTRY_COUNT = 0x00F3EB04
RACE_ENTRY_TABLE = 0x00F3EB50
RACE_ENTRY_STRIDE = 0x50


# -------------------------
# Runtime car system
# -------------------------

CAR_LIST_HEAD = 0x0ACEE9E8
CAR_LIST_TAIL = 0x0ACEE9E0

ACTIVE_CAR_COUNT = 0x0ACEE7E4

# Direct pointer to local player's runtime CarEntity.
PLAYER_CAR_PTR = 0x0ACEE7E8


# -------------------------
# Track / route
# -------------------------

TOTAL_ROUTE_LENGTH = 0x006E3AE0


# -------------------------
# CarEntity offsets
# -------------------------

CAR_PREV = 0x08
CAR_NEXT = 0x10

CAR_MODEL_INDEX = 0x00
CAR_TYPE = 0x04

CAR_PHYSICS_BODY = 0x40
CAR_PHYSICS_DATA_PTR = 0xC8


# -------------------------
# Race / progress
# -------------------------

# This is retained as a RAW field for diagnostics.
# It did NOT match the HUD lap in our tests.

CAR_TRACK_NORM = 0x6918
CAR_GAP_TO_AHEAD = 0x68B4
CAR_RACE_POSITION = 0x69C0
CAR_RACE_POSITION_SCORE = 0x69C4
CAR_FINISH_TIME = 0x6A48
CAR_FINAL_RACE_POSITION = 0x6A4C

# ============================================================
# RVGL ROUTE / RACE DISTANCE
# ============================================================

# CarEntity race-progress fields from the documented RVGL formula.
CAR_LAP_RAW = 0x1010
CAR_LAP_COUNT = 0x1010
CAR_LAP_COUNT_INT = 0x0F40

# Confirmed with Cheat Engine against RVGL HUD values.
CAR_LIVE_LAP_TIMER_MS = 0x0F44
CAR_LAST_LAP_MS = 0x0F48
CAR_BEST_LAP_MS = 0x0F4C
CAR_ROUTE_SECTION = 0x6910
CAR_TRACK_T = 0x6914

# RouteSection table
ROUTE_SECTION_TABLE = 0x006E3AF0
ROUTE_SECTION_STRIDE = 0x50
ROUTE_SECTION_ROUTE_VAL = 0x0C


# -------------------------
# Camera / spectator
# -------------------------
PRIMARY_CAMERA = 0x016F8E60
CAMERA_ATTACHED_BODY = 0xC8
PHYSICS_BODY_CAR = 0x2A0


# -------------------------
# Performance
# -------------------------

CAR_SPEED_CM_S = 0x698C


# -------------------------
# Networking / identity
# -------------------------

CAR_NETWORK_ID = 0x6A84


# -------------------------
# Physics body
# -------------------------

PHYS_X = 0x14
PHYS_Y = 0x18
PHYS_Z = 0x1C

PHYS_FORWARD_X = 0x6C
PHYS_FORWARD_Y = 0x70
PHYS_FORWARD_Z = 0x74


# -------------------------
# Speed conversion
# -------------------------

# Validated against RVGL HUD KPH display: +0x698C raw × 0.018.
SPEED_CM_S_TO_KMH = 0.018