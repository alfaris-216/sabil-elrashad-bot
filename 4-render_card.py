# -*- coding: utf-8 -*-
"""كارت «سبيل الرشاد» — 1080x1350، لوحة كحلي ولوحة عاجي.

عناصر الهوية الثابتة:
  شارة المحراب والمصحف أعلى الكارت (ذهبي على كحلي)
  لوحة الآية بإطار ذهبي، رقم الآية داخل ﴿ ﴾، واسم السورة أسفل الآية داخل اللوحة
  عنوان «تفسير السعدي» وخط فاصل، ثم نص التفسير كاملًا
  تذييل «تفسير السعدي — الآية ٢٩» وسطر أيقونات المنصّات بالذهبي

التخطيط متكيّف: يبدأ بأكبر مقاس، وينزل بحجم الآية حتى 44 وحجم التفسير حتى 28.
إذا لم يدخل النص كاملًا حتى عند الحد الأدنى، يُقسَّم على كروت (الجزء الأول/الثاني)
بنص كامل غير مقتطع.
"""
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
EMBLEM = ASSETS / 'badge_navy.png'
ICON_SPRITE = ASSETS / 'social_icons.png'

GOLD = (214, 183, 116)
GOLD_SOFT = (176, 152, 96)
NAVY = (11, 31, 58)
IVORY = (243, 234, 216)

PALETTES = {
    'navy': dict(bg=NAVY, panel=(18, 41, 74), ayah=(255, 255, 255), tafsir=(243, 234, 216),
                 accent=GOLD, surah=(203, 176, 120), muted=(150, 160, 180), frame=GOLD,
                 inner=(70, 96, 140), icons=GOLD),
    'ivory': dict(bg=IVORY, panel=NAVY, ayah=GOLD, tafsir=NAVY,
                  accent=NAVY, surah=GOLD_SOFT, muted=(120, 110, 96), frame=GOLD,
                  inner=(198, 182, 148), icons=(168, 137, 79)),
}

AYAH_MAX, AYAH_MIN = 50, 44
TAFSIR_MAX, TAFSIR_MIN = 31, 28
ORDINALS = ('الأول', 'الثاني', 'الثالث', 'الرابع')

# لكل قسم شكل لوحته وعنوانه. القرآن زي ما هو بالحرف؛ الحديث والفتوى بياخدوا مقاسات
# أوسع للنص لأن متن الحديث والسؤال أطول من آية واحدة.
PROFILES = {
    'quran': dict(heading='تفسير السعدي', a=(AYAH_MAX, AYAH_MIN), t=(TAFSIR_MAX, TAFSIR_MIN)),
    'hadith': dict(heading='شرح الحديث', a=(34, 24), t=(28, 24)),
    'qa': dict(heading='الجواب', a=(38, 26), t=(28, 24)),
}

EMBLEM_TOP = 44
EMBLEM_SIZE = 280
PANEL_W = 900
PANEL_PAD_V = 34
PANEL_PAD_H = 50
SURAH_SIZE = 24
SURAH_LINE = 34
TEXT_L, TEXT_R = 90, 990
TAFSIR_BOTTOM = 1180
FOOTER_Y = 1196
ICONS_CY = 1244
ICON_CELL = 48
ICON_GAP = 22
ICON_ORDER = ('facebook', 'instagram', 'tiktok', 'youtube', 'telegram')
ICON_SCALE = {'facebook': 1.0, 'instagram': 1.0, 'tiktok': 1.0, 'youtube': 0.86, 'telegram': 1.0}

FONT_DIRS = [Path(os.environ.get('FONT_DIR', '') or ROOT / 'fonts'), ROOT / 'fonts',
             Path('/usr/share/fonts/truetype/noto'), Path('C:/Windows/Fonts')]
FONT_FILES = {
    'title': ['Amiri-Bold.ttf', 'NotoNaskhArabic-Bold.ttf', 'NotoKufiArabic-ExtraBold.ttf', 'arialbd.ttf'],
    'bold': ['NotoNaskhArabic-Bold.ttf', 'NotoSansArabic-Bold.ttf', 'arialbd.ttf'],
    'body': ['NotoNaskhArabic-Regular.ttf', 'NotoSansArabic-Regular.ttf', 'arial.ttf'],
}
_CACHE = {}


def font_path(kind):
    for folder in FONT_DIRS:
        if not folder or not Path(folder).is_dir():
            continue
        for name in FONT_FILES[kind]:
            candidate = Path(folder) / name
            if candidate.is_file():
                return str(candidate)
    raise RuntimeError('لا يوجد خط عربي في: ' + ', '.join(str(x) for x in FONT_DIRS))


