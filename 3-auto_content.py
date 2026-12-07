# -*- coding: utf-8 -*-
"""توليد محتوى جديد تلقائيًا (قرآن / حديث / سؤال وجواب).

القرآن والحديث من مصدر جاهز ومرتّب (content_source + content_plan)، والموديل بيكتب
الشرح بس. الفتوى بيولّدها الموديل على شكل طقم: سؤال، جواب، دليل — كل واحد كارت،
والطقم بيتنشر مرة واحدة كسحب.
"""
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

HADITH_SYSTEM = """أنت تشرح حديثًا نبويًا لمنشور دعوي على صفحات التواصل.
الحديث سيُعرض على الكارت بنصه كاملًا، ومطلوب منك الشرح فقط.
القواعد:
1) لا تغيّر لفظ الحديث ولا تعِد كتابته ولا تختصره.
2) اشرح المعنى في ثلاثة إلى خمسة أسطر بعربية فصحى سهلة.
3) اذكر الفائدة العملية من الحديث في آخر سطر.
4) بلا فتوى شخصية وبلا خلاف فقهي.
أعد JSON فقط بالمفتاح explanation."""

QA_SYSTEM = """أنت تصوغ سؤالًا وجوابًا شرعيًا لمنشور على صفحات التواصل، على شكل كروت تُسحب.
القواعد:
1) السؤال قصير وواضح، من الأسئلة الشائعة التي يسألها الناس فعلًا.
2) الجواب في ثلاثة إلى خمسة أسطر، بعربية فصحى سهلة، من قول جمهور أهل العلم.
3) الدليل سطر أو سطران: نص آية أو حديث أو تخريج مختصر. لو مفيش دليل صريح، اتركه فارغًا.
4) لا تفتِ في مسألة خلافية بغير قول الجمهور، ولا تذكر أسماء معاصرة.
5) source هو المرجع الذي اعتمدت عليه بالعربية (مثل: «ابن باز، مجموع الفتاوى» أو «اللجنة الدائمة»).
أعد JSON فقط بالمفاتيح: question, answer, evidence, source."""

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


def ask(system, user, model=None, tokens=1500):
    """نداء واحد للموديل يرجّع dict من JSON."""
    messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]
    chosen = (model or os.environ.get('OPENAI_MODEL') or DEFAULT_MODEL).strip()
    last_error = None
    attempts = [(chosen, {}), (FALLBACK_MODEL, {'reasoning_effort': 'minimal'})]
    for used_model, extra in attempts:
        kwargs = dict(model=used_model, messages=messages, response_format={'type': 'json_object'}, max_completion_tokens=tokens)
        if used_model.startswith('gpt-5') and 'reasoning_effort' not in extra:
            extra = {'reasoning_effort': 'minimal'}
        kwargs.update(extra)
        try:
            resp = client().chat.completions.create(**kwargs)
            content = (resp.choices[0].message.content or '').strip()
            if not content:
                last_error = 'empty model response'
                continue
            return json.loads(content)
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f'توليد المحتوى فشل: {last_error}')


def _avoid_block(avoid):
    avoid = [str(x) for x in (avoid or []) if str(x).strip()]
    if not avoid:
        return ''
    return 'نصوص سابقة لا تكررها:\n' + '\n'.join('- ' + a[:140] for a in avoid[:25]) + '\n'


def hadith_explanation(text, model=None):
    """شرح الحديث — الموديل يكتب الشرح بس، والنص نفسه جاي من المصدر."""
    try:
        data = ask(HADITH_SYSTEM, 'الحديث:\n' + text + '\n\nاكتب الشرح الآن.', model=model, tokens=900)
        return str(data.get('explanation') or '').strip()
    except Exception:
        return ''


def qa_set(avoid=None, model=None):
    """طقم فتوى: سؤال ثم جواب ثم دليل — كروت تُسحب."""
    user = 'اكتب سؤالًا وجوابًا جديدًا.\n' + _avoid_block(avoid) + 'أعد المحتوى الآن.'
    data = ask(QA_SYSTEM, user, model=model, tokens=1200)
    question = str(data.get('question') or data.get('main_text') or '').strip()
    answer = str(data.get('answer') or data.get('explanation') or '').strip()
    if not question or not answer:
        raise RuntimeError('طقم الفتوى رجع ناقص')
    return {
        'kind': 'qa',
        'question': question,
        'answer': answer,
        'evidence': str(data.get('evidence') or '').strip(),
        'source': str(data.get('source') or '').strip(),
        'main_text': question,
        'explanation': answer,
    }


def generate(kind, avoid=None, model=None, items=None):
    """محتوى واحد جاهز للمعاينة. items = المحتوى المحفوظ، ومنه بنعرف وقفنا فين."""
    kind = kind if kind in KIND_LABEL else 'qa'
    if kind == 'quran' and content_source is not None:
        try:
            return content_source.quran_next(items)
        except Exception:
            pass  # لو المصدر وقع، نولّد بالموديل
    if kind == 'hadith' and content_source is not None:
        try:
            item = content_source.hadith_next(items)
            item['explanation'] = hadith_explanation(item.get('main_text'), model=model)
            return item
        except Exception:
            pass
    avoid = [str(x) for x in (avoid or []) if str(x).strip()]
    user = f'القسم المطلوب: {KIND_LABEL[kind]}.\n' + _avoid_block(avoid) + 'أعد المحتوى الآن.'
    data = ask(SYSTEM, user, model=model)
    main_text = str(data.get('main_text') or '').strip()
    if not main_text:
        raise RuntimeError('main_text فارغ')
    return {
        'kind': kind,
        'main_text': main_text,
        'explanation': str(data.get('explanation') or '').strip(),
        'source': str(data.get('source') or '').strip(),
    }
