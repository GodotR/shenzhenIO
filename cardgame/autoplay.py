"""Closed-loop autoplay: screenshot -> read -> solve -> execute ONE move -> repeat.

Why closed-loop instead of replaying a 47-step list: the game performs its own
moves (the flower flies home, and numbered cards may be auto-collected).  Any
open-loop replay desyncs the moment that happens and the next drag grabs the
wrong card.  Re-solving from what is actually on screen is immune to whatever
the auto-collect policy turns out to be, and it self-corrects a missed drag.

Safety:
  * park the mouse in any screen corner to abort (checked before every action)
  * --steps N   stop after N executed moves (default 1, i.e. try one and stop)
  * refuses to act when the 40-card census does not balance

Usage:
  python autoplay.py                  # execute a single move, then stop
  python autoplay.py --steps 5
  python autoplay.py --steps 999      # play to the end
  python autoplay.py --dry            # decide and print, never touch the mouse
"""
import argparse
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')

import numpy as np

import mouse
import read_board as R
import solver as S
import ui

SETTLE = 0.55          # give the game time to animate before re-reading


def grab():
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    from PIL import ImageGrab
    return np.asarray(ImageGrab.grab(all_screens=False).convert('RGB')).astype(int)


def to_state(st):
    cells = [S.LOCKED if c == 'LOCK' else (c if isinstance(c, tuple) else None)
             for c in st['cells']]
    return S.State(st['cols'], cells,
                   (st['fnd']['W'], st['fnd']['B'], st['fnd']['D']))


def describe(st):
    f = lambda c: (R.cname(c) if isinstance(c, tuple)
                   else ('锁定' if c == 'LOCK' else '空'))
    parts = [f'桌角 万{st["fnd"]["W"]} 条{st["fnd"]["B"]} 饼{st["fnd"]["D"]}',
             '暂存 ' + '/'.join(f(c) for c in st['cells']),
             f'牌桌 {sum(len(c) for c in st["cols"])} 张']
    return '   '.join(parts)


def first_real_move(state, path):
    """Skip leading forced moves the game performs itself.

    'flower' always flies home on its own.  Foundation plays MAY be automatic --
    we cannot know the policy, so we attempt them and let the next screenshot
    tell us what actually happened.
    """
    for i, label in enumerate(path):
        if label[0] == 'flower':
            continue
        return i, label
    return None, None


def fnd_target(st, card):
    """Screen x of the foundation for this suit.

    The three slots are NOT bound to fixed suits -- they fill in the order suits
    are first played.  Use the slot this suit already occupies; if the suit has
    no slot yet, use one that is still empty.
    """
    suit = card[0]
    if suit in st['fnd_slot']:
        return ui.FND_X[st['fnd_slot'][suit]]
    used = set(st['fnd_slot'].values())
    for i in range(len(ui.FND_X)):
        if i not in used:
            return ui.FND_X[i]
    return ui.FND_X[ui.FND_OF_SUIT[suit]]


def plan_action(st, state, label):
    """(kind, points, note) for a move, using live slot assignments."""
    kind, pts, note = ui.move_coords(state, label)
    if label[0] == 'fnd':
        card = label[3]
        pts = [pts[0], (fnd_target(st, card), ui.TOP_Y)]
    return kind, pts, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--steps', type=int, default=1,
                    help='最多执行多少步（每局重新计数）')
    ap.add_argument('--games', type=int, default=1,
                    help='连续打几局；打完一局自动点「新游戏」')
    ap.add_argument('--weight', type=float, default=1.6)
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--limit', type=float, default=90.0)
    args = ap.parse_args()

    if not args.dry:
        what = (f'准备连打 {args.games} 局' if args.games > 1
                else f'准备执行 {args.steps} 步')
        mouse.countdown(4, what)

    wins = losses = 0
    for game in range(1, args.games + 1):
        if args.games > 1:
            print(f'\n===== 第 {game}/{args.games} 局 =====')
        outcome = play_one(args)
        if outcome == 'won':
            wins += 1
        elif outcome in ('abort', 'dry'):
            # 'abort' = user pulled the plug or the table vanished; 'dry' = the
            # plan was printed and there is nothing further to simulate.
            break
        else:
            # 'stuck' (no solution / bad read) or 'limit' (--steps exhausted)
            losses += 1
        if game < args.games:
            if not new_game(args):
                break
    if args.games > 1:
        print(f'\n战绩: {wins} 胜 / {losses} 未通关')


