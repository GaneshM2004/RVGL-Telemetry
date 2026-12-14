"""Logging and diagnostic helpers for RVGL Telemetry."""

from __future__ import annotations

import os
import sys
from typing import TextIO

_LOG_HANDLE: TextIO | None = None


def get_log_path() -> str:
    """Return the path to RVGLTelemetry.log beside the EXE or repository root."""
    if getattr(sys, "frozen", False):
        runtime_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        runtime_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(runtime_dir, "RVGLTelemetry.log")


def setup_frozen_logging() -> str | None:
    """Redirect stdout/stderr to RVGLTelemetry.log when running without a console.

    PyInstaller --noconsole builds leave sys.stdout/sys.stderr as None on
    Windows. Redirecting both streams preserves diagnostic messages beside the
    executable without opening a console window.
    """
    global _LOG_HANDLE
    if not getattr(sys, "frozen", False):
        return None
    if sys.stdout is not None and sys.stderr is not None:
        return None

    log_path = get_log_path()
    try:
        _LOG_HANDLE = open(log_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = _LOG_HANDLE
        if sys.stderr is None:
            sys.stderr = _LOG_HANDLE
        return log_path
    except OSError:
        _LOG_HANDLE = None
        return None


def close_frozen_logging() -> None:
    """Flush and close the redirected log file if open."""
    global _LOG_HANDLE
    if _LOG_HANDLE is None:
        return
    try:
        _LOG_HANDLE.flush()
    except OSError:
        pass
    try:
        if sys.stdout is _LOG_HANDLE:
            sys.stdout = None
        if sys.stderr is _LOG_HANDLE:
            sys.stderr = None
        _LOG_HANDLE.close()
    except OSError:
        pass
    _LOG_HANDLE = None


def log_info(tag: str, message: str) -> None:
    """Write a tagged diagnostic line to the active output stream."""
    print(f"[{tag}] {message}")
