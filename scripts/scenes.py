#!/usr/bin/env python3
"""Scene cards for cutroom: takeovers, side panels and context mock-ups.

The cards are PNG overlays with transparent holes. The base cut shows through the hole, so the
creator stays inside the frame instead of being pasted on top of a screenshot. Everything is drawn
with Pillow, so cutroom does not need a browser or a motion-graphics app.
"""
from __future__ import annotations

import math
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:  # rendering still works without cards
    Image = ImageDraw = ImageFilter = ImageFont = None

BG_DARK = (10, 13, 17, 255)
BG_LIGHT = (244, 240, 231, 255)
INK_DARK = (246, 243, 235, 255)
INK_LIGHT = (17, 19, 24, 255)
MUTED_DARK = (154, 163, 173, 255)
MUTED_LIGHT = (89, 99, 110, 255)
PANEL = (20, 24, 31, 245)

_FONT_CACHE: dict[tuple[int, bool, bool], object] = {}


def _font(size: int, bold: bool = False, mono: bool = False):
    key = (size, bold, mono)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = []
    if mono:
        candidates += [
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "C:/Windows/Fonts/consolab.ttf",
        ]
    if bold:
        candidates += [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Black.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
    else:
        candidates += [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    for path in candidates:
        try:
            font = ImageFont.truetype(path, size)
            _FONT_CACHE[key] = font
            return font
        except (OSError, ValueError):
            continue
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _hex(value: str, fallback: str = "#F0412B") -> tuple[int, int, int, int]:
    value = (value or fallback).strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        value = fallback.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), 255)


