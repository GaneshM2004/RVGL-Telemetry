"""Native Win32 layered overlay window and OBS Window Capture target."""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from typing import Any

from PIL import Image, ImageDraw

from config import AppConfig
from diagnostics import log_info
from overlay_state import (
    BestLapPopupTracker,
    GapDisplayLimiter,
    SpectatorGapCache,
)
from rendering import (
    OBS_KEY_COLOR,
    compose_overlay_image,
    load_font,
    rgba_to_bgra_premultiplied,
    rgba_to_obs_rgb,
)
from win32_api import (
    AC_SRC_ALPHA,
    AC_SRC_OVER,
    BI_RGB,
    BITMAPINFO,
    BITMAPINFOHEADER,
    BLENDFUNCTION,
    CS_HREDRAW,
    CS_VREDRAW,
    DIB_RGB_COLORS,
    ERROR_CLASS_ALREADY_EXISTS,
    HTTRANSPARENT,
    HWND_BOTTOM,
    HWND_TOPMOST,
    MA_NOACTIVATE,
    PAINTSTRUCT,
    SIZE,
    SRCCOPY,
    SWP_NOACTIVATE,
    SWP_NOMOVE,
    SWP_NOOWNERZORDER,
    SWP_NOSIZE,
    SWP_SHOWWINDOW,
    SW_HIDE,
    SW_SHOWNA,
    ULW_ALPHA,
    WM_CLOSE,
    WM_DESTROY,
    WM_ERASEBKGND,
    WM_MOUSEACTIVATE,
    WM_NCHITTEST,
    WM_PAINT,
    WNDCLASSEXW,
    WS_EX_APPWINDOW,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    WS_EX_TRANSPARENT,
    WS_POPUP,
    WndProcType,
    gdi32,
    is_window_above,
    is_window_topmost,
    kernel32,
    rvgl_client_geometry,
    user32,
)

OBS_DEFAULT_WIDTH = 1920
OBS_DEFAULT_HEIGHT = 1080


