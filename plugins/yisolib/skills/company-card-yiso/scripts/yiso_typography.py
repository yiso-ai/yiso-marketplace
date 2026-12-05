"""YISO mixed-script typography. Each renderer ships this helper for standalone use."""

from functools import lru_cache
import math
import os
from pathlib import Path
import unicodedata


def script_runs(text):
    """Yield (uses_yahei, substring), keeping financial Latin text and numbers in Arial."""
    start = 0
    previous = None
    for index, char in enumerate(text):
        category = unicodedata.category(char)
        if category.startswith('M') or char in ('\u200c', '\u200d'):
            current = bool(previous)
        else:
            current = unicodedata.east_asian_width(char) in ('W', 'F', 'H')
            # Verbatim fullwidth forms need the CJK face; Arial lacks those glyphs.
        if previous is not None and current != previous:
            yield previous, text[start:index]
            start = index
        previous = current
    if previous is not None:
        yield previous, text[start:]


@lru_cache(maxsize=32)
def font_files(bold=False, cjk_path=None, latin_path=None):
    """Resolve licensed installed fonts. No font binaries are included with the skill."""
    from PIL import ImageFont

    def find(explicit, env_key, filename, family):
        override = explicit or os.environ.get(env_key)
        roots = [Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts',
                 Path(os.environ.get('LOCALAPPDATA', '.')) / 'Microsoft/Windows/Fonts']
        candidates = [override] if override else [*(root / filename for root in roots), filename]
        for candidate in candidates:
            try:
                face = ImageFont.truetype(str(candidate), 16)
            except OSError:
                continue
            if face.getname()[0].casefold() not in family:
                continue
            return str(face.path)
        raise OSError(f'找不到所需字体 {filename}，请通过 {env_key} 指向已安装的匹配字体。')

    suffix = '_BOLD_FONT' if bold else '_FONT'
    latin = find(latin_path, 'YISO_ARIAL' + suffix, 'arialbd.ttf' if bold else 'arial.ttf', {'arial'})
    cjk = find(cjk_path, 'YISO_YAHEI' + suffix, 'msyhbd.ttc' if bold else 'msyh.ttc',
               {'microsoft yahei', '微软雅黑'})
    return latin, cjk


class MixedFont:
    def __init__(self, size, latin, cjk):
        self.size = size
        self.faces = (latin, cjk)
        metrics = [face.getmetrics() for face in self.faces]
        self.metrics = tuple(max(pair) for pair in zip(*metrics))

    def getmetrics(self):
        return self.metrics

    def runs(self, text):
        return ((self.faces[int(cjk)], part) for cjk, part in script_runs(text))

    @lru_cache(maxsize=4096)
    def getlength(self, text):
        return sum(face.getlength(part) for face, part in self.runs(text))

    def _baseline_box(self, text):
        x = 0
        left = top = right = bottom = None
        for face, part in self.runs(text):
            l, t, r, b = face.getbbox(part, anchor='ls')
            if b > t:
                left = x + l if left is None else min(left, x + l)
                right = x + r if right is None else max(right, x + r)
                top = t if top is None else min(top, t)
                bottom = b if bottom is None else max(bottom, b)
            x += face.getlength(part)
        return (left or 0, top or 0, right or 0, bottom or 0)

    def _offset(self, text, anchor, bounds):
        ascent, descent = self.metrics
        width = self.getlength(text)
        x = {'l': 0, 'm': -width / 2, 'r': -width}[anchor[0]]
        y = {'a': ascent, 's': 0, 'm': (ascent - descent) / 2, 'd': -descent,
             't': -bounds[1], 'b': -bounds[3]}[anchor[1]]
        return x, y

    def getbbox(self, text, anchor=None):
        l, t, r, b = self._baseline_box(text)
        x, y = self._offset(text, anchor or 'la', (l, t, r, b))
        return math.floor(l+x), math.floor(t+y), math.ceil(r+x), math.ceil(b+y)


@lru_cache(maxsize=128)
def mixed_font(size_px, bold=False, *, cjk_path=None, latin_path=None):
    from PIL import ImageFont
    size = max(1, round(size_px))
    paths = font_files(bold, cjk_path, latin_path)
    return MixedFont(size, *(ImageFont.truetype(path, size) for path in paths))


def draw_mixed(draw, xy, text, *, font, fill, anchor='la'):
    """Paint one measured line on a common baseline; layout/wrapping is the caller's job."""
    dx, dy = font._offset(text, anchor or 'la', font._baseline_box(text))
    x, baseline = xy[0]+dx, xy[1]+dy
    for face, part in font.runs(text):
        draw.text((x, baseline), part, font=face, fill=fill, anchor='ls')
        x += face.getlength(part)
