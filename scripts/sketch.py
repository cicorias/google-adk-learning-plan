"""Hand-drawn ("whiteboard") SVG diagrams, stdlib only. Used by build_overview.py.

Shapes are drawn as two slightly wobbly pen passes, the way a marker looks on a whiteboard. Text is laid out with
real glyph widths read from the Kalam font file, so it wraps to fit each box and never spills over an edge.
"""
from __future__ import annotations

import html
import math
import random
import struct
from pathlib import Path

INK = "#1f2937"
BODY = "#374151"

# stroke colour, fill colour
PALETTE = {
    "blue": ("#1c64d6", "#e7effd"),
    "green": ("#2b8a3e", "#e4f5e8"),
    "orange": ("#d9480f", "#fff0e3"),
    "purple": ("#6741d9", "#efeafe"),
    "red": ("#c92a2a", "#ffeaea"),
    "gray": ("#495057", "#f3f4f6"),
    "yellow": ("#a07800", "#fff5c2"),
    "teal": ("#0b7285", "#e1f5f8"),
    "ink": (INK, "#ffffff"),
}

SIZES = {"kicker": 13.5, "title": 20, "body": 16.5, "mono": 15, "small": 15}


class FontMetrics:
    """Advance widths from a TrueType file's cmap (format 4) and hmtx tables."""

    def __init__(self, path: Path):
        data = path.read_bytes()
        num = struct.unpack(">H", data[4:6])[0]
        tables = {}
        for i in range(num):
            tag, _, off, ln = struct.unpack(">4sIII", data[12 + 16 * i: 28 + 16 * i])
            tables[tag.decode()] = (off, ln)
        head = tables["head"][0]
        self.upm = struct.unpack(">H", data[head + 18: head + 20])[0]
        hhea = tables["hhea"][0]
        n_metrics = struct.unpack(">H", data[hhea + 34: hhea + 36])[0]
        hmtx = tables["hmtx"][0]
        self.adv = [struct.unpack(">H", data[hmtx + 4 * i: hmtx + 4 * i + 2])[0] for i in range(n_metrics)]
        self.cmap = self._cmap(data, tables["cmap"][0])

    @staticmethod
    def _cmap(data: bytes, base: int) -> dict[int, int]:
        n = struct.unpack(">H", data[base + 2: base + 4])[0]
        for i in range(n):
            pid, eid, off = struct.unpack(">HHI", data[base + 4 + 8 * i: base + 12 + 8 * i])
            sub = base + off
            if pid == 3 and eid == 1 and struct.unpack(">H", data[sub: sub + 2])[0] == 4:
                break
        else:
            raise ValueError("no format 4 Unicode cmap")
        segx2 = struct.unpack(">H", data[sub + 6: sub + 8])[0]
        seg = segx2 // 2
        ends = struct.unpack(f">{seg}H", data[sub + 14: sub + 14 + segx2])
        p = sub + 16 + segx2
        starts = struct.unpack(f">{seg}H", data[p: p + segx2])
        deltas = struct.unpack(f">{seg}h", data[p + segx2: p + 2 * segx2])
        ro_base = p + 2 * segx2
        offsets = struct.unpack(f">{seg}H", data[ro_base: ro_base + segx2])
        out: dict[int, int] = {}
        for k in range(seg):
            for c in range(starts[k], ends[k] + 1):
                if c == 0xFFFF:
                    continue
                if offsets[k] == 0:
                    g = (c + deltas[k]) & 0xFFFF
                else:
                    addr = ro_base + 2 * k + offsets[k] + 2 * (c - starts[k])
                    g = struct.unpack(">H", data[addr: addr + 2])[0]
                    if g:
                        g = (g + deltas[k]) & 0xFFFF
                out[c] = g
        return out

    def width(self, s: str, size: float) -> float:
        total = 0
        for ch in s:
            g = self.cmap.get(ord(ch), 0)
            total += self.adv[min(g, len(self.adv) - 1)]
        return total * size / self.upm


