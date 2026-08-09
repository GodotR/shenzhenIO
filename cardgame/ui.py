"""Screen geometry + full game-state reading for SHENZHEN I/O solitaire.

read_board.py reads the tableau only.  Closed-loop play also needs the top row
(free cells, foundations, flower slot), because after the game's own auto-moves
we must re-solve from wherever it actually left us.

All coordinates are for the primary 2560x1440 monitor at virtual origin (0,0),
so image pixels map 1:1 to screen pixels.
"""
import sys
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding='utf-8')

import read_board as R

# --- tableau grid (matches read_board.py) ---
COL_X0, COL_PITCH, CARD_W = 538, 203, 158
ROW_PITCH = 41
TABLEAU_TOP = 520
TABLE_TOP = 144       # top of the green felt; the top row lives between these

# --- top row click targets, y ~317 ---
TOP_Y = 317
CELL_X = (617, 821, 1027)          # 3 free cells (暂存位)
DRAGON_BTN = {'Z': (1187, 211),    # 中
              'F': (1187, 319),    # 发
              'P': (1187, 428)}    # 白
FLOWER_XY = (1372, TOP_Y)
FND_X = (1621, 1817, 2023)         # 3 foundations (桌角)

# --- bottom buttons: 提示 (left) and 新游戏 (right) ---
# Both plates carry a red top rule at y~1220 and are ~317px wide.
BTN_Y = 1255
HINT_XY = (1694, BTN_Y)
NEWGAME_XY = (2020, BTN_Y)


