"""Read a SHENZHEN I/O solitaire board from a full-screen screenshot.

Approach (and why the earlier read_col.py failed): the card face is cream, not
white, so averaging a whole strip drowns the ink in background.  Here we mask to
lum<130 first -- that isolates the glyph strokes cleanly -- then classify.

  ink colour  ->  red = 饼/中,  green = 条/发,  black = 万/白
  glyph shape ->  digit template match picks the rank, or marks it a dragon

Usage:  python read_board.py full_screen.png
"""
import os
import sys
from collections import Counter
from PIL import Image
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

FLOWER = 'H'

# --- geometry, measured from a 2559x1439 screenshot ---
CARD_W = 158
COL_PITCH = 203
ROW_PITCH = 41
INK_LUM = 130


class TableNotFound(Exception):
    """No green felt on screen -- the game is not visible/foreground."""


def find_table(a):
    """Bounding box of the green felt."""
    H, W, _ = a.shape
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    green = (g > r + 25) & (g > b + 15) & (g > 55) & (g < 150)
    gx, gy = green.sum(axis=0), green.sum(axis=1)
    xs = np.where(gx > H * 0.15)[0]
    # The vertical extent needs a far looser threshold than the horizontal one.
    # A row crossing the tableau is mostly CARD, not felt: with 8 well-filled
    # columns the green count per row falls to ~300 out of 2560 (W*0.15 = 384),
    # so a fixed 15% cut declared the felt ended at y~521, clipped the pale mask
    # to a 21px sliver, and every column read as exactly 1 card.  Cards only ever
    # cover the middle, so a row anywhere in the table still keeps green margins
    # on both sides -- 3% is plenty to catch those and still reject non-table rows.
    ys = np.where(gy > W * 0.03)[0]
    if len(xs) == 0 or len(ys) == 0:
        raise TableNotFound(
            f'画面上找不到牌桌（绿色像素 {int(green.sum())} 个）。'
            '请把游戏窗口切到前台。')
    return int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())


N_COLS = 8
COL0_OFFSET = 62   # column 0 starts this far inside the felt bbox (measured)


def find_columns(a, tx0, tx1, ty0, ty1):
    """x start of each of the 8 tableau columns.

    Detected runs of pale pixels give the columns that CURRENTLY hold cards, but
    an emptied column produces no run -- so we must not return the runs directly
    or every later column shifts index and the whole board is misread.  Instead,
    fit the known 8-column grid: anchor on the detected runs, then emit all 8
    positions.  Empty columns simply yield no cards later on.
    """
    mx, mn = a.max(axis=2), a.min(axis=2)
    pale = (mn > 170) & ((mx - mn) < 45)
    mask = np.zeros_like(pale)
    mask[ty0:ty1 + 1, tx0:tx1 + 1] = True
    pale = pale & mask
    colsum = pale.sum(axis=0)
    runs, s = [], None
    for i, v in enumerate(colsum > 60):
        if v and s is None:
            s = i
        elif not v and s is not None:
            if i - s >= 40:
                runs.append((s, i - 1))
            s = None
    if s is not None and len(colsum) - s >= 40:
        runs.append((s, len(colsum) - 1))

    starts = [s for s, _ in runs]

    # Anchor the grid on the felt bbox, NOT on the detected runs.
    #
    # Inferring the origin from the runs alone is underdetermined: with few
    # occupied columns several candidate origins explain the data equally well
    # (with ONE occupied column, all 8 do), and picking the wrong one shifts the
    # entire grid by a whole pitch.  That is not a cosmetic error -- every drag
    # then targets the neighbouring column and grabs bare felt.  Observed live:
    # a 3-card stack really in column 2 was reported as column 1, and the run
    # stalled out with "盘面没有变化".
    #
    # The felt bbox is stable across every screenshot (tx0 ~ 476), and column 0
    # sits a fixed COL0_OFFSET inside it, so derive the origin from that and use
    # the runs only to refine it sub-pitch.
    origin = tx0 + COL0_OFFSET
    if starts:
        # snap to the runs to absorb a few px of bbox jitter, but never let the
        # correction reach a whole pitch
        deltas = []
        for s in starts:
            k = round((s - origin) / COL_PITCH)
            if 0 <= k < N_COLS:
                deltas.append(s - (origin + k * COL_PITCH))
        if deltas:
            adj = int(round(float(np.median(deltas))))
            if abs(adj) < COL_PITCH // 2:
                origin += adj
    return [origin + i * COL_PITCH for i in range(N_COLS)], pale


TABLEAU_TOP = 500   # tableau cards start at y~520; the top row lives above this


