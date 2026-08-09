"""Shenzhen Solitaire (深圳 I/O 麻将接龙) solver — corrected rule model.

Column representation: each column is stored BOTTOM-first, so the LAST element is
the exposed / movable top card (cards get pressed on top of one another).

Cards: ('W'|'B'|'D', 1..9) = 万/条/饼 ;  ('Z'|'F'|'P', 0) = 中/发/白 (dragons).
花 auto-flies to the centre slot on deal, so it is not modeled.

Rules modeled:
- Tableau stacking: a card may sit on a card of value+1 of a DIFFERENT suit.
  Dragons never stack on or under anything.
- A contiguous top segment forming a descending alternating-suit run moves as a unit.
- A single card or a whole run may move onto an empty column.
- 3 free cells (左上暂存位): each holds ONE single card, or becomes PERMANENTLY
  locked by a collected dragon set.
- Dragon collection: all 4 copies must be exposed (column top, or sitting in a free
  cell) AND a cell must be usable: an empty cell, or a cell already holding one of
  those dragons. Collecting LOCKS that cell forever.
  => with the cell area full and no dragon in it, collection is impossible.
- Foundations: 万/条/饼 each built 1..9 at the three table corners.
- Win: all 27 suit cards on foundations (columns empty, no loose cards in cells).
"""

import sys
import time
import heapq

sys.stdout.reconfigure(encoding='utf-8')

SUITS = {'W': '万', 'B': '条', 'D': '饼'}
DRAGONS = {'Z': '中', 'F': '发', 'P': '白'}
FLOWER = 'H'          # 花牌：暴露即自动飞到中上格，不占暂存位
FIDX = {'W': 0, 'B': 1, 'D': 2}


def is_dragon(c):
    return c[0] in DRAGONS


def is_flower(c):
    return c[0] == FLOWER


def is_special(c):
    """Cannot stack, cannot join a run, cannot go to a foundation."""
    return c[0] in DRAGONS or c[0] == FLOWER


def cname(c):
    if is_flower(c):
        return '花'
    return DRAGONS[c[0]] if is_dragon(c) else SUITS[c[0]] + str(c[1])


def segname(seg):
    return " ".join(cname(x) for x in seg)


LOCKED = 'LOCK'   # marker for a free cell permanently consumed by a dragon set


class State:
    """cols: tuple of tuples, BOTTOM-first (last = exposed top).
    cells: 3-tuple, each None | card | LOCKED.
    fnd: (top of 万, top of 条, top of 饼), 0 = empty."""
    __slots__ = ('cols', 'cells', 'fnd')

    def __init__(self, cols, cells, fnd):
        self.cols = tuple(tuple(c) for c in cols)
        self.cells = tuple(cells)
        self.fnd = tuple(fnd)

    def key(self):
        # column order is irrelevant to solvability -> canonicalize by sorting
        return (tuple(sorted(self.cols)), tuple(sorted(map(str, self.cells))), self.fnd)

    def won(self):
        """All suit cards home AND the board actually cleared.
        Checking only fnd==(9,9,9) is not enough: dragons can be left stranded
        in columns/cells, which verify() rightly rejects."""
        if self.fnd != (9, 9, 9):
            return False
        if any(self.cols):
            return False
        return all(x is None or x is LOCKED for x in self.cells)


def run_start(col):
    """Index i such that col[i:] is the longest movable run ending at the top."""
    n = len(col)
    if n == 0:
        return None
    if is_special(col[-1]):
        return n - 1          # a dragon/flower moves alone
    i = n - 1
    while i - 1 >= 0:
        lower, upper = col[i - 1], col[i]
        if is_special(lower):
            break
        if lower[1] != upper[1] + 1 or lower[0] == upper[0]:
            break
        i -= 1
    return i


def can_stack(card, onto):
    """May `card` be placed directly on top of `onto`?"""
    if is_special(card) or is_special(onto):
        return False
    return onto[1] == card[1] + 1 and onto[0] != card[0]


def dragon_ready(state, d):
    """All four of dragon d exposed, and a cell is available to absorb them."""
    exposed = 0
    for c in state.cols:
        if c and c[-1][0] == d:
            exposed += 1
    in_cell = 0
    for x in state.cells:
        if x is not None and x is not LOCKED and x[0] == d:
            in_cell += 1
    if exposed + in_cell != 4:
        return False
    has_slot = any(x is None for x in state.cells) or in_cell > 0
    return has_slot


def collect_dragon(state, d):
    cols = []
    for c in state.cols:
        c = list(c)
        if c and c[-1][0] == d:
            c.pop()
        cols.append(c)
    cells = list(state.cells)
    slot = None
    for i, x in enumerate(cells):
        if x is not None and x is not LOCKED and x[0] == d:
            slot = i
            break
    if slot is None:
        slot = next(i for i, x in enumerate(cells) if x is None)
    for i, x in enumerate(cells):
        if x is not None and x is not LOCKED and x[0] == d:
            cells[i] = None
    cells[slot] = LOCKED
    return State(cols, cells, state.fnd)