def find_buttons(a):
    """Locate the two bottom button plates by their red top rule.

    Returns (hint_xy, newgame_xy), or the measured defaults if not found.
    """
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    red = (r > 110) & (r > g + 40) & (r > b + 40)
    rows = red.sum(axis=1)
    ys = np.where(rows > 200)[0]
    if len(ys) == 0:
        return HINT_XY, NEWGAME_XY
    y0 = int(ys.min())
    sub = red[y0:y0 + 8]
    cols = np.where(sub.sum(axis=0) > 4)[0]
    runs, s, prev = [], None, None
    for x in cols:
        if s is None:
            s = x
        elif x - prev > 3:
            runs.append((s, prev))
            s = x
        prev = x
    if s is not None:
        runs.append((s, prev))
    runs = [(s, e) for s, e in runs if e - s > 150]
    if len(runs) < 2:
        return HINT_XY, NEWGAME_XY
    y_click = y0 + 35
    left = ((runs[0][0] + runs[0][1]) // 2, y_click)
    right = ((runs[-1][0] + runs[-1][1]) // 2, y_click)
    return left, right

# a slot counts as occupied when it shows pale card face
PALE_MIN = 0.02


def col_x(ci):
    """Left edge of tableau column ci (0-based)."""
    return COL_X0 + ci * COL_PITCH


def col_centre_x(ci):
    return col_x(ci) + CARD_W // 2


def slot_pale_frac(a, x, y, hw=50, hh=40):
    p = a[y - hh:y + hh, x - hw:x + hw]
    mn, mx = p.min(axis=2), p.max(axis=2)
    return float(((mn > 170) & ((mx - mn) < 45)).mean())


def slot_occupied(a, x, y):
    return slot_pale_frac(a, x, y) >= PALE_MIN


def slot_card_box(a, x, hw=90):
    """Bounding box of the card face rendered in a top-row slot, or None.

    Measure it rather than assume: a slot card is full-size (~158x307) and its
    top edge sits near y=167, which is NOT a fixed offset from the click point.
    """
    sub = a[TABLE_TOP:TABLEAU_TOP, x - hw:x + hw]
    mn, mx = sub.min(axis=2), sub.max(axis=2)
    pale = (mn > 170) & ((mx - mn) < 45)
    rows = np.where(pale.sum(axis=1) > 60)[0]
    cols_ = np.where(pale.sum(axis=0) > 40)[0]
    if len(rows) == 0 or len(cols_) == 0:
        return None
    return (int(cols_.min()) + x - hw, int(rows.min()) + TABLE_TOP)


def cell_is_locked(a, x):
    """True when a free cell holds a COLLECTED dragon set rather than one card.

    A collected set renders as four fanned cards, so the slot shows several
    horizontal card edges stacked in the top ~40px.  A single card shows one
    edge and then blank face.  Counting those edges separates the two cases
    without needing a template for the fanned artwork.
    """
    box = slot_card_box(a, x)
    if box is None:
        return False
    cx, cy = box
    strip = a[cy:cy + 46, cx + 10:cx + 150].mean(axis=2)
    # count dark horizontal rules across the strip
    dark_rows = (strip < 120).mean(axis=1)
    edges, prev = 0, False
    for v in dark_rows > 0.55:
        if v and not prev:
            edges += 1
        prev = v
    return edges >= 2


def read_slot(a, x, y=TOP_Y):
    """Identify the card in a top-row slot.

    Returns None (empty), 'LOCK' (a collected dragon set consuming the cell),
    or a card tuple.  Reads the rank label at the card's top-left corner, using
    the SAME offsets read_board uses relative to a card's own top edge.
    """
    box = slot_card_box(a, x)
    if box is None:
        return None
    if cell_is_locked(a, x):
        return 'LOCK'
    import identify as I
    cx, cy = box
    crop = a[cy + 9:cy + 40, cx + 12:cx + 58]
    colour, n = R.ink_colour(crop)
    g = R.glyph_bbox(crop)
    if g is None or colour is None:
        return 'UNKNOWN'
    ident, _ = I.identify([{'col': 0, 'row': 0, 'colour': colour, 'glyph': g}])
    return ident.get((0, 0), 'UNKNOWN')


def read_state(path_or_array):
    """Full game state: tableau + free cells + foundations + flower.

    IMPORTANT: the three foundation slots are NOT bound to fixed suits.  They
    fill in the order the suits are first played, so the slot holding 万 varies
    between games.  We therefore report the card sitting in each slot and derive
    the per-suit progress from that, rather than assuming slot order.
    """
    if isinstance(path_or_array, str):
        a = np.asarray(Image.open(path_or_array).convert('RGB')).astype(int)
    else:
        a = path_or_array
    cols = R.read_from_array(a)
    cells = [read_slot(a, x) for x in CELL_X]
    fnd_cards = [read_slot(a, x) for x in FND_X]
    flower = slot_occupied(a, *FLOWER_XY)

    # per-suit foundation height, plus which slot each suit occupies
    fnd = {'W': 0, 'B': 0, 'D': 0}
    fnd_slot = {}
    for i, c in enumerate(fnd_cards):
        if isinstance(c, tuple) and c[0] in fnd:
            fnd[c[0]] = c[1]
            fnd_slot[c[0]] = i

    st = {'cols': cols, 'cells': cells, 'fnd_cards': fnd_cards,
          'fnd': fnd, 'fnd_slot': fnd_slot, 'flower': flower}
    st['census'] = census(st)
    return st


def census(st):
    """Account for all 40 cards; the only real check that a read is correct."""
    on_table = sum(len(c) for c in st['cols'])
    in_cells = sum(1 for c in st['cells'] if isinstance(c, tuple))
    locked = sum(1 for c in st['cells'] if c == 'LOCK')
    collected = sum(st['fnd'].values())
    flower = 1 if st['flower'] else 0
    total = on_table + in_cells + collected + flower + locked * 4
    return {'tableau': on_table, 'cells': in_cells, 'locked_sets': locked,
            'collected': collected, 'flower': flower, 'total': total,
            'ok': total == 40}


def is_cleared(st):
    """True when the tableau and free cells are empty of loose cards.

    On a win the game clears the whole layout, including the foundation piles
    and the flower slot, so the census cannot be used here -- an empty board
    reads as 0 cards, not 40.
    """
    if any(st['cols']):
        return False
    return all(c is None or c == 'LOCK' for c in st['cells'])


def board_is_empty(a):
    """True when no cards are drawn anywhere on the felt (a won/reset layout)."""
    try:
        tx0, tx1, ty0, ty1 = R.find_table(a)
    except R.TableNotFound:
        return False
    mx, mn = a.max(axis=2), a.min(axis=2)
    pale = (mn > 170) & ((mx - mn) < 45)
    return int(pale[ty0:ty1 + 1, tx0:tx1 + 1].sum()) < 2000


EXPOSED_GRAB = 90     # how far below its top edge to grab a fully-exposed card


def card_y(col_len, idx):
    """Screen y to grab the card at index `idx` (0 = bottom of the stack).

    Cards 0..col_len-2 show only a narrow edge ROW_PITCH px tall, so aim at the
    middle of that sliver.  The LAST card is fully exposed (~307px tall) -- aim
    well inside its face rather than 20px below its top edge, which sits
    uncomfortably close to the boundary with the card above.
    """
    y = TABLEAU_TOP + ROW_PITCH * idx
    if idx == col_len - 1:
        return y + EXPOSED_GRAB
    return y + ROW_PITCH // 2


def drop_y(col_len):
    """Screen y to drop onto a column that currently holds col_len cards.

    Drop onto the body of the current top card.  For an empty column, aim at
    the middle of the empty slot outline.
    """
    if col_len == 0:
        return TABLEAU_TOP + 90
    return card_y(col_len, col_len - 1)


FND_OF_SUIT = {'W': 0, 'B': 1, 'D': 2}   # 万 / 条 / 饼 -> foundation index


def move_coords(state, label):
    """Translate a solver move into (kind, points, note).

    kind is 'drag' | 'click' | 'auto'; points is a list of (x, y).
    """
    kind = label[0]
    cols = state.cols

    if kind == 'flower':
        i = label[1]
        return 'auto', [(col_centre_x(i), card_y(len(cols[i]), len(cols[i]) - 1))], \
            '花牌暴露即自动归位，无需操作'

    if kind == 'fnd':
        where, idx, card = label[1], label[2], label[3]
        fx = FND_X[FND_OF_SUIT[card[0]]]
        if where == 'col':
            sy = card_y(len(cols[idx]), len(cols[idx]) - 1)
            src = (col_centre_x(idx), sy)
        else:
            src = (CELL_X[idx], TOP_Y)
        return 'drag', [src, (fx, TOP_Y)], '可能被游戏自动收走'

    if kind == 'dragon':
        return 'click', [DRAGON_BTN[label[1]]], '点击右侧字牌按钮'

    if kind == 'move':
        seg, a, b = label[1], label[2], label[3]
        start = len(cols[a]) - len(seg)
        src = (col_centre_x(a), card_y(len(cols[a]), start))
        dst = (col_centre_x(b), drop_y(len(cols[b])))
        note = f'整组 {len(seg)} 张' if len(seg) > 1 else ''
        return 'drag', [src, dst], note

    if kind == 'tocell':
        _, a, ci = label[1], label[2], label[3]
        src = (col_centre_x(a), card_y(len(cols[a]), len(cols[a]) - 1))
        return 'drag', [src, (CELL_X[ci], TOP_Y)], ''

    if kind == 'fromcell':
        _, ci, b = label[1], label[2], label[3]
        return 'drag', [(CELL_X[ci], TOP_Y),
                        (col_centre_x(b), drop_y(len(cols[b])))], ''

    raise ValueError(f'unknown move {label}')
