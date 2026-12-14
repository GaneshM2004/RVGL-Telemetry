"""RVGL Telemetry — native Windows overlay and OBS Window Capture entry point."""

from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes
from typing import Any

from config import AppConfig, default_config_path, load_config
from diagnostics import close_frozen_logging, log_info, setup_frozen_logging
from memory import ProcessMemory
from overlay_state import SpectatorGapCache, build_overlay_state
from overlay_windows import DualOverlayRunner
from rendering import OBS_SOURCE_OPACITY, UI_BASE_HEIGHT, UI_BASE_WIDTH
from telemetry import collect
from win32_api import (
    HOTKEY_QUIT_ID,
    HOTKEY_TOGGLE_ID,
    PM_REMOVE,
    SingleInstanceGuard,
    WM_HOTKEY,
    WM_QUIT,
    enable_per_monitor_dpi_awareness,
    find_main_window,
    find_process_id,
    get_primary_display_adapter,
    inspect_window_presentation,
    is_process_alive,
    register_global_hotkeys,
    unregister_global_hotkeys,
    user32,
)

RELEASE_VERSION = "1.0.3"
PROCESS_NAME = "RVGL.exe"

TELEMETRY_HZ = 10.0
WINDOW_TRACK_HZ = 30.0
UI_REFRESH_MS = 16


