import json, os, re, sys, threading, time, traceback, urllib.parse, urllib.request, urllib.error, uuid
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_env(path=None):
    """يقرأ .env الموجود بجانب البوت. الكود القديم كان بيعتمد على run_bot.ps1 بس،
    فأي تشغيل مباشر لبايثون كان بيموت بـ KeyError قبل ما يبدأ."""
    path = Path(path or (ROOT / '.env'))
    if not path.is_file():
        return False
    try:
        lines = path.read_text(encoding='utf-8-sig', errors='replace').splitlines()
    except OSError:
        return False
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'").strip()
        if key and key not in os.environ:
            os.environ[key] = value
    return True


load_env()

# إعدادات جاية من GitHub Secrets (نص .env كامل) بدل ما تتحط في الجهاز
_raw_config = (os.environ.get('BOT_CONFIG') or '').strip()
if _raw_config:
    for _line in _raw_config.replace('\\n', '\n').splitlines():
        _line = _line.strip()
        if not _line or _line.startswith('#') or '=' not in _line:
            continue
        _k, _v = _line.split('=', 1)
        _k = _k.strip()
        _v = _v.strip().strip('"').strip("'").strip()
        if _k and not os.environ.get(_k):
            os.environ[_k] = _v

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from quran_workflow.content_extract import extract
from quran_workflow.airtable_db import create_item, list_items, update_status
import content_plan
from quran_workflow.buffer_db import publish_media_item
from render_card import render_card, render_card_pages
import auto_content

STATE = ROOT / 'bot_state.json'
QUEUE = ROOT / 'manual_queue.json'
CONFIG = ROOT / 'schedule_config.json'
LOG = ROOT / 'bot.log'
PAGE_SIZE = 10
BASE = 'https://api.telegram.org/bot' + (os.environ.get('TELEGRAM_BOT_TOKEN') or '') + '/'


def admin_ids():
    raw = (os.environ.get('TELEGRAM_ADMIN_CHAT_ID') or '2021636669')
    ids = []
    for part in str(raw).replace('"', '').replace("'", '').split(','):
        part = part.strip()
        if part:
            try:
                ids.append(int(part))
            except ValueError:
                raise SystemExit(f'TELEGRAM_ADMIN_CHAT_ID غير صالح في .env: {part!r} — لازم يكون رقم زي 2021636669')
    return ids


ADMIN_CHAT_ID = admin_ids()[0]
ADMIN_IDS = set(admin_ids())


def log(*parts):
    text = ' '.join(str(p) for p in parts)
    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    print(text, flush=True)
    try:
        with LOG.open('a', encoding='utf-8') as f:
            f.write(f'[{stamp}] {text}\n')
    except OSError:
        pass


def cleanup_file(file_path):
    try:
        if file_path:
            Path(file_path).unlink(missing_ok=True)
    except Exception as exc:
        log('cleanup error:', repr(exc))


def read_json(path, default):
    try:
        if not path.exists():
            return default
        with path.open(encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError, TypeError) as exc:
        log('json read error:', path, repr(exc))
        return default


def write_json(path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, path)
    except OSError as exc:
        cleanup_file(tmp)
        log('json write error:', path, repr(exc))
        raise


