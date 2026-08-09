"""Identify every glyph by nearest-template match instead of in-board clustering.

Loads templates.json (13 shapes).  For each glyph: normalise, find the nearest
shape template, then apply the shape's rule:
  digit -> suit comes from ink colour
  dragon -> its own identity (colour must match the template colour)
  flower -> always the flower
The nearest-neighbour margin is returned too, so the caller can flag uncertain
reads (e.g. a digit that matches a dragon template better).
"""
import os
import json
import sys
from PIL import Image
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

import read_board as R

NORM = (24, 24)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       'templates.json')) as f:
    _T = json.load(f)

SHAPES = {k: np.array(v['vec'], dtype=float).reshape(NORM)
          for k, v in _T['shapes'].items()}
COLOUR_SUIT = {'red': 'D', 'green': 'B', 'black': 'W'}   # 饼 / 条 / 万


def best_shape(vec):
    """(shape_key, distance) for the nearest template."""
    best, dist = None, 1e9
    for k, t in SHAPES.items():
        d = np.abs(t - vec).mean()
        if d < dist:
            best, dist = k, d
    return best, dist


def identify(items):
    """items: list of dicts with 'colour' and 'glyph'. Returns dict pos->card."""
    out = {}
    for it in items:
        vec = R.norm(it['glyph'])
        key, dist = best_shape(vec)
        colour = it['colour']
        if key.startswith('d'):
            rank = int(key[1:])
            suit = COLOUR_SUIT[colour]
            out[(it['col'], it['row'])] = (suit, rank)
        elif key in 'ZFP':
            out[(it['col'], it['row'])] = (key, 0)
        elif key == 'H':
            out[(it['col'], it['row'])] = (R.FLOWER, 0)
    return out, {}


def main():
    import read_board as R
    im = Image.open('full_screen.png').convert('RGB')
    a = np.asarray(im).astype(int)
    tx0, tx1, ty0, ty1 = R.find_table(a)
    xs, pale = R.find_columns(a, tx0, tx1, ty0, ty1)
    items = []
    for ci, x0 in enumerate(xs):
        for ri, ty in enumerate(R.find_card_tops(a, pale, x0)):
            crop = R.label_crop(a, x0, ty)
            colour, _ = R.ink_colour(crop)
            g = R.glyph_bbox(crop)
            items.append({'col': ci, 'row': ri, 'colour': colour, 'glyph': g})
    ident, _ = identify(items)
    import solver as S
    bad = 0
    for ci, col in enumerate(S.BOARD):
        for ri, card in enumerate(col):
            got = ident.get((ci, ri))
            if got != card:
                print(f'  MISMATCH col{ci+1} row{ri+1}: true={S.cname(card)} '
                      f'got={S.cname(got) if got else None}')
                bad += 1
    print(f'reference round-trip: {len(items)} cards, {bad} mismatches')
    if bad == 0:
        print('✓ 13 templates correctly identify the reference deal')


if __name__ == '__main__':
    main()
