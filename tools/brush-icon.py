#!/usr/bin/env python3
"""Paint icons/dazibao.svg as a May 68 silkscreen print: a hand-cut red block,
毛 in brush calligraphy printed off-register in black with a white shadow.

  python3 tools/brush-icon.py --font PATH/TO/ma-shan-zheng-114-400-normal.woff2

Every shape is a plain filled path. The Omarchy bar draws the SVG with Qt,
which ignores filters, masks and clip paths, so the print texture is real
geometry: ink gaps, squeegee skips and splatter are cut and added as shapes. A fixed seed per stroke keeps the output the same on every run.

The font: Ma Shan Zheng (SIL Open Font License 1.1), from the npm package
@fontsource/ma-shan-zheng. Only the outline of one glyph goes into the icon.
Needs: pip install fonttools brotli skia-pathops
"""
import argparse
import math
import os
import random

import pathops
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.basePen import BasePen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- settings you may want to change ------------------------------------------
RED = "#e0141c"
BLACK = "#171516"
WHITE = "#ffffff"
PAPER = "#f2e8d5"        # shows through the gaps in the red ink
BLOCK = [(118, 70), (404, 64), (410, 448), (112, 452)]   # before the tilt
BLOCK_TILT = -10         # degrees
GLYPH_HEIGHT = 340       # 毛 is larger than the block on purpose
GLYPH_CENTRE = (262, 258)
GLYPH_TILT = 6
MISREGISTER = (9, -6)    # how far the black screen missed
WHITE_SHADOW = (9, 9)    # down-right, like the rest of the icon set
DRY = 0.22
# ------------------------------------------------------------------------------


def poly(points):
    p = pathops.Path()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    p.close()
    return p


def union(paths):
    out = pathops.Path()
    builder = pathops.OpBuilder()
    for p in paths:
        builder.add(p, pathops.PathOp.UNION)
    return builder.resolve()


def subtract(a, b):
    return pathops.op(a, b, pathops.PathOp.DIFFERENCE)


def wobble(rng, n=3):
    """A smooth random function on [0, 1]: a few low-frequency sines."""
    waves = [(rng.uniform(0.6, 3.5), rng.uniform(0, 6.3), rng.uniform(0.2, 1.0)) for _ in range(n)]
    total = sum(a for _, _, a in waves)
    return lambda t: sum(a * math.sin(f * math.tau * t + ph) for f, ph, a in waves) / total


def brush(p0, p1, width, seed, bristles=18, fray_start=0.012, fray_end=0.035, dry=DRY, edge=0.035, steps=30, tip=7):
    """One brush stroke from p0 to p1: overlapping bristles, unioned."""
    rng = random.Random(seed)
    (x0, y0), (x1, y1) = p0, p1
    length = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    nx, ny = -uy, ux
    sway = wobble(rng)            # the whole stroke bends a little
    parts = []
    for i in range(bristles):
        across = (i + 0.5) / bristles - 0.5            # -0.5 .. 0.5
        outer = abs(across) * 2                         # 0 in the middle, 1 at the edge
        half = width / bristles * rng.uniform(0.75, 1.05)
        start = length * fray_start * rng.random() * (0.3 + outer)
        end = length * (1 - fray_end * rng.random() ** 1.5 * (0.4 + 1.6 * outer))
        own = wobble(rng)
        pieces = [(start, end)]
        if rng.random() < dry * (0.5 + outer):          # a dry gap toward the end
            g0 = rng.uniform(start + 0.55 * (end - start), end - 0.08 * (end - start))
            g1 = min(end, g0 + rng.uniform(0.04, 0.16) * length)
            pieces = [(start, g0), (g1, end)]
        for a, b in pieces:
            if b - a < 4:
                continue
            left, right = [], []
            for k in range(steps + 1):
                t = (1 - math.cos(math.pi * k / steps)) / 2   # denser near the ends
                s = a + (b - a) * t
                taper = max(0.0, min(1.0, (s - a) / tip, (b - s) / tip)) ** 0.6   # short pointed tips
                off = across * width + sway(s / length) * width * edge + own(s / length) * width * edge * 0.5 * outer
                cx, cy = x0 + ux * s + nx * off, y0 + uy * s + ny * off
                h = half * taper
                left.append((cx + nx * h, cy + ny * h))
                right.append((cx - nx * h, cy - ny * h))
            parts.append(poly(left + right[::-1]))
    return union(parts)