class NativeOverlay:
    """Per-pixel-alpha Win32 layered overlay positioned over the RVGL client."""

    CLASS_NAME = "RVGLTelemetryNativeOverlay"

    def __init__(
        self,
        config: AppConfig | None = None,
        gap_cache: SpectatorGapCache | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self.gap_cache = gap_cache
        self.hinstance = kernel32.GetModuleHandleW(None)
        self.hwnd: int | None = None
        # Keep a strong reference to the ctypes callback for the window lifetime.
        self._wndproc_callback = WndProcType(self._wndproc)

        self._last_geometry: tuple[int, int, int, int] | None = None
        self._last_image_signature: tuple[Any, ...] | None = None
        self._visible = False
        self.user_enabled = bool(self.config.enabled)

        self.popup_tracker = BestLapPopupTracker()
        self.gap_limiter = GapDisplayLimiter()
        self._test_popup_armed = False
        self._current_popup: dict[str, Any] | None = None

        self._register_class()
        self._create_window()

    def _register_class(self) -> None:
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_HREDRAW | CS_VREDRAW
        wc.lpfnWndProc = ctypes.cast(self._wndproc_callback, ctypes.c_void_p)
        wc.hInstance = self.hinstance
        wc.lpszClassName = self.CLASS_NAME

        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            err = ctypes.get_last_error()
            if err != ERROR_CLASS_ALREADY_EXISTS:
                raise ctypes.WinError(err)

    def _create_window(self) -> None:
        ex_style = (
            WS_EX_TOPMOST
            | WS_EX_LAYERED
            | WS_EX_TRANSPARENT
            | WS_EX_TOOLWINDOW
            | WS_EX_NOACTIVATE
        )
        self.hwnd = user32.CreateWindowExW(
            ex_style,
            self.CLASS_NAME,
            "RVGL Telemetry",
            WS_POPUP,
            0,
            0,
            100,
            100,
            None,
            None,
            self.hinstance,
            None,
        )
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())

    def _wndproc(self, hwnd, message, wparam, lparam):
        if message == WM_NCHITTEST:
            return HTTRANSPARENT
        if message == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if message == WM_ERASEBKGND:
            return 1
        if message == WM_CLOSE:
            user32.DestroyWindow(hwnd)
            return 0
        if message == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _sync_geometry_and_zorder(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        rvgl_hwnd: int | None,
    ) -> None:
        if not self.hwnd:
            return
        target = (int(x), int(y), max(1, int(width)), max(1, int(height)))
        geometry_changed = target != self._last_geometry

        if geometry_changed or not self._visible:
            self._last_geometry = target
            user32.SetWindowPos(
                self.hwnd,
                HWND_TOPMOST,
                target[0],
                target[1],
                target[2],
                target[3],
                SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
            return

        # Recover cleanly if RVGL or another window stripped TOPMOST or raised above us.
        if not is_window_topmost(self.hwnd) or (
            rvgl_hwnd and not is_window_above(self.hwnd, rvgl_hwnd)
        ):
            user32.SetWindowPos(
                self.hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
            log_info("NATIVE", "Reasserted TOPMOST Z-order above RVGL.")

    def hide(self, reset_race_state: bool = False) -> None:
        if self.hwnd and (self._visible or user32.IsWindowVisible(self.hwnd)):
            user32.ShowWindow(self.hwnd, SW_HIDE)
        self._visible = False
        self._last_geometry = None
        self._last_image_signature = None

        if reset_race_state:
            self.popup_tracker.reset()
            self.gap_limiter.reset()
            if self.gap_cache is not None:
                self.gap_cache.clear()

    def show_no_activate(self) -> None:
        if not self.hwnd:
            return
        if not self._visible or not user32.IsWindowVisible(self.hwnd):
            # SW_SHOWNA displays the layered window without activating or stealing
            # focus from a fullscreen/borderless game window.
            user32.ShowWindow(self.hwnd, SW_SHOWNA)
            self._visible = True

    def render_window(
        self,
        hwnd: int,
        image: Image.Image,
        screen_x: int | None = None,
        screen_y: int | None = None,
    ) -> None:
        bgra = rgba_to_bgra_premultiplied(image)
        width, height = image.size

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bmi.bmiHeader.biSizeImage = width * height * 4

        screen_dc = user32.GetDC(None)
        if not screen_dc:
            raise ctypes.WinError(ctypes.get_last_error())

        mem_dc = None
        dib = None
        old_obj = None
        bits = ctypes.c_void_p()

        try:
            mem_dc = gdi32.CreateCompatibleDC(screen_dc)
            if not mem_dc:
                raise ctypes.WinError(ctypes.get_last_error())

            dib = gdi32.CreateDIBSection(
                mem_dc,
                ctypes.byref(bmi),
                DIB_RGB_COLORS,
                ctypes.byref(bits),
                None,
                0,
            )
            if not dib or not bits.value:
                raise ctypes.WinError(ctypes.get_last_error())

            old_obj = gdi32.SelectObject(mem_dc, dib)
            if not old_obj:
                raise ctypes.WinError(ctypes.get_last_error())

            ctypes.memmove(bits.value, bgra, len(bgra))

            source_point = wintypes.POINT(0, 0)
            size = SIZE(width, height)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

            if screen_x is not None and screen_y is not None:
                dest_point = wintypes.POINT(int(screen_x), int(screen_y))
                dest_ptr = ctypes.byref(dest_point)
            else:
                dest_ptr = None

            ok = user32.UpdateLayeredWindow(
                hwnd,
                screen_dc,
                dest_ptr,
                ctypes.byref(size),
                mem_dc,
                ctypes.byref(source_point),
                0,
                ctypes.byref(blend),
                ULW_ALPHA,
            )
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if old_obj and mem_dc:
                gdi32.SelectObject(mem_dc, old_obj)
            if dib:
                gdi32.DeleteObject(dib)
            if mem_dc:
                gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)

    def set_enabled(self, enabled: bool) -> None:
        self.user_enabled = bool(enabled)
        if not self.user_enabled:
            self.hide(reset_race_state=False)
            log_info("NATIVE", "Overlay hidden (F9 to show)")
        else:
            log_info("NATIVE", "Overlay enabled")

    def toggle_enabled(self) -> None:
        self.set_enabled(not self.user_enabled)

    def update(self, rvgl_hwnd: int | None, state: dict[str, Any]) -> None:
        if not self.user_enabled:
            self.hide(reset_race_state=False)
            return

        geometry = rvgl_client_geometry(rvgl_hwnd) if rvgl_hwnd else None
        process_gone = state.get("error") == "RVGL.exe not running"
        if geometry is None or not state.get("ok"):
            self.hide(reset_race_state=process_gone)
            return

        x, y, width, height = geometry
        now = time.perf_counter()

        if (not self._test_popup_armed) and os.environ.get("RVGL_OVERLAY_TEST_POPUP") == "1":
            self._test_popup_armed = True
            self.popup_tracker.trigger_test(now)
            log_info("BEST LAP", "Visual test popup active")

        popup = self.popup_tracker.update(state, now)
        self._current_popup = popup
        render_state = self.gap_limiter.apply(state, now)

        image, offset_x, offset_y = compose_overlay_image(
            render_state,
            height,
            width,
            popup=popup,
            config=self.config,
        )
        image_x = x + offset_x
        image_y = y + offset_y
        image_w, image_h = image.size

        popup_signature = (
            None
            if popup is None
            else (
                popup.get("driver", ""),
                popup.get("lap_ms", 0),
                round(float(popup.get("alpha", 0.0)), 4),
                popup.get("slide_y", 0),
            )
        )
        signature = (
            image_w,
            image_h,
            len(render_state.get("leaderboard", [])),
            popup_signature,
            tuple(
                (
                    r.get("position"),
                    r.get("name"),
                    round(float(r.get("gap_m") or 0.0), 1),
                    bool(r.get("finished", False)),
                )
                for r in render_state.get("leaderboard", [])
            ),
            tuple(
                (r.get("rank"), r.get("name"), r.get("best_lap"))
                for r in render_state.get("top5", [])
            ),
            image_x,
            image_y,
        )

        needs_upload = (
            popup is not None
            or not self._visible
            or signature != self._last_image_signature
        )
        if needs_upload and self.hwnd:
            # Upload pixels and target coordinates before showing so DWM never
            # displays an uninitialized layered surface.
            self.render_window(self.hwnd, image, screen_x=image_x, screen_y=image_y)
            self._last_image_signature = signature

        self._sync_geometry_and_zorder(image_x, image_y, image_w, image_h, rvgl_hwnd)
        self.show_no_activate()

    def close(self) -> None:
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None
        self._visible = False


class OBSLayerWindow:
    """Single normal Win32 window captured by OBS via Window Capture + Color Key."""

    CLASS_NAME = "RVGLTelemetryOBS_SINGLE"
    TITLE = "RVGL Telemetry OBS"

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or AppConfig()
        self.hinstance = kernel32.GetModuleHandleW(None)
        self.hwnd: int | None = None
        self._wndproc = WndProcType(self._wnd_proc)
        self._bits = None
        self._bitmap_info = BITMAPINFO()
        self._width = OBS_DEFAULT_WIDTH
        self._height = OBS_DEFAULT_HEIGHT
        self._waiting = True
        self._last_geometry: tuple[int, int, int, int, bool] | None = None

        self._register_class()
        self._create_window()
        self.set_waiting_geometry()

    def _register_class(self) -> None:
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_HREDRAW | CS_VREDRAW
        wc.lpfnWndProc = ctypes.cast(self._wndproc, ctypes.c_void_p)
        wc.hInstance = self.hinstance
        wc.lpszClassName = self.CLASS_NAME
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            err = ctypes.get_last_error()
            if err != ERROR_CLASS_ALREADY_EXISTS:
                raise ctypes.WinError(err)

    def _create_window(self) -> None:
        ex_style = WS_EX_NOACTIVATE | WS_EX_APPWINDOW
        self.hwnd = user32.CreateWindowExW(
            ex_style,
            self.CLASS_NAME,
            self.TITLE,
            WS_POPUP,
            0,
            0,
            self._width,
            self._height,
            None,
            None,
            self.hinstance,
            None,
        )
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())

    def _apply_geometry(self, x: int, y: int, width: int, height: int, waiting: bool) -> None:
        self._waiting = waiting
        self._width = max(320, int(width))
        self._height = max(180, int(height))
        key = (int(x), int(y), self._width, self._height, waiting)
        if key == self._last_geometry or not self.hwnd:
            return
        self._last_geometry = key
        user32.SetWindowPos(
            self.hwnd,
            HWND_BOTTOM,
            key[0],
            key[1],
            key[2],
            key[3],
            SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_NOOWNERZORDER,
        )

    def set_waiting_geometry(self) -> None:
        """Keep a compact visible capture target while RVGL is unavailable/minimized."""
        sw = max(320, user32.GetSystemMetrics(0))
        sh = max(180, user32.GetSystemMetrics(1))
        wait_w, wait_h = 320, 180
        x = max(0, sw - wait_w - 12)
        y = max(0, sh - wait_h - 60)
        self._apply_geometry(x, y, wait_w, wait_h, waiting=True)

    def set_geometry(self, x: int, y: int, width: int, height: int) -> None:
        self._apply_geometry(int(x), int(y), int(width), int(height), waiting=False)

    def _make_image(
        self,
        state: dict[str, Any],
        width: int,
        height: int,
        popup: dict[str, Any] | None,
    ) -> Image.Image:
        if self._waiting:
            out = Image.new("RGB", (int(width), int(height)), OBS_KEY_COLOR)
            draw = ImageDraw.Draw(out)
            draw.rectangle((8, 8, int(width) - 8, int(height) - 8), fill=(5, 13, 20))
            draw.text((18, 22), "RVGL Telemetry OBS", fill=(0, 234, 255), font=load_font("arialbd", 18))
            draw.text((18, 55), "Waiting for RVGL...", fill=(235, 235, 235), font=load_font("arial", 14))
            return out

        rgba, _ox, _oy = compose_overlay_image(
            state,
            int(height),
            int(width),
            popup=popup,
            config=self.config,
            panel_width_override=self.config.obs_panel_width,
            text_scale_factor_override=self.config.obs_text_scale_factor,
        )
        return rgba_to_obs_rgb(rgba)

    def render(
        self,
        state: dict[str, Any],
        width: int,
        height: int,
        popup: dict[str, Any] | None,
    ) -> None:
        image = self._make_image(state, int(width), int(height), popup)
        bgrx = image.tobytes("raw", "BGRX")
        self._bits = ctypes.create_string_buffer(bgrx)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = int(width)
        bmi.bmiHeader.biHeight = -int(height)
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bmi.bmiHeader.biSizeImage = int(width) * int(height) * 4
        self._bitmap_info = bmi
        if self.hwnd:
            user32.InvalidateRect(self.hwnd, None, False)

    def _wnd_proc(self, hwnd, message, wparam, lparam):
        if message == WM_NCHITTEST:
            return HTTRANSPARENT
        if message == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if message == WM_ERASEBKGND:
            return 1
        if message == WM_PAINT:
            ps = PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            if hdc and self._bits is not None:
                gdi32.StretchDIBits(
                    hdc,
                    0,
                    0,
                    self._width,
                    self._height,
                    0,
                    0,
                    self._width,
                    self._height,
                    ctypes.cast(self._bits, ctypes.c_void_p),
                    ctypes.byref(self._bitmap_info),
                    DIB_RGB_COLORS,
                    SRCCOPY,
                )
            user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if message == WM_CLOSE:
            # Closing the taskbar/OBS window shuts down the entire application.
            user32.PostQuitMessage(0)
            return 0
        if message == WM_DESTROY:
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def close(self) -> None:
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            try:
                user32.DestroyWindow(self.hwnd)
            except (OSError, ctypes.ArgumentError):
                pass
            self.hwnd = None