def new_game(args):
    """Click 新游戏 and wait for a fresh 40-card deal to appear."""
    try:
        a = grab()
    except Exception as e:
        print(f'✗ 截图失败: {e}')
        return False
    _, newgame = ui.find_buttons(a)
    print(f'  点击「新游戏」 {newgame}')
    if args.dry:
        return True
    try:
        mouse.click(newgame)
    except mouse.Aborted as e:
        print(f'\n■ {e}')
        return False
    # Wait for the deal to land.  Cards fly in over ~1s, so reads during the
    # animation legitimately fail or come up short -- keep polling.
    #
    # The fresh table is NOT 40 cards.  The instant the deal lands the game
    # auto-plays whatever it exposed: a 花 flies to the top slot, and any
    # exposed 1 goes straight to its foundation -- which can then cascade
    # (collecting 万1 exposes the 万2 sitting underneath it, which is collected
    # in turn).  The tableau can therefore legitimately sit at 36-39 cards, so
    # a "≥39 cards on the table" readiness test hangs forever whenever the deal
    # exposed two 1s (or a 1 plus the flower).  The 40-card census is the right
    # signal: it already counts the auto-collected cards in the foundation
    # heights and the flower slot, so census==40 means exactly "every card is
    # readable and nothing is still in flight".
    last = None
    for _ in range(30):
        time.sleep(0.4)
        try:
            st = ui.read_state(grab())
        except (R.TableNotFound, ValueError) as e:
            last = f'{type(e).__name__}'
            continue
        n = sum(len(c) for c in st['cols'])
        last = f'牌桌 {n} 张, 清点 {st["census"]["total"]}/40'
        if st['census']['ok']:
            print(f'  新局已就绪（{last}）')
            return True
    print(f'✗ 等待新局超时（最后看到: {last}）。')
    return False


def play_one(args):
    """Play the current deal. Returns 'won' | 'stuck' | 'abort'."""

    done = 0
    last_key = None
    stalls = 0
    for turn in range(1, args.steps + 1):
        mouse.check_abort()
        st = None
        # The game animates: cards fly to the foundations, and on a win the whole
        # table sweeps clear.  A read taken mid-flight is legitimately broken (a
        # card in transit has no readable glyph, and the census comes up short),
        # so a single bad read means "look again", not "give up".  Both failures
        # were seen live: 「列6 行1 读不到字形」 right after the winning collect,
        # and 「清点 13/40」 mid-cascade.
        for attempt in range(6):
            mouse.check_abort()
            a = grab()
            # a cleared felt means the game was won: no cards anywhere, so the
            # 40-card census does not apply and read_state would see 0 cards
            if ui.board_is_empty(a):
                print('🎉 通关！')
                return 'won'
            try:
                cand = ui.read_state(a)
            except R.TableNotFound as e:
                print(f'✗ {e}')
                return 'abort'
            except ValueError as e:
                if attempt == 5:
                    print(f'✗ 读图失败: {e}')
                    return 'stuck'
                time.sleep(0.45)
                continue
            if ui.is_cleared(cand):
                print('🎉 通关！')
                return 'won'
            if cand['census']['ok']:
                st = cand
                break
            if attempt == 5:
                t = cand['census']['total']
                print(f'✗ 清点 {t}/40 连续 6 次不平，停手。读图可能有误。')
                return 'stuck'
            time.sleep(0.45)
        if st is None:
            return 'stuck'
        print(f'\n[{turn}] {describe(st)}')

        state = to_state(st)
        if state.won():
            print('🎉 已通关。')
            return 'won'

        # if the board has not changed after an executed move, the drag missed.
        # (In --dry mode no move is ever executed, so the board is not expected
        # to change -- skip the check there entirely.)
        if not args.dry:
            key = state.key()
            if key == last_key:
                stalls += 1
                if stalls >= 2:
                    print('✗ 连续两次操作后盘面没有变化，说明拖动没被游戏接受，停手。')
                    return 'stuck'
            else:
                stalls = 0
            last_key = key

        path, nodes, status = S.solve(state, weight=args.weight,
                                      time_limit=args.limit)
        if not path:
            print(f'✗ 从当前局面找不到解法 ({status})，停手。')
            return 'stuck'
        ok, msg, _ = S.verify(state, path)
        if not ok:
            print(f'✗ 解法自检失败: {msg}，停手。')
            return 'stuck'

        idx, label = first_real_move(state, path)
        if label is None:
            print('  剩下全是游戏自动完成的步骤，等待…')
            time.sleep(SETTLE)
            continue

        # replay any skipped forced moves so coordinates match this label
        sim = state
        for l in path[:idx]:
            sim, _ = S.step(sim, l)
        kind, pts, note = plan_action(st, sim, label)
        _, desc = S.step(sim, label)

        tail = f'  (还需 {len(path)} 步)'
        print(f'  → [{kind}] {desc}{tail}')
        print(f'     {pts[0]}' + (f' → {pts[1]}' if len(pts) > 1 else ''))

        if args.dry:
            # No mouse, so the screen never changes.  Re-reading it would replay
            # this same turn forever, which tells us nothing.  In dry mode just
            # print the whole remaining plan once and stop.
            print(f'\n  余下 {len(path)} 步计划:')
            sim = state
            for i, l in enumerate(path, 1):
                sim, d = S.step(sim, l)
                print(f'    {i:2d}. {d}')
            return 'dry'

        try:
            if kind == 'drag':
                mouse.drag(pts[0], pts[1])
            elif kind == 'click':
                mouse.click(pts[0])
            else:
                time.sleep(SETTLE)
                continue
        except mouse.Aborted as e:
            print(f'\n■ {e}')
            return 'abort'
        done += 1
        time.sleep(SETTLE)

    # fell out of the loop: --steps was exhausted, not a win and not stuck
    print(f'\n执行了 {done} 步，达到步数上限。')
    return 'limit'


if __name__ == '__main__':
    try:
        main()
    except mouse.Aborted as e:
        print(f'\n■ {e}')
