"""Build and persist a shape-template library from the reference screenshot.

The reference deal (full_screen.png) was hand-verified and matches
solver.BOARD, so we know every card's true identity there.  Shape (rank glyph)
is shared across the three suits, so we only need one representative position
per distinct shape:  9 digits + 3 dragons + 1 flower = 13 templates.

Mid-game reading then matches any glyph against these frozen templates and uses
ink colour only to pick the suit.  This is what makes reading work for partial
boards (a fresh deal is 39 cards; mid-game far fewer), because it no longer
depends on the "9 digits x3 / dragons x4" census that only holds for a full
40-card deal.

Run once:  python build_templates.py
Writes:    templates.json
"""
import json
import sys
from PIL import Image
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

import read_board as R

NORM = (24, 24)

# shape label -> one (column, row) in the reference where that shape appears
# (from the hand-verified BOARD of the reference deal)
SHAPE_ANCHORS = {
    'd1': (0, 0),   # 饼1
    'd2': (1, 4),   # 万2
    'd3': (2, 4),   # 饼3
    'd4': (2, 0),   # 万4
    'd5': (1, 0),   # 条5
    'd6': (0, 3),   # 条6
    'd7': (3, 4),   # 万7
    'd8': (2, 2),   # 条8
    'd9': (4, 2),   # 饼9
    'Z': (3, 0),    # 中
    'F': (0, 2),    # 发
    'P': (0, 1),    # 白
    'H': (6, 1),    # 花
}


def norm(g, size=NORM):
    img = Image.fromarray((g * 255).astype(np.uint8))
    return np.asarray(img.resize(size, Image.BILINEAR)).astype(float) / 255.0


def main():
    im = Image.open('full_screen.png').convert('RGB')
    a = np.asarray(im).astype(int)
    tx0, tx1, ty0, ty1 = R.find_table(a)
    xs, pale = R.find_columns(a, tx0, tx1, ty0, ty1)

    # glyph at every position of the reference
    glyphs = {}
    for ci, x0 in enumerate(xs):
        for ri, ty in enumerate(R.find_card_tops(a, pale, x0)):
            crop = R.label_crop(a, x0, ty)
            colour, _ = R.ink_colour(crop)
            g = R.glyph_bbox(crop)
            glyphs[(ci, ri)] = (colour, g)

    shapes = {}
    for key, pos in SHAPE_ANCHORS.items():
        colour, g = glyphs[pos]
        shapes[key] = {
            'vec': [float(x) for row in norm(g).tolist() for x in row],
            'colour': colour,
        }
        print(f'  {key:3s} anchor {pos} colour={colour} '
              f'shape={g.shape[1]}x{g.shape[0]}')

    with open('templates.json', 'w') as f:
        json.dump({'norm': list(NORM), 'shapes': shapes}, f)
    print(f'\nwrote templates.json with {len(shapes)} shapes')


if __name__ == '__main__':
    main()