def _measure(draw, text: str, font) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return []
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if _measure(draw, candidate, font)[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _draw_wrapped(draw, text: str, font, fill, box: tuple[int, int, int, int], spacing: float = 1.14, accent=None):
    x1, y1, x2, _ = box
    lines = _wrap(draw, text, font, max(10, x2 - x1))
    line_h = int(font.size * spacing) if hasattr(font, "size") else 24
    y = y1
    for line in lines:
        _draw_rich_line(draw, line, font, fill, (x1, y), accent)
        y += line_h
    return y


def _rich_runs(text: str):
    parts = str(text or "").split("*")
    return [(part, index % 2 == 1) for index, part in enumerate(parts) if part]


def _draw_rich_line(draw, text: str, font, fill, xy, accent=None):
    x, y = xy
    for part, is_accent in _rich_runs(text):
        color = accent or fill
        if is_accent:
            draw.text((x, y), part, font=font, fill=color)
        else:
            draw.text((x, y), part, font=font, fill=fill)
        x += _measure(draw, part, font)[0]


def _fit_font(draw, text: str, max_width: int, max_lines: int, start: int, min_size: int, bold=True, mono=False):
    size = start
    longest = max((_measure(draw, word, _font(size, bold=bold, mono=mono))[0] for word in str(text or "").split()), default=0)
    while size > min_size:
        font = _font(size, bold=bold, mono=mono)
        longest = max((_measure(draw, word, font)[0] for word in str(text or "").split()), default=0)
        if len(_wrap(draw, text, font, max_width)) <= max_lines and longest <= max_width:
            return font
        size -= max(2, size // 20)
    return _font(min_size, bold=bold, mono=mono)


def _kicker(draw, text: str, xy, color, size):
    font = _font(size, bold=True, mono=True)
    draw.text(xy, str(text or "").upper(), font=font, fill=color)


def _footer(draw, text: str, W: int, H: int, color, size):
    font = _font(size, bold=False, mono=True)
    draw.text((int(W * 0.07), int(H * 0.94)), str(text or "CUTROOM").upper(), font=font, fill=color)


def _rounded(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _shadow(img: Image.Image, box, radius, blur=24, alpha=90):
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(shadow)
    d.rounded_rectangle(box, radius=radius, fill=(0, 0, 0, alpha))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    # Keep the shadow outside the card only, so a transparent photo hole still shows the base cut.
    mask = Image.new("L", img.size, 255)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=0)
    shadow.putalpha(Image.composite(shadow.getchannel("A"), Image.new("L", img.size, 0), mask))
    return Image.alpha_composite(shadow, img)


def _statement(props: dict, W: int, H: int, accent: str):
    dark = props.get("dark", True)
    bg = BG_DARK if dark else BG_LIGHT
    ink = INK_DARK if dark else INK_LIGHT
    muted = MUTED_DARK if dark else MUTED_LIGHT
    accent_rgb = _hex(accent)
    img = Image.new("RGBA", (W, H), bg)
    draw = ImageDraw.Draw(img)

    # A faint grid gives the flat plate a little structure.
    grid = (255, 255, 255, 10) if dark else (0, 0, 0, 10)
    step = max(40, W // 18)
    for x in range(0, W, step):
        draw.line((x, 0, x, H), fill=grid, width=1)
    for y in range(0, H, step):
        draw.line((0, y, W, y), fill=grid, width=1)

    kind = props.get("kind", "statement")
    kicker = props.get("kicker") or ("CHAPTER" if kind == "chapter" else "ONE IDEA")
    _kicker(draw, kicker, (int(W * 0.07), int(H * 0.07)), accent_rgb, max(14, int(H * 0.017)))
    draw.rectangle((int(W * 0.07), int(H * 0.115), int(W * 0.07) + max(5, W // 160), int(H * 0.30)), fill=accent_rgb)

    if kind == "number":
        value = str(props.get("value") or props.get("text") or "")
        font = _fit_font(draw, value, int(W * 0.76), 1, int(H * 0.20), int(H * 0.09))
        draw.text((int(W * 0.10), int(H * 0.28)), value, font=font, fill=accent_rgb)
        label = props.get("label") or props.get("sub") or ""
        _draw_wrapped(draw, label, _font(max(20, int(H * 0.033)), bold=True), ink, (int(W * 0.10), int(H * 0.53), int(W * 0.86), int(H * 0.75)))
    elif kind == "list":
        title = props.get("title") or props.get("text") or ""
        _draw_wrapped(draw, title, _fit_font(draw, title, int(W * 0.78), 2, int(H * 0.075), int(H * 0.04)), ink, (int(W * 0.10), int(H * 0.18), int(W * 0.88), int(H * 0.42)))
        y = int(H * 0.46)
        for index, item in enumerate((props.get("items") or [])[:5], 1):
            if isinstance(item, (list, tuple)):
                item = item[0]
            draw.text((int(W * 0.10), y), f"{index:02d}", font=_font(max(18, int(H * 0.022)), bold=True, mono=True), fill=accent_rgb)
            _draw_wrapped(draw, str(item), _font(max(22, int(H * 0.035)), bold=True), ink, (int(W * 0.17), y - int(H * 0.004), int(W * 0.88), y + int(H * 0.08)))
            y += int(H * 0.095)
    elif kind == "chapter":
        number = str(props.get("num") or props.get("number") or "")
        title = props.get("title") or props.get("text") or ""
        if number:
            draw.text((int(W * 0.10), int(H * 0.16)), number, font=_font(int(H * 0.22), bold=True), fill=accent_rgb)
        _draw_wrapped(draw, title, _fit_font(draw, title, int(W * 0.76), 3, int(H * 0.08), int(H * 0.045)), ink, (int(W * 0.10), int(H * 0.46), int(W * 0.88), int(H * 0.78)))
    else:
        text = props.get("text") or props.get("title") or ""
        font = _fit_font(draw, text, int(W * 0.78), 4, int(H * 0.095), int(H * 0.05), bold=True)
        _draw_wrapped(draw, text, font, ink, (int(W * 0.10), int(H * 0.20), int(W * 0.90), int(H * 0.78)), accent=accent_rgb)
        sub = props.get("sub") or ""
        if sub:
            _draw_wrapped(draw, sub, _font(max(18, int(H * 0.026))), muted, (int(W * 0.10), int(H * 0.80), int(W * 0.80), int(H * 0.90)), accent=accent_rgb)

    _footer(draw, props.get("handle") or "CUTROOM", W, H, muted, max(12, int(H * 0.014)))
    return img


def _context(props: dict, W: int, H: int, accent: str):
    device = str(props.get("device") or "phone").lower()
    accent_rgb = _hex(accent)
    ink, muted = INK_DARK, MUTED_DARK
    img = Image.new("RGBA", (W, H), BG_DARK)
    draw = ImageDraw.Draw(img)
    headline = props.get("text") or props.get("headline") or ""
    label = props.get("label") or device.upper()
    _kicker(draw, label, (int(W * 0.06), int(H * 0.055)), accent_rgb, max(12, int(H * 0.014)))

    hole = None
    if device == "phone":
        body = (int(W * 0.27), int(H * 0.10), int(W * 0.73), int(H * 0.90))
        _rounded(draw, body, int(W * 0.07), fill=(24, 28, 36, 255), outline=(255, 255, 255, 40), width=2)
        screen = (body[0] + int(W * 0.025), body[1] + int(H * 0.035), body[2] - int(W * 0.025), body[3] - int(H * 0.035))
        # Keep the notification and the lower UI opaque; the creator shows in the middle.
        hole = (screen[0], body[1] + int(H * 0.16), screen[2], body[1] + int(H * 0.74))
        _rounded(draw, hole, int(W * 0.05), fill=(0, 0, 0, 0))
        draw.rounded_rectangle((int(W * 0.45), body[1] + int(H * 0.012), int(W * 0.55), body[1] + int(H * 0.022)), radius=4, fill=(255, 255, 255, 55))
        # notification card
        notif = (body[0] + int(W * 0.03), body[1] + int(H * 0.06), body[2] - int(W * 0.03), body[1] + int(H * 0.15))
        _rounded(draw, notif, int(W * 0.02), fill=(38, 44, 54, 245))
        draw.text((notif[0] + 18, notif[1] + 14), (props.get("app") or "MESSAGES").upper(), font=_font(max(10, int(H * 0.011)), bold=True, mono=True), fill=accent_rgb)
        _draw_wrapped(draw, props.get("notif") or "Someone just asked the question you answer in this video.", _font(max(13, int(H * 0.015)), bold=True), ink, (notif[0] + 18, notif[1] + int(H * 0.032), notif[2] - 18, notif[3] - 12))
        # lower UI
        y = int(H * 0.76)
        draw.text((body[0] + int(W * 0.03), y), "LIKE  " + str(props.get("likes") or "12.4K"), font=_font(max(12, int(H * 0.014)), bold=True), fill=ink)
        draw.text((body[0] + int(W * 0.20), y), "COMMENTS  " + str(props.get("comments") or "312"), font=_font(max(12, int(H * 0.014)), bold=True), fill=ink)
        _draw_wrapped(draw, headline, _font(max(16, int(H * 0.019)), bold=True), ink, (body[0] + int(W * 0.03), int(H * 0.81), body[2] - int(W * 0.03), int(H * 0.88)))
    elif device == "tv":
        body = (int(W * 0.10), int(H * 0.12), int(W * 0.90), int(H * 0.72))
        _rounded(draw, body, int(W * 0.012), fill=(18, 22, 28, 255), outline=(255, 255, 255, 35), width=2)
        screen = (body[0] + int(W * 0.02), body[1] + int(H * 0.025), body[2] - int(W * 0.02), body[3] - int(H * 0.10))
        # Leave the ticker area opaque.
        hole = (screen[0], screen[1], screen[2], int(H * 0.61))
        _rounded(draw, hole, int(W * 0.006), fill=(0, 0, 0, 0))
        draw.rectangle((int(W * 0.44), body[3], int(W * 0.56), body[3] + int(H * 0.04)), fill=(18, 22, 28, 255))
        draw.rectangle((int(W * 0.36), body[3] + int(H * 0.04), int(W * 0.64), body[3] + int(H * 0.052)), fill=(18, 22, 28, 255))
        draw.rounded_rectangle((int(W * 0.14), int(H * 0.15), int(W * 0.24), int(H * 0.185)), radius=5, fill=accent_rgb)
        draw.text((int(W * 0.152), int(H * 0.159)), "● LIVE", font=_font(max(10, int(H * 0.012)), bold=True, mono=True), fill=INK_LIGHT)
        ticker_y = int(H * 0.62)
        draw.rectangle((int(W * 0.10), ticker_y, int(W * 0.90), ticker_y + int(H * 0.045)), fill=accent_rgb)
        draw.text((int(W * 0.12), ticker_y + int(H * 0.008)), "BREAKING  ·  " + (headline or "THE THING YOU NAMED"), font=_font(max(11, int(H * 0.013)), bold=True, mono=True), fill=INK_LIGHT)
    elif device == "editor":
        body = (int(W * 0.05), int(H * 0.07), int(W * 0.95), int(H * 0.91))
        _rounded(draw, body, int(W * 0.012), fill=(15, 18, 24, 255), outline=(255, 255, 255, 30), width=2)
        draw.rectangle((body[0], body[1], body[2], body[1] + int(H * 0.045)), fill=(26, 31, 40, 255))
        draw.text((body[0] + 16, body[1] + int(H * 0.012)), "CUTROOM  ·  EDIT", font=_font(max(11, int(H * 0.013)), bold=True, mono=True), fill=MUTED_DARK)
        monitor = (body[0] + int(W * 0.02), body[1] + int(H * 0.07), body[0] + int(W * 0.56), body[1] + int(H * 0.53))
        hole = monitor
        _rounded(draw, monitor, 4, fill=(0, 0, 0, 0))
        # inspector
        insp = (body[0] + int(W * 0.60), body[1] + int(H * 0.07), body[2] - int(W * 0.02), body[1] + int(H * 0.53))
        _rounded(draw, insp, 4, fill=(22, 27, 35, 255))
        for i, (name, value) in enumerate((("SCALE", "112%"), ("POSITION", "0.0"), ("SPEED", "1.06×"), ("LUMA", "BT.709"))):
            yy = insp[1] + int(H * 0.03) + i * int(H * 0.055)
            draw.text((insp[0] + 12, yy), name, font=_font(max(9, int(H * 0.010)), bold=True, mono=True), fill=MUTED_DARK)
            draw.text((insp[0] + 12, yy + int(H * 0.018)), value, font=_font(max(11, int(H * 0.012)), bold=True), fill=INK_DARK)
        # timeline
        tl = (body[0] + int(W * 0.02), body[1] + int(H * 0.60), body[2] - int(W * 0.02), body[3] - int(H * 0.02))
        _rounded(draw, tl, 4, fill=(18, 22, 29, 255))
        draw.text((tl[0] + 12, tl[1] + 8), "V1  ·  THE CUT", font=_font(max(9, int(H * 0.010)), bold=True, mono=True), fill=MUTED_DARK)
        for i in range(8):
            x1 = tl[0] + int(W * 0.02) + i * int(W * 0.085)
            x2 = x1 + int(W * 0.075)
            _rounded(draw, (x1, tl[1] + int(H * 0.035), x2, tl[1] + int(H * 0.105)), 3, fill=(44 + i * 6, 54, 68, 255))
        draw.rectangle((tl[0] + int(W * 0.20), tl[1] + int(H * 0.025), tl[0] + int(W * 0.205), tl[3] - int(H * 0.02)), fill=accent_rgb)
        # waveform
        for i in range(36):
            x = tl[0] + int(W * 0.02) + i * int(W * 0.018)
            h = int(H * (0.008 + 0.018 * abs(math.sin(i * 1.7))))
            draw.line((x, tl[3] - int(H * 0.04), x, tl[3] - int(H * 0.04) - h), fill=(90, 190, 160, 220), width=2)
    elif device == "browser":
        body = (int(W * 0.06), int(H * 0.08), int(W * 0.94), int(H * 0.90))
        _rounded(draw, body, int(W * 0.014), fill=(247, 244, 237, 255), outline=(0, 0, 0, 25), width=2)
        bar = (body[0], body[1], body[2], body[1] + int(H * 0.06))
        _rounded(draw, (bar[0], bar[1], bar[2], bar[1] + int(H * 0.06)), int(W * 0.012), fill=(230, 226, 216, 255))
        draw.ellipse((bar[0] + 16, bar[1] + 14, bar[0] + 28, bar[1] + 26), fill=(240, 90, 75, 255))
        draw.ellipse((bar[0] + 38, bar[1] + 14, bar[0] + 50, bar[1] + 26), fill=(240, 190, 70, 255))
        draw.ellipse((bar[0] + 60, bar[1] + 14, bar[0] + 72, bar[1] + 26), fill=(90, 190, 120, 255))
        _rounded(draw, (bar[0] + 92, bar[1] + 10, bar[2] - 60, bar[1] + 32), 9, fill=(255, 255, 255, 255))
        draw.text((bar[0] + 104, bar[1] + 14), props.get("url") or "your-site.com/the-line", font=_font(max(9, int(H * 0.011)), mono=True), fill=(90, 99, 110, 255))
        page = (body[0] + int(W * 0.03), bar[3] + int(H * 0.03), body[2] - int(W * 0.03), body[3] - int(H * 0.03))
        # Leave the accent rule and the headline outside the hole.
        hole = (page[0], page[1] + int(H * 0.03), page[2], page[3] - int(H * 0.12))
        _rounded(draw, hole, 4, fill=(0, 0, 0, 0))
        draw.rectangle((page[0], page[1], page[0] + int(W * 0.30), page[1] + int(H * 0.018)), fill=accent_rgb)
        _draw_wrapped(draw, headline, _font(max(16, int(H * 0.020)), bold=True), (17, 19, 24, 255), (body[0] + int(W * 0.04), body[3] - int(H * 0.10), body[2] - int(W * 0.04), body[3] - int(H * 0.02)))
    elif device == "laptop":
        body = (int(W * 0.14), int(H * 0.13), int(W * 0.86), int(H * 0.70))
        _rounded(draw, body, int(W * 0.012), fill=(22, 26, 33, 255), outline=(255, 255, 255, 35), width=2)
        screen = (body[0] + int(W * 0.02), body[1] + int(H * 0.02), body[2] - int(W * 0.02), body[3] - int(H * 0.03))
        hole = screen
        _rounded(draw, screen, 4, fill=(0, 0, 0, 0))
        base = (int(W * 0.10), body[3], int(W * 0.90), body[3] + int(H * 0.06))
        _rounded(draw, base, int(W * 0.008), fill=(32, 37, 46, 255))
        draw.rectangle((int(W * 0.42), body[3] + int(H * 0.025), int(W * 0.58), body[3] + int(H * 0.032)), fill=(60, 68, 80, 255))
    elif device == "call":
        body = (int(W * 0.07), int(H * 0.10), int(W * 0.93), int(H * 0.86))
        _rounded(draw, body, int(W * 0.012), fill=(20, 24, 31, 255), outline=(255, 255, 255, 30), width=2)
        draw.text((body[0] + 16, body[1] + 12), "CALL  ·  00:12:48", font=_font(max(10, int(H * 0.012)), bold=True, mono=True), fill=MUTED_DARK)
        grid = (body[0] + int(W * 0.02), body[1] + int(H * 0.05), body[2] - int(W * 0.02), body[3] - int(H * 0.05))
        gap = int(W * 0.008)
        cw = (grid[2] - grid[0] - gap) // 2
        ch = (grid[3] - grid[1] - gap) // 2
        tiles = [
            (grid[0], grid[1], grid[0] + cw, grid[1] + ch),
            (grid[0] + cw + gap, grid[1], grid[2], grid[1] + ch),
            (grid[0], grid[1] + ch + gap, grid[0] + cw, grid[2]),
            (grid[0] + cw + gap, grid[1] + ch + gap, grid[2], grid[3]),
        ]
        for index, tile in enumerate(tiles):
            _rounded(draw, tile, int(W * 0.008), fill=(36, 42, 52, 255))
            if index == 0:
                hole = tile
                _rounded(draw, tile, int(W * 0.008), fill=(0, 0, 0, 0))
            else:
                draw.text((tile[0] + 14, tile[1] + 12), ["MAYA", "DEV", "AI"][index - 1], font=_font(max(9, int(H * 0.010)), bold=True, mono=True), fill=MUTED_DARK)
                draw.ellipse((tile[0] + cw // 2 - 28, tile[1] + ch // 2 - 28, tile[0] + cw // 2 + 28, tile[1] + ch // 2 + 28), fill=(58, 66, 80, 255))
    elif device == "cinema":
        draw.rectangle((0, int(H * 0.70), W, H), fill=(8, 10, 13, 255))
        screen = (int(W * 0.10), int(H * 0.08), int(W * 0.90), int(H * 0.62))
        _rounded(draw, screen, 4, fill=(0, 0, 0, 0), outline=(255, 255, 255, 35), width=3)
        hole = screen
        for i in range(7):
            x = int(W * (0.12 + i * 0.12))
            y = int(H * 0.74)
            draw.ellipse((x - 22, y - 22, x + 22, y + 22), fill=(16, 19, 24, 255))
            draw.rectangle((x - 26, y, x + 26, H), fill=(16, 19, 24, 255))
    elif device == "polaroid":
        paper = (int(W * 0.17), int(H * 0.12), int(W * 0.83), int(H * 0.82))
        img = _shadow(img, paper, int(W * 0.01), blur=30, alpha=120)
        draw = ImageDraw.Draw(img)
        _rounded(draw, paper, 4, fill=(248, 244, 232, 255))
        photo = (paper[0] + int(W * 0.04), paper[1] + int(H * 0.04), paper[2] - int(W * 0.04), paper[1] + int(H * 0.50))
        hole = photo
        _rounded(draw, photo, 2, fill=(0, 0, 0, 0))
        draw.text((paper[0] + int(W * 0.05), photo[3] + int(H * 0.03)), props.get("caption") or headline, font=_font(max(16, int(H * 0.022)), bold=False), fill=(30, 33, 38, 255))
        draw.rectangle((paper[0] + int(W * 0.04), paper[1] - int(H * 0.02), paper[0] + int(W * 0.13), paper[1] + int(H * 0.005)), fill=(240, 230, 190, 220))
    elif device == "post":
        card = (int(W * 0.10), int(H * 0.10), int(W * 0.90), int(H * 0.84))
        img = _shadow(img, card, int(W * 0.015), blur=28, alpha=110)
        draw = ImageDraw.Draw(img)
        _rounded(draw, card, int(W * 0.015), fill=(255, 255, 255, 255))
        draw.ellipse((card[0] + 18, card[1] + 18, card[0] + 58, card[1] + 58), fill=(58, 66, 80, 255))
        draw.text((card[0] + 72, card[1] + 20), props.get("name") or "YOUR NAME", font=_font(max(12, int(H * 0.014)), bold=True), fill=(17, 19, 24, 255))
        draw.text((card[0] + 72, card[1] + 40), "just now  ·  public", font=_font(max(9, int(H * 0.010)), mono=True), fill=(120, 128, 138, 255))
        photo = (card[0] + 14, card[1] + 78, card[2] - 14, card[3] - int(H * 0.12))
        hole = photo
        _rounded(draw, photo, 4, fill=(0, 0, 0, 0))
        draw.text((card[0] + 18, card[3] - int(H * 0.09)), f"LIKE {props.get('likes') or '12,408'}     COMMENT 312     SHARE", font=_font(max(10, int(H * 0.012)), bold=True), fill=(17, 19, 24, 255))
        _draw_wrapped(draw, headline, _font(max(12, int(H * 0.014))), (40, 44, 52, 255), (card[0] + 18, card[3] - int(H * 0.06), card[2] - 18, card[3] - 8))
    else:
        _draw_wrapped(draw, headline, _font(max(24, int(H * 0.04)), bold=True), ink, (int(W * 0.08), int(H * 0.10), int(W * 0.92), int(H * 0.30)))

    # A real screenshot can replace the generic screen. Keep a bubble for the creator.
    image_path = props.get("_image_path")
    if image_path and hole:
        try:
            shot = Image.open(image_path).convert("RGBA")
            hole_w = hole[2] - hole[0]
            hole_h = hole[3] - hole[1]
            scale = max(hole_w / shot.width, hole_h / shot.height)
            shot = shot.resize((max(1, round(shot.width * scale)), max(1, round(shot.height * scale))), Image.LANCZOS)
            left = hole[0] + (hole_w - shot.width) // 2
            top = hole[1] + (hole_h - shot.height) // 2
            img.paste(shot, (left, top))
            draw = ImageDraw.Draw(img)
            cx = hole[0] + hole_w // 2
            cy = hole[1] + hole_h // 2
            radius = max(24, int(min(hole_w, hole_h) * 0.24))
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(0, 0, 0, 0))
            draw.ellipse(
                (cx - radius, cy - radius, cx + radius, cy + radius),
                outline=accent_rgb,
                width=max(3, int(W * 0.004)),
            )
        except (OSError, ValueError):
            pass

    _footer(draw, props.get("handle") or "CUTROOM", W, H, muted, max(11, int(H * 0.013)))
    return img


def _beside(props: dict, W: int, H: int, accent: str):
    side = str(props.get("side") or "left").lower()
    panel_w = int(W * 0.38)
    x0 = 0 if side == "left" else W - panel_w
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    margin = int(W * 0.025)
    box = (x0 + margin, int(H * 0.06), x0 + panel_w - margin, int(H * 0.94))
    _rounded(draw, box, int(W * 0.015), fill=PANEL, outline=(255, 255, 255, 30), width=2)
    accent_rgb = _hex(accent)
    draw.rectangle((box[0], box[1] + int(H * 0.03), box[0] + max(5, W // 180), box[3] - int(H * 0.03)), fill=accent_rgb)
    pad = int(W * 0.035)
    _kicker(draw, props.get("kicker") or "ONE IDEA", (box[0] + pad, box[1] + int(H * 0.05)), accent_rgb, max(11, int(H * 0.013)))
    text = props.get("text") or props.get("title") or ""
    _draw_wrapped(draw, text, _fit_font(draw, text, box[2] - box[0] - 2 * pad, 5, int(H * 0.045), int(H * 0.024)), INK_DARK, (box[0] + pad, box[1] + int(H * 0.11), box[2] - pad, box[3] - int(H * 0.12)), accent=accent_rgb)
    items = props.get("items") or []
    if items:
        y = int(H * 0.56)
        for item in items[:4]:
            if isinstance(item, (list, tuple)):
                item = item[0]
            draw.text((box[0] + pad, y), "—", font=_font(max(12, int(H * 0.017)), bold=True), fill=accent_rgb)
            _draw_wrapped(draw, str(item), _font(max(13, int(H * 0.018)), bold=True), INK_DARK, (box[0] + pad + 24, y, box[2] - pad, y + int(H * 0.07)))
            y += int(H * 0.08)
    _footer(draw, props.get("handle") or "CUTROOM", W, H, MUTED_DARK, max(10, int(H * 0.012)))
    return img


def render_cards(plan: dict, W: int, H: int, out_dir: Path, workspace: Path | None = None):
    """Write one PNG per scene that needs a card. Returns overlay descriptors."""
    if Image is None:
        print("Pillow is not installed; scene cards are skipped. Run `sh setup.sh`.")
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    accent = plan.get("accent", "#F0412B")
    beats = plan.get("beats") or []
    cards = []
    for index, beat in enumerate(beats):
        stage = str(beat.get("stage") or "face").lower()
        if stage not in {"takeover", "beside"} and stage not in {
            "phone", "tv", "editor", "browser", "laptop", "call", "cinema", "polaroid", "post"
        }:
            continue
        props = dict(beat.get("props") or {})
        if props.get("image"):
            image_path = Path(props["image"])
            if not image_path.is_absolute() and workspace is not None:
                image_path = Path(workspace) / image_path
            if image_path.exists():
                props["_image_path"] = str(image_path)
        if stage == "takeover":
            image = _statement(props, W, H, accent)
            x, y = 0, 0
        elif stage == "beside":
            image = _beside(props, W, H, accent)
            x, y = 0, 0
        else:
            props.setdefault("device", stage)
            props.setdefault("text", beat.get("text", ""))
            props.setdefault("handle", plan.get("handle", "@yourhandle"))
            image = _context(props, W, H, accent)
            x, y = 0, 0
        path = out_dir / f"card_{index:03d}.png"
        image.save(path)
        start = float(beat.get("at", 0))
        until = beat.get("until")
        if until is None:
            until = float(beats[index + 1]["at"]) if index + 1 < len(beats) else start + float(beat.get("duration", 3))
        cards.append(
            {
                "path": path,
                "x": x,
                "y": y,
                "start": start,
                "end": float(until),
                "stage": stage,
                "full": stage != "beside",
            }
        )
    return cards
