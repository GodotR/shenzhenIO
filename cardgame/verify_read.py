"""Independent cross-check of read_board.py.

The narrow-edge label and the big artwork on a fully-exposed card are two
separate pieces of evidence for the same card.  Compare them: for each column's
bottom card, classify the LARGE central glyph's ink colour and confirm it agrees
with the suit the narrow-edge reader assigned.  Also dump raw RGB per label so
borderline colour calls can be eyeballed.
"""
import sys
from PIL import Image
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
import read_board as R

path = sys.argv[1] if len(sys.argv) > 1 else 'full_screen.png'
im = Image.open(path).convert('RGB')
a = np.asarray(im).astype(int)
tx0, tx1, ty0, ty1 = R.find_table(a)
xs, pale = R.find_columns(a, tx0, tx1, ty0, ty1)
cols = R.read(path)

print('--- 每张窄边标签的墨色 RGB（判定依据）---')
for ci, x0 in enumerate(xs):
    tops = R.find_card_tops(a, pale, x0)
    print(f'\n列{ci+1}:')
    for ri, ty in enumerate(tops):
        crop = R.label_crop(a, x0, ty)
        m = R.ink_mask(crop)
        r = crop[:, :, 0][m].mean()
        g = crop[:, :, 1][m].mean()
        b = crop[:, :, 2][m].mean()
        colour, n = R.ink_colour(crop)
        card = R.cname(cols[ci][ri])
        print(f'  行{ri+1} {card:4s} {colour:5s} n={n:4d} '
              f'RGB=({r:5.1f},{g:5.1f},{b:5.1f})  '
              f'R-G={r-g:+6.1f} G-R={g-r:+6.1f}')

print('\n--- 暴露牌：窄边标签 vs 中央大图 ---')
for ci, x0 in enumerate(xs):
    tops = R.find_card_tops(a, pale, x0)
    ext = R.column_extent(pale, x0)
    face_top, face_bot = tops[-1] + 45, ext[1] - 60
    face = a[face_top:face_bot, x0 + 20:x0 + R.CARD_W - 20]
    m = face.mean(axis=2) < R.INK_LUM
    if m.sum() < 30:
        print(f'  列{ci+1}: 中央墨量不足')
        continue
    r = face[:, :, 0][m].mean()
    g = face[:, :, 1][m].mean()
    b = face[:, :, 2][m].mean()
    if r > g + 60 and r > b + 60:
        fc = 'red'
    elif g > r + 40 and g > b + 15:
        fc = 'green'
    else:
        fc = 'black'
    card = cols[ci][-1]
    edge = R.COLOUR_SUIT.get(card[0]) and card[0]
    exp = {v: k for k, v in R.COLOUR_SUIT.items()}
    exp.update({v: k for k, v in R.COLOUR_DRAGON.items()})
    want = exp.get(card[0], '?')
    ok = '✓' if fc == want else '✗ 不一致'
    print(f'  列{ci+1}: 窄边判定={R.cname(card):4s}(应为{want:5s})  '
          f'中央大图={fc:5s} n={int(m.sum()):5d}  {ok}')