def _api_request(method, data, files=None, timeout=60):
    if files:
        boundary = '----Sabil' + uuid.uuid4().hex
        body = []
        for key, value in data.items():
            body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
        for key, filename, payload, ctype in files:
            body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"; filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'.encode())
            body.append(payload)
            body.append(b'\r\n')
        body.append(f'--{boundary}--\r\n'.encode())
        req = urllib.request.Request(BASE + method, data=b''.join(body), method='POST', headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
    else:
        req = urllib.request.Request(BASE + method, data=urllib.parse.urlencode(data).encode(), method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def api(method, critical=False, **data):
    """أي خطأ من تليجرام كان بيتبلع ويرجع {'ok':False}، فاللوب يفضل يلف على الفاضي
    والرسايل تعلق من غير أي رسالة. بقى الخطأ المهم (زي getUpdates) بيرمي استثناء يتسجل."""
    try:
        result = _api_request(method, data)
        if not result.get('ok'):
            message = f"telegram {method} failed: {result.get('description')}"
            if critical:
                raise RuntimeError(message)
            log(message)
        return result
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors='replace')
        message = f'telegram HTTP error: {method} {exc.code} {body[-600:]}'
        if critical:
            raise RuntimeError(message)
        log(message)
        return {'ok': False, 'description': body}
    except urllib.error.URLError as exc:
        message = f'telegram network error: {method} {exc!r}'
        if critical:
            raise RuntimeError(message)
        log(message)
        return {'ok': False, 'description': str(exc)}
    except RuntimeError:
        raise
    except Exception as exc:
        message = f'telegram api error: {method} {exc!r}'
        if critical:
            raise RuntimeError(message)
        log(message)
        return {'ok': False, 'description': str(exc)}


def send(text, markup=None, chat_id=None):
    chat_id = chat_id or ADMIN_CHAT_ID
    text = text or ''
    for start in range(0, max(len(text), 1), 3800):
        chunk = text[start:start + 3800]
        data = {'chat_id': chat_id, 'text': chunk}
        if markup:
            data['reply_markup'] = json.dumps(markup, ensure_ascii=False)
        api('sendMessage', **data)


def send_photo(path, caption, markup=None):
    payload = Path(path).read_bytes()
    data = {'chat_id': str(ADMIN_CHAT_ID), 'caption': caption}
    if markup:
        data['reply_markup'] = json.dumps(markup, ensure_ascii=False)
    return _api_request('sendPhoto', data, files=[('photo', Path(path).name, payload, 'image/png')], timeout=120)


def send_video(path, caption, markup=None):
    """يبعت الفيديو للمعاينة بنفس أزرار الاعتماد بتاعة الكارت."""
    payload = Path(path).read_bytes()
    data = {'chat_id': str(ADMIN_CHAT_ID), 'caption': caption, 'supports_streaming': 'true'}
    if markup:
        data['reply_markup'] = json.dumps(markup, ensure_ascii=False)
    return _api_request('sendVideo', data, files=[('video', Path(path).name, payload, 'video/mp4')], timeout=300)


def home():
    return {'keyboard': [[{'text': '✨ محتوى جديد'}], [{'text': '⬆️ تحميل محتوى'}, {'text': '📤 نشر محتوى'}], [{'text': '⏰ المواعيد'}, {'text': '🗓 محتوى اليوم'}], [{'text': '📚 القاعدة'}, {'text': '⏳ للمراجعة'}]], 'resize_keyboard': True, 'is_persistent': True}


def inline_footer(back='home'):
    return [[{'text': '🔙 رجوع', 'callback_data': f'back|{back}'}, {'text': '❌ إلغاء', 'callback_data': 'cancel'}]]


def cancel(back='home'):
    return {'inline_keyboard': inline_footer(back)}


def sections(action):
    return {'inline_keyboard': [[{'text': '📖 قرآن', 'callback_data': f'{action}|quran'}, {'text': '📜 حديث', 'callback_data': f'{action}|hadith'}], [{'text': '❓ سؤال وجواب', 'callback_data': f'{action}|qa'}]] + inline_footer('home')}


def state():
    return read_json(STATE, {})


def save_state(s):
    write_json(STATE, s)


def kind_name(k):
    return {'quran': 'قرآن', 'hadith': 'حديث', 'qa': 'سؤال وجواب'}.get(k, k)


def next_slot(kind, items):
    cfg = read_json(CONFIG, {'slots': []})
    slots = cfg.get('slots') or [{'time': '09:00', 'kind': kind}]
    start = date.today() + timedelta(days=1)
    for n in range(366):
        d = (start + timedelta(days=n)).isoformat()
        for slot in slots:
            if slot.get('kind') in (kind, 'all') and not any(str(x.get('scheduled_date'))[:10] == d and x.get('publish_time') == slot.get('time') for x in items):
                return d, slot.get('time', '09:00')
    return start.isoformat(), slots[0].get('time', '09:00')


def save_item(item):
    items = list_items()
    kind = item.get('kind', 'qa')
    d, t = next_slot(kind, items)
    item = dict(item)
    item.update({'kind': kind, 'scheduled_date': item.get('scheduled_date') or d, 'publish_time': item.get('publish_time') or t, 'airtable_status': 'معتمد', 'id': item.get('id') or f'content-{int(time.time())}'})
    rid, _ = create_item(item)
    item['record_id'] = rid
    local = read_json(QUEUE, [])
    local.append(item)
    write_json(QUEUE, local)
    return item


def summary(x):
    return f"القسم: {kind_name(x.get('kind'))}\n\n{x.get('main_text','')}\n\nالشرح: {x.get('explanation') or 'غير موجود'}\n\nالمصدر: {x.get('source') or 'غير محدد'}\n\nالموعد التالي: {x.get('scheduled_date') or 'غير محدد'} — {x.get('publish_time') or ''}"


def split_qa(x):
    """يفصل الجواب عن الدليل (محفوظين في نفس حقل الشرح) عشان يبقوا كروت تُسحب."""
    answer = str(x.get('explanation') or '')
    evidence = ''
    if 'الدليل:' in answer:
        answer, evidence = answer.split('الدليل:', 1)
        evidence = 'الدليل:' + evidence
    return str(x.get('main_text') or ''), answer.strip(), evidence.strip()


def post_text(x):
    """نص المنشور على المنصات: للفتوى السؤال والجواب والدليل والمصدر."""
    if x.get('kind') != 'qa':
        return x.get('main_text') or ''
    question, answer, evidence = split_qa(x)
    parts = [question, answer, evidence, x.get('source') or '']
    return '\n\n'.join(p for p in parts if p)


def card_paths(x, stem):
    """كروت العنصر بالترتيب: كارت واحد للقرآن والحديث (أو أجزاء لو النص طال)،
    وللفتوى كارت سؤال وكارت جواب يُسحبان."""
    kind = x.get('kind', 'qa')
    stem = Path(str(stem))
    if kind != 'qa':
        return render_card_pages(kind, x.get('main_text', ''), x.get('explanation', ''), x.get('source', ''), stem)
    question, answer, evidence = split_qa(x)
    first = stem.with_name(stem.stem + '-1.png')
    second = stem.with_name(stem.stem + '-2.png')
    return [render_card('qa', question, 'الجواب في الكادر التالي', '', first, title='السؤال'),
            render_card('qa', answer, evidence, x.get('source', ''), second, title='الجواب')]


def verse_media(x, stem):
    """الآية الطويلة: فيديو بخلفية صورة ونص وتلاوة، وكادر ثابت للمعاينة والنشر."""
    import verse_video
    ref = content_plan.posted_ref(x.get('source')) or ''
    if not ref:
        raise RuntimeError('تعذر تحديد رقم الآية من سطر المصدر: ' + str(x.get('source')))
    caption = re.sub(r'^.*?،\s*(سورة\s)', r'\1', str(x.get('source') or '')).strip() or 'القرآن الكريم'
    stem = Path(str(stem))
    video_path = stem.with_name(stem.stem + '.mp4')
    frame_path = stem.with_name(stem.stem + '-frame.png')
    audio_path = stem.with_name(stem.stem + '-audio.mp3')
    try:
        glossary = x.get('explanation') if x.get('glossary_caption') else None
        verse_video.verse_audio(ref, audio_path)
        meta = verse_video.build_video(verse_video.pick_background(ref), x.get('main_text', ''), caption, audio_path, video_path, frame_path, glossary=glossary)
        log('video ready:', ref, meta.get('duration'), meta.get('size'))
    finally:
        cleanup_file(audio_path)
    return [frame_path], video_path


def media_for(x, stem):
    """ميديا العنصر: (مسارات الكادر، مسار الفيديو أو None).

    آية القرآن اللي طولها ٢٠٠ حرف أو أكتر تخرج فيديو من verse_video، وغيرها كارت.
    """
    if x.get('kind') == 'quran' and (x.get('format') or 'card') == 'video':
        return verse_media(x, stem)
    return card_paths(x, stem), None


def send_preview(x):
    stem = ROOT / f'preview_{int(time.time())}.png'
    paths, video = [], None
    try:
        try:
            paths, video = media_for(x, stem)
        except Exception as exc:
            log('render error:', repr(exc))
            send('تعذر رسم الكادر: ' + str(exc)[:300], cancel('upload'))
            return
        markup = {'inline_keyboard': [[{'text': '✅ اعتماد ونشر', 'callback_data': 'upload_save'}, {'text': '✏️ تعديل', 'callback_data': 'upload_edit'}, {'text': '⏭️ تخطي', 'callback_data': 'upload_skip'}]] + inline_footer('upload')}
        caption = 'معاينة الكادر الذي سيُنشر. راجع النص كاملًا قبل الحفظ.'
        if video:
            caption = 'معاينة الفيديو الذي سيُنشر. راجع النص والتلاوة قبل الحفظ.'
        if len(paths) > 1:
            caption = f'معاينة {len(paths)} كروت تُسحب بالترتيب. راجع النص كاملًا قبل الحفظ.'
        if x.get('glossary_caption'):
            caption = f"{x['glossary_caption']}\n\n{caption}"
        if video:
            try:
                send_video(video, caption, markup)
            except Exception as exc:
                log('send video error:', repr(exc))
                send('تعذر إرسال الفيديو: ' + str(exc)[:300] + '\n\nالنص:\n' + summary(x), markup)
            return
        for index, path in enumerate(paths):
            last = index == len(paths) - 1
            try:
                send_photo(path, caption if last else ' ', markup if last else None)
            except Exception as exc:
                log('send photo error:', repr(exc))
                send('تعذر إرسال المعاينة كصورة: ' + str(exc)[:300] + '\n\nالنص:\n' + summary(x), markup)
                break
    finally:
        for path in paths + ([video] if video else []):
            cleanup_file(path)


def publish_item_now(x, mode='shareNow', due_at=None):
    """ينشر العنصر على القنوات ويرجّع رسالة الحالة. بيستخدمه زر الاعتماد والنشر والنشر اليدوي."""
    output = ROOT / f'card_{x.get("record_id", int(time.time()))}.png'
    paths, video = [], None
    try:
        paths, video = media_for(x, output)
        post_item = dict(x)
        post_item['post_text'] = post_text(x)
        _, _, results, errors = publish_media_item(post_item, paths, mode=mode, due_at=due_at, video_path=video)
        if mode == 'customScheduled' and errors and not results:
            log('customScheduled failed, retrying addToQueue:', errors)
            _, _, results, errors = publish_media_item(x, paths, mode='addToQueue', video_path=video)
            send('ملاحظة: Buffer رفض الموعد المحدد، فاتحط في أول مكان فاضي في الطابور.', home())
        ok = [r['service'] for r in results if r.get('post')]
        if ok:
            update_status(x, 'تم النشر' if mode == 'shareNow' else 'مجدول')
        message = ('✅ تم الاعتماد والنشر: ' if mode == 'shareNow' else '⏰ تمت الجدولة: ') + (', '.join(ok) or 'لا شيء')
        if errors:
            message += '\n\n⚠️ فشل: ' + ', '.join(f"{e['service']} ({e['error'][:120]})" for e in errors)
        return message
    finally:
        for path in paths + ([video] if video else []):
            cleanup_file(path)
        cleanup_file(str(output).rsplit('.', 1)[0] + '_short.mp4')


def database_menu():
    return {'inline_keyboard': [[{'text': '📖 القرآن الكريم', 'callback_data': 'db|quran|all|0'}], [{'text': '📜 الأحاديث', 'callback_data': 'db|hadith|all|0'}], [{'text': '❓ سؤال وجواب', 'callback_data': 'db|qa|all|0'}], [{'text': '⏳ بانتظار المراجعة', 'callback_data': 'db|all|بانتظار المراجعة|0'}, {'text': '✅ المعتمد', 'callback_data': 'db|all|معتمد|0'}], [{'text': '🗓 المجدول', 'callback_data': 'db|all|مجدول|0'}, {'text': '🚀 تم النشر', 'callback_data': 'db|all|تم النشر|0'}]] + inline_footer('home')}


def send_contents(kind=None, status=None, page=0):
    items = list_items(kind if kind in ('quran', 'hadith', 'qa') else None)
    items = [x for x in items if not status or x.get('airtable_status') == status]
    total = len(items)
    start = page * PAGE_SIZE
    shown = items[start:start + PAGE_SIZE]
    if not shown:
        send('لا يوجد محتوى بهذا التصنيف.', database_menu())
        return
    text = '📚 ' + (kind_name(kind) if kind in ('quran', 'hadith', 'qa') else 'قاعدة المحتوى') + f' — صفحة {page+1}/{max(1,(total+PAGE_SIZE-1)//PAGE_SIZE)}\n\n' + '\n'.join(f'{start+i+1}. {kind_name(x.get("kind"))} — {(x.get("main_text") or "")[:180]}\nالحالة: {x.get("airtable_status") or "غير محددة"}' for i, x in enumerate(shown))
    rows = []
    if page > 0:
        rows.append([{'text': '◀️ السابق', 'callback_data': f'db|{kind or "all"}|{status or "all"}|{page-1}'}])
    if start + PAGE_SIZE < total:
        rows.append([{'text': '▶️ التالي', 'callback_data': f'db|{kind or "all"}|{status or "all"}|{page+1}'}])
    rows += inline_footer('database')
    send(text, {'inline_keyboard': rows})


def send_publish_items(kind, page=0):
    items = [x for x in list_items(kind) if x.get('airtable_status') not in ('تم النشر', 'published')]
    total = len(items)
    start = page * PAGE_SIZE
    shown = items[start:start + PAGE_SIZE]
    if not shown:
        send(f'لا يوجد محتوى معتمد في قسم {kind_name(kind)}.', home())
        return
    rows = [[{'text': f'{start+i+1}. {(x.get("main_text") or "")[:45]}', 'callback_data': f'pick|{kind}|{x.get("record_id")}'}] for i, x in enumerate(shown)]
    if page > 0:
        rows.append([{'text': '◀️ السابق', 'callback_data': f'pubpage|{kind}|{page-1}'}])
    if start + PAGE_SIZE < total:
        rows.append([{'text': '▶️ التالي', 'callback_data': f'pubpage|{kind}|{page+1}'}])
    rows += inline_footer('publish')
    send(f'اختر محتوى {kind_name(kind)} للنشر — صفحة {page+1}/{max(1,(total+PAGE_SIZE-1)//PAGE_SIZE)}:', {'inline_keyboard': rows})


def download_photo(m):
    photos = m.get('photo') or []
    if not photos:
        return None
    p = api('getFile', file_id=photos[-1]['file_id']).get('result', {}).get('file_path')
    if not p:
        raise RuntimeError('Telegram لم يعط مسار الصورة')
    with urllib.request.urlopen(f'https://api.telegram.org/file/bot{os.environ.get("TELEGRAM_BOT_TOKEN","")}/{p}', timeout=60) as r:
        return r.read()


def handle_upload(x):
    if not x.get('main_text'):
        send('لم أستطع استخراج نص واضح. أرسل النص أو صورة أوضح.', cancel('upload'))
        return
    if not x.get('explanation'):
        save_state({'step': 'upload_optional_explanation', 'pending': x})
        send('هل يوجد تفسير أو شرح؟ أرسله الآن، أو اضغط «بدون شرح» للانتقال إلى معاينة الصورة.', {'inline_keyboard': [[{'text': '✅ بدون شرح — معاينة', 'callback_data': 'upload_no_explanation'}]] + inline_footer('upload')})
        return
    save_state({'step': 'upload_confirm', 'pending': x})
    send_preview(x)


def parse_hhmm(text):
    match = re.match(r'^\s*(\d{1,2})\s*[:.\-]?\s*(\d{2})\s*$', text or '')
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return f'{hour:02d}:{minute:02d}'
    return None


def ask_slot_time(s):
    index = s.get('index', 0)
    send(f"أرسل وقت الموعاد {index+1} بصيغة 09:00 (ساعة:دقيقة، 24 ساعة).", cancel('home'))


def finish_schedule(s):
    slots = s.get('slots') or []
    write_json(CONFIG, {'slots': slots})
    save_state({})
    send('✅ تم حفظ المواعيد:\n' + '\n'.join(f'{x.get("time")} — {kind_name(x.get("kind"))}' for x in slots), home())


def process_message(m):
    incoming_chat = (m.get('chat') or {}).get('id')
    if incoming_chat not in ADMIN_IDS:
        log(f'ignored Telegram message from chat_id={incoming_chat}; expected configured admin chat')
        return
    text = (m.get('text') or '').strip()
    s = state()
    if text in ('/start', '/menu', 'القائمة'):
        save_state({})
        send('اختر العملية:', home())
        return
    if text == '✨ محتوى جديد':
        save_state({'step': 'auto_kind'})
        send('أولّد محتوى جديد في أي قسم؟', {'inline_keyboard': [[{'text': '📖 قرآن', 'callback_data': 'autogen|quran'}, {'text': '📜 حديث', 'callback_data': 'autogen|hadith'}], [{'text': '❓ سؤال وجواب', 'callback_data': 'autogen|qa'}]] + inline_footer('home')})
        return
    if text == '⬆️ تحميل محتوى':
        save_state({'step': 'upload_kind'})
        send('اختر القسم الذي سيُحفظ فيه المحتوى:', sections('upload'))
        return
    if text == '📤 نشر محتوى':
        save_state({'step': 'publish_kind'})
        send('اختر القسم الذي تريد النشر منه:', sections('publish'))
        return
    if text == '📚 القاعدة':
        send('اختر القسم أو حالة المحتوى:', database_menu())
        return
    if text == '⏳ للمراجعة':
        send_contents(status='بانتظار المراجعة')
        return
    if text == '🗓 محتوى اليوم':
        today = date.today().isoformat()
        items = [x for x in list_items() if str(x.get('scheduled_date'))[:10] == today]
        send('🗓 محتوى اليوم:\n\n' + ('\n'.join(f'{i+1}. {kind_name(x.get("kind"))} — {(x.get("main_text") or "")[:120]}' for i, x in enumerate(items)) if items else 'لا يوجد محتوى مجدول اليوم.'), home())
        return
    if text == '⏰ المواعيد':
        cfg = read_json(CONFIG, {'slots': [{'time': '09:00', 'kind': 'quran'}, {'time': '20:00', 'kind': 'hadith'}]})
        save_state({'step': 'schedule_count'})
        send('⏰ المواعيد الحالية:\n' + '\n'.join(f'{x.get("time")} — {kind_name(x.get("kind"))}' for x in cfg.get('slots', [])) + '\n\nأرسل عدد المواعيد الجديد (رقم من 1 إلى 10).', cancel('home'))
        return
    if text == '❌ إلغاء':
        save_state({})
        send('تم الإلغاء.', home())
        return
    if s.get('step') == 'schedule_count':
        if not text.isdigit() or not (1 <= int(text) <= 10):
            send('ابعت رقم من 1 إلى 10.', cancel('home'))
            return
        s = {'step': 'schedule_time', 'slots': [], 'count': int(text), 'index': 0}
        save_state(s)
        ask_slot_time(s)
        return
    if s.get('step') == 'schedule_time':
        parsed = parse_hhmm(text)
        if not parsed:
            send('الصيغة غلط. ابعت الوقت زي 09:00 أو 20:30.', cancel('home'))
            return
        s['time'] = parsed
        s['step'] = 'schedule_kind'
        save_state(s)
        send(f"وقت الموعاد {s.get('index',0)+1}: {parsed}\nاختر القسم:", {'inline_keyboard': [[{'text': '📖 قرآن', 'callback_data': 'slotkind|quran'}, {'text': '📜 حديث', 'callback_data': 'slotkind|hadith'}], [{'text': '❓ سؤال وجواب', 'callback_data': 'slotkind|qa'}]] + inline_footer('home')})
        return
    if s.get('step') == 'schedule_kind':
        send('اختر القسم من الأزرار فوق، أو اضغط إلغاء.', cancel('home'))
        return
    if s.get('step') == 'upload_optional_explanation':
        x = s.get('pending') or {}
        x['explanation'] = text
        save_state({'step': 'upload_confirm', 'pending': x})
        send_preview(x)
        return
    if m.get('photo') and s.get('step') == 'upload_content':
        try:
            handle_upload(extract(text=m.get('caption'), image_bytes=download_photo(m), expected_kind=s.get('kind')))
        except Exception as e:
            log('photo error', repr(e))
            send('تعذر قراءة الصورة الآن: ' + str(e)[:300] + '\n\nأرسل صورة أوضح أو النص كتابةً.', cancel('upload'))
        return
    if s.get('step') == 'upload_content':
        try:
            handle_upload(extract(text=text, expected_kind=s.get('kind')))
        except Exception as e:
            log('extract error', repr(e))
            send('حدث خطأ في قراءة المحتوى: ' + str(e)[:300] + '\n\nأرسله مرة أخرى.', cancel('upload'))
        return
    if s.get('step') == 'upload_explanation':
        x = s.get('pending') or {}
        x['explanation'] = text
        save_state({'step': 'upload_confirm', 'pending': x})
        send_preview(x)
        return
    if s.get('step'):
        send('مش فاهم الطلب ده في الخطوة الحالية. استخدم الأزرار أو اضغط إلغاء.', cancel('home'))


def process_callback(u):
    c = u.get('callback_query')
    if not c or (c.get('message', {}).get('chat', {}) or {}).get('id') not in ADMIN_IDS:
        return
    a = c.get('data', '')
    api('answerCallbackQuery', callback_query_id=c['id'])
    if a == 'cancel':
        save_state({})
        send('تم الإلغاء.', home())
        return
    if a.startswith('back|'):
        target = a.split('|', 1)[1]
        if target == 'upload':
            save_state({'step': 'upload_kind'})
            send('اختر القسم:', sections('upload'))
        elif target == 'publish':
            save_state({'step': 'publish_kind'})
            send('اختر القسم:', sections('publish'))
        elif target == 'database':
            send('اختر القسم أو الحالة:', database_menu())
        else:
            save_state({})
            send('القائمة الرئيسية:', home())
        return
    if a.startswith('autogen|'):
        kind = a.split('|')[1]
        send('⏳ بولّد محتوى ' + kind_name(kind) + '… ثانية واحدة.', home())
        threading.Thread(target=auto_generate_for, args=(kind,), daemon=True).start()
        return
    if a.startswith('upload|'):
        kind = a.split('|')[1]
        save_state({'step': 'upload_content', 'kind': kind})
        send(f'أرسل محتوى {kind_name(kind)} الآن نصًا أو صورة:', cancel('upload'))
        return
    if a.startswith('publish|'):
        send_publish_items(a.split('|')[1], 0)
        return
    if a.startswith('pubpage|'):
        _, kind, page = a.split('|')
        send_publish_items(kind, int(page))
        return
    if a.startswith('db|'):
        _, kind, status, page = a.split('|')
        send_contents(None if kind == 'all' else kind, None if status == 'all' else status, int(page))
        return
    if a.startswith('slotkind|'):
        kind = a.split('|')[1]
        s = state()
        if s.get('step') != 'schedule_kind':
            send('انتهت صلاحية الخطوة. ابدأ من «⏰ المواعيد».', home())
            return
        slots = s.get('slots') or []
        slots.append({'time': s.get('time'), 'kind': kind})
        s['slots'] = slots
        s['index'] = s.get('index', 0) + 1
        if s['index'] < s.get('count', 1):
            s['step'] = 'schedule_time'
            save_state(s)
            ask_slot_time(s)
        else:
            finish_schedule(s)
        return
    if a == 'upload_no_explanation':
        x = state().get('pending') or {}
        x['explanation'] = ''
        save_state({'step': 'upload_confirm', 'pending': x})
        send_preview(x)
        return
    if a == 'upload_save':
        x = state().get('pending') or {}
        try:
            save_item(x)
        except Exception as exc:
            log('airtable save error:', repr(exc))
            send('❌ لم يتم الحفظ في Airtable: ' + str(exc)[:300] + '\n\nالمحتوى لسه في الانتظار، جرّب «✅ اعتماد ونشر» تاني.', {'inline_keyboard': [[{'text': '✅ اعتماد ونشر', 'callback_data': 'upload_save'}, {'text': '❌ إلغاء', 'callback_data': 'cancel'}]]})
            return
        save_state({})
        try:
            message = publish_item_now(x)
        except Exception as exc:
            log('publish after approve error:', repr(exc))
            message = ('✅ اتحفظ في Airtable، لكن النشر مارجعش تأكيد: ' + str(exc)[:300]
                       + '\n\nتقدر تنشره من «📤 نشر محتوى».')
        send(message, home())
        return
    if a == 'upload_skip':
        pending = state().get('pending') or {}
        kind = pending.get('kind') if pending.get('kind') in ('quran', 'hadith', 'qa') else 'quran'
        save_state({})
        send('⏭️ تم التخطي، بجيب اللي بعده (' + kind_name(kind) + ').', home())
        auto_generate_for(kind)
        return
    if a == 'upload_edit':
        pending = state().get('pending') or {}
        save_state({'step': 'upload_content', 'kind': pending.get('kind', 'qa')})
        send('أرسل النسخة المعدلة:', cancel('upload'))
        return
    if a.startswith('pick|'):
        _, kind, rid = a.split('|', 2)
        x = next((x for x in list_items(kind) if x.get('record_id') == rid), None)
        if not x:
            send('تعذر العثور على المحتوى.', home())
            return
        save_state({'step': 'publish_confirm', 'pending': x})
        send('معاينة المحتوى:\n\n' + summary(x), {'inline_keyboard': [[{'text': '🚀 نشر الآن', 'callback_data': 'publish_now'}, {'text': '⏰ النشر في الموعد التالي', 'callback_data': 'publish_next'}]] + inline_footer('publish')})
        return
    if a in ('publish_now', 'publish_next'):
        x = state().get('pending') or {}
        mode = 'shareNow' if a == 'publish_now' else 'customScheduled'
        due_at = None
        if a == 'publish_next' and x.get('scheduled_date') and x.get('publish_time'):
            due_at = f'{str(x.get("scheduled_date"))[:10]}T{x.get("publish_time")}:00'
        try:
            message = publish_item_now(x, mode=mode, due_at=due_at)
            save_state({})
            send(message, home())
        except Exception as e:
            log('publish error', repr(e))
            send('❌ لم يتم النشر؛ Buffer لم يؤكد العملية:\n' + str(e)[:400], home())
        return


def doctor():
    log('--- بدء تشغيل بوت سبيل الرشاد ---')
    log('المجلد:', ROOT)
    log('.env:', 'موجود' if (ROOT / '.env').is_file() else 'مش موجود')
    for key in ('TELEGRAM_BOT_TOKEN', 'TELEGRAM_ADMIN_CHAT_ID', 'AIRTABLE_PAT', 'AIRTABLE_BASE_ID', 'BUFFER_API_KEY', 'OPENAI_API_KEY', 'CLOUDINARY_CLOUD_NAME'):
        value = os.environ.get(key) or ''
        log(f'  {key}:', 'موجود' if value else 'ناقص')
    log('ADMIN_CHAT_ID:', ADMIN_CHAT_ID)
    try:
        me = api('getMe', critical=True).get('result', {})
        log('البوت:', '@' + str(me.get('username')))
    except Exception as exc:
        log('getMe فشل:', exc)
    try:
        api('deleteWebhook', drop_pending_updates='false')
        log('تم التأكد إن مفيش ويب هوك قديم بيمنع getUpdates.')
    except Exception as exc:
        log('deleteWebhook فشل:', exc)


AUTO_DONE = ROOT / 'auto_done.json'
DEFAULT_SLOTS = [{'time': '09:00', 'kind': 'quran'}, {'time': '20:00', 'kind': 'hadith'}]


def auto_generate_for(kind):
    try:
        items = list_items(kind)
        avoid = [x.get('main_text') for x in items]
    except Exception:
        items, avoid = [], []
    try:
        item = content_plan.generate(kind, items=items, avoid=avoid)
        if kind == 'qa':
            answer = item.get('answer') or ''
            if item.get('evidence'):
                answer = answer + '\nالدليل: ' + item['evidence']
            item['explanation'] = answer
    except Exception as exc:
        log('auto generate error:', repr(exc))
        send('⚠️ تعذر توليد محتوى ' + kind_name(kind) + ':\n' + str(exc)[:300], home())
        return
    save_state({'step': 'upload_confirm', 'pending': item})
    send('✨ محتوى جديد (' + kind_name(kind) + ') — راجعه قبل الحفظ.', home())
    send_preview(item)


def auto_loop():
    log('المولّد التلقائي اشتغل.')
    while True:
        try:
            now = datetime.now()
            cfg = read_json(CONFIG, {'slots': DEFAULT_SLOTS})
            slots = cfg.get('slots') or DEFAULT_SLOTS
            done = read_json(AUTO_DONE, {})
            changed = False
            for slot in slots:
                t = str(slot.get('time') or '')
                kind = str(slot.get('kind') or '')
                if ':' not in t or kind not in ('quran', 'hadith', 'qa'):
                    continue
                key = now.date().isoformat() + '|' + t + '|' + kind
                if done.get(key):
                    continue
                hh, mm = t.split(':')[:2]
                try:
                    due = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
                except ValueError:
                    continue
                if now >= due and (now - due).total_seconds() < 3 * 3600:
                    done[key] = True
                    changed = True
                    auto_generate_for(kind)
            if changed:
                write_json(AUTO_DONE, done)
        except Exception:
            log('auto loop error:', traceback.format_exc())
        time.sleep(45)


def start_auto():
    try:
        threading.Thread(target=auto_loop, daemon=True).start()
    except Exception:
        log('auto loop start error:', traceback.format_exc())


def main():
    doctor()
    start_auto()
    offset = None
    failures = 0
    while True:
        try:
            params = {'timeout': 25, 'limit': 20, 'allowed_updates': json.dumps(['message', 'callback_query'])}
            if offset is not None:
                params['offset'] = offset
            updates = api('getUpdates', critical=True, **params).get('result', [])
            failures = 0
            for u in updates:
                offset = u['update_id'] + 1
                try:
                    if u.get('message'):
                        process_message(u['message'])
                    if u.get('callback_query'):
                        process_callback(u)
                except Exception:
                    log('handler error for update', u.get('update_id'))
                    log(traceback.format_exc())
        except Exception as exc:
            failures += 1
            log('polling error:', repr(exc))
            if '409' in str(exc) or 'webhook' in str(exc).lower():
                log('تلميح: فيه ويب هوك متسجل على البوت. شغّل deleteWebhook أو أعد تشغيل البوت بعد تحديث الكود.')
            if '401' in str(exc) or 'Unauthorized' in str(exc):
                log('تلميح: التوكن مرفوض. راجع TELEGRAM_BOT_TOKEN في .env.')
            time.sleep(min(30, 3 * failures))


if __name__ == '__main__':
    main()
