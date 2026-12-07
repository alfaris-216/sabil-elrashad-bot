# -*- coding: utf-8 -*-
"""شارة «سبيل الرشاد» — محراب ومصحف ذهبي على كحلي.

تُنتج assets/badge_navy.png (2000x2000، خلفية القرص #0B1F3A).
لا اسم ولا شعار نصي داخل الشارة: الشعار النصي يُكتب بجانبها في الكارت.
"""
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = HERE / 'fonts'
OUT = HERE / 'assets'
OUT.mkdir(parents=True, exist_ok=True)

S = 2000
CX = CY = S // 2
NAVY = (11, 31, 58)

STOPS = [(0.00, (255, 249, 226)), (0.09, (248, 229, 172)), (0.20, (219, 184, 114)),
         (0.33, (253, 240, 192)), (0.46, (204, 165, 99)), (0.60, (240, 217, 156)),
         (0.74, (190, 148, 84)), (0.88, (228, 198, 134)), (1.00, (168, 130, 72))]


def diag_grad(w, h):
    img = Image.new('RGB', (w, h))
    px = img.load()
    denom = max(1, (w + h - 2))
    for y in range(h):
        for x in range(w):
            t = (x + y) / denom
            c = STOPS[-1][1]
            for i in range(len(STOPS) - 1):
                t0, c0 = STOPS[i]
                t1, c1 = STOPS[i + 1]
                if t0 <= t <= t1:
                    f = (t - t0) / max(1e-6, t1 - t0)
                    c = tuple(int(c0[k] + (c1[k] - c0[k]) * f) for k in range(3))
                    break
            px[x, y] = c
    return img


def paint(mask):
    bbox = mask.getbbox()
    out = Image.new('RGBA', mask.size, (0, 0, 0, 0))
    if not bbox:
        return out
    x0, y0, x1, y1 = bbox
    region = Image.new('RGBA', mask.size, (0, 0, 0, 0))
    region.paste(diag_grad(x1 - x0, y1 - y0).convert('RGBA'), (x0, y0))
    out.paste(region, (0, 0), mask)
    return out


def ring(d, cx, cy, r, width, fill=255):
    r = int(round(r))
    width = max(1, int(round(width)))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=fill, width=width)


def stroke(d, pts, width, fill=255):
    width = max(1, int(round(width)))
    d.line([(float(x), float(y)) for x, y in pts], fill=fill, width=width, joint='curve')


def bez(p0, p1, p2, n=48):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1])
            for t in (i / n for i in range(n + 1))]


def bez4(p0, p1, p2, p3, n=48):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def offset_polyline(pts, d_off):
    out = []
    n = len(pts)
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts[-2][0], y - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        if (x + nx * d_off - CX) ** 2 + (y + ny * d_off - CY) ** 2 > (x - nx * d_off - CX) ** 2 + (y - ny * d_off - CY) ** 2:
            nx, ny = -nx, -ny
        out.append((x + nx * d_off, y + ny * d_off))
    return out


def badge_frame(m):
    d = ImageDraw.Draw(m)
    ring(d, CX, CY, 930, 11)
    ring(d, CX, CY, 884, 11)


def arch(m, base, half, spring, apex, gap=52):
    d = ImageDraw.Draw(m)
    ctrl_y = apex + 0.36 * (spring - apex)
    left = [(CX - half, base), (CX - half, spring)]
    arc = bez((CX - half, spring), (CX - half, ctrl_y), (CX, apex), 90) + \
        bez((CX, apex), (CX + half, ctrl_y), (CX + half, spring), 90)[1:]
    stroke(d, left + arc + [(CX + half, base)], 15)
    hi = half - gap
    ai = apex + gap
    ci = ai + 0.36 * (spring - ai)
    ileft = [(CX - hi, base), (CX - hi, spring)]
    iarc = bez((CX - hi, spring), (CX - hi, ci), (CX, ai), 90) + \
        bez((CX, ai), (CX + hi, ci), (CX + hi, spring), 90)[1:]
    stroke(d, ileft + iarc + [(CX + hi, base)], 5)


