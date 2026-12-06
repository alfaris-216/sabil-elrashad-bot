"""رسم كارت المحتوى 1080x1350 مع دعم الخط العربي على ويندوز ولينكس."""
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
ROOT = Path(__file__).resolve().parent
FONT_DIRS = [Path(os.environ.get('FONT_DIR', '') or ROOT / 'fonts'), ROOT / 'fonts', Path('C:/Windows/Fonts'), Path('/usr/share/fonts/truetype/noto'), Path('/usr/share/fonts/truetype/dejavu')]
FONT_FILES = {
    'title': ['NotoKufiArabic-ExtraBold.ttf', 'NotoKufiArabic-Bold.ttf', 'tahomabd.ttf', 'arialbd.ttf', 'NotoSansArabic-Bold.ttf'],
    'body': ['NotoNaskhArabic-Regular.ttf', 'NotoSansArabic-Regular.ttf', 'tahoma.ttf', 'arial.ttf'],
    'bodybold': ['NotoNaskhArabic-Bold.ttf', 'NotoSansArabic-Bold.ttf', 'tahomabd.ttf', 'arialbd.ttf'],
    'small': ['NotoNaskhArabic-Regular.ttf', 'NotoSansArabic-Regular.ttf', 'tahoma.ttf', 'arial.ttf'],
}
_FONT_CACHE = {}


def font_path(name):
    for folder in FONT_DIRS:
        if not folder or not Path(folder).is_dir():
            continue
        for filename in FONT_FILES.get(name, FONT_FILES['body']):
            candidate = Path(folder) / filename
            if candidate.is_file():
                return str(candidate)
    raise RuntimeError('لم أجد خط عربي. ضع ملفات NotoNaskhArabic وNotoKufiArabic داخل مجلد fonts بجانب render_card.py، أو عيّن FONT_DIR في .env. بحثت في: ' + ', '.join(str(x) for x in FONT_DIRS))


def font(name, size):
    key = (name, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(font_path(name), size)
    return _FONT_CACHE[key]


def wrap(draw, text, fnt, max_width):
    words = (text or '').split()
    lines, current = [], ''
    for word in words:
        trial = f'{current} {word}'.strip()
        if not current or measure(draw, trial, fnt) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def measure(draw, text, fnt):
    try:
        return draw.textbbox((0, 0), text, font=fnt, direction='rtl')[2]
    except (ValueError, KeyError):
        return draw.textbbox((0, 0), text, font=fnt)[2]


def draw_rtl(draw, text, fnt, xy, fill, anchor='ra'):
    try:
        draw.text(xy, text, font=fnt, fill=fill, anchor=anchor, direction='rtl', language='ar')
    except (ValueError, KeyError):
        draw.text(xy, text, font=fnt, fill=fill, anchor=anchor)



def _safe(value):
    """الخط العربي مش فيه أقواس إنجليزية ولا علامات تنصيص، وبيقلبها لو حطيناها، فبنشيلها."""
    s = str(value or '')
    for a in ('\u2014', '\u2013', '(', ')', '"', "'", '\u2018', '\u2019', '\u201c', '\u201d'):
        s = s.replace(a, '' if a in ('(', ')', '"', "'", '\u2018', '\u2019', '\u201c', '\u201d') else '-')
    return ' '.join(s.split())

def render_card(kind, text, explanation='', source='', output=None, title=None):
    text = _safe(text)
    explanation = _safe(explanation)
    source = _safe(source)
    colors = {
        'quran': ((9, 45, 39), (231, 202, 126), (250, 246, 227), 'آية وتفسير'),
        'hadith': ((25, 43, 68), (205, 168, 88), (247, 243, 226), 'حديث وشرح'),
        'qa': ((45, 35, 58), (224, 180, 104), (250, 245, 231), 'سؤال وجواب'),
    }
    bg, gold, cream, default_title = colors.get(kind, colors['qa'])
    image = Image.new('RGB', (W, H), bg)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W-28, H-28), radius=28, outline=gold, width=5)
    draw.rounded_rectangle((52, 52, W-52, H-52), radius=20, outline=(140, 160, 145), width=2)
    draw_rtl(draw, 'سبيل الرشاد', font('title', 52), (W//2, 125), gold, 'ma')
    draw_rtl(draw, title or default_title, font('bodybold', 38), (W//2, 195), (190, 215, 190), 'ma')
    draw.line((150, 245, W-150, 245), fill=gold, width=3)

    body_size = 42 if len(text or '') < 260 else 36 if len(text or '') < 440 else 30
    while body_size > 20:
        body_font = font('bodybold', body_size)
        lines = wrap(draw, text, body_font, 870)
        if 305 + len(lines) * (body_size + 20) <= (H - 330 if explanation else H - 160):
            break
        body_size -= 2
    body_font = font('bodybold', body_size)
    body_lines = wrap(draw, text, body_font, 870)
    body_height = len(body_lines) * (body_size + 20)

    ex_size = 0
    ex_lines = []
    ex_height = 0
    if explanation:
        ex_size = 32 if len(explanation) < 420 else 27 if len(explanation) < 700 else 23
        while ex_size >= 16:
            ex_font = font('body', ex_size)
            ex_lines = wrap(draw, explanation, ex_font, 870)
            if 305 + body_height + 135 + len(ex_lines) * (ex_size + 12) <= H - 140:
                break
            ex_size -= 2
        ex_size = max(16, ex_size)
        ex_font = font('body', ex_size)
        ex_lines = wrap(draw, explanation, ex_font, 870)
        ex_height = len(ex_lines) * (ex_size + 12)

    total = body_height + (135 + ex_height if explanation else 0)
    area_top, area_bottom = 305, H - 140
    y = area_top + max(0, (area_bottom - area_top - total) // 2)

    for line in body_lines:
        draw_rtl(draw, line, body_font, (W - 105, y), cream)
        y += body_size + 20
    y += 22
    if explanation:
        draw.line((150, y, W - 150, y), fill=(140, 170, 145), width=2)
        y += 58
        draw_rtl(draw, 'التفسير والشرح', font('bodybold', 34), (W - 105, y), gold)
        y += 55
        for line in ex_lines:
            draw_rtl(draw, line, ex_font, (W - 105, y), (232, 238, 224))
            y += ex_size + 12
    if source:
        draw_rtl(draw, source, font('small', 30), (W//2, H-95), (231, 202, 126), 'ma')
    output = Path(output or (ROOT / 'generated_card.png'))
    image.save(output, quality=95)
    return str(output)


if __name__ == '__main__':
    print(render_card('quran', 'نص تجريبي', 'شرح تجريبي', 'سبيل الرشاد'))
