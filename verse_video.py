# -*- coding: utf-8 -*-
"""فيديو آية: خلفية صورة حقيقية + نص الآية فوقها مع تعتيم للقراءة + تلاوة.

الفكرة: بنعمل إطار ثابت 1080x1920 بالبايثون (Pillow) من الصورة والنص، وبعدها ffmpeg
بيحوّل الإطار لفيديو بطول التلاوة + ثانية ونص ثبات في الآخر.
مفيش أي زخرفة ولا برواز: الصورة هي الخلفية، والنص فوقها على تعتيم.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from render_card import F, _safe, measure, rtl, wrap, arabic_num

W, H = 1080, 1920
FPS = 30
TAIL_SECONDS = 1.5
MIN_SECONDS = 6.0
MAX_SECONDS = 95.0
GOLD = (214, 183, 116)
IVORY = (243, 234, 216)
TEXT_W = 900
SCRIM_TOP = 0.30
SCRIM_BOTTOM = 0.92
SCRIM_MAX = 0.78


def ffmpeg_path():
    """مسار ffmpeg المستخدم فعليًا."""
    found = shutil.which('ffmpeg')
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise RuntimeError('ffmpeg مش موجود في PATH')


def _cover(image_path):
    """يقص الصورة لتغطية 1080x1920 بدون تشويه."""
    src = Image.open(image_path).convert('RGB')
    scale = max(W / src.width, H / src.height)
    size = (max(W, int(src.width * scale + 0.5)), max(H, int(src.height * scale + 0.5)))
    resized = src.resize(size, Image.LANCZOS)
    left = (resized.width - W) // 2
    top = (resized.height - H) // 2
    return resized.crop((left, top, left + W, top + H))


def _scrim(frame):
    """تعتيم متدرّج من فوق لتحت عشان النص يبان على أي صورة."""
    layer = Image.new('L', (1, H))
    pixels = []
    for y in range(H):
        ratio = y / (H - 1)
        if ratio < SCRIM_TOP:
            value = 0
        elif ratio > SCRIM_BOTTOM:
            value = int(255 * SCRIM_MAX)
        else:
            span = (ratio - SCRIM_TOP) / (SCRIM_BOTTOM - SCRIM_TOP)
            value = int(255 * SCRIM_MAX * span)
        pixels.append(value)
    layer.putdata(pixels)
    mask = layer.resize((W, H))
    dark = Image.new('RGB', (W, H), (4, 10, 22))
    return Image.composite(dark, frame, mask.point(lambda v: v))


def _fit_lines(draw, text, sizes=(58, 54, 50, 46, 42, 38, 34, 30, 27)):
    """أكبر مقاس يدخل النص في المساحة المتاحة، من غير كلمة يتيمة آخر سطر."""
    fallback = None
    for size in sizes:
        font = F('bold', size)
        lines = wrap(draw, text, font, TEXT_W)
        step = int(size * 1.85)
        if len(lines) * step <= 1120:
            if fallback is None:
                fallback = (font, lines, step, size)
            if len(lines) == 1 or measure(draw, lines[-1], font) >= 0.45 * TEXT_W:
                return font, lines, step, size
    if fallback is not None:
        return fallback
    font = F('bold', sizes[-1])
    return font, wrap(draw, text, font, TEXT_W), int(sizes[-1] * 1.85), sizes[-1]


def strip_ayah_number(text):
    """يشيل رقم الآية اللي جاي في آخر النص القرآني (٢٥٥ مثلًا)."""
    import re
    return re.sub(r'[\u0660-\u0669\u06f0-\u06f9]+\s*$', '', text).strip()


BACKGROUND_DIR = Path(__file__).resolve().parent / 'assets' / 'backgrounds'


def pick_background(ref=''):
    """خلفية الفيديو: صور المستخدم في assets/backgrounds، وإلا تدرّج غامق مؤقت.

    الاختيار ثابت لكل آية (نفس الآية تاخد نفس الصورة كل مرة).
    """
    if BACKGROUND_DIR.is_dir():
        images = sorted(q for q in BACKGROUND_DIR.iterdir()
                        if q.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp'))
        if images:
            seed = sum(ord(c) for c in str(ref))
            return str(images[seed % len(images)])
    out = Path(tempfile.gettempdir()) / 'verse_placeholder_bg.png'
    if not out.exists():
        image = Image.new('RGB', (W, H))
        brush = ImageDraw.Draw(image)
        for y in range(H):
            ratio = y / (H - 1)
            brush.line([(0, y), (W, y)], fill=(int(8 + 14 * ratio), int(18 + 26 * ratio), int(34 + 34 * ratio)))
        image.save(out)
    return str(out)


def build_frame(background, verse_text, caption, output, glossary=None):
    """إطار ثابت 1080x1920: خلفية + تعتيم + نص الآية + معاني الكلمات + سطر السورة."""
    frame = _scrim(_cover(background))
    draw = ImageDraw.Draw(frame)
    text = strip_ayah_number(_safe(verse_text))
    font, lines, step, size = _fit_lines(draw, text)
    gl_lines = []
    gfont = F('body', 34)
    if glossary:
        for row in _safe(glossary).split('\n'):
            row = row.strip()
            if row:
                gl_lines.extend(wrap(draw, row, gfont, TEXT_W))
    total = len(lines) * step
    y = (H - total) // 2 - (120 if gl_lines else 40)
    for line in lines:
        rtl(draw, line, font, (W // 2, y), IVORY, 'ma')
        y += step
    if gl_lines:
        y += 30
        for line in gl_lines:
            rtl(draw, line, gfont, (W // 2, y), IVORY, 'ma')
            y += 52
    if caption:
        rtl(draw, _safe(caption), F('body', 34), (W // 2, y + 30), GOLD, 'ma')
    frame.save(output, quality=95)
    return {'font_size': size, 'lines': len(lines), 'glossary_lines': len(gl_lines)}


def build_video(background, verse_text, caption, audio_path, output, frame_path=None, glossary=None):
    """الفيديو النهائي: 1080x1920، 30fps، H.264 + AAC، طوله طول التلاوة + ثبات."""
    ffmpeg = ffmpeg_path()
    frame_path = frame_path or str(Path(tempfile.gettempdir()) / 'verse_frame.png')
    meta = build_frame(background, verse_text, caption, frame_path, glossary=glossary)
    probe = subprocess.run([ffmpeg.replace('ffmpeg', 'ffprobe'), '-v', 'error', '-show_entries',
                            'format=duration', '-of', 'csv=p=0', str(audio_path)],
                           capture_output=True, text=True, timeout=60)
    try:
        audio_len = float((probe.stdout or '0').strip() or 0)
    except ValueError:
        audio_len = 0.0
    duration = min(MAX_SECONDS, max(MIN_SECONDS, audio_len + TAIL_SECONDS)) if audio_len else MIN_SECONDS
    command = [
        ffmpeg, '-y', '-loop', '1', '-i', frame_path, '-i', str(audio_path),
        '-t', f'{duration:.2f}',
        '-vf', f'fps={FPS},scale={W}:{H},format=yuv420p',
        '-af', 'apad=pad_dur=2',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
        '-c:a', 'aac', '-b:a', '128k', '-ar', '44100',
        '-movflags', '+faststart', '-shortest', str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-800:])
    meta.update({'duration': round(duration, 2), 'audio_seconds': round(audio_len, 2),
                 'ffmpeg': ffmpeg, 'size': [W, H], 'fps': FPS})
    return meta

# ---------------------------------------------------------------- التلاوة

RECITER = 'Alafasy'          # مشاري راشد العفاسي
RECITATION_ID = 7            # رقم التلاوة في واجهة quran.com
AUDIO_CDN = 'https://verses.quran.com/'
EVERYAYAH = 'https://everyayah.com/data/Alafasy_128kbps/'


def verse_audio(ref, output, timeout=60):
    """ينزّل تلاوة الآية mp3 ويرجّع المسار.

    المصدر الأساسي: quran.com API v4 (recitations/7/by_ayah) والملف نفسه على
    verses.quran.com. البديل: everyayah.com بنمط SSSAAA.mp3.
    """
    import json
    import urllib.request

    surah, ayah = [int(x) for x in str(ref).split(':')]
    urls = []
    try:
        api = f'https://api.quran.com/api/v4/recitations/{RECITATION_ID}/by_ayah/{surah}:{ayah}'
        req = urllib.request.Request(api, headers={'User-Agent': 'SabilElrashadBot/1.0', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode('utf-8'))
        for item in data.get('audio_files') or []:
            path = (item.get('url') or '').lstrip('/')
            if path:
                urls.append(AUDIO_CDN + path)
    except Exception:
        pass
    urls.append(f'{EVERYAYAH}{surah:03d}{ayah:03d}.mp3')

    last_error = None
    for url in urls:
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'SabilElrashadBot/1.0'})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
            if len(payload) < 5000:
                raise RuntimeError('ملف الصوت صغير جدًا')
            Path(output).write_bytes(payload)
            return str(output)
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f'تعذر تنزيل تلاوة {ref}: {last_error}')
