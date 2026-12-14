"""Configuration loading and validation for RVGL Telemetry."""

from __future__ import annotations

import os
import sys
from configparser import ConfigParser, Error as ConfigParserError
from dataclasses import dataclass


def default_config_path() -> str:
    """Return the expected config.ini path beside the EXE or repository root."""
    if getattr(sys, "frozen", False):
        # In a PyInstaller one-file build, __file__ points inside the
        # temporary extraction directory, so keep user config beside the EXE.
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, "config.ini")


CONFIG_DEFAULTS: dict[str, dict[str, str]] = {
    "Overlay": {"enabled": "true"},
    "RaceBoard": {"left_margin": "10", "top_margin": "200"},
    "BestLaps": {"right_margin": "18", "bottom_margin": "275"},
    "Appearance": {"panel_width": "240", "panel_opacity": "100", "text_scale": "100"},
    "OBS": {"panel_width": "200", "text_scale": "80"},
}


@dataclass(frozen=True)
class AppConfig:
    """Validated runtime settings for the native overlay and OBS output."""

    enabled: bool = True
    race_left_margin: int = 10
    race_top_margin: int = 200
    best_right_margin: int = 18
    best_bottom_margin: int = 275
    panel_width: int = 240
    panel_opacity: float = 100.0
    text_scale: float = 100.0
    obs_panel_width: int = 200
    obs_text_scale: float = 80.0

    @property
    def panel_opacity_factor(self) -> float:
        return self.panel_opacity / 100.0

    @property
    def text_scale_factor(self) -> float:
        return self.text_scale / 100.0

    @property
    def obs_text_scale_factor(self) -> float:
        return self.obs_text_scale / 100.0

    @property
    def panel_fill_alpha(self) -> int:
        return int(round(100 * self.panel_opacity_factor))

    @property
    def panel_border_alpha(self) -> int:
        return int(round(210 * self.panel_opacity_factor))

    @property
    def panel_shadow_alpha(self) -> int:
        return int(round(65 * self.panel_opacity_factor))


def _read_bool_setting(
    parser: ConfigParser, section: str, option: str, default: bool
) -> bool:
    try:
        return parser.getboolean(section, option, fallback=default)
    except (TypeError, ValueError):
        return default


def _read_int_setting(
    parser: ConfigParser,
    section: str,
    option: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    try:
        value = parser.getint(section, option, fallback=default)
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _read_float_setting(
    parser: ConfigParser,
    section: str,
    option: str,
    default: float,
    minimum: float,
    maximum: float,
) -> float:
    try:
        value = parser.getfloat(section, option, fallback=default)
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def load_config(
    config_path: str | None = None,
    *,
    create_if_missing: bool = True,
) -> AppConfig:
    """Load config.ini from disk, clamping each setting to its supported range."""
    path = config_path or default_config_path()
    parser = ConfigParser()
    for section, values in CONFIG_DEFAULTS.items():
        parser[section] = dict(values)

    if os.path.exists(path):
        try:
            parser.read(path, encoding="utf-8")
        except (OSError, UnicodeDecodeError, ConfigParserError) as exc:
            print(f"[CONFIG] Read failed ({path}): {exc!r}; using defaults.")
    elif create_if_missing:
        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                parser.write(fh)
        except OSError as exc:
            print(f"[CONFIG] Could not create config.ini ({path}): {exc!r}")

    return AppConfig(
        enabled=_read_bool_setting(parser, "Overlay", "enabled", True),
        race_left_margin=_read_int_setting(parser, "RaceBoard", "left_margin", 10, 0, 200),
        race_top_margin=_read_int_setting(parser, "RaceBoard", "top_margin", 200, 0, 500),
        best_right_margin=_read_int_setting(parser, "BestLaps", "right_margin", 18, 0, 500),
        best_bottom_margin=_read_int_setting(parser, "BestLaps", "bottom_margin", 275, 0, 500),
        panel_width=_read_int_setting(parser, "Appearance", "panel_width", 240, 180, 500),
        panel_opacity=_read_float_setting(parser, "Appearance", "panel_opacity", 100.0, 40.0, 100.0),
        text_scale=_read_float_setting(parser, "Appearance", "text_scale", 100.0, 75.0, 125.0),
        obs_panel_width=_read_int_setting(parser, "OBS", "panel_width", 200, 160, 500),
        obs_text_scale=_read_float_setting(parser, "OBS", "text_scale", 80.0, 50.0, 125.0),
    )
