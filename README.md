# RVGL Telemetry

A lightweight telemetry overlay for RVGL.

RVGL Telemetry adds:

- Live race leaderboard
- Gap to the car ahead
- Best Laps Top 5
- New race-best lap notification
- OBS support
- Automatic resolution and Windows display scaling
- Configurable panel width

## Download

Get the latest Windows release here:

**[Download RVGL Telemetry](../../releases/latest)**

## Quick Start

1. Download the latest Windows ZIP.
2. Extract it anywhere.
3. Start RVGL.
4. Run `RVGLTelemetry.exe`.
5. Start or join a race.

## Controls

`F9` — Show / hide the in-game telemetry overlay

`Ctrl + Alt + Q` — Quit RVGL Telemetry

F8 is not used because RVGL uses it for screenshots.

## OBS

Start RVGLTelemetry.exe and add:

`RVGL Telemetry OBS`

as a Window Capture source in OBS.

Use an OBS Color Key filter with:

color :`#00FF00`(Green)
Opacity: 72%

See the README included with the Windows release for the full setup.

## Configuration

`config.ini` can be used to adjust the panel size and appearance.

Default panel width:

`240`

## Notes

Windowed or Borderless Windowed mode is recommended.