class SharedTelemetryState:
    """Thread-safe container shared between the telemetry worker and GUI loop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rvgl_hwnd: int | None = None
        self._state: dict[str, Any] = {
            "ok": False,
            "error": "Waiting for RVGL...",
            "mode": "WAITING",
            "viewed_name": "",
            "viewed_position": None,
            "leaderboard": [],
            "top5": [],
        }

    def set_error(self, error: str, *, clear_hwnd: bool = False) -> None:
        with self._lock:
            if clear_hwnd:
                self._rvgl_hwnd = None
            self._state.update(
                {
                    "ok": False,
                    "error": error,
                    "mode": "WAITING",
                }
            )

    def update(self, rvgl_hwnd: int | None, new_state: dict[str, Any]) -> None:
        with self._lock:
            self._rvgl_hwnd = rvgl_hwnd
            self._state = new_state

    def snapshot(self) -> tuple[int | None, dict[str, Any]]:
        with self._lock:
            copied = dict(self._state)
            copied["leaderboard"] = list(self._state.get("leaderboard", []))
            copied["top5"] = list(self._state.get("top5", []))
            return self._rvgl_hwnd, copied


def _log_presentation_if_changed(
    hwnd: int,
    last_signature: tuple[Any, ...] | None,
    adapter_name: str,
    warned_fullscreen: bool,
) -> tuple[tuple[Any, ...] | None, bool]:
    info = inspect_window_presentation(hwnd)
    if info is None:
        return last_signature, warned_fullscreen

    signature = (
        info["client"],
        info["window_rect"],
        info["monitor_rect"],
        info["has_caption"],
        info["fullscreen_bounds"],
        info["dpi"],
    )
    if signature != last_signature:
        log_info(
            "WINDOW",
            f"RVGL client={info['client']} window={info['window_rect']} "
            f"monitor={info['monitor_rect']} fullscreen_bounds={info['fullscreen_bounds']} "
            f"caption={info['has_caption']} dpi={info['dpi']}",
        )
        if info["fullscreen_bounds"] and not warned_fullscreen and "amd" in adapter_name.lower():
            log_info(
                "COMPAT",
                "RVGL is covering the monitor without a window frame on AMD graphics. "
                "If the overlay is hidden in exclusive fullscreen, switch RVGL to "
                "Windowed mode (F11 or -window) or test -nores.",
            )
            warned_fullscreen = True
    return signature, warned_fullscreen


def telemetry_worker(
    stop_event: threading.Event,
    store: SharedTelemetryState,
    gap_cache: SpectatorGapCache,
    adapter_name: str,
) -> None:
    """Poll RVGL process memory at 10 Hz and publish formatted overlay snapshots."""
    interval = 1.0 / TELEMETRY_HZ
    pid: int | None = None
    mem: ProcessMemory | None = None
    rvgl_hwnd: int | None = None
    last_pres_sig: tuple[Any, ...] | None = None
    warned_fullscreen = False

    try:
        while not stop_event.is_set():
            tick_start = time.perf_counter()

            try:
                if mem is not None and not is_process_alive(mem.handle):
                    mem.close()
                    mem = None
                    pid = None
                    rvgl_hwnd = None
                    last_pres_sig = None

                if pid is None or mem is None:
                    pid = find_process_id(PROCESS_NAME)
                    if pid is None:
                        store.set_error(f"{PROCESS_NAME} not running", clear_hwnd=True)
                        rvgl_hwnd = None
                        last_pres_sig = None
                        stop_event.wait(0.5)
                        continue
                    mem = ProcessMemory(pid)

                hwnd_valid = (
                    bool(rvgl_hwnd)
                    and bool(user32.IsWindow(rvgl_hwnd))
                    and bool(user32.IsWindowVisible(rvgl_hwnd))
                )
                if not hwnd_valid:
                    rvgl_hwnd = find_main_window(pid)

                if not rvgl_hwnd:
                    store.set_error("RVGL window not found", clear_hwnd=True)
                    stop_event.wait(0.25)
                    continue

                last_pres_sig, warned_fullscreen = _log_presentation_if_changed(
                    rvgl_hwnd, last_pres_sig, adapter_name, warned_fullscreen
                )

                telemetry = collect(mem)
                new_state = build_overlay_state(telemetry, gap_cache=gap_cache)
                store.update(rvgl_hwnd, new_state)

            except Exception as exc:
                store.set_error(repr(exc), clear_hwnd=True)
                if mem is not None:
                    mem.close()
                    mem = None
                pid = None
                rvgl_hwnd = None
                last_pres_sig = None

            remaining = interval - (time.perf_counter() - tick_start)
            if remaining > 0:
                stop_event.wait(remaining)
    finally:
        if mem is not None:
            mem.close()


def run_dual_overlay(
    config: AppConfig,
    store: SharedTelemetryState,
    gap_cache: SpectatorGapCache,
) -> None:
    """Run the Win32 message loop for the native overlay, OBS window, and hotkeys."""
    runner = DualOverlayRunner(config=config, gap_cache=gap_cache)
    msg = wintypes.MSG()
    interval = UI_REFRESH_MS / 1000.0
    max_sleep = 1.0 / WINDOW_TRACK_HZ
    next_update = 0.0
    registered_hotkeys = register_global_hotkeys()

    try:
        while True:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_QUIT:
                    return
                if msg.message == WM_HOTKEY:
                    hotkey_id = int(msg.wParam)
                    if hotkey_id == HOTKEY_TOGGLE_ID:
                        runner.native.toggle_enabled()
                    elif hotkey_id == HOTKEY_QUIT_ID:
                        log_info("HOTKEY", "Clean shutdown requested.")
                        return
                    continue
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            now = time.perf_counter()
            if now >= next_update:
                try:
                    rvgl_hwnd, state = store.snapshot()
                    runner.update(rvgl_hwnd, state)
                except Exception as exc:
                    log_info("DUAL", f"Update error: {exc!r}")
                next_update = now + interval

            sleep_for = min(max_sleep, max(0.002, next_update - time.perf_counter()))
            time.sleep(sleep_for)
    except KeyboardInterrupt:
        log_info("EXIT", "Interrupt received; shutting down cleanly.")
    finally:
        unregister_global_hotkeys(registered_hotkeys)
        runner.close()


def main() -> None:
    setup_frozen_logging()
    dpi_mode = enable_per_monitor_dpi_awareness()

    guard = SingleInstanceGuard()
    if not guard.acquire():
        close_frozen_logging()
        return

    stop_event = threading.Event()
    worker: threading.Thread | None = None

    try:
        config_path = default_config_path()
        config = load_config(config_path)
        adapter_name = get_primary_display_adapter()

        print(f"RVGL TELEMETRY v{RELEASE_VERSION} — NATIVE + SINGLE OBS WINDOW")
        print("=" * 70)
        print("Native overlay: per-pixel alpha layered window over RVGL")
        print("OBS window: RVGL Telemetry OBS (Window Capture + Color Key #00FF00)")
        print(f"OBS recommended source opacity: ~{OBS_SOURCE_OPACITY * 100:.0f}%")
        print("Hotkeys: F9 = toggle native overlay | Ctrl+Alt+Q = clean quit")
        print(f"UI baseline: {UI_BASE_WIDTH}x{UI_BASE_HEIGHT} -> automatic client scaling")
        print(f"DPI awareness: {dpi_mode}")
        print(f"Display adapter: {adapter_name}")
        print(f"Config: {config_path}")
        print()

        store = SharedTelemetryState()
        gap_cache = SpectatorGapCache()

        worker = threading.Thread(
            target=telemetry_worker,
            args=(stop_event, store, gap_cache, adapter_name),
            daemon=True,
            name="rvgl-overlay-telemetry",
        )
        worker.start()

        run_dual_overlay(config, store, gap_cache)
    finally:
        stop_event.set()
        if worker is not None and worker.is_alive():
            worker.join(timeout=1.5)
        guard.release()
        close_frozen_logging()


if __name__ == "__main__":
    main()
