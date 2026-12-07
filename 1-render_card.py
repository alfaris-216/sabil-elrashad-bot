# -*- coding: utf-8 -*-
"""كارت «سبيل الرشاد» — كحلي وذهبي، 1080x1350.

تصميم ثابت الهوية:
  شارة المحراب والمصحف أعلى الكارت (ذهبي على كحلي الكارت)
  لوحة الآية بإطار ذهبي ورقم الآية داخل ﴿ ﴾
  اسم السورة خارج اللوحة، عنوان «تفسير السعدي» وخط فاصل
  نص التفسير كاملًا، ثم سطر المصدر في التذييل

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

GOLD = (214, 183, 116)
GOLD_SOFT = (176, 152, 96)
BG = (11, 31, 58)
PANEL = (18, 41, 74)
AYAH_INK = (255, 255, 255)
TAFSIR_INK = (243, 234, 216)
MUTED = (150, 160, 180)
HAIRLINE = (70, 96, 140)

AYAH_MAX, AYAH_MIN = 50, 44
TAFSIR_MAX, TAFSIR_MIN = 31, 28
ORDINALS = ('الأول', 'الثاني', 'الثالث', 'الرابع')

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


_BRACKETS = ('\u007b', '\u007d', '\u005b', '\u005d', '\ufd3e', '\ufd3f', '\u06de', '\u00ab', '\u00bb')


def _strip(text):
    """يشيل أقواس التفسير وعلامات التنصيص: «» [] {} ﴿﴾ والزخرفة."""
    s = str(text or '')
    for ch in _BRACKETS:
        s = s.replace(ch, ' ')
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


# ---------------------------------------------------------------- layout

FRAME_TOP = 30
EMBLEM_TOP = 50
EMBLEM_SIZE = 300
PANEL_W = 900
PANEL_PAD_V = 40
PANEL_PAD_H = 50
TEXT_R = 990
TEXT_L = 90
FOOTER_Y = 1268
TAFSIR_BOTTOM = 1246


def _layout(d, ayah_lines, mark, tafsir, a_size, t_size, emblem=True):
    lh_a = int(a_size * 1.72)
    panel_top = EMBLEM_TOP + EMBLEM_SIZE + 30 if emblem else 130
    panel_h = len(ayah_lines) * lh_a + 2 * PANEL_PAD_V
    panel_bot = panel_top + panel_h
    head_top = panel_bot + 40
    rule_y = head_top + 56
    tafsir_top = rule_y + 24
    step = int(t_size * 1.78)
    ft = F('body', t_size)
    lines = wrap(d, tafsir, ft, TEXT_R - TEXT_L)
    need = len(lines) * step
    return dict(panel_top=panel_top, panel_h=panel_h, panel_bot=panel_bot, head_top=head_top,
                rule_y=rule_y, tafsir_top=tafsir_top, step=step, lines=lines,
                fits=need <= (TAFSIR_BOTTOM - tafsir_top), a_size=a_size, t_size=t_size)


def fit(d, ayah, mark, tafsir, emblem=True):
    """أكبر توليفة تدخل الكارت، أو None لو احتاج تقسيمًا."""
    best = None
    for a_size in range(AYAH_MAX, AYAH_MIN - 1, -2):
        fa = F('bold', a_size)
        lines = wrap(d, (ayah + ' ' + mark).strip(), fa, PANEL_W - 2 * PANEL_PAD_H)
        for t_size in range(TAFSIR_MAX, TAFSIR_MIN - 1, -1):
            lay = _layout(d, lines, mark, tafsir, a_size, t_size, emblem)
            if lay['fits']:
                return lay
            if best is None:
                best = lay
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


def paginate(d, ayah, mark, tafsir, emblem=True):
    lay = fit(d, ayah, mark, tafsir, emblem)
    if lay:
        return [(tafsir, lay)]
    parts = [tafsir]
    while len(parts) < 4:
        grown = []
        for p in parts:
            grown.extend(_split_two(p) if len(p) > 120 else [p])
        parts = grown
        pages = []
        ok = True
        for p in parts:
            lay = fit(d, ayah, mark, p, emblem)
            if not lay:
                ok = False
                break
            pages.append((p, lay))
        if ok:
            return pages
    # آخر حل: أصغر مقاس، والنص كما هو
    lay = _layout(d, wrap(d, (ayah + ' ' + mark).strip(), F('bold', AYAH_MIN), PANEL_W - 2 * PANEL_PAD_H),
                  mark, parts[0], AYAH_MIN, TAFSIR_MIN, emblem)
    return [(p, lay) for p in parts]


# ---------------------------------------------------------------- render

def _draw_page(ayah, mark, text, lay, surah, source_line, out, part=None, parts=1, emblem=True):
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)

    d.rectangle((30, 30, W - 30, H - 30), outline=GOLD, width=2)
    d.rectangle((42, 42, W - 42, H - 42), outline=HAIRLINE, width=1)

    if emblem and EMBLEM.is_file():
        badge = Image.open(EMBLEM).convert('RGBA')
        badge.thumbnail((EMBLEM_SIZE, EMBLEM_SIZE), Image.LANCZOS)
        img.paste(badge, ((W - badge.width) // 2, EMBLEM_TOP), badge)

    # لوحة الآية
    box_x0 = (W - PANEL_W) // 2
    d.rounded_rectangle((box_x0, lay['panel_top'], box_x0 + PANEL_W, lay['panel_top'] + lay['panel_h']),
                        radius=16, fill=PANEL, outline=GOLD, width=2)
    fa = F('bold', lay['a_size'])
    lh_a = int(lay['a_size'] * 1.72)
    ty = lay['panel_top'] + PANEL_PAD_V + (lh_a - lay['a_size']) // 2
    for ln in wrap(d, (ayah + ' ' + mark).strip(), fa, PANEL_W - 2 * PANEL_PAD_H):
        rtl(d, ln, fa, (W // 2, ty), AYAH_INK, 'ma')
        ty += lh_a

    # عنوان التفسير + اسم السورة
    rtl(d, 'تفسير السعدي', F('title', 40), (TEXT_R, lay['head_top']), GOLD, 'ra')
    left_label = f'الجزء {ORDINALS[part]}' if parts > 1 and part is not None else f'سورة {surah}'
    rtl(d, left_label, F('body', 26), (TEXT_L, lay['head_top'] + 16), MUTED, 'la')
    d.line((TEXT_L, lay['rule_y'], TEXT_R, lay['rule_y']), fill=HAIRLINE, width=1)

    ft = F('body', lay['t_size'])
    ty = lay['tafsir_top']
    for ln in lay['lines']:
        rtl(d, ln, ft, (TEXT_R, ty), TAFSIR_INK, 'ra')
        ty += lay['step']

    rtl(d, source_line, F('body', 26), (W // 2, FOOTER_Y), MUTED, 'ma')
    img.save(out, quality=95)
    return str(out)


def render_card_pages(kind, text, explanation='', source='', output=None, title=None, ayah_no=None):
    """يرسم الكارت (أو كروت) ويرجّع قائمة المسارات."""
    ayah = _strip(_safe(text))
    tafsir = _strip(_safe(explanation))
    surah = _strip(_safe(source)) or 'فاطر'
    if ayah_no is not None:
        ayah = re.sub(r'\s*[\u0660-\u0669]+\s*$', '', ayah).strip()
        mark = '﴿' + arabic_num(ayah_no) + '﴾'
    else:
        ayah, mark = split_ayah(ayah)
    if not tafsir:
        tafsir = ''

    probe = ImageDraw.Draw(Image.new('RGB', (W, H), BG))
    emblem = EMBLEM.is_file()
    pages = paginate(probe, ayah, mark, tafsir, emblem)

    stem = Path(output or (ROOT / 'generated_card.png'))
    out_paths = []
    for i, (chunk, lay) in enumerate(pages):
        path = stem if i == 0 else stem.with_name(f'{stem.stem}-{i + 1}{stem.suffix}')
        src = f'تفسير السعدي، سورة {surah}، الآية {mark.strip("﴿﴾")}'
        _draw_page(ayah, mark, chunk, lay, surah, src, path, part=i, parts=len(pages), emblem=emblem)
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
    ayah, tafsir = DEMO_AYAH, DEMO_TAFSIR
    ayah_file = Path('/tmp/sabil/ayah.txt')
    tafsir_file = Path('/tmp/sabil/tafsir.html')
    if len(sys.argv) > 3:
        ayah = Path(sys.argv[2]).read_text(encoding='utf-8')
        tafsir = Path(sys.argv[3]).read_text(encoding='utf-8')
    elif ayah_file.is_file() and tafsir_file.is_file():
        ayah = ayah_file.read_text(encoding='utf-8')
        body = re.sub(r'<[^>]+>', ' ', tafsir_file.read_text(encoding='utf-8'))
        body = re.sub(r'^\s*\{\s*[^{}]{0,500}\}\s*', '', body)
        tafsir = ' '.join(body.split())
    print(render_card_pages('quran', ayah, tafsir, 'فاطر', out, ayah_no=29))