class Sketch:
    """One diagram. Coordinates are in viewBox units; the page scales the SVG to the text width."""

    fonts: dict[str, FontMetrics] = {}

    @classmethod
    def load_fonts(cls, folder: Path) -> None:
        cls.fonts = {
            "regular": FontMetrics(folder / "Kalam-Regular.ttf"),
            "bold": FontMetrics(folder / "Kalam-Bold.ttf"),
        }

    def __init__(self, w: int, h: int, seed: int = 7, label: str = ""):
        self.w, self.h, self.label = w, h, label
        self.rng = random.Random(seed)
        self.layers: list[list[str]] = [[], [], [], [], []]  # groups, arrows, shapes, text, labels
        self.warnings: list[str] = []

    # ------------------------------------------------------------------ measuring and wrapping
    def tw(self, s: str, kind: str) -> float:
        size = SIZES[kind]
        if kind == "mono":
            return len(s) * size * 0.6
        font = self.fonts["bold" if kind in {"title", "kicker"} else "regular"]
        extra = 0.06 * size * len(s) if kind == "kicker" else 0
        return font.width(s, size) + extra

    def wrap(self, s: str, kind: str, width: float) -> list[str]:
        lines: list[str] = []
        for para in s.split("\n"):
            words, cur = para.split(" "), ""
            for word in words:
                trial = f"{cur} {word}".strip()
                if cur and self.tw(trial, kind) > width:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            lines.append(cur)
        for line in lines:
            if self.tw(line, kind) > width + 0.5:
                self.warnings.append(f"{self.label}: '{line}' ({kind}) is wider than {width:.0f}")
        return lines

    # ------------------------------------------------------------------ pen strokes
    def _j(self, a: float) -> float:
        return self.rng.uniform(-a, a)

    def _seg(self, x1, y1, x2, y2, amp=1.5, over=0.0) -> str:
        length = math.hypot(x2 - x1, y2 - y1) or 1
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        x1, y1, x2, y2 = x1 - ux * over, y1 - uy * over, x2 + ux * over, y2 + uy * over
        a = min(amp, 0.35 + length * 0.01)
        nx, ny = -uy, ux
        b1, b2 = self._j(a * 1.3), self._j(a * 1.3)
        c1 = (x1 + (x2 - x1) * 0.33 + nx * b1, y1 + (y2 - y1) * 0.33 + ny * b1)
        c2 = (x1 + (x2 - x1) * 0.67 + nx * b2, y1 + (y2 - y1) * 0.67 + ny * b2)
        return (f"M{x1 + self._j(a):.1f},{y1 + self._j(a):.1f} C{c1[0]:.1f},{c1[1]:.1f} "
                f"{c2[0]:.1f},{c2[1]:.1f} {x2 + self._j(a):.1f},{y2 + self._j(a):.1f}")

    def _pen(self, segs, color, width=2.2, dash=False, passes=2, layer=2, overshoot=2.5) -> None:
        dash_attr = ' stroke-dasharray="7 6"' if dash else ""
        d1 = " ".join(self._seg(*s, over=self.rng.uniform(0, overshoot)) for s in segs)
        self.layers[layer].append(
            f'<path d="{d1}" stroke="{color}" stroke-width="{width}" fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round"{dash_attr}/>')
        if passes > 1 and not dash:
            d2 = " ".join(self._seg(*s, amp=2.0, over=self.rng.uniform(0, overshoot * 0.6)) for s in segs)
            self.layers[layer].append(
                f'<path d="{d2}" stroke="{color}" stroke-width="{width * 0.55:.2f}" fill="none" '
                f'stroke-linecap="round" opacity="0.75"/>')

    def _fill_poly(self, pts, fill, layer=2, opacity=1.0) -> None:
        p = " ".join(f"{x + self._j(1.6):.1f},{y + self._j(1.6):.1f}" for x, y in pts)
        self.layers[layer].append(f'<polygon points="{p}" fill="{fill}" opacity="{opacity}"/>')

    @staticmethod
    def _rect_segs(x, y, w, h):
        return [(x, y, x + w, y), (x + w, y, x + w, y + h), (x + w, y + h, x, y + h), (x, y + h, x, y)]

    # ------------------------------------------------------------------ text
    def text(self, x, y, s, kind="body", color=None, anchor="middle", layer=3, halo=False) -> None:
        size = SIZES[kind]
        fam = "mono" if kind == "mono" else "hand"
        weight = "700" if kind in {"title", "kicker"} else "400"
        color = color or (INK if kind == "title" else BODY)
        ls = ' letter-spacing="0.06em"' if kind == "kicker" else ""
        halo_attr = ' class="halo"' if halo else ""
        self.layers[layer].append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{color}" '
            f'text-anchor="{anchor}" data-f="{fam}"{ls}{halo_attr}>{html.escape(s)}</text>')

    def _block(self, x, y, w, h, items, anchor="middle", pad=12, valign="middle") -> None:
        """items: list of (kind, text, colour). Wraps each to the box width and centres the block."""
        laid: list[tuple[str, str, str | None]] = []
        for kind, s, color in items:
            for line in self.wrap(s, kind, w - 2 * pad):
                laid.append((kind, line, color))
        heights = [SIZES[k] * (1.18 if k != "kicker" else 1.35) for k, _, _ in laid]
        total = sum(heights)
        if total > h - 6:
            self.warnings.append(f"{self.label}: text block {total:.0f} taller than box {h}: {laid[0][1]!r}")
        cy = y + (h - total) / 2 if valign == "middle" else y + pad
        tx = {"middle": x + w / 2, "start": x + pad}[anchor]
        for (kind, line, color), lh in zip(laid, heights, strict=True):
            self.text(tx, cy + SIZES[kind] * 0.86, line, kind, color, anchor=anchor)
            cy += lh

    # ------------------------------------------------------------------ shapes
    def box(self, x, y, w, h, title=None, lines=(), color="blue", kicker=None, shape="rect", dash=False,
            anchor="middle", pad=12) -> tuple[float, float, float, float]:
        stroke, fill = PALETTE[color]
        if shape == "rect":
            self._fill_poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill)
            self._pen(self._rect_segs(x, y, w, h), stroke, dash=dash)
        elif shape == "diamond":
            cx, cy = x + w / 2, y + h / 2
            pts = [(cx, y), (x + w, cy), (cx, y + h), (x, cy)]
            self._fill_poly(pts, fill)
            self._pen([(*pts[i], *pts[(i + 1) % 4]) for i in range(4)], stroke)
            x, w, y, h = x + w * 0.17, w * 0.66, y + h * 0.12, h * 0.76
        elif shape == "db":
            self._cylinder(x, y, w, h, stroke, fill)
            y, h = y + 16, h - 16
        elif shape == "round":
            for k in range(2):
                j = self._j
                self.layers[2].append(
                    f'<rect x="{x + j(1.2):.1f}" y="{y + j(1.2):.1f}" width="{w + j(1.5):.1f}" '
                    f'height="{h + j(1.5):.1f}" rx="{h / 2.6:.1f}" fill="{fill if k == 0 else "none"}" '
                    f'stroke="{stroke}" stroke-width="{2.2 if k == 0 else 1.2}" opacity="{1 if k == 0 else .75}"/>')
        items = []
        if kicker:
            items.append(("kicker", kicker.upper(), stroke))
        if title:
            items.append(("title", title, None))
        for line in lines:
            if line.startswith("`"):
                items.append(("mono", line.strip("`"), "#0f3d75"))
            elif line.startswith("~"):
                items.append(("small", line[1:], "#6b7280"))
            else:
                items.append(("body", line, None))
        self._block(x, y, w, h, items, anchor=anchor, pad=pad)
        return x, y, w, h

    def _cylinder(self, x, y, w, h, stroke, fill) -> None:
        ry = 9
        cx = x + w / 2
        self.layers[2].append(
            f'<path d="M{x},{y + ry} L{x},{y + h - ry} A{w / 2},{ry} 0 0 0 {x + w},{y + h - ry} '
            f'L{x + w},{y + ry} Z" fill="{fill}"/>')
        self.layers[2].append(f'<ellipse cx="{cx}" cy="{y + ry}" rx="{w / 2}" ry="{ry}" fill="{fill}"/>')
        self._pen([(x, y + ry, x, y + h - ry), (x + w, y + ry, x + w, y + h - ry)], stroke, overshoot=0.5)
        for k in range(2):
            wid = 2.2 if k == 0 else 1.2
            self.layers[2].append(
                f'<ellipse cx="{cx + self._j(1):.1f}" cy="{y + ry + self._j(0.8):.1f}" rx="{w / 2 + self._j(1):.1f}" '
                f'ry="{ry + self._j(0.6):.1f}" fill="none" stroke="{stroke}" stroke-width="{wid}"/>')
            self.layers[2].append(
                f'<path d="M{x + self._j(.8):.1f},{y + h - ry} A{w / 2},{ry + self._j(.6):.1f} 0 0 0 '
                f'{x + w + self._j(.8):.1f},{y + h - ry}" fill="none" stroke="{stroke}" stroke-width="{wid}"/>')

    def group(self, x, y, w, h, label, color="gray", fill=True, label_anchor="start") -> None:
        stroke, tint = PALETTE[color]
        if fill:
            self._fill_poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], tint, layer=0, opacity=0.55)
        self._pen(self._rect_segs(x, y, w, h), stroke, width=1.8, dash=True, layer=0)
        lx = x + 12 if label_anchor == "start" else x + w / 2
        self.text(lx, y + 21, label, "title", stroke, anchor=label_anchor, layer=0)

    def note(self, x, y, w, h, lines, title=None, angle=-1.5) -> None:
        stroke, fill = PALETTE["yellow"]
        cx, cy = x + w / 2, y + h / 2
        self.layers[2].append(f'<g transform="rotate({angle} {cx} {cy})">')
        self._fill_poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill)
        self.layers[2].append(f'<polygon points="{x + w - 18},{y + h} {x + w},{y + h - 18} {x + w},{y + h}" '
                              f'fill="#f0dc84"/>')
        self.layers[2].append("</g>")
        items = ([("title", title, None)] if title else []) + [("body", s, None) for s in lines]
        self._block(x, y, w, h, items)

    def actor(self, cx, y, label) -> None:
        segs = [(cx, y + 20, cx, y + 46), (cx - 16, y + 30, cx + 16, y + 30),
                (cx, y + 46, cx - 13, y + 66), (cx, y + 46, cx + 13, y + 66)]
        self.layers[2].append(f'<circle cx="{cx}" cy="{y + 10}" r="10" fill="#fff" stroke="{INK}" '
                              f'stroke-width="2.2"/>')
        self._pen(segs, INK, overshoot=0.5)
        self._block(cx - 56, y + 70, 112, 60, [("title", label, None)], valign="top", pad=0)

    def arrow(self, pts, label=None, at=None, color=INK, dash=False, head="end", label_kind="small",
              label_dy=-7, label_anchor="middle", width=2.0) -> None:
        segs = [(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1)]
        self._pen(segs, color, width=width, dash=dash, passes=1 if dash else 2, layer=1, overshoot=0)
        ends = []
        if head in {"end", "both"}:
            ends.append((pts[-2], pts[-1]))
        if head in {"start", "both"}:
            ends.append((pts[1], pts[0]))
        for (px, py), (tx, ty) in ends:
            ang = math.atan2(ty - py, tx - px)
            hs = []
            for s in (-1, 1):
                a = ang + math.pi + s * 0.45
                hs.append((tx, ty, tx + 13 * math.cos(a), ty + 13 * math.sin(a)))
            self._pen(hs, color, width=width, passes=1, layer=1, overshoot=0)
        if label:
            if at is None:
                i = max(range(len(segs)), key=lambda k: math.hypot(segs[k][2] - segs[k][0], segs[k][3] - segs[k][1]))
                x1, y1, x2, y2 = segs[i]
                at = ((x1 + x2) / 2, (y1 + y2) / 2 + label_dy)
            for n, line in enumerate(label.split("\n")):
                self.text(at[0], at[1] + n * SIZES[label_kind] * 1.15, line, label_kind, color, anchor=label_anchor,
                          layer=4, halo=True)

    # ------------------------------------------------------------------ output
    def svg(self) -> str:
        body = "\n".join("\n".join(layer) for layer in self.layers)
        return (f'<svg class="sk" viewBox="0 0 {self.w} {self.h}" xmlns="http://www.w3.org/2000/svg" '
                f'role="img" aria-label="{html.escape(self.label)}">\n{body}\n</svg>')