def streaks(box, count, seed, angle_deg, lmin, lmax, wmin, wmax):
    """Thin dry-brush gaps, to cut out of a shape."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = box
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    out = []
    for _ in range(count):
        cx, cy = rng.uniform(x0, x1), rng.uniform(y0, y1)
        ln, w = rng.uniform(lmin, lmax), rng.uniform(wmin, wmax)
        pts = []
        for k in range(9):
            t = k / 8
            s = (t - 0.5) * ln
            h = w * math.sin(math.pi * t) * 0.5
            pts.append((cx + ux * s - uy * h, cy + uy * s + ux * h))
        for k in range(8, -1, -1):
            t = k / 8
            s = (t - 0.5) * ln
            h = w * math.sin(math.pi * t) * 0.5
            pts.append((cx + ux * s + uy * h, cy + uy * s - ux * h))
        out.append(poly(pts))
    return union(out)


class ToPathops(BasePen):
    """Font outline -> pathops path, mapped onto the icon canvas."""

    def __init__(self, glyphset, path, mapping):
        super().__init__(glyphset)
        self.path, self.map = path, mapping

    def _moveTo(self, p):
        self.path.moveTo(*self.map(p))

    def _lineTo(self, p):
        self.path.lineTo(*self.map(p))

    def _curveToOne(self, a, b, c):
        self.path.cubicTo(*self.map(a), *self.map(b), *self.map(c))

    def _qCurveToOne(self, a, b):
        self.path.quadTo(*self.map(a), *self.map(b))

    def _closePath(self):
        self.path.close()


def glyph(font_path):
    font = TTFont(font_path)
    gs = font.getGlyphSet()
    name = font.getBestCmap()[0x6BDB]
    bounds = BoundsPen(gs)
    gs[name].draw(bounds)
    bx0, by0, bx1, by1 = bounds.bounds
    s = GLYPH_HEIGHT / (by1 - by0)
    cx, cy = GLYPH_CENTRE
    mx, my = (bx0 + bx1) / 2, (by0 + by1) / 2
    path = pathops.Path()
    gs[name].draw(ToPathops(gs, path, lambda p: (cx + (p[0] - mx) * s, cy - (p[1] - my) * s)))
    path.simplify()
    return path


def d(path):
    """SVG path data, rounded to 0.1 px (fontTools' pen splits multi-point curves)."""
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    path.draw(pen)
    return pen.getCommands()


def moved(path, dx, dy):
    return path.transform(1, 0, 0, 1, dx, dy)


def hand(points, seed, amount=2.2, step=10):
    """A polygon with hand-painted edges: each side gently wavers, no fringe."""
    rng = random.Random(seed)
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / step))
        f = wobble(rng, 4)
        nx, ny = -(y1 - y0), x1 - x0
        ln = math.hypot(nx, ny)
        for k in range(n):
            t = k / n
            o = f(t) * amount * math.sin(math.pi * t) + rng.uniform(-0.35, 0.35) * amount
            out.append((x0 + (x1 - x0) * t + nx / ln * o, y0 + (y1 - y0) * t + ny / ln * o))
    return poly(out)


def clip(a, b):
    return pathops.op(a, b, pathops.PathOp.INTERSECTION)


def bold(path, r, n=16):
    """Thicken an outline by r px: the union of copies moved round a circle."""
    copies = [path] + [path.transform(1, 0, 0, 1, r * math.cos(k * math.tau / n), r * math.sin(k * math.tau / n)) for k in range(n)]
    return union(copies)


