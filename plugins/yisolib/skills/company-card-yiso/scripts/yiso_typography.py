"""YISO mixed-script typography. Each renderer ships this helper for standalone use."""

from functools import lru_cache
import math
import os
from pathlib import Path
import unicodedata


def script_runs(text):
    """Yield (uses_cjk_face, substring) for the user-selected font pair."""
    start = 0
    previous = None
    for index, char in enumerate(text):
        category = unicodedata.category(char)
        if category.startswith('M') or char in ('\u200c', '\u200d'):
            current = bool(previous)
        else:
            current = unicodedata.east_asian_width(char) in ('W', 'F', 'H')
            # Fullwidth forms use the selected CJK face.
        if previous is not None and current != previous:
            yield previous, text[start:index]
            start = index
        previous = current
    if previous is not None:
        yield previous, text[start:]


def font_files(bold=False, cjk_path=None, latin_path=None):
    """Load only font files explicitly selected by the user's local Agent."""
    from PIL import ImageFont

    def find(explicit, env_key, legacy_key):
        selected = explicit or os.environ.get(env_key) or os.environ.get(legacy_key)
        if not selected:
            raise OSError(f"Client font not configured: set {env_key} to a locally available font file.")
        try:
            path = Path(selected).expanduser().resolve(strict=True)
            if not path.is_file():
                raise OSError("Not a font file")
            ImageFont.truetype(str(path), 16)
        except (OSError, ValueError):
            raise OSError(f"Cannot load the user-selected font for {env_key}; select a readable local font file.") from None
        return str(path)

    suffix = '_BOLD_FONT' if bold else '_FONT'
    latin = find(latin_path, 'YISO_LATIN' + suffix, 'YISO_ARIAL' + suffix)
    cjk = find(cjk_path, 'YISO_CJK' + suffix, 'YISO_YAHEI' + suffix)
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
def _mixed_font(size, paths):
    from PIL import ImageFont
    return MixedFont(size, *(ImageFont.truetype(path, size) for path in paths))


def mixed_font(size_px, bold=False, *, cjk_path=None, latin_path=None):
    paths = font_files(bold, cjk_path, latin_path)
    return _mixed_font(max(1, round(size_px)), paths)


def draw_mixed(draw, xy, text, *, font, fill, anchor='la'):
    """Paint one measured line on a common baseline; layout/wrapping is the caller's job."""
    dx, dy = font._offset(text, anchor or 'la', font._baseline_box(text))
    x, baseline = xy[0]+dx, xy[1]+dy
    for face, part in font.runs(text):
        draw.text((x, baseline), part, font=face, fill=fill, anchor='ls')
        x += face.getlength(part)
