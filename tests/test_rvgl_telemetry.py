"""Regression test suite for RVGL Telemetry."""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import threading
import unittest
from ctypes import wintypes
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_ROOT = os.path.join(PROJECT_ROOT, "src")
if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

import RVGLTelemetry
from config import AppConfig, load_config
from overlay_state import (
    BEST_LAP_UNSET_MS,
    BestLapPopupTracker,
    GapDisplayLimiter,
    SpectatorGapCache,
    build_best_lap_top5,
    build_race_leaderboard,
    format_rvgl_time_ms,
)
from overlay_windows import DualOverlayRunner, NativeOverlay, OBSLayerWindow
from rendering import (
    LOW_RES_RACE_TOP_MIN_PX,
    OBS_KEY_COLOR,
    compose_overlay_image,
    compute_board_placements,
    compute_ui_scale,
    render_overlay_image,
    rgba_to_bgra_premultiplied,
    rgba_to_obs_rgb,
)
from win32_api import (
    GWL_EXSTYLE,
    HOTKEY_QUIT_ID,
    HOTKEY_TOGGLE_ID,
    HTTRANSPARENT,
    MA_NOACTIVATE,
    PM_REMOVE,
    SingleInstanceGuard,
    WM_CLOSE,
    WM_MOUSEACTIVATE,
    WM_NCHITTEST,
    WM_QUIT,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TOPMOST,
    WS_EX_TRANSPARENT,
    _get_window_long_ptr,
    enable_per_monitor_dpi_awareness,
    get_window_dpi,
    register_global_hotkeys,
    unregister_global_hotkeys,
    user32,
)


def _sample_cars():
    return [
        SimpleNamespace(
            address=0x1001,
            car_type=1,
            race_position_0=0,
            race_position_1=1,
            race_distance=5000.0,
            gap_to_leader_m=0.0,
            finished=False,
            final_race_position_0=-1,
            is_player=True,
            name="P1_PLAYER",
            best_lap_time_ms=25123,
            internal_lap=1,
            track_t=100.0,
        ),
        SimpleNamespace(
            address=0x1002,
            car_type=2,
            race_position_0=1,
            race_position_1=2,
            race_distance=4400.0,
            gap_to_leader_m=3.0,
            finished=False,
            final_race_position_0=-1,
            is_player=False,
            name="CPU_RIVAL_LONG_NAME_TEST",
            best_lap_time_ms=26450,
            internal_lap=1,
            track_t=700.0,
        ),
        SimpleNamespace(
            address=0x1003,
            car_type=2,
            race_position_0=2,
            race_position_1=3,
            race_distance=4000.0,
            gap_to_leader_m=5.0,
            finished=True,
            final_race_position_0=2,
            is_player=False,
            name="FINISHED_CAR",
            best_lap_time_ms=BEST_LAP_UNSET_MS,
            internal_lap=2,
            track_t=10.0,
        ),
    ]


def _sample_state():
    cars = _sample_cars()
    return {
        "ok": True,
        "mode": "PLAYER",
        "viewed_name": "P1_PLAYER",
        "viewed_position": 1,
        "leaderboard": build_race_leaderboard(cars, show_live_gaps=True),
        "top5": build_best_lap_top5(cars),
        "race_finished": False,
    }


def _drain_thread_messages():
    msg = wintypes.MSG()
    drained = []
    for _ in range(256):
        if not user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            break
        drained.append(int(msg.message))
        if msg.message != WM_QUIT:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    return drained


class ConfigTests(unittest.TestCase):
    def test_defaults_and_file_creation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "config.ini")
            cfg = load_config(cfg_path, create_if_missing=True)
            self.assertTrue(os.path.exists(cfg_path))
            self.assertTrue(cfg.enabled)
            self.assertEqual(cfg.panel_width, 240)
            self.assertEqual(cfg.panel_opacity, 100.0)
            self.assertEqual(cfg.text_scale, 100.0)
            self.assertEqual(cfg.obs_panel_width, 200)
            self.assertEqual(cfg.obs_text_scale, 80.0)

    def test_clamping_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "config.ini")
            with open(cfg_path, "w", encoding="utf-8") as fh:
                fh.write(
                    "[Overlay]\nenabled = not_a_bool\n"
                    "[Appearance]\npanel_width = 9999\npanel_opacity = 5\ntext_scale = 10\n"
                    "[OBS]\npanel_width = 50\ntext_scale = 500\n"
                )
            cfg = load_config(cfg_path, create_if_missing=False)
            self.assertTrue(cfg.enabled)
            self.assertEqual(cfg.panel_width, 500)
            self.assertEqual(cfg.panel_opacity, 40.0)
            self.assertEqual(cfg.text_scale, 75.0)
            self.assertEqual(cfg.obs_panel_width, 160)
            self.assertEqual(cfg.obs_text_scale, 125.0)