class DualOverlayRunner:
    """Keep the native overlay and the single OBS capture window synchronized."""

    def __init__(
        self,
        config: AppConfig | None = None,
        gap_cache: SpectatorGapCache | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self.native = NativeOverlay(config=self.config, gap_cache=gap_cache)
        self.obs = OBSLayerWindow(config=self.config)
        self._last_obs_sig: tuple[Any, ...] | None = None

    def update(self, rvgl_hwnd: int | None, state: dict[str, Any]) -> None:
        self.native.update(rvgl_hwnd, state)

        geometry = rvgl_client_geometry(rvgl_hwnd) if rvgl_hwnd else None
        if geometry is not None:
            x, y, width, height = geometry
            self.obs.set_geometry(x, y, width, height)
        else:
            self.obs.set_waiting_geometry()

        popup = self.native._current_popup
        if popup is not None:
            popup = self.native.popup_tracker.active_popup(time.perf_counter())

        width = max(320, self.obs._width)
        height = max(180, self.obs._height)
        sig = (
            width,
            height,
            len(state.get("leaderboard", [])),
            tuple(
                (
                    r.get("position"),
                    r.get("name"),
                    round(float(r.get("gap_m") or 0.0), 1),
                    bool(r.get("finished", False)),
                )
                for r in state.get("leaderboard", [])
            ),
            tuple(
                (r.get("rank"), r.get("name"), r.get("best_lap"))
                for r in state.get("top5", [])
            ),
            bool(self.obs._waiting),
            None
            if popup is None
            else (
                popup.get("driver"),
                popup.get("lap_ms"),
                round(float(popup.get("alpha", 0.0)), 3),
                popup.get("slide_y"),
            ),
        )

        if sig != self._last_obs_sig:
            self.obs.render(state, width, height, popup)
            self._last_obs_sig = sig

    def close(self) -> None:
        self.obs.close()
        self.native.close()
