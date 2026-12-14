# Contributing to RVGL Telemetry

Contributions that add new features and improve reliability, rendering quality, diagnostics, or documentation are welcome.

## Development Setup

1. Use Windows 10/11 with Python 3.11–3.13.
2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Run the application from source:

   ```powershell
   python src\RVGLTelemetry.py
   ```

## Testing

Run the automated test suite before opening a pull request:

```powershell
python -m unittest discover -s tests -v
```

If your change affects overlay window behaviour, DPI scaling, or fullscreen compatibility, also follow the hardware verification checklist in [docs/MANUAL_TEST_PROCEDURE.md](docs/MANUAL_TEST_PROCEDURE.md) and note which GPU/display modes were tested.

## Code Guidelines

- Keep `src/addresses.py`, `src/memory.py`, `src/models.py`, and `src/telemetry.py` memory offsets and race-math intact unless a change specifically targets verified RVGL version updates.
- Do not introduce DLL injection, OpenGL/SDL hooks, or external binaries/dependencies without strong justification.
- Preserve existing `config.ini` keys, `F9` / `Ctrl+Alt+Q` hotkeys, and `RVGL Telemetry OBS` Window Capture compatibility.
- Keep Win32 API bindings isolated in `src/win32_api.py`, add type hints on public functions, and release GDI/Win32 handles explicitly.

## Pull Requests

- Keep pull requests focused on one clear change.
- Include the test output (`python -m unittest discover -s tests -v`) in your PR description.
- Do not commit generated `build/`, `dist/`, `release/`, `*.exe`, `*.zip`, or `RVGLTelemetry.log` files.
