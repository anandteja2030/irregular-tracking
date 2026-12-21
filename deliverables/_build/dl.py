"""Minimal deterministic diagram drawing library (Pillow).

Coordinates are given in final-image pixels; the canvas draws at SS x scale and
downsamples with LANCZOS so every edge and every glyph is anti-aliased.
"""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

SS = 2                      # supersample factor
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
REG = os.path.join(FONT_DIR, "DejaVuSans.ttf")
BOLD = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")

# ---------------------------------------------------------------- palette
INK = "#0F2438"
MUTED = "#51636F"
FAINT = "#8494A0"
LINE = "#B9C6CF"
NAVY = "#123A55"
BLUE = "#1F5C8B"
TEAL = "#0E6F79"
AMBER = "#A86400"
RED = "#9E2B25"
GREEN = "#1B6B3A"
PURPLE = "#4F3B87"
GREY = "#5B6B77"

TINT = {
    "navy": "#E7EDF2",
    "blue": "#E6EFF7",
    "teal": "#E2F0F1",
    "amber": "#FAEEDC",
    "red": "#F8E6E4",
    "green": "#E5F0E8",
    "purple": "#ECE8F5",
    "grey": "#EDF1F4",
}

_font_cache: dict = {}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(BOLD if bold else REG, size * SS)
    return _font_cache[key]