def simplify(state, log):
    """Apply forced/always-safe moves: flower auto-fly, foundation plays,
    and dragon collections."""
    while True:
        moved = False
        # the flower flies to the centre slot the instant it is exposed
        for i, c in enumerate(state.cols):
            if c and is_flower(c[-1]):
                cols = [list(x) for x in state.cols]
                cols[i].pop()
                state = State(cols, state.cells, state.fnd)
                log.append(('flower', i))
                moved = True
                break
        if moved:
            continue
        # play to foundations from column tops
        for i, c in enumerate(state.cols):
            if not c:
                continue
            card = c[-1]
            if is_dragon(card):
                continue
            if card[1] == state.fnd[FIDX[card[0]]] + 1:
                cols = [list(x) for x in state.cols]
                cols[i].pop()
                fnd = list(state.fnd)
                fnd[FIDX[card[0]]] = card[1]
                state = State(cols, state.cells, fnd)
                log.append(('fnd', 'col', i, card))
                moved = True
                break
        if moved:
            continue
        # play to foundations from free cells
        for i, x in enumerate(state.cells):
            if x is None or x is LOCKED or is_dragon(x):
                continue
            if x[1] == state.fnd[FIDX[x[0]]] + 1:
                cells = list(state.cells)
                cells[i] = None
                fnd = list(state.fnd)
                fnd[FIDX[x[0]]] = x[1]
                state = State(state.cols, cells, fnd)
                log.append(('fnd', 'cell', i, x))
                moved = True
                break
        if moved:
            continue
        break
    return state


def gen_moves(state):
    """All branching moves. Returns list of (label, next_state)."""
    out = []
    n = len(state.cols)

    # dragon collection (locks a cell -> a real cost, so treat as a choice)
    for d in 'ZFP':
        if dragon_ready(state, d):
            out.append((('dragon', d), collect_dragon(state, d)))

    empties = [j for j in range(n) if not state.cols[j]]

    for i, col in enumerate(state.cols):
        if not col:
            continue
        s = run_start(col)
        # every suffix of the run starting at or after s is movable
        for k in range(s, len(col)):
            seg = col[k:]
            head = seg[0]                     # card that touches the destination
            # onto another column
            for j in range(n):
                if j == i or not state.cols[j]:
                    continue
                if can_stack(head, state.cols[j][-1]):
                    cols = [list(x) for x in state.cols]
                    cols[j].extend(seg)
                    del cols[i][k:]
                    out.append((('move', seg, i, j), State(cols, state.cells, state.fnd)))
            # onto an empty column (only one representative empty col; pointless if
            # it just relocates a whole column)
            if empties and k > 0:
                j = empties[0]
                cols = [list(x) for x in state.cols]
                cols[j] = list(seg)
                del cols[i][k:]
                out.append((('move', seg, i, j), State(cols, state.cells, state.fnd)))
        # top single card -> a free cell
        top = col[-1]
        for ci, x in enumerate(state.cells):
            if x is None:
                cols = [list(x2) for x2 in state.cols]
                cols[i].pop()
                cells = list(state.cells)
                cells[ci] = top
                out.append((('tocell', top, i, ci), State(cols, cells, state.fnd)))
                break                          # cells are interchangeable

    # free cell -> column
    for ci, x in enumerate(state.cells):
        if x is None or x is LOCKED:
            continue
        for j in range(n):
            if state.cols[j]:
                if can_stack(x, state.cols[j][-1]):
                    cols = [list(c) for c in state.cols]
                    cols[j].append(x)
                    cells = list(state.cells)
                    cells[ci] = None
                    out.append((('fromcell', x, ci, j), State(cols, cells, state.fnd)))
        if empties:
            j = empties[0]
            cols = [list(c) for c in state.cols]
            cols[j] = [x]
            cells = list(state.cells)
            cells[ci] = None
            out.append((('fromcell', x, ci, j), State(cols, cells, state.fnd)))
    return out


def heuristic(state):
    """Lower bound-ish estimate of remaining moves."""
    remaining = 27 - sum(state.fnd)
    buried = 0
    for c in state.cols:
        # cards buried under others while the foundation already wants them
        for idx, x in enumerate(c):
            if not is_special(x) and x[1] == state.fnd[FIDX[x[0]]] + 1:
                buried += len(c) - idx - 1
                break
    # dragons still loose (in columns or cells) each need collecting: one
    # collection per set of 4, plus moves to expose them.
    dragons_left = sum(1 for c in state.cols for x in c if is_dragon(x)) \
        + sum(1 for x in state.cells
              if x is not None and x is not LOCKED and is_dragon(x))
    flowers_left = sum(1 for c in state.cols for x in c if is_flower(x))
    return remaining + buried * 0.35 + (dragons_left + 3) // 4 + flowers_left


