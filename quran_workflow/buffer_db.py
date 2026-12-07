import base64
import json
import mimetypes
import os
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API = 'https://api.buffer.com'
CHANNELS = {
    'facebook': os.environ.get('BUFFER_FACEBOOK_CHANNEL_ID', '6aea2c28e29c69a1714ef322'),
    'tiktok': os.environ.get('BUFFER_TIKTOK_CHANNEL_ID', '6aea2c4fe29c69a1714ef847'),
    'youtube': os.environ.get('BUFFER_YOUTUBE_CHANNEL_ID', '6aea2715e29c69a1714e823d'),
}


# ---------- رفع الملفات للحصول على رابط عام ----------
# الكود القديم كان بينادي manus-upload-file، وهو أمر موجود في ساندبوكس مانوس بس
# ومش موجود على ويندوز. بقى الرفع بمكتبات بايثون القياسية، عبر مزوّد تختاره من .env.
# Buffer محتاج رابط HTTPS عام يقدر يقرأ منه الصورة والفيديو.

def _multipart(fields, files):
    boundary = '----Sabil' + uuid.uuid4().hex
    body = []
    for name, value in fields.items():
        body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for name, filename, data, ctype in files:
        body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'.encode())
        body.append(data)
        body.append(b'\r\n')
    body.append(f'--{boundary}--\r\n'.encode())
    return b''.join(body), f'multipart/form-data; boundary={boundary}'


