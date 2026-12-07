# -*- coding: utf-8 -*-
"""يبني شريط أيقونات المنصّات بألوان العلامات الرسمية.

المصدر: ملفات العلامات الرسمية من ويكيميديا كومنز (SVG → PNG 960px) في
/tmp/sabil/brand/. لا تلوين ولا إعادة رسم: كل علامة كما هي.

الناتج: assets/social_icons.png — خمس خلايا 48x48، كل علامة موسّطة داخل
خليتها بارتفاع حبر موحّد تقريبًا مع هامش أمان حولها.
"""
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
SRC = Path('/tmp/sabil/brand')
OUT = HERE / 'assets'
CELL = 48
ORDER = ('facebook', 'instagram', 'tiktok', 'youtube', 'telegram')
INK_H = {'facebook': 26, 'instagram': 26, 'tiktok': 26, 'youtube': 22, 'telegram': 26}


def ink_bbox(im):
    alpha = im.split()[3].point(lambda a: 255 if a > 8 else 0)
    return alpha.getbbox()


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    sprite = Image.new('RGBA', (CELL * len(ORDER), CELL), (0, 0, 0, 0))
    for i, name in enumerate(ORDER):
        im = Image.open(SRC / f'{name}.png').convert('RGBA')
        bbox = ink_bbox(im)
        if not bbox:
            raise RuntimeError(f'علامة فارغة: {name}')
        mark = im.crop(bbox)
        h = INK_H[name]
        w = max(1, int(round(mark.width * h / mark.height)))
        mark = mark.resize((w, h), Image.LANCZOS)
        cell = Image.new('RGBA', (CELL, CELL), (0, 0, 0, 0))
        cell.paste(mark, ((CELL - w) // 2, (CELL - h) // 2), mark)
        sprite.paste(cell, (i * CELL, 0), cell)
    path = OUT / 'social_icons.png'
    sprite.save(path)
    return str(path), sprite.size


if __name__ == '__main__':
    print(build())