def solve(start, budget=3_000_000, weight=2.0, time_limit=None, verbose=False):
    log0 = []
    s0 = simplify(start, log0)
    t0 = time.time()
    counter = 0
    pq = [(weight * heuristic(s0), len(log0), counter, s0, tuple(log0))]
    best = {s0.key(): len(log0)}
    nodes = 0
    while pq:
        if nodes >= budget:
            return None, nodes, 'budget'
        if time_limit and time.time() - t0 > time_limit:
            return None, nodes, 'timeout'
        f, g, _, st, path = heapq.heappop(pq)
        if best.get(st.key(), 1 << 30) < g:
            continue
        nodes += 1
        if verbose and nodes % 50000 == 0:
            print(f'  ...{nodes} nodes, g={g}, h={heuristic(st):.1f}, '
                  f'fnd={st.fnd}, {time.time()-t0:.0f}s', flush=True)
        if st.won():
            return list(path), nodes, 'solved'
        for label, ns in gen_moves(st):
            log = [label]
            ns2 = simplify(ns, log)
            g2 = g + len(log)
            k = ns2.key()
            if best.get(k, 1 << 30) <= g2:
                continue
            best[k] = g2
            counter += 1
            heapq.heappush(pq, (g2 + weight * heuristic(ns2), g2, counter,
                                ns2, path + tuple(log)))
    return None, nodes, 'exhausted'


def step(st, label, n=0):
    """Legality-checked application of one move.
    Returns (new_state, description) or raises ValueError."""
    if True:
        kind = label[0]
        cols = [list(c) for c in st.cols]
        cells = list(st.cells)
        fnd = list(st.fnd)

        def fail(m):
            raise ValueError(f'step {n}: {m}')

        if kind == 'flower':
            i = label[1]
            if not cols[i] or not is_flower(cols[i][-1]):
                fail(f'step {n}: col{i+1} top is not the flower')
            cols[i].pop()
            desc = f'花 → 中上格'

        elif kind == 'fnd':
            src, idx, card = label[1], label[2], label[3]
            if src == 'col':
                if not cols[idx] or cols[idx][-1] != card:
                    fail(f'{cname(card)} not on top of col{idx+1}')
                cols[idx].pop()
            else:
                if cells[idx] != card:
                    fail(f'{cname(card)} not in cell{idx+1}')
                cells[idx] = None
            if is_special(card):
                fail(f'{cname(card)} cannot go to a foundation')
            if card[1] != fnd[FIDX[card[0]]] + 1:
                fail(f'cannot place {cname(card)}, '
                     f'{SUITS[card[0]]} foundation at {fnd[FIDX[card[0]]]}')
            fnd[FIDX[card[0]]] = card[1]
            desc = f'{cname(card)} → 桌角{SUITS[card[0]]}'

        elif kind == 'dragon':
            d = label[1]
            exposed = [i for i, c in enumerate(cols) if c and c[-1][0] == d]
            incell = [i for i, x in enumerate(cells)
                      if x is not None and x is not LOCKED and x[0] == d]
            if len(exposed) + len(incell) != 4:
                fail(f'only {len(exposed)+len(incell)} {DRAGONS[d]} exposed')
            free = [i for i, x in enumerate(cells) if x is None]
            if not free and not incell:
                fail(f'cannot collect {DRAGONS[d]} — free cells are full')
            slot = incell[0] if incell else free[0]
            for i in exposed:
                cols[i].pop()
            for i in incell:
                cells[i] = None
            cells[slot] = LOCKED
            desc = f'收集 4×{DRAGONS[d]} → 锁定暂存位{slot+1}'

        elif kind == 'move':
            seg, a, b = label[1], label[2], label[3]
            seg = tuple(seg)
            if tuple(cols[a][len(cols[a]) - len(seg):]) != seg:
                fail(f'segment {segname(seg)} not on top of col{a+1}')
            for lower, upper in zip(seg, seg[1:]):
                if is_special(lower) or is_special(upper):
                    fail('dragon/flower inside run')
                if lower[1] != upper[1] + 1 or lower[0] == upper[0]:
                    fail(f'{segname(seg)} is not a valid run')
            if cols[b]:
                if not can_stack(seg[0], cols[b][-1]):
                    fail(f'{cname(seg[0])} cannot go on {cname(cols[b][-1])}')
                desc = f'列{a+1} [{segname(seg)}] → 列{b+1} 压在 {cname(cols[b][-1])} 上'
            else:
                desc = f'列{a+1} [{segname(seg)}] → 空列{b+1}'
            del cols[a][len(cols[a]) - len(seg):]
            cols[b].extend(seg)

        elif kind == 'tocell':
            card, a, ci = label[1], label[2], label[3]
            if not cols[a] or cols[a][-1] != card:
                fail(f'{cname(card)} not on top of col{a+1}')
            if cells[ci] is not None:
                fail(f'cell{ci+1} occupied')
            cols[a].pop()
            cells[ci] = card
            desc = f'列{a+1} {cname(card)} → 暂存位{ci+1}'

        elif kind == 'fromcell':
            card, ci, b = label[1], label[2], label[3]
            if cells[ci] != card:
                fail(f'{cname(card)} not in cell{ci+1}')
            if cols[b]:
                if not can_stack(card, cols[b][-1]):
                    fail(f'{cname(card)} cannot go on {cname(cols[b][-1])}')
                desc = f'暂存位{ci+1} {cname(card)} → 列{b+1} 压在 {cname(cols[b][-1])} 上'
            else:
                desc = f'暂存位{ci+1} {cname(card)} → 空列{b+1}'
            cells[ci] = None
            cols[b].append(card)
        else:
            fail(f'unknown move {kind}')

        return State(cols, cells, fnd), desc