class ScalingAndPositioningTests(unittest.TestCase):
    def test_resolution_scaling_baseline_and_proportional(self):
        self.assertAlmostEqual(compute_ui_scale(1280, 720), 1.0)
        self.assertAlmostEqual(compute_ui_scale(1920, 1080), 1.5)
        self.assertAlmostEqual(compute_ui_scale(640, 480), 0.5)

    def test_overlay_positioning_720p_1080p_and_low_res_clamp(self):
        cfg = AppConfig()
        state = _sample_state()

        img_720, ox, oy = compose_overlay_image(state, 720, 1280, config=cfg)
        self.assertEqual((ox, oy), (0, 0))
        self.assertEqual(img_720.size, (1280, 720))

        placements_720 = compute_board_placements(1280, 720, (240, 112), (240, 90), cfg)
        self.assertEqual(placements_720["race"], (10, 200))
        self.assertEqual(placements_720["best"], (1280 - 18 - 240, 720 - 275 - 90))

        placements_640 = compute_board_placements(640, 480, (180, 90), (180, 80), cfg)
        self.assertEqual(placements_640["race"][1], LOW_RES_RACE_TOP_MIN_PX)

    def test_obs_dimensions_and_text_scale_are_independent(self):
        cfg = AppConfig(panel_width=320, text_scale=110.0, obs_panel_width=180, obs_text_scale=70.0)
        state = _sample_state()

        native_race = render_overlay_image(state, 720, 1280, board="race", ui_scale=1.0, config=cfg)
        obs_race = render_overlay_image(
            state,
            720,
            1280,
            board="race",
            ui_scale=1.0,
            config=cfg,
            panel_width_override=cfg.obs_panel_width,
            text_scale_factor_override=cfg.obs_text_scale_factor,
        )
        self.assertEqual(native_race.width, 320)
        self.assertEqual(obs_race.width, 180)


class RenderingAndTelemetryTests(unittest.TestCase):
    def test_race_leaderboard_and_best_laps_rendering(self):
        cars = _sample_cars()
        leaderboard = build_race_leaderboard(cars, show_live_gaps=True)
        self.assertEqual(leaderboard[0]["position"], 1)
        self.assertEqual(leaderboard[0]["gap_m"], 0.0)
        self.assertAlmostEqual(leaderboard[1]["gap_m"], 3.0)
        self.assertTrue(leaderboard[2]["finished"])

        top5 = build_best_lap_top5(cars)
        self.assertEqual(len(top5), 2)  # 300000 ms sentinel excluded
        self.assertEqual(top5[0]["best_lap"], format_rvgl_time_ms(25123))

        state = _sample_state()
        composed, _, _ = compose_overlay_image(
            state,
            720,
            1280,
            popup={"driver": "P1_PLAYER", "lap_ms": 25123, "alpha": 1.0, "slide_y": 0},
        )
        # Transparent outside panels, opaque/translucent inside panels
        self.assertEqual(composed.getpixel((0, 0))[3], 0)
        self.assertGreater(composed.getpixel((30, 215))[3], 0)

        premul = rgba_to_bgra_premultiplied(composed)
        self.assertEqual(len(premul), 1280 * 720 * 4)

        obs_rgb = rgba_to_obs_rgb(composed)
        self.assertEqual(obs_rgb.mode, "RGB")
        self.assertEqual(obs_rgb.getpixel((0, 0)), OBS_KEY_COLOR)
        self.assertNotEqual(obs_rgb.getpixel((30, 215)), OBS_KEY_COLOR)

    def test_best_lap_popup_tracker_and_gap_limiter(self):
        tracker = BestLapPopupTracker()
        # First tick establishes baseline without emitting popup
        self.assertIsNone(tracker.update(_sample_state(), now=1.0))

        faster = _sample_state()
        faster["top5"][0]["best_lap_ms"] = 24000
        popup = tracker.update(faster, now=2.0)
        self.assertIsNotNone(popup)
        self.assertEqual(popup["lap_ms"], 24000)

        limiter = GapDisplayLimiter(interval_seconds=0.5)
        first = limiter.apply(_sample_state(), now=10.0)
        self.assertAlmostEqual(first["leaderboard"][1]["gap_m"], 3.0)

        changed = _sample_state()
        changed["leaderboard"][1]["gap_m"] = 9.5
        held = limiter.apply(changed, now=10.2)
        self.assertAlmostEqual(held["leaderboard"][1]["gap_m"], 3.0)

        updated = limiter.apply(changed, now=10.6)
        self.assertAlmostEqual(updated["leaderboard"][1]["gap_m"], 9.5)