def F(kind, size):
    key = (kind, size)
    if key not in _CACHE:
        _CACHE[key] = ImageFont.truetype(font_path(kind), size)
    return _CACHE[key]


def _safe(value):
    """يشيل الأقواس وعلامات التنصيص والزخرفة، ويحوّل الشرطات الطويلة."""
    s = str(value or '')
    for ch in ('\u007b', '\u007d', '\u005b', '\u005d', '\ufd3e', '\ufd3f', '\u06de',
               '\u00ab', '\u00bb', '\u0028', '\u0029', '\u0022', '\u0027',
               '\u2018', '\u2019', '\u201c', '\u201d'):
        s = s.replace(ch, ' ')
    for ch in ('\u2014', '\u2013', '\u2212'):
        s = s.replace(ch, '-')
    return ' '.join(s.split())


def measure(d, text, f):
    try:
        return d.textlength(text, font=f, direction='rtl')
    except Exception:
        return d.textlength(text, font=f)


def wrap(d, text, f, maxw):
    words, lines, cur = text.split(), [], ''
    for w in words:
        trial = (cur + ' ' + w).strip()
        if not cur or measure(d, trial, f) <= maxw:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def rtl(d, text, f, xy, fill, anchor='ra'):
    try:
        d.text(xy, text, font=f, fill=fill, anchor=anchor, direction='rtl', language='ar')
    except Exception:
        d.text(xy, text, font=f, fill=fill, anchor=anchor)


def arabic_num(n):
    return str(n).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))


def split_ayah(text):
    """يفصل رقم الآية في آخر النص ويضعه داخل ﴿ ﴾."""
    text = text.strip()
    m = re.search(r'([\u0660-\u0669\u06f0-\u06f9]{1,3})\s*$', text)
    if m:
        return text[:m.start()].strip(), '﴿' + m.group(1) + '﴾'
    return text, ''


def draw_icons(img, cy=ICONS_CY, gap=ICON_GAP):
    """سطر أيقونات المنصّات بألوان العلامات الرسمية، موسّط ومسافاته متساوية."""
    if not ICON_SPRITE.is_file():
        return
    sprite = Image.open(ICON_SPRITE).convert('RGBA')
    cell = sprite.height
    tiles = [sprite.crop((i * cell, 0, (i + 1) * cell, cell)) for i in range(len(ICON_ORDER))]
    total = len(tiles) * cell + gap * (len(tiles) - 1)
    x = (W - total) // 2
    for tile in tiles:
        img.paste(tile, (x, int(round(cy - cell / 2))), tile)
        x += cell + gap


# ---------------------------------------------------------------- layout

def _panel_height(n_ayah, a_size, caption=True):
    return n_ayah * int(a_size * 1.72) + (SURAH_LINE if caption else 0) + 2 * PANEL_PAD_V


def _layout(d, ayah, mark, tafsir, a_size, t_size, emblem=True, caption=''):
    lh_a = int(a_size * 1.72)
    panel_top = EMBLEM_TOP + EMBLEM_SIZE + 24 if emblem else 120
    panel_h = _panel_height(len(wrap(d, (ayah + ' ' + mark).strip(), F('bold', a_size), PANEL_W - 2 * PANEL_PAD_H)), a_size, bool(caption))
    panel_bot = panel_top + panel_h
    head_top = panel_bot + 32
    rule_y = head_top + 50
    tafsir_top = rule_y + 20
    step = int(t_size * 1.76)
    lines = wrap(d, tafsir, F('body', t_size), TEXT_R - TEXT_L)
    need = len(lines) * step
    return dict(panel_top=panel_top, panel_h=panel_h, panel_bot=panel_bot, head_top=head_top,
                rule_y=rule_y, tafsir_top=tafsir_top, step=step, lines=lines,
                fits=need <= (TAFSIR_BOTTOM - tafsir_top), a_size=a_size, t_size=t_size, lh_a=lh_a)


def fit(d, ayah, mark, tafsir, emblem=True, caption='', a_range=(AYAH_MAX, AYAH_MIN),
        t_range=(TAFSIR_MAX, TAFSIR_MIN)):
    """أكبر توليفة تدخل الكارت، أو None لو احتاج تقسيمًا."""
    for t_size in range(t_range[0], t_range[1] - 1, -1):
        for a_size in range(a_range[0], a_range[1] - 1, -2):
            lay = _layout(d, ayah, mark, tafsir, a_size, t_size, emblem, caption)
            if lay['fits']:
                return lay
    return None


