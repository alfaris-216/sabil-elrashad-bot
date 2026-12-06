"""توليد محتوى جديد تلقائيًا (قرآن / حديث / سؤال وجواب) بدون ما المستخدم يرفع حاجة."""
import json
import os

try:
    import content_source
except Exception:  # لو الملف مش موجود، نكمل بالموديل
    content_source = None

DEFAULT_MODEL = 'gpt-4.1-mini'
FALLBACK_MODEL = 'gpt-5-nano'

KIND_LABEL = {
    'quran': 'آية قرآنية مع تفسيرها',
    'hadith': 'حديث نبوي صحيح مع شرحه',
    'qa': 'سؤال وجواب شرعي',
}

SYSTEM = """أنت محرر محتوى إسلامي دقيق يصنع منشورًا واحدًا قصيرًا للنشر على صفحات التواصل.
التزم بهذه القواعد حرفيًا:
1) لا تؤلف نصًا قرآنيًا ولا حديثًا. انقل الآية أو الحديث كما هو من مصدر معروف.
2) في القرآن: اختر آية واضحة، واكتب التفسير من تفسير معتمد (تفسير السعدي أو ابن كثير أو الطبري)، واذكر في المصدر اسم التفسير واسم السورة ورقم الآية.
3) في الحديث: اختر حديثًا صحيحًا من صحيح البخاري أو صحيح مسلم، واذكر الصحابي الراوي والمصدر ورقم الحديث إن أمكن.
4) في سؤال وجواب: اكتب سؤالًا شرعيًا شائعًا وإجابة مختصرة موثقة، واذكر في المصدر المرجع الذي اعتمدت عليه.
5) الشرح من ثلاثة إلى ستة أسطر، بعربية فصحى سهلة، بلا مبالغة، وبلا فتوى شخصية في المسائل الخلافية.
6) لا تكرر أي نص موجود في قائمة «نصوص سابقة».
7) main_text هو النص المنقول نفسه فقط (الآية أو الحديث أو السؤال). explanation هو التفسير أو الشرح أو الإجابة.
8) اكتب حقل source بالعربية فقط، مثل: «رواه البخاري، حديث رقم 1» أو «تفسير السعدي، سورة البقرة: 5». لا تكتبه بالإنجليزية.
أعد JSON فقط بالمفاتيح: main_text, explanation, source, kind."""

_client = None


def client():
    global _client
    if _client is None:
        from openai import OpenAI
        key = (os.environ.get('OPENAI_API_KEY') or '').strip()
        if not key:
            raise RuntimeError('OPENAI_API_KEY غير موجود في .env — التوليد التلقائي يحتاجه.')
        base = (os.environ.get('OPENAI_API_BASE') or '').strip()
        _client = OpenAI(api_key=key, base_url=base) if base else OpenAI(api_key=key)
    return _client


def generate(kind, avoid=None, model=None):
    kind = kind if kind in KIND_LABEL else 'qa'
    avoid = [str(x) for x in (avoid or []) if str(x).strip()]
    if kind == 'quran' and content_source is not None:
        try:
            return content_source.quran(avoid=avoid)
        except Exception:
            pass  # لو المصدر وقع، نولّد بالموديل
    user = f'القسم المطلوب: {KIND_LABEL[kind]}.\n'
    if avoid:
        user += 'نصوص سابقة لا تكررها:\n' + '\n'.join('- ' + a[:140] for a in avoid[:25]) + '\n'
    user += 'أعد المحتوى الآن.'
    messages = [
        {'role': 'system', 'content': SYSTEM},
        {'role': 'user', 'content': user},
    ]
    chosen = (model or os.environ.get('OPENAI_MODEL') or DEFAULT_MODEL).strip()
    last_error = None
    attempts = [(chosen, {}), (FALLBACK_MODEL, {'reasoning_effort': 'minimal'})]
    for used_model, extra in attempts:
        kwargs = dict(model=used_model, messages=messages, response_format={'type': 'json_object'}, max_completion_tokens=1500)
        if used_model.startswith('gpt-5') and 'reasoning_effort' not in extra:
            extra = {'reasoning_effort': 'minimal'}
        kwargs.update(extra)
        try:
            resp = client().chat.completions.create(**kwargs)
            content = (resp.choices[0].message.content or '').strip()
            if not content:
                last_error = 'empty model response'
                continue
            data = json.loads(content)
            main_text = str(data.get('main_text') or '').strip()
            if not main_text:
                last_error = 'main_text فارغ'
                continue
            return {
                'kind': kind,
                'main_text': main_text,
                'explanation': str(data.get('explanation') or '').strip(),
                'source': str(data.get('source') or '').strip(),
            }
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f'توليد المحتوى فشل: {last_error}')
