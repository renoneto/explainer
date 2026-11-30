"""Regenerate templates/hf/fonts/static/: one static TTF per weight the overlay uses, cut from the variable fonts in
templates/hf/fonts. make-video.sh burns the overlay in with libass, which cannot pick a weight of a variable font, so
each weight gets its own file and a unique family name (the name overlay.ass asks for). Run it only after changing a
font or adding a weight to hf_build.STATIC_FONTS; the output is committed. Needs fontTools (pip install fonttools brotli).
Usage: python3 static_fonts.py"""
import os, sys
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hf_build import STATIC_FONTS, TPL


def main():
    out = f'{TPL}/fonts/static'
    os.makedirs(out, exist_ok=True)
    for family, (src, axes) in STATIC_FONTS.items():
        f = instancer.instantiateVariableFont(TTFont(f'{TPL}/fonts/{src}'), axes)
        f.flavor = None
        name = f['name']
        for rec in list(name.names):
            if rec.nameID in (16, 17, 21, 22, 25):
                name.removeNames(nameID=rec.nameID)
        for nid, val in ((1, family), (2, 'Regular'), (3, family), (4, family), (6, family.replace(' ', '-'))):
            name.setName(val, nid, 3, 1, 0x409)
            name.setName(val, nid, 1, 0, 0)
        f['OS/2'].usWeightClass = 400
        f['OS/2'].fsSelection = (f['OS/2'].fsSelection & ~0b100001) | 0b1000000  # regular, not bold or italic
        f['head'].macStyle = 0
        path = f'{out}/{family.replace(" ", "-")}.ttf'
        f.save(path)
        print(path, os.path.getsize(path))


if __name__ == '__main__':
    main()