def column_extent(pale, x0):
    """First and last y where this column shows a card face.

    Restricted to the tableau band: the foundations and free cells sit in the
    same x columns near y~170, and letting those in makes a column look like it
    starts at the top of the screen (which collapses card detection to 1).
    """
    band = pale[:, x0 + 8:x0 + CARD_W - 8]
    rows = np.where(band.sum(axis=1) > (CARD_W - 16) * 0.5)[0]
    rows = rows[rows >= TABLEAU_TOP]
    if len(rows) == 0:
        return None
    return int(rows.min()), int(rows.max())


def find_card_tops(a, pale, x0):
    """Top edge y of each stacked card.

    The narrow edges sit at a fixed ROW_PITCH from the top of the column; the
    last card is fully exposed and much taller.  So: anchor on the top of the
    pale region and step down by the pitch while a highlight line keeps
    appearing.  Card count = narrow edges + 1 (the bottom card's narrow edge and
    its expanded face are the SAME card).
    """
    ext = column_extent(pale, x0)
    if ext is None:
        return []          # empty tableau column
    y_top, y_bot = ext
    lum = a[:, x0 + 8:x0 + CARD_W - 8].mean(axis=2).mean(axis=1)

    def is_edge(y):
        if y + 6 >= len(lum):
            return False
        return lum[y] > 200 and lum[y] > lum[y + 5] + 6

    tops = [y_top]
    while True:
        nxt = tops[-1] + ROW_PITCH
        if nxt + ROW_PITCH > y_bot:
            break
        hit = next((nxt + d for d in (0, -1, 1, -2, 2, -3, 3) if is_edge(nxt + d)),
                   None)
        if hit is None:
            break
        tops.append(hit)
    return tops


def ink_mask(crop):
    return crop.mean(axis=2) < INK_LUM


def ink_colour(crop):
    """'red' | 'green' | 'black' | None, from the glyph strokes only."""
    m = ink_mask(crop)
    if m.sum() < 20:
        return None, 0
    r = crop[:, :, 0][m].mean()
    g = crop[:, :, 1][m].mean()
    b = crop[:, :, 2][m].mean()
    n = int(m.sum())
    if r > g + 60 and r > b + 60:
        return 'red', n
    if g > r + 40 and g > b + 15:
        return 'green', n
    return 'black', n


def label_crop(a, x0, ty):
    """The single glyph on a narrow edge.

    Each narrow edge carries exactly ONE glyph: a rank digit, or a dragon
    character.  The suit is not written -- it is carried by the ink colour.
    Inset generously so the card's own border does not enter the bbox.
    """
    return a[ty + 9:ty + 40, x0 + 12:x0 + 58]


def glyph_bbox(crop):
    """Tight bbox of the FIRST glyph in a crop.

    A narrow edge shows the rank glyph and, below it, the top sliver of the next
    card's glyph.  Split on blank rows and keep only the first block, otherwise
    that sliver pollutes the bitmap and shape matching falls apart.
    """
    m = ink_mask(crop)
    rows = m.sum(axis=1)
    blocks, s = [], None
    for i, v in enumerate(rows > 0):
        if v and s is None:
            s = i
        elif not v and s is not None:
            blocks.append((s, i))
            s = None
    if s is not None:
        blocks.append((s, len(rows)))
    blocks = [(s, e) for s, e in blocks if e - s >= 4]
    if not blocks:
        return None
    y0, y1 = blocks[0]
    m = m[y0:y1]
    xs = np.where(m.sum(axis=0) > 0)[0]
    if len(xs) == 0:
        return None
    return m[:, xs.min():xs.max() + 1]


SHAPE_THR = 0.16
NORM_SIZE = (24, 24)

# Rank templates are bootstrapped from the reference screenshot: for each rank,
# one (column, row) where that digit is known to appear.  Read off once by eye
# from probe_shapes.py output, then frozen here.
REF_IMAGE = 'full_screen.png'
RANK_ANCHORS = {
    1: (0, 0), 6: (0, 3), 5: (1, 0), 2: (1, 4), 4: (2, 0),
    8: (2, 2), 3: (2, 4), 7: (3, 4), 9: (4, 2),
}


def norm(g, size=NORM_SIZE):
    img = Image.fromarray((g * 255).astype(np.uint8))
    return np.asarray(img.resize(size, Image.BILINEAR)).astype(float) / 255.0


def cluster(items):
    """Group glyphs by shape.  Rendering is deterministic, so the same rank
    always yields the same bitmap regardless of suit."""
    cl = []
    for it in items:
        v = norm(it['glyph'])
        hit = next((k for k, c in enumerate(cl)
                    if np.abs(c['v'] - v).mean() < SHAPE_THR), None)
        if hit is None:
            cl.append({'v': v, 'members': [it]})
        else:
            cl[hit]['members'].append(it)
    return cl


# ink colour -> suit, for numbered cards and for dragons
COLOUR_SUIT = {'red': 'D', 'green': 'B', 'black': 'W'}   # 饼 / 条 / 万
COLOUR_DRAGON = {'red': 'Z', 'green': 'F', 'black': 'P'}  # 中 / 發 / 白


