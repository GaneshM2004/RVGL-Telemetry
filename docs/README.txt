RVGL Telemetry v1.0.3
======================

A small telemetry overlay for RVGL. It adds a race leaderboard and a Best
Laps board without replacing the game's normal HUD.

GETTING STARTED
---------------

1. Extract the files to any folder.
2. Start RVGL.
3. Run RVGLTelemetry.exe.
4. Start or join a race.

The program can also be started before RVGL. It will wait for the game and
connect when RVGL is running.

PLAYER CONTROLS
---------------

F9           Show or hide the in-game telemetry overlay.
Ctrl + Alt + Q
             Quit RVGL Telemetry.

F8 is not used because RVGL uses F8 for screenshots.

The program is designed to run as a single instance. Closing the telemetry
window shuts the telemetry program down cleanly.

WHAT IS SHOWN
-------------

Race board
- Current race position
- Driver name
- Gap to the car directly ahead
- FINISH when a driver has finished

Best Laps
- Top five best laps recorded in the race
- "No Time Set" until a real lap time is available

RVGL's initial 300000 ms best-lap value is treated as an unset value and is
not shown as a real lap time.

A short "NEW RACE BEST LAP" message appears when a new race-best lap is set.

RESOLUTION AND DISPLAY SCALING
------------------------------

The layout was originally tuned at 1280x720 and scales automatically to the
RVGL client resolution.

The release has been tested with a range of resolutions, including 640x480,
800x600, 1280x720 and 1920x1080. Windows display scaling such as 100%, 125%
and 150% is supported.

Fullscreen and Windowed modes are supported when Windows Desktop Window
Manager (DWM) composition is active. On some OpenGL systems, the fullscreen
presentation method determines whether external overlays remain visible.

FULLSCREEN ON SOME NVIDIA SYSTEMS
---------------------------------

If the overlay works in Windowed mode but disappears in Full Screen:

1. Open NVIDIA Control Panel.
2. Go to Manage 3D settings.
3. Find "Vulkan/OpenGL present method".
4. Set it to "Prefer layered on DXGI Swapchain".
5. Apply the setting and restart RVGL.

If available, apply the setting specifically to RVGL rather than globally.

FULLSCREEN ON AMD RADEON SYSTEMS
--------------------------------

AMD Software: Adrenalin Edition does not expose an equivalent setting to
NVIDIA's "Prefer layered on DXGI Swapchain" for OpenGL applications.

When RVGL runs in exclusive OpenGL Full Screen mode and bypasses Windows
DWM composition, external transparent overlay windows cannot be composited
on top of the game surface.

Recommended workaround on AMD Radeon graphics:
1. Run RVGL in Windowed mode (press F11 in-game, or launch rvgl.exe -window).
2. Set RVGL's resolution to match your desktop resolution if you want a
   full-screen layout.

Optional test:
- You may also try launching RVGL with "rvgl.exe -nores" (which prevents
  display mode changes when entering fullscreen). Depending on the AMD driver
  and Windows version, this may or may not keep DWM composition active.
- Note: "OpenGL Triple Buffering" in AMD Adrenalin only adds a third buffer
  when V-Sync is enabled and is not an equivalent to NVIDIA's DXGI
  swapchain setting.

CONFIGURATION
-------------

config.ini is kept beside RVGLTelemetry.exe.

PLAYER OVERLAY
--------------

The default player panel width is:

[Appearance]
panel_width = 240

The allowed range is 180 to 500 pixels.

You can also change panel opacity and text scale in the same section.

OBS / STREAMING
---------------

Start RVGLTelemetry.exe and add "RVGL Telemetry OBS" as a Window Capture
source in OBS.

Add an OBS Color Key filter using:

#00FF00

The OBS output has separate size settings, so a streamer can make it smaller
without changing the player's in-game overlay.

Example:

[OBS]
panel_width = 200
text_scale = 80

OBS panel width: 160 to 500
OBS text scale: 50 to 125

A source opacity of about 72% works well with the default OBS appearance.

LOG FILE
--------

The release build does not open a Command Prompt.

If something goes wrong, diagnostic output may be written to:

    RVGLTelemetry.log

The log is stored beside RVGLTelemetry.exe.

TROUBLESHOOTING
---------------

Overlay not visible
- Make sure RVGL is running.
- Make sure RVGLTelemetry.exe is running.
- Try restarting both RVGL and the telemetry program.
- If the problem happens only in Full Screen on NVIDIA, use the NVIDIA
  Control Panel setting described above.
- If the problem happens only in Full Screen on AMD Radeon, press F11 to
  switch RVGL to Windowed mode (or launch with rvgl.exe -window).

OBS shows a green background
- Check that the Color Key filter is using #00FF00.

F9 does nothing
- Another program may already be using the F9 global hotkey.

REPORTING A PROBLEM
-------------------

When reporting a problem, include:
- RVGL version
- RVGL resolution and display mode (Windowed or Full Screen)
- Windows display scaling
- GPU model and driver version
- RVGLTelemetry.log, if it was created
- A screenshot when possible
