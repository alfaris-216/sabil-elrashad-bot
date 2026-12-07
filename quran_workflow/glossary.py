"""معاني الكلمات — للفيديوهات فقط.

النطاق: البلوك اللي تحت الآية في الفيديو. الكروت زي ما هي: آية + تفسير السعدي، ومفيش عليها معاني ولا سطر مصدر.

القاعدة: الكارت داخل الفيديو بياخد أول ٣ مداخل على الأكثر بترتيب المصدر، وبحد أقصى ٣ سطور.
الكابشن بياخد المعاني كاملة + سطر المصدر.
مفيش قطع لمعنى، مفيش إعادة ترتيب، ومفيش تخطي مدخل عشان نوصل لواحد أقصر بعده.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'content', 'quran_meanings.json')

MAX_ENTRIES = 3
MAX_LINES = 3
CHARS_PER_LINE = 45
SOURCE_LINE = 'المعاني من السراج في بيان غريب القرآن'

_cache = None


def _data():
    global _cache
    if _cache is None:
        try:
            with open(DATA, encoding='utf-8') as handle:
                _cache = json.load(handle)
        except FileNotFoundError:
            _cache = {'verses': {}}
    return _cache


def has(ref):
    """هل الآية عندها معاني من مصدر؟"""
    return bool(_data().get('verses', {}).get(str(ref)))


def entries(ref):
    """كل المداخل بترتيب المصدر."""
    return list(_data().get('verses', {}).get(str(ref)) or [])


def _lines(meaning):
    return max(1, -(-len(meaning) // CHARS_PER_LINE))


def card_entries(ref, max_entries=MAX_ENTRIES, max_lines=MAX_LINES):
    """المداخل اللي بتدخل تحت الآية في الفيديو: بترتيب المصدر لحد ما الحد يخلص."""
    out = []
    used = 0
    for row in entries(ref):
        if len(out) >= max_entries:
            break
        need = _lines(row['meaning'])
        if used + need > max_lines:
            break
        out.append(row)
        used += need
    return out


def card_text(ref):
    """النص اللي بيتحط تحت الآية في الفيديو."""
    return '\n'.join('{}: {}'.format(row['word'], row['meaning']) for row in card_entries(ref))


def caption_text(ref):
    """كابشن الفيديو: كل المعاني كاملة + سطر المصدر."""
    rows = entries(ref)
    if not rows:
        return ''
    body = '\n'.join('{}: {}'.format(row['word'], row['meaning']) for row in rows)
    return '{}\n\n{}'.format(body, source_line(ref))


def source_line(ref):
    """سطر المصدر: أسماء الكتب اللي جت منها معاني الآية، بالترتيب."""
    books = []
    for row in entries(ref):
        name = row.get('book') or SOURCE_LINE
        if name not in books:
            books.append(name)
    return ('المعاني من ' + ' و'.join(books)) if books else SOURCE_LINE


def overflow(ref):
    """هل في معاني مش داخلة تحت الآية (يعني لازم تروح الكابشن)؟"""
    return len(card_entries(ref)) < len(entries(ref))
