"""Isolated Win32 ctypes bindings, window geometry helpers, and hotkeys."""

from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes
from typing import Iterable

from diagnostics import log_info

# ------------------------------------------------------------------
# Win32 constants
# ------------------------------------------------------------------

WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000

WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

GWL_STYLE = -16
GWL_EXSTYLE = -20
GW_HWNDPREV = 3

HWND_TOPMOST = -1
HWND_BOTTOM = 1

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_NOOWNERZORDER = 0x0200

SW_HIDE = 0
SW_SHOWNA = 8

WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_QUIT = 0x0012
WM_ERASEBKGND = 0x0014
WM_MOUSEACTIVATE = 0x0021
WM_NCHITTEST = 0x0084
WM_HOTKEY = 0x0312

PM_REMOVE = 0x0001

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_F9 = 0x78
HOTKEY_TOGGLE_ID = 0x5A01
HOTKEY_QUIT_ID = 0x5A02

HTTRANSPARENT = -1
MA_NOACTIVATE = 3

CS_VREDRAW = 0x0001
CS_HREDRAW = 0x0002
ERROR_ALREADY_EXISTS = 183
ERROR_CLASS_ALREADY_EXISTS = 1410

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
BI_RGB = 0
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
STILL_ACTIVE = 259

MONITOR_DEFAULTTONEAREST = 0x00000002
DISPLAY_DEVICE_ACTIVE = 0x00000001
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004

SINGLE_INSTANCE_MUTEX_NAME = "Local\\RVGLTelemetry_v1_SingleInstance"


# ------------------------------------------------------------------
# DLL loading and callback / structure definitions
# ------------------------------------------------------------------

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

# Pointer-sized LRESULT via c_ssize_t avoids 64-bit ctypes callback truncation.
WndProcType = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)

EnumWindowsProc = ctypes.WINFUNCTYPE(
    wintypes.BOOL,
    wintypes.HWND,
    wintypes.LPARAM,
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class RGBQUAD(ctypes.Structure):
    _fields_ = [
        ("rgbBlue", wintypes.BYTE),
        ("rgbGreen", wintypes.BYTE),
        ("rgbRed", wintypes.BYTE),
        ("rgbReserved", wintypes.BYTE),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", RGBQUAD * 1),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", wintypes.BYTE),
        ("BlendFlags", wintypes.BYTE),
        ("SourceConstantAlpha", wintypes.BYTE),
        ("AlphaFormat", wintypes.BYTE),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", wintypes.BYTE * 32),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


# ------------------------------------------------------------------
# Function prototypes
# ------------------------------------------------------------------

user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
    ctypes.POINTER(SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
    wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wintypes.BOOL
user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.BOOL]
user32.InvalidateRect.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.EnumDisplayDevicesW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DISPLAY_DEVICEW), wintypes.DWORD,
]
user32.EnumDisplayDevicesW.restype = wintypes.BOOL

_get_window_long_ptr = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
_get_window_long_ptr.argtypes = [wintypes.HWND, ctypes.c_int]
_get_window_long_ptr.restype = ctypes.c_ssize_t

if hasattr(user32, "GetDpiForWindow"):
    user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.GetDpiForWindow.restype = wintypes.UINT

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetExitCodeProcess.restype = wintypes.BOOL
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wintypes.BOOL
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.StretchDIBits.argtypes = [
    wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wintypes.UINT, wintypes.DWORD,
]
gdi32.StretchDIBits.restype = ctypes.c_int


# ------------------------------------------------------------------
# DPI, process, and window helpers
# ------------------------------------------------------------------

def enable_per_monitor_dpi_awareness() -> str:
    """Request Per-Monitor V2 DPI awareness before any overlay window exists."""
    try:
        fn = getattr(user32, "SetProcessDpiAwarenessContext")
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = wintypes.BOOL
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4
        if fn(ctypes.c_void_p(-4)):
            return "Per-Monitor V2"
    except (AttributeError, OSError):
        pass
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        fn = getattr(shcore, "SetProcessDpiAwareness")
        fn.argtypes = [ctypes.c_int]
        fn.restype = ctypes.c_long
        if int(fn(2)) == 0:
            return "Per-Monitor"
    except (AttributeError, OSError):
        pass
    return "System/default"


