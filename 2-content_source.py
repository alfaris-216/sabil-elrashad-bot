"""جلب المحتوى من مصدر جاهز: نص الآية بخط مجمع الملك فهد (qpc_hafs) وتفسير السعدي من quran.com.

الترتيب بقى متسلسل: كل آية بتجيلها بعد اللي قبلها بالترتيب، وكل حديث بنفس ترتيبه
في سلسلته. الاختيار العشوائي القديم اتشال — الخطة في content_plan.py.
"""
import json
import re
import urllib.request

try:
    import content_plan
except Exception:  # لو الملف مش موجود، البوت يشتغل بالوضع القديم
    content_plan = None

QURAN_API = 'https://api.quran.com/api/v4'
TAFSIR_ID = 91  # تفسير السعدي

VERSES = [
    '2:152', '2:186', '2:216', '2:255', '2:286', '3:139', '3:159', '3:173', '3:200',
    '4:86', '6:17', '7:96', '8:46', '9:51', '9:105', '10:57', '11:88', '12:87', '13:11',
    '14:7', '15:49', '16:90', '16:97', '17:7', '17:80', '18:10', '20:114', '21:87',
    '23:1', '24:35', '25:63', '29:69', '31:17', '33:41', '33:56', '35:29', '39:53',
    '40:60', '41:30', '42:19', '48:29', '49:10', '49:12', '51:56', '55:13', '57:28',
    '59:22', '61:10', '64:11', '65:3', '67:2', '73:20', '76:8', '87:14', '91:9',
    '93:5', '94:5', '94:6', '95:4', '103:1', '103:2', '103:3', '107:1',
    '112:1', '112:2', '112:3', '112:4',
]

_chapters = {}


def _get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'SabilElrashadBot/1.0', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _strip_leading_quote(text):
    text = re.sub(r'^\s*\{\s*[^{}]{0,500}\}\s*', '', text or '')
    return text.replace('{', '').replace('}', '').replace('\u06de', '').strip()


def _clean(html):
    text = re.sub(r'<[^>]+>', ' ', html or '')
    for a, b in (('&quot;', '"'), ('&amp;', '&'), ('&lt;', '<'), ('&gt;', '>'), ('&nbsp;', ' '), ('&#39;', "'")):
        text = text.replace(a, b)
    return re.sub(r'\s+', ' ', text).strip()


def _shorten(text, limit=650):
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for mark in ('۔', '.', '!', '؟', ':', '، '):
        pos = cut.rfind(mark)
        if pos > limit * 0.55:
            return cut[:pos + 1].strip()
    return cut.rsplit(' ', 1)[0].strip() + '...'


def _chapter_name(number):
    global _chapters
    if not _chapters:
        try:
            data = _get(f'{QURAN_API}/chapters?language=ar')
            _chapters = {c['id']: c.get('name_arabic') or c.get('name_simple') for c in data.get('chapters', [])}
        except Exception:
            _chapters = {}
    return _chapters.get(int(number), '')


MAX_TAFSIR = 4000
MAX_TRIES = 6


def quran_at(surah, ayah):
    """آية محددة + تفسير السعدي كاملًا بدون اقتطاع (الكارت بيتقسم لو طال)."""
    key = f'{surah}:{ayah}'
    verse = _get(f'{QURAN_API}/verses/by_key/{key}?fields=text_qpc_hafs&language=ar').get('verse', {})
    text = (verse.get('text_qpc_hafs') or verse.get('text_uthmani') or '').strip()
    text = re.sub(r'\s*[\u0660-\u0669\u06f0-\u06f9]+\s*$', '', text).strip()
    if not text:
        raise RuntimeError(f'نص الآية {key} فاضي')
    tafsir = _get(f'{QURAN_API}/tafsirs/{TAFSIR_ID}/by_ayah/{key}').get('tafsir', {})
    explanation = _strip_leading_quote(_clean(tafsir.get('text')))
    if len(explanation) < 80:
        raise RuntimeError(f'تفسير الآية {key} قصير جدًا')
    if len(explanation) > MAX_TAFSIR:
        explanation = _shorten(explanation, MAX_TAFSIR)
    name = _chapter_name(surah)
    source = f'تفسير السعدي، سورة {name}، الآية {ayah}' if name else f'تفسير السعدي، الآية {key}'
    return {'kind': 'quran', 'main_text': text, 'explanation': explanation, 'source': source,
            'ref': key, 'surah': surah, 'ayah': ayah, 'surah_name': name}


def quran_next(items=None):
    """الآية اللي بعد آخر آية محفوظة في قاعدة المحتوى، بالترتيب من أول المصحف."""
    if content_plan is None:
        raise RuntimeError('content_plan.py مش موجود')
    start = content_plan.quran_next(items)['index']
    last_error = None
    for step in range(MAX_TRIES):
        position = content_plan.quran_at(start + step)
        try:
            return quran_at(position['surah'], position['ayah'])
        except Exception as exc:  # آية تفسيرها قصير أو الخدمة وقعت — نكمّل اللي بعدها
            last_error = exc
    raise RuntimeError(f'تعذر جلب آية من quran.com: {last_error}')


def quran(avoid=None):
    """متوافق مع الاستدعاء القديم: بقى متسلسل بدل عشوائي."""
    return quran_next(None)


def hadith_next(items=None):
    """الحديث اللي بعد آخر حديث محفوظ، بالترتيب داخل كل سلسلة (النووية ثم القدسية)."""
    if content_plan is None:
        raise RuntimeError('content_plan.py مش موجود')
    entry = content_plan.hadith_next(items)
    return {'kind': 'hadith', 'main_text': entry['text'], 'explanation': '', 'source': entry['source'],
            'series': entry['series'], 'number': entry['number'], 'takhrij': entry.get('takhrij', '')}
