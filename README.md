# RVGL Telemetry

A lightweight Windows telemetry overlay and OBS capture companion for **Re-Volt GL (RVGL)**.

RVGL Telemetry reads live race state directly from `RVGL.exe` without injecting DLLs or modifying game files, and renders:

- **Race leaderboard:** live position, driver name, gap to the car ahead and `FINISH` status
- **Best Laps Top 5:** fastest recorded race laps with automatic exclusion of RVGL's unset `300000 ms` sentinel
- **New Race Best Lap banner:** compact animated notification when the overall race record drops
- **OBS Window Capture output:** a separate `RVGL Telemetry OBS` window using a `#00FF00` color key and independent sizing

## Controls

| Shortcut | Action |
| --- | --- |
| `F9` | Show or hide the in-game overlay |
| `Ctrl + Alt + Q` | Quit RVGL Telemetry cleanly |

## Fullscreen Compatibility

The in-game overlay uses a native Win32 per-pixel-alpha layered window (`WS_EX_LAYERED` + `UpdateLayeredWindow`), which depends on Windows Desktop Window Manager (DWM) composition:

- **NVIDIA GPUs:** If the overlay disappears in Full Screen, open **NVIDIA Control Panel → Manage 3D settings → Vulkan/OpenGL present method** and set it to **Prefer layered on DXGI Swapchain**.
- **AMD Radeon GPUs:** On certain AMD/OpenGL configurations, the native overlay may not appear in Full Screen because AMD Software: Adrenalin Edition does not expose an equivalent DXGI-layered OpenGL presentation toggle and exclusive OpenGL fullscreen can bypass DWM composition. Running RVGL in **Windowed mode** is the supported workaround.

## Configuration

Settings live in `config.ini` beside `RVGLTelemetry.exe` (or in the repository root when running from source):

```ini
[Appearance]
panel_width = 240
panel_opacity = 100
text_scale = 100

[OBS]
panel_width = 200
text_scale = 80
```

In OBS, add **RVGL Telemetry OBS** as a Window Capture source, apply a **Color Key** filter for `#00FF00`, and optionally set source opacity around `72%`.

## Running From Source

Requires Windows and Python 3.11–3.13:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src\RVGLTelemetry.py
```

Run the regression tests:

```powershell
python -m unittest discover -s tests -v
```

## Building the Windows Release

Run [scripts/BUILD_WINDOWS_RELEASE.bat](scripts/BUILD_WINDOWS_RELEASE.bat) to build the standalone no-console `dist\RVGLTelemetry.exe` using [RVGLTelemetry.spec](RVGLTelemetry.spec) and stage `release\`, then run [scripts/MAKE_PUBLIC_ZIP.bat](scripts/MAKE_PUBLIC_ZIP.bat) to produce `RVGL-Telemetry-v1.0.3-Windows.zip` (`RVGLTelemetry.exe`, `config.ini`, and `README.txt`). Prebuilt binaries are distributed via GitHub Releases rather than committed to the repository.

## Repository Layout

```text
src/         Application source modules
tests/       Automated regression tests
docs/        Player release README, build notes, and hardware test checklist
scripts/     Windows PyInstaller build and ZIP packaging scripts
assets/      Application icon
```

## License

Licensed under the [MIT License](LICENSE).
