# RVGL Telemetry Manual Hardware Test Procedure

This checklist covers manual verification on real GPU/display configurations
that cannot be simulated in headless unit tests.

## 1. Windowed RVGL (Baseline — All GPUs)

1. Launch `RVGL.exe` in Windowed mode (`F11` or `rvgl.exe -window`).
2. Launch `RVGLTelemetry.exe`.
3. Start or join a race.
4. Verify:
   - Race leaderboard and Best Laps boards appear aligned to the RVGL client area.
   - Mouse clicks pass through the overlay to RVGL (click-through).
   - `F9` toggles the native overlay off and back on without losing race state.
   - `RVGL Telemetry OBS` window updates independently with `#00FF00` background.
   - Closing `RVGL Telemetry OBS` or pressing `Ctrl+Alt+Q` shuts down cleanly.
   - Check `RVGLTelemetry.log` for `[WINDOW]` presentation lines (`caption=True`, `fullscreen_bounds=False`).

## 2. Fullscreen RVGL — NVIDIA Graphics

1. In NVIDIA Control Panel -> Manage 3D settings, set
   **Vulkan/OpenGL present method** to **Prefer layered on DXGI Swapchain**.
2. Launch RVGL in Full Screen (`F11`) at 1280x720 and native desktop resolution.
3. Launch `RVGLTelemetry.exe` and start a race.
4. Verify:
   - Overlay remains visible on top of fullscreen RVGL.
   - Overlay does not steal focus or minimize RVGL when shown or toggled with `F9`.
   - `NEW RACE BEST LAP` banner renders smoothly without flickering.

## 3. Fullscreen RVGL — AMD Radeon Vega (e.g., Acer Aspire 3 NX.HVTEL.004)

Because AMD Software: Adrenalin Edition does not expose a DXGI swapchain
layering toggle for OpenGL, test the following sequence on the target laptop:

1. **Test A — Default RVGL Full Screen (`F11`)**:
   - Launch RVGL in Full Screen and start `RVGLTelemetry.exe`.
   - Record whether the overlay is visible or hidden behind exclusive fullscreen.
   - Save `RVGLTelemetry.log` (check `[WINDOW]` and `[COMPAT]` lines).
2. **Test B — RVGL Full Screen with `-nores`**:
   - Launch `rvgl.exe -nores` in Full Screen at desktop resolution (1920x1080).
   - Record whether the overlay remains visible and whether `F9` / Alt-Tab work
     without dropping Z-order.
3. **Test C — RVGL Windowed Fallback (`F11` / `-window`)**:
   - Switch RVGL to Windowed mode (`F11` or `rvgl.exe -window`) at 1920x1080 or 1280x720.
   - Confirm the overlay is visible, click-through, and stays topmost over RVGL.
4. **Test D — Windows Display Scaling (100%, 125%, 150%)**:
   - Confirm panel alignment and crisp text at the laptop's native scaling setting.