def _split_two(text):
    """يقسم النص عند نهاية جملة قريبة من المنتصف."""
    mid = len(text) // 2
    for sep in ('.', '،', '؛'):
        left = text.rfind(sep, 0, mid + 120)
        right = text.find(sep, mid - 120)
        cands = [p for p in (left, right) if 60 < p < len(text) - 60]
        if cands:
            pos = min(cands, key=lambda p: abs(p - mid)) + 1
            return text[:pos].strip(), text[pos:].strip()
    pos = text.rfind(' ', 0, mid)
    return text[:pos].strip(), text[pos:].strip()


def paginate(d, ayah, mark, tafsir, emblem=True, caption='', a_range=(AYAH_MAX, AYAH_MIN),
             t_range=(TAFSIR_MAX, TAFSIR_MIN)):
    lay = fit(d, ayah, mark, tafsir, emblem, caption, a_range, t_range)
    if lay:
        return [(tafsir if tafsir.strip() else ayah, lay)]
    if not tafsir.strip():
        # نص طويل في اللوحة نفسها (حديث أو سؤال): نقسّم اللوحة على كروت
        parts = [ayah]
        while len(parts) < 4:
            grown = []
            for p in parts:
                grown.extend(_split_two(p) if len(p) > 120 else [p])
            parts = grown
            pages = []
            for p in parts:
                lay = fit(d, p, mark, '', emblem, caption, a_range, t_range)
                if not lay:
                    break
                pages.append((p, lay))
            if len(pages) == len(parts):
                return [(t, lay) for t, lay in pages]
        lay = _layout(d, parts[0], mark, '', a_range[1], t_range[1], emblem, caption)
        return [(p, lay) for p in parts]
    parts = [tafsir]
    while len(parts) < 4:
        grown = []
        for p in parts:
            grown.extend(_split_two(p) if len(p) > 120 else [p])
        parts = grown
        pages = []
        for p in parts:
            lay = fit(d, ayah, mark, p, emblem, caption, a_range, t_range)
            if not lay:
                break
            pages.append((p, lay))
        if len(pages) == len(parts):
            return pages
    lay = _layout(d, ayah, mark, parts[0], a_range[1], t_range[1], emblem, caption)
    return [(p, lay) for p in parts]


# ---------------------------------------------------------------- render