def turn(path, deg, c=(256, 256)):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return path.transform(ca, sa, -sa, ca, c[0] - c[0] * ca + c[1] * sa, c[1] - c[0] * sa - c[1] * ca)


def blob(x, y, r, rng, n=8):
    return poly([(x + r * rng.uniform(0.45, 1.25) * math.cos(k * math.tau / n),
                  y + r * rng.uniform(0.45, 1.25) * math.sin(k * math.tau / n)) for k in range(n)])


def distress(shape, seed, n, rmin, rmax, skips=6):
    """Silkscreen wear: ink gaps, more of them near the edges, and squeegee skips."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = shape.bounds
    out = []
    for _ in range(n):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if rng.random() < 0.55:
            e = rng.expovariate(1 / 18)
            x, y = [(x, y0 + e), (x, y1 - e), (x0 + e, y), (x1 - e, y)][rng.randrange(4)]
        out.append(blob(x, y, rng.uniform(rmin, rmax), rng))
    for _ in range(skips):
        y = rng.uniform(y0 + 10, y1 - 10)
        x = rng.uniform(x0, x1 - 60)
        ln, h = rng.uniform(40, 160), rng.uniform(1.2, 3.5)
        out.append(poly([(x, y), (x + ln * 0.5, y - h), (x + ln, y + rng.uniform(-2, 2)), (x + ln * 0.5, y + h)]))
    return union(out)


def splatter(seed, n, box):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        x, y = rng.uniform(box[0], box[2]), rng.uniform(box[1], box[3])
        r = rng.choice([1.5, 2, 2.5, 3, 5, 8])
        out.append(blob(x, y, r, rng))
        if r >= 5:
            for _ in range(rng.randint(2, 5)):
                a, dd = rng.uniform(0, math.tau), r + rng.uniform(4, 14)
                out.append(blob(x + dd * math.cos(a), y + dd * math.sin(a), rng.uniform(1, 2.2), rng))
    return union(out)


def paint(font_path):
    """A May 68 silkscreen: a hand-cut red block, 毛 slammed on off-register in
    black with a white shadow, worn ink, red splatter."""
    block = turn(hand(BLOCK, "c3", 5, step=9), BLOCK_TILT)
    red = subtract(block, distress(block, "d3", 260, 0.8, 4.0))
    mao = turn(glyph(font_path), GLYPH_TILT)
    mao = turn(moved(mao, *MISREGISTER), -3)
    white = moved(mao, *WHITE_SHADOW)
    black = subtract(mao, distress(mao, "d3r", 140, 0.6, 3.0, 3))
    white = subtract(white, distress(white, "d3w", 60, 0.6, 2.4, 2))
    layers = [
        ("paper under the red ink (shows in the gaps)", PAPER, block),
        ("red block", RED, red),
        ("white shadow", WHITE, white),
        ("毛, Ma Shan Zheng (OFL 1.1), black screen", BLACK, black),
        ("splatter", RED, splatter("s3", 22, (40, 30, 480, 490))),
    ]
    body = "\n".join(f'  <!-- {name} -->\n  <path fill="{fill}" d="{d(p)}"/>' for name, fill, p in layers)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <title>Dazibao</title>
  <desc>A May 68 silkscreen: a hand-cut red block with 毛 printed off-register in black, with a white shadow.</desc>
  <!-- GENERATED by tools/brush-icon.py. Edit the script, not this file. -->
{body}
</svg>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--font", required=True, help="Ma Shan Zheng (woff2/ttf) with U+6BDB 毛")
    ap.add_argument("--out", default=os.path.join(ROOT, "icons", "dazibao.svg"))
    args = ap.parse_args()
    svg = paint(args.font)
    with open(args.out + ".tmp", "w", encoding="utf-8", newline="\n") as handle:
        handle.write(svg)
    os.replace(args.out + ".tmp", args.out)
    print(f"brush-icon: {len(svg) // 1024} KB -> {os.path.relpath(args.out)}")


if __name__ == "__main__":
    main()