def scan(path):
    """Extract every narrow-edge glyph from a screenshot."""
    im = Image.open(path).convert('RGB')
    a = np.asarray(im).astype(int)
    tx0, tx1, ty0, ty1 = find_table(a)
    xs, pale = find_columns(a, tx0, tx1, ty0, ty1)
    items = []
    for ci, x0 in enumerate(xs):
        for ri, ty in enumerate(find_card_tops(a, pale, x0)):
            crop = label_crop(a, x0, ty)
            colour, n = ink_colour(crop)
            g = glyph_bbox(crop)
            if g is None or colour is None:
                raise SystemExit(f'列{ci+1} 行{ri+1}: 读不到字形')
            items.append({'col': ci, 'row': ri, 'colour': colour, 'glyph': g})
    return items, len(xs)


def rank_templates():
    """Normalised bitmap per rank, bootstrapped from the reference screenshot."""
    ref = os.path.join(os.path.dirname(os.path.abspath(__file__)), REF_IMAGE)
    items, _ = scan(ref)
    by_pos = {(it['col'], it['row']): it for it in items}
    return {r: norm(by_pos[p]['glyph']) for r, p in RANK_ANCHORS.items()}


def identify(items):
    """Assign a card identity to every glyph by nearest-template match.

    Earlier this used in-board clustering with rules like "a shape appearing 4x
    in one colour is a dragon" / "a lone shape is the flower".  That only holds
    for a COMPLETE 40-card deal -- mid-game a digit may appear once, and it got
    labelled a flower.  Template matching against templates.json (built once
    from the verified reference deal) works for any partial board.
    """
    import identify as _I
    ident, _ = _I.identify(items)
    return ident


NAMES = {'W': '万', 'B': '条', 'D': '饼',
         'Z': '中', 'F': '发', 'P': '白', FLOWER: '花'}


def cname(c):
    s, v = c
    return NAMES[s] if v == 0 else f'{NAMES[s]}{v}'


def scan_array(a):
    """Same as scan() but from an in-memory RGB array (for live screenshots).

    A cleared tableau is a legitimate state (it means the game was won), so an
    empty result is returned rather than raised.
    """
    tx0, tx1, ty0, ty1 = find_table(a)
    xs, pale = find_columns(a, tx0, tx1, ty0, ty1)
    items = []
    for ci, x0 in enumerate(xs):
        for ri, ty in enumerate(find_card_tops(a, pale, x0)):
            crop = label_crop(a, x0, ty)
            colour, n = ink_colour(crop)
            g = glyph_bbox(crop)
            if g is None or colour is None:
                raise ValueError(f'列{ci+1} 行{ri+1}: 读不到字形')
            items.append({'col': ci, 'row': ri, 'colour': colour, 'glyph': g})
    return items, (len(xs) if xs else N_COLS)


def read_from_array(a):
    items, ncols = scan_array(a)
    ident = identify(items)
    cols = [[] for _ in range(ncols)]
    for it in items:
        cols[it['col']].append(ident[(it['col'], it['row'])])
    return cols


def read(path):
    a = np.asarray(Image.open(path).convert('RGB')).astype(int)
    return read_from_array(a)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else REF_IMAGE
    cols = read(path)
    total = sum(len(c) for c in cols)

    print(f'{path}: {len(cols)} 列, 共 {total} 张\n')
    print('盘面（底 → 顶，最右为暴露的可动牌）:')
    for i, c in enumerate(cols, 1):
        print(f'  列{i}: ' + ' '.join(cname(x) for x in c))
    print('\n顶部可动牌: ' + ' '.join(cname(c[-1]) for c in cols if c))

    # census check -- the reader is only trustworthy if the deck adds up
    cnt = Counter(x for c in cols for x in c)
    bad = []
    for s in 'WBD':
        for v in range(1, 10):
            if cnt[(s, v)] != 1:
                bad.append(f'{NAMES[s]}{v} x{cnt[(s, v)]}')
    for d in 'ZFP':
        if cnt[(d, 0)] != 4:
            bad.append(f'{NAMES[d]} x{cnt[(d, 0)]}')
    print()
    if bad:
        print('✗ 牌组不完整: ' + ', '.join(bad))
    else:
        flower = '，花牌在场' if cnt[(FLOWER, 0)] else '，花牌已收集'
        print(f'✓ 牌组校验通过：万/条/饼 各 1-9 齐全，中/发/白 各 4 张{flower}')

    print('\n--- 粘贴进 solver.py ---')
    print('BOARD = [')
    for c in cols:
        cards = ', '.join(f'({s}, {v})' for s, v in c)
        print(f'    [{cards}],'.ljust(58) + '# ' + ' '.join(cname(x) for x in c))
    print(']')


if __name__ == '__main__':
    main()