class Win32LifecycleTests(unittest.TestCase):
    def tearDown(self):
        _drain_thread_messages()

    def test_dpi_awareness_and_window_dpi(self):
        mode = enable_per_monitor_dpi_awareness()
        self.assertIn(mode, ("Per-Monitor V2", "Per-Monitor", "System/default"))
        overlay = NativeOverlay()
        try:
            dpi = get_window_dpi(overlay.hwnd)
            self.assertGreaterEqual(dpi, 96)
        finally:
            overlay.close()
            _drain_thread_messages()

    def test_native_overlay_styles_clickthrough_and_layered_render(self):
        overlay = NativeOverlay()
        try:
            ex_style = int(_get_window_long_ptr(overlay.hwnd, GWL_EXSTYLE))
            self.assertTrue(ex_style & WS_EX_LAYERED)
            self.assertTrue(ex_style & WS_EX_TRANSPARENT)
            self.assertTrue(ex_style & WS_EX_TOPMOST)
            self.assertTrue(ex_style & WS_EX_NOACTIVATE)

            self.assertEqual(
                overlay._wndproc(overlay.hwnd, WM_NCHITTEST, 0, 0),
                HTTRANSPARENT,
            )
            self.assertEqual(
                overlay._wndproc(overlay.hwnd, WM_MOUSEACTIVATE, 0, 0),
                MA_NOACTIVATE,
            )

            img = Image.new("RGBA", (120, 80), (10, 20, 30, 180))
            overlay.render_window(overlay.hwnd, img, screen_x=0, screen_y=0)
        finally:
            overlay.close()
            _drain_thread_messages()

    def test_closing_windows_posts_quit_and_runner_shuts_down(self):
        runner = DualOverlayRunner()
        try:
            self.assertIsNotNone(runner.native.hwnd)
            self.assertIsNotNone(runner.obs.hwnd)

            # Closing OBS window posts WM_QUIT
            user32.SendMessageW(runner.obs.hwnd, WM_CLOSE, 0, 0)
            self.assertIn(WM_QUIT, _drain_thread_messages())

            # Closing native window destroys it and posts WM_QUIT
            user32.SendMessageW(runner.native.hwnd, WM_CLOSE, 0, 0)
            self.assertIn(WM_QUIT, _drain_thread_messages())
        finally:
            runner.close()
            _drain_thread_messages()

    def test_single_instance_protection(self):
        name = f"Local\\RVGLTelemetry_Test_{os.getpid()}"
        first = SingleInstanceGuard(name)
        second = SingleInstanceGuard(name)
        try:
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
        finally:
            second.release()
            first.release()

        reacquired = SingleInstanceGuard(name)
        try:
            self.assertTrue(reacquired.acquire())
        finally:
            reacquired.release()

    def test_hotkey_registration_and_cleanup(self):
        # Verify registration/unregistration flow deterministically via mock,
        # plus real Win32 RegisterHotKey/UnregisterHotKey roundtrip.
        with patch.object(user32, "RegisterHotKey", return_value=True) as mock_reg, \
             patch.object(user32, "UnregisterHotKey", return_value=True) as mock_unreg:
            registered = register_global_hotkeys()
            self.assertEqual(
                [hid for hid, _ in registered],
                [HOTKEY_TOGGLE_ID, HOTKEY_QUIT_ID],
            )
            self.assertEqual(mock_reg.call_count, 2)
            unregister_global_hotkeys(registered)
            self.assertEqual(mock_unreg.call_count, 2)

        real_registered = register_global_hotkeys()
        unregister_global_hotkeys(real_registered)

    def test_dual_overlay_runner_update_and_shutdown(self):
        runner = DualOverlayRunner()
        try:
            state = _sample_state()
            with patch("overlay_windows.rvgl_client_geometry", return_value=(0, 0, 1280, 720)):
                runner.update(rvgl_hwnd=None, state=state)
                # When rvgl_hwnd is None, NativeOverlay hides cleanly and OBS parks
                self.assertFalse(runner.native._visible)
                self.assertTrue(runner.obs._waiting)

            # Verify NativeOverlay.update + OBSLayerWindow.render with a live state
            with patch("overlay_windows.rvgl_client_geometry", return_value=(10, 10, 1280, 720)), \
                 patch("overlay_windows.is_window_above", return_value=True):
                runner.update(rvgl_hwnd=runner.obs.hwnd, state=state)
                self.assertTrue(runner.native._visible)
                self.assertFalse(runner.obs._waiting)
                self.assertIsNotNone(runner.obs._bits)
        finally:
            runner.close()
            _drain_thread_messages()

    def test_telemetry_worker_clean_shutdown(self):
        stop_event = threading.Event()
        store = RVGLTelemetry.SharedTelemetryState()
        cache = SpectatorGapCache()
        with patch.object(RVGLTelemetry, "find_process_id", return_value=None):
            worker = threading.Thread(
                target=RVGLTelemetry.telemetry_worker,
                args=(stop_event, store, cache, "Test Adapter"),
                daemon=True,
            )
            worker.start()
            stop_event.set()
            worker.join(timeout=2.0)
            self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
