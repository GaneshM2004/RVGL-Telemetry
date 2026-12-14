"""Per-pixel-alpha overlay and OBS image rendering using Pillow and NumPy."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw, ImageFont

try:
    import numpy as np
except ImportError:
    np = None

from config import AppConfig
from overlay_state import BEST_MAX_ROWS, clip_name, format_rvgl_time_ms

# Design baseline tuned at 1280x720 RVGL client resolution.
UI_BASE_WIDTH = 1280
UI_BASE_HEIGHT = 720

# Low-resolution readability floors prevent tiny glyphs below 1280x720.
LOW_RES_TEXT_SCALE_FLOOR = 0.65
LOW_RES_PANEL_WIDTH_MIN = 180
LOW_RES_RACE_ROW_MIN_PX = 10
LOW_RES_BEST_ROW_MIN_PX = 14
LOW_RES_HEADER_MIN_PX = 24
LOW_RES_RACE_TOP_MIN_PX = 150

RACE_MAX_PLAYERS = 23
RACE_FIXED_FROM_PLAYERS = 17
RACE_MAX_PANEL_HEIGHT = 370

RACE_HEADER_HEIGHT = 38
RACE_ROW_HEIGHT = 20
RACE_ROW_HEIGHT_MIN = 14

BEST_HEADER_HEIGHT = 38
BEST_ROW_HEIGHT = 20
BEST_ROW_HEIGHT_MIN = 17

BEST_LAP_POPUP_WIDTH = 420
BEST_LAP_POPUP_HEIGHT = 82
BEST_LAP_POPUP_TOP = 34

OBS_KEY_COLOR = (0, 255, 0)
OBS_REF_BG = (36, 40, 44)
OBS_SOURCE_OPACITY = 0.72

_FONT_PATHS = {
    "arial": r"C:\Windows\Fonts\arial.ttf",
    "arialbd": r"C:\Windows\Fonts\arialbd.ttf",
    "consola": r"C:\Windows\Fonts\consola.ttf",
    "consolab": r"C:\Windows\Fonts\consolab.ttf",
}


@lru_cache(maxsize=64)
def load_font(name: str, size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    path = _FONT_PATHS.get(name)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def draw_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.ImageFont | ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    anchor: str = "la",
) -> None:
    x, y = xy
    draw.text((x + 1, y + 1), text, font=font, fill=(0, 0, 0, 170), anchor=anchor)
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor)


def _row_height_for_count(count: int, normal: int, minimum: int) -> int:
    if count <= 5:
        return normal + 2
    if count <= 12:
        return normal
    if count <= 16:
        return max(minimum, normal - 2)
    return minimum


def _race_metrics(count: int) -> tuple[int, int, int, int, int, int, int]:
    count = max(1, min(int(count), RACE_MAX_PLAYERS))

    if count < RACE_FIXED_FROM_PLAYERS:
        row_h = _row_height_for_count(count, RACE_ROW_HEIGHT, RACE_ROW_HEIGHT_MIN)
        panel_h = RACE_HEADER_HEIGHT + count * row_h + 8
        return panel_h, row_h, 17, 10, 15, 14, 13

    panel_h = RACE_MAX_PANEL_HEIGHT
    available = panel_h - RACE_HEADER_HEIGHT - 8
    row_h = max(RACE_ROW_HEIGHT_MIN, min(RACE_ROW_HEIGHT, available // count))

    if count <= 20:
        name_size, pos_size, gap_size = 13, 12, 11
    else:
        name_size, pos_size, gap_size = 12, 11, 10

    return panel_h, row_h, 17, 10, name_size, pos_size, gap_size


def clip_text_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont | ImageFont.FreeTypeFont,
    max_width: int,
) -> str:
    """Truncate text by rendered pixel width so columns never overlap."""
    text = str(text or "")
    max_width = max(1, int(max_width))
    try:
        if draw.textbbox((0, 0), text, font=font)[2] <= max_width:
            return text
        ellipsis = "…"
        if draw.textbbox((0, 0), ellipsis, font=font)[2] > max_width:
            ellipsis = "..."
        if draw.textbbox((0, 0), ellipsis, font=font)[2] > max_width:
            return ""
        lo, hi = 0, len(text)
        best = ellipsis
        while lo <= hi:
            mid = (lo + hi) // 2
            candidate = text[:mid].rstrip() + ellipsis
            w = draw.textbbox((0, 0), candidate, font=font)[2]
            if w <= max_width:
                best = candidate
                lo = mid + 1
            else:
                hi = mid - 1
        return best
    except (OSError, ValueError, TypeError):
        return text


def _scale_px(value: float, factor: float) -> int:
    return max(1, int(round(float(value) * factor)))


def compute_ui_scale(game_width: int, game_height: int) -> float:
    return max(
        0.1,
        min(
            max(1, int(game_width)) / float(UI_BASE_WIDTH),
            max(1, int(game_height)) / float(UI_BASE_HEIGHT),
        ),
    )


def compute_board_placements(
    game_width: int,
    game_height: int,
    race_size: tuple[int, int],
    best_size: tuple[int, int],
    config: AppConfig | None = None,
) -> dict[str, tuple[int, int]]:
    """Compute screen-relative panel coordinates inside the RVGL client area."""
    cfg = config or AppConfig()
    ui_scale = compute_ui_scale(game_width, game_height)

    race_left = _scale_px(cfg.race_left_margin, ui_scale)
    # Clamp top margin at sub-720p sizes so the board stays below RVGL's weapon slot.
    race_top = max(_scale_px(cfg.race_top_margin, ui_scale), LOW_RES_RACE_TOP_MIN_PX)
    race_x = max(0, min(race_left, game_width - race_size[0]))
    race_y = max(0, min(race_top, game_height - race_size[1]))

    best_right = _scale_px(cfg.best_right_margin, ui_scale)
    best_bottom = _scale_px(cfg.best_bottom_margin, ui_scale)
    best_x = max(0, game_width - best_right - best_size[0])
    best_y = max(0, game_height - best_bottom - best_size[1])

    return {
        "race": (race_x, race_y),
        "best": (best_x, best_y),
    }


def render_best_lap_popup(
    driver_name: str,
    lap_ms: int,
    alpha: float,
    slide_y: int,
    ui_scale: float = 1.0,
    text_scale_factor: float = 1.0,
) -> Image.Image:
    """Render the temporary top-center NEW RACE BEST LAP banner."""
    ui_scale = max(0.1, float(ui_scale))

    def s(value: float) -> int:
        return _scale_px(value, ui_scale)

    popup_w = s(BEST_LAP_POPUP_WIDTH)
    popup_h = s(BEST_LAP_POPUP_HEIGHT)
    image = Image.new("RGBA", (popup_w, popup_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")

    alpha = max(0.0, min(1.0, float(alpha)))
    a = int(round(alpha * 255))
    if a <= 0:
        return image

    y = s(slide_y)
    radius = max(3, s(10))

    draw.rounded_rectangle(
        (s(7), s(7) + y, popup_w - s(5), popup_h - s(3) + y),
        radius=radius,
        fill=(0, 0, 0, int(120 * alpha)),
    )
    draw.rounded_rectangle(
        (s(2), s(2) + y, popup_w - s(10), popup_h - s(10) + y),
        radius=radius,
        fill=(5, 13, 19, int(205 * alpha)),
        outline=(0, 234, 255, int(210 * alpha)),
        width=max(1, s(2)),
    )
    draw.rounded_rectangle(
        (s(14), s(31) + y, popup_w - s(22), s(34) + y),
        radius=max(1, s(2)),
        fill=(0, 234, 255, int(190 * alpha)),
    )

    text_scale = max(ui_scale, LOW_RES_TEXT_SCALE_FLOOR) * max(0.1, float(text_scale_factor))

    title_font = load_font("arialbd", max(8, _scale_px(14, text_scale)))
    name_font = load_font("arialbd", max(9, _scale_px(20, text_scale)))
    time_font = load_font("consolab", max(9, _scale_px(20, text_scale)))

    cyan = (0, 234, 255, a)
    white = (250, 252, 255, a)
    yellow = (255, 220, 80, a)

    draw_text(draw, (popup_w // 2, s(13) + y), "NEW RACE BEST LAP", title_font, cyan, "ma")
    draw_text(draw, (s(18), s(57) + y), clip_name(driver_name or "UNKNOWN", 18), name_font, white, "lm")
    draw_text(draw, (popup_w - s(22), s(57) + y), format_rvgl_time_ms(lap_ms), time_font, yellow, "rm")
    return image


def render_overlay_image(
    state: dict[str, Any],
    game_height: int,
    game_width: int,
    board: str = "race",
    ui_scale: float = 1.0,
    config: AppConfig | None = None,
    panel_width_override: float | None = None,
    text_scale_factor_override: float | None = None,
) -> Image.Image:
    """Render either the race leaderboard or the Best Laps panel as an RGBA image."""
    cfg = config or AppConfig()
    leaderboard = state.get("leaderboard", [])
    top5 = state.get("top5", [])[:BEST_MAX_ROWS]

    ui_scale = max(0.1, float(ui_scale))
    text_factor = (
        cfg.text_scale_factor
        if text_scale_factor_override is None
        else max(0.1, float(text_scale_factor_override))
    )
    text_scale = max(ui_scale, LOW_RES_TEXT_SCALE_FLOOR) * text_factor

    def s(value: float) -> int:
        return _scale_px(value, ui_scale)

    def ts(value: float) -> int:
        return _scale_px(value, text_scale)

    panel_width_value = (
        cfg.panel_width
        if panel_width_override is None
        else max(1.0, float(panel_width_override))
    )
    panel_width_floor = LOW_RES_PANEL_WIDTH_MIN if panel_width_override is None else 160
    panel_w = max(panel_width_floor, s(panel_width_value))

    if board == "best":
        rows = top5
        row_h_base = _row_height_for_count(
            len(rows), BEST_ROW_HEIGHT, BEST_ROW_HEIGHT_MIN
        )
        header_h = max(LOW_RES_HEADER_MIN_PX, s(BEST_HEADER_HEIGHT))
        row_h = max(LOW_RES_BEST_ROW_MIN_PX, s(row_h_base))
        panel_h = header_h + max(1, len(rows)) * row_h + max(8, s(8))
    else:
        rows = leaderboard[:RACE_MAX_PLAYERS]
        (
            _panel_h_base,
            row_h_base,
            title_size,
            column_size,
            name_size,
            pos_size,
            gap_size,
        ) = _race_metrics(len(rows))

        header_h = max(LOW_RES_HEADER_MIN_PX, s(RACE_HEADER_HEIGHT))
        row_h = max(LOW_RES_RACE_ROW_MIN_PX, s(row_h_base))
        natural_h = header_h + max(1, len(rows)) * row_h + max(8, s(8))
        scaled_max_h = s(RACE_MAX_PANEL_HEIGHT)
        panel_h = max(
            scaled_max_h if len(rows) >= RACE_FIXED_FROM_PLAYERS else 0,
            natural_h,
        )

        safe_top = max(8, s(cfg.race_top_margin))
        safe_bottom = max(12, int(round(game_height * 0.08)))
        max_fit_h = max(header_h + 8, int(game_height - safe_top - safe_bottom))
        if panel_h > max_fit_h and rows:
            row_h = max(9, (max_fit_h - header_h - max(8, s(8))) // len(rows))
            panel_h = header_h + len(rows) * row_h + max(8, s(8))

    image = Image.new("RGBA", (panel_w, panel_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")

    def draw_panel(x1: int, y1: int, x2: int, y2: int) -> None:
        shadow_off_x = max(1, s(2))
        shadow_off_y = max(1, s(3))
        radius = max(3, s(7))
        draw.rounded_rectangle(
            (x1 + shadow_off_x, y1 + shadow_off_y, x2 + shadow_off_x, y2 + shadow_off_y),
            radius=radius,
            fill=(0, 0, 0, cfg.panel_shadow_alpha),
        )
        draw.rounded_rectangle(
            (x1, y1, x2, y2),
            radius=radius,
            fill=(5, 13, 20, cfg.panel_fill_alpha),
            outline=(0, 234, 255, cfg.panel_border_alpha),
            width=max(1, s(2)),
        )

    def font_scaled(name: str, base_size: int, minimum: int = 8):
        return load_font(name, max(minimum, ts(base_size)))

    cyan = (0, 234, 255, 255)
    white = (250, 252, 255, 255)
    muted = (185, 197, 204, 255)
    header_muted = (130, 150, 160, 255)

    draw_panel(0, 0, panel_w - 1, panel_h - 1)

    if board == "race":
        title_font = font_scaled("arialbd", title_size, 9)
        column_font = font_scaled("arialbd", column_size, 7)
        board_font = font_scaled("arialbd", name_size, 8)
        gap_font = font_scaled("consolab", gap_size, 8)
        pos_font = font_scaled("consolab", pos_size, 8)

        pos_x = max(8, s(14))
        name_x = max(pos_x + max(24, s(26)), min(s(48), int(panel_w * 0.22)))
        right_x = panel_w - max(8, s(12))
        header_y = max(15, int(round(header_h * 0.76)))

        draw_text(
            draw,
            (panel_w // 2, max(12, int(round(header_h * 0.34)))),
            "RACE",
            title_font,
            cyan,
            "ma",
        )
        draw_text(draw, (pos_x, header_y), "POS", column_font, header_muted, "la")
        draw_text(draw, (name_x, header_y), "NAME", column_font, header_muted, "la")
        draw_text(draw, (right_x, header_y), "GAP", column_font, header_muted, "ra")

        row_y_px = header_h
        if not rows:
            draw_text(
                draw,
                (pos_x, row_y_px + max(12, row_h // 2)),
                "Waiting for race...",
                board_font,
                muted,
                "la",
            )
        else:
            gap_reserve = max(34, int(panel_w * 0.24))
            name_max_w = max(24, right_x - gap_reserve - name_x)
            for row in rows:
                position = row.get("position", "?")
                raw_name = row.get("name", "UNKNOWN")
                gap_m = row.get("gap_m")
                is_player = bool(row.get("is_player", False))
                try:
                    position_num = int(position)
                except (TypeError, ValueError):
                    position_num = 999

                name_fill = cyan if is_player else white
                row_mid_y = row_y_px + (row_h / 2.0)
                name = clip_text_to_width(draw, raw_name, board_font, name_max_w)
                draw_text(draw, (pos_x, row_mid_y), f"P{position}", pos_font, cyan, "lm")
                draw_text(draw, (name_x, row_mid_y), name, board_font, name_fill, "lm")

                if bool(row.get("finished", False)):
                    gap_text = "FINISH"
                    gap_fill = cyan
                elif position_num == 1:
                    gap_text = "LEADER"
                    gap_fill = cyan
                elif gap_m is None:
                    gap_text = "--"
                    gap_fill = white
                else:
                    gap_text = f"+{gap_m:.1f} m"
                    gap_fill = white

                draw_text(draw, (right_x, row_mid_y), gap_text, gap_font, gap_fill, "rm")
                row_y_px += row_h
    else:
        title_font = font_scaled("arialbd", 17, 9)
        board_font = font_scaled("arialbd", 15, 8)
        pos_font = font_scaled("consolab", 14, 8)
        time_font = font_scaled("consolab", 13, 8)

        draw_text(
            draw,
            (panel_w // 2, max(12, int(round(header_h * 0.38)))),
            "BEST LAPS",
            title_font,
            cyan,
            "ma",
        )
        best_row_y_px = header_h
        rank_x = max(8, s(14))
        name_x = max(rank_x + max(22, s(22)), min(s(40), int(panel_w * 0.17)))
        time_x = panel_w - max(8, s(12))

        if not rows:
            empty_font = font_scaled("arialbd", 13, 8)
            draw_text(
                draw,
                (panel_w // 2, best_row_y_px + max(10, row_h // 2)),
                "No Time Set",
                empty_font,
                muted,
                "ma",
            )
        else:
            time_reserve = max(48, int(panel_w * 0.30))
            name_max_w = max(28, time_x - time_reserve - name_x)
            for row in rows:
                rank = row.get("rank", "")
                raw_name = row.get("name", "UNKNOWN")
                lap = row.get("best_lap", "--:--:---")
                row_mid_y = best_row_y_px + (row_h / 2.0)
                name = clip_text_to_width(draw, raw_name, board_font, name_max_w)
                draw_text(draw, (rank_x, row_mid_y), str(rank), pos_font, cyan, "lm")
                draw_text(draw, (name_x, row_mid_y), name, board_font, white, "lm")
                draw_text(draw, (time_x, row_mid_y), lap, time_font, white, "rm")
                best_row_y_px += row_h

    return image


def compose_overlay_image(
    state: dict[str, Any],
    game_height: int,
    game_width: int,
    popup: dict[str, Any] | None = None,
    config: AppConfig | None = None,
    panel_width_override: float | None = None,
    text_scale_factor_override: float | None = None,
) -> tuple[Image.Image, int, int]:
    """Compose the full-client RGBA overlay surface at RVGL's client dimensions."""
    cfg = config or AppConfig()
    game_width = max(1, int(game_width))
    game_height = max(1, int(game_height))

    ui_scale = compute_ui_scale(game_width, game_height)

    race_image = render_overlay_image(
        state,
        game_height,
        game_width,
        board="race",
        ui_scale=ui_scale,
        config=cfg,
        panel_width_override=panel_width_override,
        text_scale_factor_override=text_scale_factor_override,
    )
    best_image = render_overlay_image(
        state,
        game_height,
        game_width,
        board="best",
        ui_scale=ui_scale,
        config=cfg,
        panel_width_override=panel_width_override,
        text_scale_factor_override=text_scale_factor_override,
    )

    placements = compute_board_placements(
        game_width,
        game_height,
        race_image.size,
        best_image.size,
        config=cfg,
    )

    canvas = Image.new("RGBA", (game_width, game_height), (0, 0, 0, 0))
    canvas.alpha_composite(race_image, placements["race"])
    canvas.alpha_composite(best_image, placements["best"])

    if popup is not None:
        popup_text_factor = (
            cfg.text_scale_factor
            if text_scale_factor_override is None
            else max(0.1, float(text_scale_factor_override))
        )
        popup_image = render_best_lap_popup(
            popup.get("driver", "UNKNOWN"),
            popup.get("lap_ms", 0),
            popup.get("alpha", 0.0),
            popup.get("slide_y", 0),
            ui_scale=ui_scale,
            text_scale_factor=popup_text_factor,
        )
        popup_x = max(0, (game_width - popup_image.width) // 2)
        popup_y = max(
            0,
            min(
                _scale_px(BEST_LAP_POPUP_TOP, ui_scale)
                + _scale_px(popup.get("slide_y", 0), ui_scale),
                max(0, game_height - popup_image.height),
            ),
        )
        canvas.alpha_composite(popup_image, (popup_x, popup_y))

    return canvas, 0, 0


def rgba_to_bgra_premultiplied(image: Image.Image) -> bytes:
    """Convert an RGBA image into premultiplied BGRA bytes required by UpdateLayeredWindow."""
    if np is not None:
        arr = np.asarray(image, dtype=np.uint16)
        alpha = arr[:, :, 3:4]
        rgb = (arr[:, :, :3] * alpha + 127) // 255
        bgra = np.concatenate(
            (rgb[:, :, 2:3], rgb[:, :, 1:2], rgb[:, :, 0:1], alpha), axis=2
        )
        return bgra.astype(np.uint8, copy=False).tobytes()

    raw = image.tobytes("raw", "RGBA")
    src = memoryview(raw)
    out = bytearray(len(raw))
    for i in range(0, len(raw), 4):
        r, g, b, a = src[i], src[i + 1], src[i + 2], src[i + 3]
        out[i] = (b * a) // 255
        out[i + 1] = (g * a) // 255
        out[i + 2] = (r * a) // 255
        out[i + 3] = a
    return bytes(out)


def rgba_to_obs_rgb(rgba_image: Image.Image) -> Image.Image:
    """Flatten an RGBA overlay onto an OBS chroma-key (#00FF00) RGB frame.

    Fully transparent pixels become pure #00FF00 for OBS Color Key removal.
    Semi-transparent panel pixels are blended against a neutral dark tone so
    the single opaque OBS window keeps readable contrast without a second BG window.
    """
    src = rgba_image.convert("RGBA")
    if np is not None:
        arr = np.asarray(src, dtype=np.uint8)
        h, w, _ = arr.shape
        out = np.empty((h, w, 3), dtype=np.uint8)
        out[:, :] = OBS_KEY_COLOR

        alpha = arr[:, :, 3]
        semi = (alpha > 0) & (alpha < 220)
        solid = alpha >= 220

        if np.any(semi):
            aa = alpha[semi].astype(np.float32)[:, None] / 255.0
            rgb = arr[semi, :3].astype(np.float32)
            ref = np.array(OBS_REF_BG, dtype=np.float32)
            blended = np.rint(rgb * aa + ref * (1.0 - aa))
            out[semi] = np.clip(blended, 0, 255).astype(np.uint8)

        if np.any(solid):
            out[solid] = arr[solid, :3]

        return Image.fromarray(out, "RGB")

    out_img = Image.new("RGB", src.size, OBS_KEY_COLOR)
    pixels = src.load()
    dest = out_img.load()
    w, h = src.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            if a == 0:
                continue
            if a < 220:
                aa = a / 255.0
                dest[x, y] = (
                    round(r * aa + OBS_REF_BG[0] * (1.0 - aa)),
                    round(g * aa + OBS_REF_BG[1] * (1.0 - aa)),
                    round(b * aa + OBS_REF_BG[2] * (1.0 - aa)),
                )
            else:
                dest[x, y] = (r, g, b)
    return out_img