def _post_multipart(url, fields, files, timeout=300):
    body, ctype = _multipart(fields, files)
    req = urllib.request.Request(url, data=body, method='POST', headers={'Content-Type': ctype, 'User-Agent': 'SabilElrashadBot/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode('utf-8', errors='replace')


def _upload_cloudinary(path):
    cloud = (os.environ.get('CLOUDINARY_CLOUD_NAME') or '').strip()
    preset = (os.environ.get('CLOUDINARY_UPLOAD_PRESET') or '').strip()
    if not cloud or not preset:
        raise RuntimeError('CLOUDINARY_CLOUD_NAME أو CLOUDINARY_UPLOAD_PRESET ناقص في .env')
    data = Path(path).read_bytes()
    ctype = mimetypes.guess_type(str(path))[0] or 'application/octet-stream'
    text = _post_multipart(f'https://api.cloudinary.com/v1_1/{cloud}/auto/upload', {'upload_preset': preset}, [('file', Path(path).name, data, ctype)])
    result = json.loads(text)
    url = result.get('secure_url') or result.get('url')
    if not url:
        raise RuntimeError(str(result)[:300])
    return url


def _upload_imgbb(path):
    key = (os.environ.get('IMGBB_API_KEY') or '').strip()
    if not key:
        raise RuntimeError('IMGBB_API_KEY غير موجود في .env')
    if str(path).lower().endswith('.mp4'):
        raise RuntimeError('imgbb للصور فقط، مش للفيديو')
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    body = urllib.parse.urlencode({'image': b64}).encode()
    req = urllib.request.Request(f'https://api.imgbb.com/1/upload?key={key}', data=body, method='POST')
    with urllib.request.urlopen(req, timeout=180) as response:
        result = json.loads(response.read().decode())
    url = (result.get('data') or {}).get('url')
    if not url:
        raise RuntimeError(str(result)[:300])
    return url



REPO = (os.environ.get('GITHUB_REPOSITORY') or 'alfaris-216/sabil-elrashad-bot').strip()
RAW_BASE = f'https://raw.githubusercontent.com/{REPO}/main/cards'
REPO_ROOT = Path(__file__).resolve().parent.parent
CARDS_DIR = REPO_ROOT / 'cards'


def _upload_repo(path):
    """ينشر الملف في مجلد cards/ جوه المستودع العام ويرجّع رابط raw مباشر.

    مفيش حساب ولا هوست خارجي: المستودع عام، وBuffer بيقرأ من raw.githubusercontent.com.
    اسم الملف بيفضل ثابت لنفس الكارت، فمفيش روابط قديمة.
    """
    src = Path(path)
    name = src.name
    cards = CARDS_DIR
    cards.mkdir(parents=True, exist_ok=True)
    dest = cards / name
    data = src.read_bytes()
    if not (dest.exists() and dest.read_bytes() == data):
        dest.write_bytes(data)
        env = dict(os.environ)
        env.setdefault('GIT_AUTHOR_NAME', 'sabil-bot')
        env.setdefault('GIT_AUTHOR_EMAIL', 'sabil-bot@users.noreply.github.com')
        env.setdefault('GIT_COMMITTER_NAME', env['GIT_AUTHOR_NAME'])
        env.setdefault('GIT_COMMITTER_EMAIL', env['GIT_AUTHOR_EMAIL'])
        rel = str(dest.relative_to(REPO_ROOT))
        for cmd in (['git', 'add', rel], ['git', 'commit', '-m', f'card: {name}']):
            r = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, env=env)
            if r.returncode != 0 and 'nothing to commit' not in (r.stdout + r.stderr):
                raise RuntimeError(f'{" ".join(cmd)}: {(r.stderr or r.stdout)[:300]}')
        for attempt in range(3):
            r = subprocess.run(['git', 'push', 'origin', 'HEAD:main'], cwd=str(REPO_ROOT), capture_output=True, text=True, env=env)
            if r.returncode == 0:
                break
            if attempt == 2:
                raise RuntimeError(f'git push: {(r.stderr or r.stdout)[:300]}')
            time.sleep(3)
    return f'{RAW_BASE}/{name}'


UPLOADERS = {'cloudinary': _upload_cloudinary, 'imgbb': _upload_imgbb, 'repo': _upload_repo}


def upload_public(path):
    preferred = (os.environ.get('UPLOAD_PROVIDER') or '').strip().lower()
    if not preferred:
        # من غير حساب Cloudinary، بننشر في cards/ جوه المستودع العام (مفيش حساب ولا هوست خارجي)
        preferred = 'cloudinary' if (os.environ.get('CLOUDINARY_CLOUD_NAME') or '').strip() else 'repo'
    order = [preferred] + [name for name in UPLOADERS if name != preferred]
    errors = []
    for name in order:
        uploader = UPLOADERS.get(name)
        if not uploader:
            continue
        try:
            url = uploader(path)
            print(f'upload ok via {name}: {url[:80]}', flush=True)
            return url
        except Exception as exc:
            errors.append(f'{name}: {exc}')
            print(f'upload failed via {name}: {exc}', flush=True)
    raise RuntimeError('تعذر رفع الملف للحصول على رابط عام. اضبط مزوّد الرفع في .env (CLOUDINARY_CLOUD_NAME وCLOUDINARY_UPLOAD_PRESET).\n' + '\n'.join(errors))


# ---------- Buffer ----------

def _graphql(query):
    token = os.environ.get('BUFFER_API_KEY', '')
    if not token:
        raise RuntimeError('BUFFER_API_KEY غير مضبوط')
    req = urllib.request.Request(API, data=json.dumps({'query': query}, ensure_ascii=False).encode(), method='POST', headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.loads(response.read().decode())
    if result.get('errors'):
        raise RuntimeError(result['errors'])
    return result.get('data', {}).get('createPost', {})


def _post_result(result, label):
    if result.get('message'):
        raise RuntimeError(result['message'])
    post = result.get('post')
    if not post or not post.get('id'):
        raise RuntimeError(f'Buffer لم يؤكد إنشاء {label}: {result}')
    return post


def create_image_post(service, text, image_url, mode='addToQueue', due_at=None):
    """image_url: رابط واحد، أو قائمة روابط لمنشور واحد بعدة صور (سحب)."""
    channel_id = CHANNELS[service]
    urls = list(image_url) if isinstance(image_url, (list, tuple)) else [image_url]
    assets = ', '.join('{image: {url: %s, metadata: {altText: "سبيل الرشاد"}}}' % json.dumps(u) for u in urls)
    fields = [f'channelId: "{channel_id}"', 'schedulingType: automatic', f'mode: {mode}', f'text: {json.dumps(text, ensure_ascii=False)}', f'assets: [{assets}]']
    if due_at:
        fields.append(f'dueAt: "{due_at}"')
    if service == 'facebook':
        fields.append('metadata: {facebook: {type: post}}')
    elif service == 'tiktok':
        fields.append('metadata: {tiktok: {title: "سبيل الرشاد"}}')
    query = 'mutation Publish { createPost(input: {' + ', '.join(fields) + '}) { ... on PostActionSuccess { post { id status dueAt } } ... on MutationError { message } } }'
    return _post_result(_graphql(query), 'المنشور')


def make_vertical_video(image_path):
    output = str(image_path).rsplit('.', 1)[0] + '_short.mp4'
    command = [
        'ffmpeg', '-y', '-loop', '1', '-i', str(image_path), '-t', '8',
        '-vf', 'scale=1080:1350:force_original_aspect_ratio=decrease,pad=1080:1920:0:285:color=0x0b1f3a,format=yuv420p',
        '-r', '30', '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', output,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        raise RuntimeError('ffmpeg مش موجود في PATH. ثبّته وأضف مجلده إلى PATH.')
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-800:])
    return output


def create_video_post(service, text, video_url, mode='addToQueue', due_at=None):
    channel_id = CHANNELS[service]
    fields = [f'channelId: "{channel_id}"', 'schedulingType: automatic', f'mode: {mode}', f'text: {json.dumps(text, ensure_ascii=False)}', f'assets: [{{video: {{url: {json.dumps(video_url)}}}}}]']
    if due_at:
        fields.append(f'dueAt: "{due_at}"')
    if service == 'facebook':
        fields.append('metadata: {facebook: {type: reel}}')
    elif service == 'tiktok':
        fields.append('metadata: {tiktok: {title: "سبيل الرشاد"}}')
    elif service == 'youtube':
        fields.append('metadata: {youtube: {title: "سبيل الرشاد | محتوى إسلامي", categoryId: "22", privacy: public, notifySubscribers: true, madeForKids: false}}')
    query = 'mutation PublishVideo { createPost(input: {' + ', '.join(fields) + '}) { ... on PostActionSuccess { post { id status dueAt } } ... on MutationError { message } } }'
    return _post_result(_graphql(query), f'فيديو {service}')


def publish_image_item(item, image_path, services, mode='addToQueue'):
    text = item.get('main_text') or ''
    image_url = upload_public(image_path)
    results = []
    for service in services:
        if service == 'youtube':
            results.append({'service': service, 'skipped': 'YouTube يحتاج فيديو Shorts وليس صورة'})
            continue
        results.append({'service': service, 'post': create_image_post(service, text, image_url, mode=mode)})
    return image_url, results


def publish_media_item(item, image_path, mode='addToQueue', due_at=None, video_path=None):
    """ينشر على الأربع قنوات. لو قناة فشلت الباقي يكمل، والأخطاء ترجع مع النتيجة.

    image_path: مسار واحد، أو قائمة مسارات (الفتوى: سؤال ثم جواب) فتبقى منشورًا واحدًا
    بعدة صور تُسحب. الفيديو (ريلز/تيك توك/شورتس) بيتعمل من الكارت الأول، إلا لو
    اتسلّم فيديو جاهز في video_path (آية بتلاوة) فبيتبعت هو نفسه.
    """
    paths = list(image_path) if isinstance(image_path, (list, tuple)) else [image_path]
    text = item.get('post_text') or item.get('main_text') or ''
    image_urls = [upload_public(p) for p in paths]
    image_url = image_urls[0]
    video_file = video_path or make_vertical_video(paths[0])
    video_url = upload_public(video_file)
    targets = [
        ('facebook post', lambda: create_image_post('facebook', text, image_urls, mode=mode, due_at=due_at)),
        ('facebook reel', lambda: create_video_post('facebook', text, video_url, mode=mode, due_at=due_at)),
        ('tiktok', lambda: create_video_post('tiktok', text, video_url, mode=mode, due_at=due_at)),
        ('youtube shorts', lambda: create_video_post('youtube', text, video_url, mode=mode, due_at=due_at)),
    ]
    results, errors = [], []
    for label, call in targets:
        try:
            results.append({'service': label, 'post': call()})
        except Exception as exc:
            errors.append({'service': label, 'error': str(exc)[:300]})
            print(f'publish failed {label}: {exc}', flush=True)
    return image_url, video_url, results, errors
