# -*- coding: utf-8 -*-
"""يبني شريط أيقونات المنصّات المستخدم في تذييل الكارت.

المصدر: أيقونات simple-icons (SVG) محوّلة إلى PNG في /tmp/sabil/icons/.
الناتج: assets/social_icons.png — خمس خلايا مربّعة متساوية (160x160)،
كل أيقونة بيضاء (قناة ألفا) موسّطة داخل خليتها، فتُلوَّن وقت الرسم.
"""
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
SRC = Path('/tmp/sabil/icons')
OUT = HERE / 'assets'
CELL = 160
INK_MAX_H = 140
INK_MAX_W = 150
ORDER = ('facebook', 'instagram', 'tiktok', 'youtube', 'telegram')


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
            raise RuntimeError(f'أيقونة فارغة: {name}')
        icon = im.crop(bbox)
        k = min(INK_MAX_H / icon.height, INK_MAX_W / icon.width)
        icon = icon.resize((max(1, int(round(icon.width * k))),
                            max(1, int(round(icon.height * k)))), Image.LANCZOS)
        # أبيض صلب مع ألفا الأيقونة
        white = Image.new('RGBA', icon.size, (255, 255, 255, 255))
        cell = Image.new('RGBA', (CELL, CELL), (0, 0, 0, 0))
        cell.paste(white, ((CELL - icon.width) // 2, (CELL - icon.height) // 2), icon)
        sprite.paste(cell, (i * CELL, 0), cell)
    path = OUT / 'social_icons.png'
    sprite.save(path)
    return str(path), sprite.size


if __name__ == '__main__':
    print(build())