def verify(start, path):
    """Replay the whole path with per-move legality checks.
    Returns (ok, message, lines)."""
    st = start
    lines = []
    for n, label in enumerate(path, 1):
        try:
            st, desc = step(st, label, n)
        except ValueError as e:
            return False, str(e), lines
        lines.append(f'{n:2d}. {desc}')
    if not st.won():
        return False, f'ended without winning: foundations {st.fnd}', lines
    if any(st.cols):
        return False, 'ended with cards left in columns', lines
    if any(x is not None and x is not LOCKED for x in st.cells):
        return False, 'ended with loose cards in cells', lines
    return True, 'ok', lines


W, B, D, Z, F, P = 'W', 'B', 'D', 'Z', 'F', 'P'

# 关卡 6 (full_screen.png，由 read_board.py 自动识别) —— 最后一张 = 暴露的可动牌。
H = FLOWER
BOARD = [
    [(D, 1), (P, 0), (F, 0), (B, 6), (F, 0)],   # 饼1 白 发 条6 发     顶=发
    [(B, 5), (P, 0), (F, 0), (D, 5), (W, 2)],   # 条5 白 发 饼5 万2    顶=万2
    [(W, 4), (D, 4), (B, 8), (W, 6), (D, 3)],   # 万4 饼4 条8 万6 饼3  顶=饼3
    [(Z, 0), (W, 8), (Z, 0), (P, 0), (W, 7)],   # 中 万8 中 白 万7     顶=万7
    [(D, 7), (W, 5), (D, 9), (B, 1), (Z, 0)],   # 饼7 万5 饼9 条1 中   顶=中
    [(W, 9), (B, 9), (B, 3), (W, 3), (B, 7)],   # 万9 条9 条3 万3 条7  顶=条7
    [(Z, 0), (H, 0), (W, 1), (P, 0), (B, 4)],   # 中 花 万1 白 条4     顶=条4
    [(D, 8), (F, 0), (B, 2), (D, 2), (D, 6)],   # 饼8 发 条2 饼2 饼6   顶=饼6
]
# 全新开局，收集区全空
START_FND = (0, 0, 0)


def show_board(state):
    print('盘面（每列 底 → 顶，最右为可动牌）:')
    for i, c in enumerate(state.cols, 1):
        print(f'  列{i}: ' + ' '.join(cname(x) for x in c))
    cell_txt = ', '.join('空' if x is None else ('已锁定' if x is LOCKED else cname(x))
                         for x in state.cells)
    print(f'  暂存位: {cell_txt}')
    print(f'  桌角: 万{state.fnd[0]} 条{state.fnd[1]} 饼{state.fnd[2]}')


def main():
    start = State(BOARD, [None, None, None], START_FND)
    show_board(start)
    total = sum(len(c) for c in BOARD)
    print(f'  合计 {total} 张牌\n')

    weight = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    tl = float(sys.argv[2]) if len(sys.argv) > 2 else 240.0
    print(f'A* 搜索 (weight={weight}, 限时 {tl:.0f}s) ...', flush=True)
    path, nodes, status = solve(start, weight=weight, time_limit=tl, verbose=True)
    print(f'状态: {status}，展开 {nodes} 个节点')
    if not path:
        print('=> 未找到解法。')
        return
    ok, msg, lines = verify(start, path)
    print(f'独立校验: {"每一步合法 ✓" if ok else "非法 ✗ " + msg}   共 {len(path)} 步\n')
    if not ok:
        for l in lines[-5:]:
            print(l)
        return
    for l in lines:
        print(l)


if __name__ == '__main__':
    main()