def plinth(m, base, half):
    d = ImageDraw.Draw(m)
    d.rectangle([CX - half - 58, base, CX + half + 58, base + 22], fill=255)
    d.rectangle([CX - half - 22, base + 34, CX + half + 22, base + 48], fill=255)
    d.rectangle([CX - half + 24, base + 60, CX + half - 24, base + 70], fill=255)


def book(m, cx, top, bot, half_w):
    """مصحف مفتوح: صفحتان بخط كعب، حواف منحنية، شريط حافة ذهبي، ثلاثة سطور محفورة."""
    d = ImageDraw.Draw(m)
    spine_top = top + 26
    spine_bot = bot - 10
    for sgn in (-1, 1):
        outer_x = cx + sgn * half_w
        p_top_out = (outer_x, top + 6)
        p_bot_out = (outer_x, bot - 26)
        page = [(cx, spine_top)]
        page += bez4((cx, spine_top), (cx + sgn * half_w * 0.45, top - 12),
                     (cx + sgn * half_w * 0.85, top - 6), p_top_out, 44)[1:]
        page += bez4(p_top_out, (outer_x + sgn * 10, (top + bot) / 2),
                     (outer_x + sgn * 6, bot - 40), p_bot_out, 44)[1:]
        page += bez4(p_bot_out, (cx + sgn * half_w * 0.7, bot + 16),
                     (cx + sgn * half_w * 0.32, spine_bot + 10), (cx, spine_bot), 44)[1:]
        d.polygon(page, fill=255)

        edge = offset_polyline(page[:], 16)
        stroke(d, edge + [edge[0]], 4, fill=0)

        for k in range(3):
            t = 0.24 + k * 0.17
            y = spine_top + (spine_bot - spine_top) * t
            ln = bez4((cx + sgn * half_w * 0.10, y),
                      (cx + sgn * half_w * 0.40, y - 16),
                      (cx + sgn * half_w * 0.72, y - 14),
                      (cx + sgn * half_w * 0.86, y + 4), 36)
            stroke(d, ln, 6, fill=0)

    stroke(d, [(cx, spine_top - 6), (cx, spine_bot + 6)], 9, fill=0)


def build(ground=NAVY, name='badge_navy', group_scale=1.5):
    """الشارة بدون اسم: المحراب والمصحف والقاعدة، موسّطة وملء القرص."""
    base, half, spring, apex = 1080, 296, 690, 400

    # طبقة مستقلة للرمز، ثم تكبيرها وتوسيطها داخل القرص
    layer = Image.new('L', (S, S), 0)
    arch(layer, base, half, spring, apex)
    plinth(layer, base, half)
    # المصحف مكبَّر 12% وواقف على القاعدة
    top, bot, half_w = 738, 1054, 237
    book(layer, CX, top, bot, half_w)

    bbox = layer.getbbox()
    mark = layer.crop(bbox)
    new_w = int(round(mark.width * group_scale))
    new_h = int(round(mark.height * group_scale))
    mark = mark.resize((new_w, new_h), Image.LANCZOS)

    m = Image.new('L', (S, S), 0)
    m.paste(mark, ((S - new_w) // 2, (S - new_h) // 2))
    badge_frame(m)
    gold = paint(m)
    canvas = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    disc = Image.new('L', (S, S), 0)
    ImageDraw.Draw(disc).ellipse([CX - 924, CY - 924, CX + 924, CY + 924], fill=255)
    canvas.paste(Image.new('RGBA', (S, S), ground + (255,)), (0, 0), disc)
    canvas.paste(gold, (0, 0), gold)
    path = OUT / f'{name}.png'
    canvas.save(path)
    return str(path)


if __name__ == '__main__':
    print(build())