def get_window_dpi(hwnd: int | None) -> int:
    """Return the effective DPI for a window, defaulting to 96."""
    if hwnd and hasattr(user32, "GetDpiForWindow"):
        try:
            dpi = int(user32.GetDpiForWindow(hwnd))
            if dpi > 0:
                return dpi
        except (AttributeError, OSError):
            pass
    return 96


def get_primary_display_adapter() -> str:
    """Return the active primary display adapter name for diagnostics."""
    device = DISPLAY_DEVICEW()
    device.cb = ctypes.sizeof(DISPLAY_DEVICEW)
    index = 0
    first_active = ""
    while user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
        flags = int(device.StateFlags)
        name = str(device.DeviceString).strip()
        if flags & DISPLAY_DEVICE_PRIMARY_DEVICE and name:
            return name
        if (flags & DISPLAY_DEVICE_ACTIVE) and not first_active and name:
            first_active = name
        index += 1
        device = DISPLAY_DEVICEW()
        device.cb = ctypes.sizeof(DISPLAY_DEVICEW)
    return first_active or "Unknown display adapter"


class SingleInstanceGuard:
    """Named Windows mutex preventing concurrent RVGL Telemetry instances."""

    def __init__(self, mutex_name: str = SINGLE_INSTANCE_MUTEX_NAME):
        self.mutex_name = mutex_name
        self.handle: int | None = None

    def acquire(self) -> bool:
        try:
            ctypes.set_last_error(0)
            handle = kernel32.CreateMutexW(None, True, self.mutex_name)
            if not handle:
                log_info("INSTANCE", "Could not create single-instance mutex; continuing.")
                return True
            if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                log_info("INSTANCE", "Another RVGL Telemetry instance is already running.")
                return False
            self.handle = handle
            return True
        except (OSError, ctypes.ArgumentError) as exc:
            log_info("INSTANCE", f"Mutex setup failed ({exc!r}); continuing.")
            return True

    def release(self) -> None:
        if self.handle:
            try:
                kernel32.CloseHandle(self.handle)
            except (OSError, ctypes.ArgumentError):
                pass
            self.handle = None


