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
        self._notdef = tuple(self._mask_key(face, '\u0378') for face in self.faces)
        self._glyph_cache = ({}, {})

    @staticmethod
    def _mask_key(face, char):
        mask = face.getmask(char)
        return mask.size, bytes(mask)

    def _has_glyph(self, face_index, char):
        if char.isspace():
            return True
        cache = self._glyph_cache[face_index]
        found = cache.get(char)
        if found is None:
            size, raw = self._mask_key(self.faces[face_index], char)
            found = bool(size[0] and size[1]) and (size, raw) != self._notdef[face_index]
            cache[char] = found
        return found

    def getmetrics(self):
        return self.metrics

    _FALLBACK_ASCII = {'\u2212': '-', '\u2013': '-', '\u2014': '--', '\u2192': '->'}

    def runs(self, text):
        # Route non-ASCII punctuation/symbols (e.g. '→', '−') to the alternate
        # user-selected face when the primary face lacks that glyph; if neither
        # face has a mathematical symbol such as U+2212, substitute ASCII.
        out = []
        for cjk, part in script_runs(text):
            primary = int(cjk)
            if all(ord(ch) < 128 for ch in part):
                if out and out[-1][0] == primary:
                    out[-1] = (primary, out[-1][1] + part)
                else:
                    out.append((primary, part))
                continue
            alt = 1 - primary
            for ch in part:
                if self._has_glyph(primary, ch):
                    idx, glyph = primary, ch
                elif self._has_glyph(alt, ch):
                    idx, glyph = alt, ch
                elif ch in self._FALLBACK_ASCII:
                    idx, glyph = primary, self._FALLBACK_ASCII[ch]
                else:
                    idx, glyph = primary, ch
                if out and out[-1][0] == idx:
                    out[-1] = (idx, out[-1][1] + glyph)
                else:
                    out.append((idx, glyph))
        return [(self.faces[idx], chunk) for idx, chunk in out]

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