def wrap(text: str, f, max_w: int) -> list[str]:
    """Greedy word wrap using measured widths (max_w in final pixels)."""
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if f.getlength(trial) / SS <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class Canvas:
    def __init__(self, w: int, h: int, bg: str = "#FFFFFF"):
        self.w, self.h = w, h
        self.img = Image.new("RGB", (w * SS, h * SS), bg)
        self.d = ImageDraw.Draw(self.img)

    # ------------------------------------------------------------- inputs
    def _box(self, x0, y0, x1, y1):
        return [x0 * SS, y0 * SS, x1 * SS, y1 * SS]

    def text(self, xy, s, size=36, bold=False, color=INK, anchor="la", max_w=None,
             spacing=1.22):
        f = font(size, bold)
        lines = []
        for part in s.split("\n"):
            lines += wrap(part, f, max_w) if max_w else [part]
        x, y = xy[0] * SS, xy[1] * SS
        lh = size * SS * spacing
        anc = {"l": "la", "m": "ma", "r": "ra"}[anchor[0]]
        for i, ln in enumerate(lines):
            self.d.text((x, y + i * lh), ln, font=f, fill=color, anchor=anc)

        return len(lines) * (size * spacing)

    def measure(self, s, size=36, bold=False, max_w=None):
        f = font(size, bold)
        lines = []
        for part in s.split("\n"):
            lines += wrap(part, f, max_w) if max_w else [part]
        return max(f.getlength(l) / SS for l in lines), len(lines) * size * 1.22

    # ------------------------------------------------------------- shapes
    def shadow(self, box, r=18, dy=6, alpha="#DDE3E8"):
        x0, y0, x1, y1 = box
        self.d.rounded_rectangle(self._box(x0 + 3, y0 + dy, x1 + 3, y1 + dy),
                                 radius=r * SS, fill=alpha)

    def card(self, box, fill="#FFFFFF", outline=LINE, width=3, r=18, shadow=True):
        if shadow:
            self.shadow(box, r=r)
        self.d.rounded_rectangle(self._box(*box), radius=r * SS, fill=fill,
                                 outline=outline, width=width * SS)

    def bar(self, x, y0, y1, color, w=12, r=6):
        self.d.rounded_rectangle(self._box(x, y0, x + w, y1), radius=r * SS,
                                 fill=color)

    def diamond(self, cx, cy, w, h, fill="#FFFFFF", outline=GREY, width=3):
        pts = [(cx, cy - h / 2), (cx + w / 2, cy), (cx, cy + h / 2), (cx - w / 2, cy)]
        self.d.polygon([(p[0] * SS, p[1] * SS) for p in pts], fill=fill,
                       outline=outline, width=width * SS)

    def circle(self, cx, cy, r, fill, outline=None, width=0):
        self.d.ellipse(self._box(cx - r, cy - r, cx + r, cy + r), fill=fill,
                       outline=outline, width=width * SS)

    def pill(self, cx, cy, w, h, fill, text, size=28, color="#FFFFFF", bold=True):
        x0, y0 = cx - w / 2, cy - h / 2
        self.d.rounded_rectangle(self._box(x0, y0, x0 + w, y0 + h),
                                 radius=(h / 2) * SS, fill=fill)
        self.text((cx, cy), text, size=size, bold=bold, color=color, anchor="mm")

    # -------------------------------------------------------------- lines
    def _arrowhead(self, tip, angle, color, size=22):
        """angle in radians pointing from shaft towards tip."""
        import math
        a = angle
        p1 = (tip[0] - size * math.cos(a - 0.42), tip[1] - size * math.sin(a - 0.42))
        p2 = (tip[0] - size * math.cos(a + 0.42), tip[1] - size * math.sin(a + 0.42))
        self.d.polygon([(tip[0] * SS, tip[1] * SS), (p1[0] * SS, p1[1] * SS),
                        (p2[0] * SS, p2[1] * SS)], fill=color)

    def line(self, pts, color=NAVY, width=5, dashed=False, head=True,
             head_at_end=True, joint=10):
        import math
        pts = [(p[0], p[1]) for p in pts]
        for i in range(len(pts) - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            if dashed:
                self._dashed(x0, y0, x1, y1, color, width)
            else:
                self.d.line([(x0 * SS, y0 * SS), (x1 * SS, y1 * SS)],
                            fill=color, width=width * SS, joint="curve")
        # rounded joints
        for p in pts[1:-1]:
            self.d.ellipse(self._box(p[0] - width / 2, p[1] - width / 2,
                                     p[0] + width / 2, p[1] + width / 2),
                           fill=color)
        if head and len(pts) >= 2:
            if head_at_end:
                (xa, ya), (xb, yb) = pts[-2], pts[-1]
            else:
                (xa, ya), (xb, yb) = pts[1], pts[0]
            ang = math.atan2(yb - ya, xb - xa)
            self._arrowhead((xb, yb), ang, color)

    def _dashed(self, x0, y0, x1, y1, color, width, dash=26, gap=18):
        import math
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist == 0:
            return
        ux, uy = dx / dist, dy / dist
        pos = 0.0
        while pos < dist:
            end = min(pos + dash, dist)
            self.d.line([((x0 + ux * pos) * SS, (y0 + uy * pos) * SS),
                         ((x0 + ux * end) * SS, (y0 + uy * end) * SS)],
                        fill=color, width=width * SS)
            pos = end + gap

    def bracket(self, x, y0, y1, color=LINE, width=3):
        self.line([(x, y0), (x, y1)], color=color, width=width, head=False)

    # -------------------------------------------------------------- output
    def save(self, path):
        out = self.img.resize((self.w, self.h), Image.LANCZOS)
        out.save(path, dpi=(300, 300))
        return path


# ------------------------------------------------------------------ layout
def header(c: Canvas, eyebrow: str, title: str, subtitle: str,
           accent: str = NAVY, y: int = 84, title_size: int = 62,
           sub_size: int = 33, left: int = 120, right: int = 3280) -> int:
    c.text((left, y), eyebrow.upper(), size=30, bold=True, color=accent)
    ty = y + 46
    th = c.text((left, ty), title, size=title_size, bold=True, color=INK,
                max_w=right - left)
    sy = ty + th + 12
    c.text((left, sy), subtitle, size=sub_size, color=MUTED, max_w=right - left)
    ry = sy + sub_size * 2.35
    c.d.rectangle(c._box(left, ry, right, ry + 2), fill="#DCE4E9")
    c.d.rectangle(c._box(left, ry, left + 400, ry + 5), fill=accent)
    return ry + 34


def footer(c: Canvas, text_left: str, text_right: str = ""):
    y = c.h - 62
    c.d.rectangle(c._box(120, y - 26, 3280, y - 24), fill="#E4EAEE")
    c.text((120, y - 6), text_left, size=26, color=FAINT)
    if text_right:
        c.text((3280, y - 6), text_right, size=26, color=FAINT, anchor="ra")


def stage_card(c: Canvas, box, number, title, detail, accent, tint,
               num_bg=None, detail_size=33):
    x0, y0, x1, y1 = box
    c.card(box, fill=tint, outline=accent, width=3, r=16)
    # accent rail
    c.bar(x0 + 1, y0 + 10, y1 - 10, accent, w=13, r=6)
    # number bubble
    c.circle(x0 + 74, (y0 + y1) / 2, 40, num_bg or accent)
    c.text((x0 + 74, (y0 + y1) / 2), str(number), size=38, bold=True,
           color="#FFFFFF", anchor="mm")
    c.text((x0 + 140, y0 + 26), title, size=43, bold=True, color=INK)
    c.text((x0 + 140, y0 + 86), detail, size=detail_size, color=MUTED,
           max_w=(x1 - x0) - 200, spacing=1.18)