def _find_process_id_tasklist(process_name: str) -> int | None:
    try:
        output = subprocess.check_output(
            ["tasklist", "/FI", f"IMAGENAME eq {process_name}", "/FO", "CSV", "/NH"],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None

    target = process_name.lower()
    for line in output.splitlines():
        if not line or line.startswith("INFO:"):
            continue
        parts = [part.strip('"') for part in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == target:
            try:
                return int(parts[1])
            except ValueError:
                return None
    return None


def find_process_id(process_name: str = "RVGL.exe") -> int | None:
    """Locate a running process ID by image name using Toolhelp32."""
    target = process_name.lower()
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        return _find_process_id_tasklist(process_name)

    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return None
        while True:
            if str(entry.szExeFile).lower() == target:
                return int(entry.th32ProcessID)
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
        return None
    finally:
        kernel32.CloseHandle(snapshot)


def is_process_alive(process_handle: int | None) -> bool:
    """Return True while the opened Win32 process handle has not exited."""
    if not process_handle:
        return False
    exit_code = wintypes.DWORD(0)
    if not kernel32.GetExitCodeProcess(process_handle, ctypes.byref(exit_code)):
        return False
    return int(exit_code.value) == STILL_ACTIVE


def find_main_window(pid: int | None) -> int | None:
    """Return the largest visible top-level window belonging to pid."""
    if pid is None:
        return None

    found: list[tuple[int, int]] = []

    @EnumWindowsProc
    def enum_proc(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True

        window_pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
        if window_pid.value == pid:
            rect = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                width = rect.right - rect.left
                height = rect.bottom - rect.top
                # Ignore hidden/helper windows created by SDL or drivers.
                if width >= 400 and height >= 300:
                    found.append((int(hwnd), width * height))
        return True

    user32.EnumWindows(enum_proc, 0)
    if not found:
        return None
    found.sort(key=lambda item: item[1], reverse=True)
    return found[0][0]


def rvgl_client_geometry(hwnd: int | None) -> tuple[int, int, int, int] | None:
    """Return (screen_x, screen_y, width, height) of the RVGL client area."""
    if not hwnd:
        return None

    # RVGL keeps its previous client dimensions while minimized; hiding on
    # IsIconic prevents the overlay from painting over the Windows desktop.
    if user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
        return None

    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None

    point = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(point)):
        return None

    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width < 100 or height < 100:
        return None

    return (int(point.x), int(point.y), int(width), int(height))


def is_window_topmost(hwnd: int | None) -> bool:
    if not hwnd:
        return False
    ex_style = int(_get_window_long_ptr(hwnd, GWL_EXSTYLE))
    return bool(ex_style & WS_EX_TOPMOST)


def is_window_above(upper_hwnd: int | None, lower_hwnd: int | None) -> bool:
    """Return True if upper_hwnd appears above lower_hwnd in Z-order."""
    if not upper_hwnd or not lower_hwnd:
        return False
    if upper_hwnd == lower_hwnd:
        return True

    # Walk upward from lower_hwnd toward the top of Z-order; if we encounter
    # upper_hwnd, upper_hwnd is positioned above lower_hwnd.
    cursor = user32.GetWindow(lower_hwnd, GW_HWNDPREV)
    for _ in range(512):
        if not cursor:
            return False
        if int(cursor) == int(upper_hwnd):
            return True
        cursor = user32.GetWindow(cursor, GW_HWNDPREV)
    return False


def inspect_window_presentation(hwnd: int | None) -> dict[str, object] | None:
    """Collect window style, monitor bounds, and DPI details for diagnostics."""
    if not hwnd or not user32.IsWindow(hwnd):
        return None

    client_geo = rvgl_client_geometry(hwnd)
    win_rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(win_rect)):
        return None

    style = int(_get_window_long_ptr(hwnd, GWL_STYLE))
    ex_style = int(_get_window_long_ptr(hwnd, GWL_EXSTYLE))

    mon_w = 0
    mon_h = 0
    mon_left = 0
    mon_top = 0
    hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if hmon:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            mon_left = int(mi.rcMonitor.left)
            mon_top = int(mi.rcMonitor.top)
            mon_w = int(mi.rcMonitor.right - mi.rcMonitor.left)
            mon_h = int(mi.rcMonitor.bottom - mi.rcMonitor.top)

    win_w = int(win_rect.right - win_rect.left)
    win_h = int(win_rect.bottom - win_rect.top)
    has_caption = bool(style & (WS_CAPTION | WS_THICKFRAME))
    covers_monitor = (
        mon_w > 0
        and mon_h > 0
        and int(win_rect.left) <= mon_left
        and int(win_rect.top) <= mon_top
        and win_w >= mon_w
        and win_h >= mon_h
    )

    return {
        "client": client_geo,
        "window_rect": (int(win_rect.left), int(win_rect.top), win_w, win_h),
        "monitor_rect": (mon_left, mon_top, mon_w, mon_h),
        "style": style,
        "ex_style": ex_style,
        "has_caption": has_caption,
        "fullscreen_bounds": bool(covers_monitor and not has_caption),
        "dpi": get_window_dpi(hwnd),
    }


def register_global_hotkeys() -> list[tuple[int, str]]:
    """Register F9 (overlay toggle) and Ctrl+Alt+Q (clean quit) on this thread."""
    registered: list[tuple[int, str]] = []
    specs = [
        (HOTKEY_TOGGLE_ID, MOD_NOREPEAT, VK_F9, "F9"),
        (HOTKEY_QUIT_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("Q"), "Ctrl+Alt+Q"),
    ]

    for hotkey_id, modifiers, vk, label in specs:
        if user32.RegisterHotKey(None, hotkey_id, modifiers, vk):
            registered.append((hotkey_id, label))
        else:
            log_info("HOTKEY", f"Could not register {label}; it may already be in use.")

    if any(hid == HOTKEY_TOGGLE_ID for hid, _ in registered):
        log_info("HOTKEY", "Toggle native overlay: F9")
    if any(hid == HOTKEY_QUIT_ID for hid, _ in registered):
        log_info("HOTKEY", "Clean quit: Ctrl+Alt+Q")
    return registered


def unregister_global_hotkeys(registered: Iterable[tuple[int, str]]) -> None:
    """Unregister any previously registered global hotkeys."""
    for hotkey_id, _label in registered:
        try:
            user32.UnregisterHotKey(None, hotkey_id)
        except (OSError, ctypes.ArgumentError):
            pass