def _draw_page(ayah, mark, text, lay, surah, out, pal='navy', part=None, parts=1, emblem=True,
               heading='تفسير السعدي'):
    p = PALETTES[pal]
    img = Image.new('RGB', (W, H), p['bg'])
    d = ImageDraw.Draw(img)

    d.rectangle((30, 30, W - 30, H - 30), outline=p['frame'], width=2)
    d.rectangle((42, 42, W - 42, H - 42), outline=p['inner'], width=1)

    if emblem and EMBLEM.is_file():
        badge = Image.open(EMBLEM).convert('RGBA')
        badge.thumbnail((EMBLEM_SIZE, EMBLEM_SIZE), Image.LANCZOS)
        img.paste(badge, ((W - badge.width) // 2, EMBLEM_TOP), badge)

    # لوحة الآية
    box_x0 = (W - PANEL_W) // 2
    d.rounded_rectangle((box_x0, lay['panel_top'], box_x0 + PANEL_W, lay['panel_top'] + lay['panel_h']),
                        radius=16, fill=p['panel'], outline=p['frame'], width=2)
    fa = F('bold', lay['a_size'])
    lh_a = lay['lh_a']
    ty = lay['panel_top'] + PANEL_PAD_V + (lh_a - lay['a_size']) // 2
    for ln in wrap(d, (ayah + ' ' + mark).strip(), fa, PANEL_W - 2 * PANEL_PAD_H):
        rtl(d, ln, fa, (W // 2, ty), p['ayah'], 'ma')
        ty += lh_a

    # اسم السورة داخل اللوحة تحت الآية، ورقم الجزء يسارًا عند التقسيم
    sur_y = lay['panel_top'] + lay['panel_h'] - PANEL_PAD_V - SURAH_LINE + 6
    if surah:
        rtl(d, surah, F('body', SURAH_SIZE), (box_x0 + PANEL_W - PANEL_PAD_H, sur_y), p['surah'], 'ra')
    if parts > 1 and part is not None:
        rtl(d, f'الجزء {ORDINALS[part]}', F('body', SURAH_SIZE),
            (box_x0 + PANEL_PAD_H, sur_y), p['surah'], 'la')

    # عنوان التفسير
    rtl(d, heading, F('title', 40), (TEXT_R, lay['head_top']), p['accent'], 'ra')
    d.line((TEXT_L, lay['rule_y'], TEXT_R, lay['rule_y']), fill=p['inner'], width=1)

    ft = F('body', lay['t_size'])
    ty = lay['tafsir_top']
    for ln in lay['lines']:
        rtl(d, ln, ft, (TEXT_R, ty), p['tafsir'], 'ra')
        ty += lay['step']

    draw_icons(img)

    img.save(out, quality=95)
    return str(out)


def render_card_pages(kind, text, explanation='', source='', output=None, title=None,
                      ayah_no=None, palette='navy'):
    """يرسم الكارت (أو كروت) ويرجّع قائمة المسارات."""
    prof = PROFILES.get(kind) or PROFILES['qa']
    heading = title or prof['heading']
    ayah = _safe(text)
    tafsir = _safe(explanation)
    caption = _safe(source)
    if kind == 'quran':
        found = re.search(r'\u0633\u0648\u0631\u0629\s+([^\s\u060c,]+)', caption)
        surah = found.group(1) if found else (caption or '\u0641\u0627\u0637\u0631')
        if ayah_no is not None:
            ayah = re.sub(r'\s*[\u0660-\u0669]+\s*$', '', ayah).strip()
            mark = '\ufd3f' + arabic_num(ayah_no) + '\ufd3e'
        else:
            ayah, mark = split_ayah(ayah)
        caption = surah if surah.startswith('\u0633\u0648\u0631\u0629') else ('\u0633\u0648\u0631\u0629 ' + surah)
    else:
        mark = ''

    probe = ImageDraw.Draw(Image.new('RGB', (W, H), PALETTES[palette]['bg']))
    emblem = EMBLEM.is_file()
    pages = paginate(probe, ayah, mark, tafsir, emblem, caption, prof['a'], prof['t'])

    stem = Path(output or (ROOT / 'generated_card.png'))
    out_paths = []
    for i, (chunk, lay) in enumerate(pages):
        path = stem if i == 0 else stem.with_name(f'{stem.stem}-{i + 1}{stem.suffix}')
        panel_text = ayah if tafsir.strip() else chunk
        _draw_page(panel_text, mark, chunk, lay, caption, path, palette, part=i, parts=len(pages),
                   emblem=emblem, heading=heading)
        out_paths.append(str(path))
    return out_paths


def render_card(kind, text, explanation='', source='', output=None, title=None):
    """واجهة البوت: يرجّع مسار الكارت الأول، ويكتب بقية الأجزاء بجانبه."""
    return render_card_pages(kind, text, explanation, source, output, title)[0]


DEMO_AYAH = ('إِنَّ ٱلَّذِينَ يَتۡلُونَ كِتَٰبَ ٱللَّهِ وَأَقَامُواْ ٱلصَّلَوٰةَ وَأَنفَقُواْ مِمَّا '
             'رَزَقۡنَٰهُمۡ سِرّٗا وَعَلَانِيَةٗ يَرۡجُونَ تِجَٰرَةٗ لَّن تَبُورَ ٢٩')
DEMO_TAFSIR = ('أي: يتبعونه في أوامره فيمتثلونها، وفي نواهيه فيتركونها، وفي أخباره فيصدقونها ويعتقدونها، '
               'ولا يقدمون عليه ما خالفه من الأقوال، ويتلون أيضا ألفاظه بدراسته ومعانيه بتتبعها واستخراجها.')


if __name__ == '__main__':
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'generated_card.png')
    pal = sys.argv[2] if len(sys.argv) > 2 else 'navy'
    ayah, tafsir = DEMO_AYAH, DEMO_TAFSIR
    ayah_file = Path('/tmp/sabil/ayah.txt')
    tafsir_file = Path('/tmp/sabil/tafsir.html')
    if len(sys.argv) > 4:
        ayah = Path(sys.argv[3]).read_text(encoding='utf-8')
        tafsir = Path(sys.argv[4]).read_text(encoding='utf-8')
    elif ayah_file.is_file() and tafsir_file.is_file():
        ayah = ayah_file.read_text(encoding='utf-8')
        body = re.sub(r'<[^>]+>', ' ', tafsir_file.read_text(encoding='utf-8'))
        body = re.sub(r'^\s*\{\s*[^{}]{0,500}\}\s*', '', body)
        tafsir = ' '.join(body.split())
    print(render_card_pages('quran', ayah, tafsir, 'فاطر', out, ayah_no=29, palette=pal))
