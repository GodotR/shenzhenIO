"""Regression tests for board reading.  Run: python test_read.py

Each case below is a board that once broke the reader.  They are cheap to run and
catch the two failure modes that cost a live game each:

  regress-grid-shift   -- the 8-column grid slid a whole pitch (203px), so a stack
                          really in column 2 was reported in column 1 and every
                          drag grabbed bare felt
  regress-dense-board  -- a densely filled tableau starved find_table's row
                          threshold, clipping the felt to a 21px sliver so every
                          column read as exactly 1 card
"""
import sys
from PIL import Image
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, '.')

import read_board as R
import ui

S = 'screenshots/'

# (file, expected col0 x, expected per-column card counts or None, needs 40 census)
CASES = [
    ('full_screen.png',           537, [5, 5, 5, 5, 5, 5, 5, 5], True),
    ('live.png',                  537, [4, 5, 4, 5, 5, 4, 5, 5], True),
    ('stuck.png',                 537, [4, 5, 4, 3, 5, 3, 1, 3], True),
    (S + 'regress-dense-board.png', 537, [3, 5, 5, 5, 6, 5, 1, 5], True),
    (S + 'regress-grid-shift.jpg',  537, [0, 3, 0, 0, 0, 0, 0, 0], True),
    ('final.png',                 None, None,                     False),
]


def run():
    bad = 0
    for path, want_col0, want_counts, want_census in CASES:
        a = np.asarray(Image.open(path).convert('RGB')).astype(int)
        name = path.split('/')[-1]

        if not want_census:
            # a won board: everything swept away, census does not apply
            if not ui.board_is_empty(a):
                print(f'✗ {name}: 应该判定为空盘（通关），但 board_is_empty=False')
                bad += 1
            else:
                print(f'✓ {name}: 空盘（通关）判定正确')
            continue

        tx0, tx1, ty0, ty1 = R.find_table(a)
        xs, _ = R.find_columns(a, tx0, tx1, ty0, ty1)

        # the grid must be anchored, not inferred: a one-pitch slip is silent
        # on screen but makes every drag miss
        if want_col0 is not None and abs(xs[0] - want_col0) > 4:
            print(f'✗ {name}: 列0 x={xs[0]}，应为 ~{want_col0}（网格整体偏移了？）')
            bad += 1
            continue
        if len(xs) != R.N_COLS:
            print(f'✗ {name}: 只找到 {len(xs)} 列，应为 {R.N_COLS}')
            bad += 1
            continue

        # the felt must reach the bottom of the tableau, or column heights collapse
        if ty1 - ty0 < 700:
            print(f'✗ {name}: 牌桌高度只有 {ty1-ty0}px，太矮（行阈值又被牌挤掉了？）')
            bad += 1
            continue

        st = ui.read_state(a)
        counts = [len(c) for c in st['cols']]
        cen = st['census']

        ok = True
        if want_counts is not None and counts != want_counts:
            print(f'✗ {name}: 各列张数 {counts}，应为 {want_counts}')
            ok = False
        if not cen['ok']:
            print(f"✗ {name}: 清点 {cen['total']}/40 不平")
            ok = False
        if ok:
            print(f"✓ {name}: 列0={xs[0]} 各列{counts} 清点{cen['total']}/40")
        else:
            bad += 1

    print()
    if bad:
        print(f'{bad} 个用例失败')
        return 1
    print(f'全部 {len(CASES)} 个用例通过')
    return 0


if __name__ == '__main__':
    sys.exit(run())
