"""Read the live screen and solve from wherever the game currently is.

This is the read half of closed-loop play: it never assumes a fresh deal, so it
works mid-game after the player (or the game's own auto-moves) has changed
things.

Usage:
  python live_solve.py                 grab the primary screen and solve
  python live_solve.py shot.png        solve a saved screenshot
  python live_solve.py shot.png 1.5    with an A* weight
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import solver as S
import read_board as R
import ui


def grab():
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    from PIL import ImageGrab
    im = ImageGrab.grab(all_screens=False).convert('RGB')
    return np.asarray(im).astype(int)


def show(st):
    f = lambda c: R.cname(c) if isinstance(c, tuple) else ('锁定' if c == 'LOCK' else '空')
    print('盘面（底 → 顶，最右为可动牌）:')
    for i, c in enumerate(st['cols'], 1):
        print(f'  列{i}: ' + (' '.join(R.cname(x) for x in c) if c else '(空)'))
    print(f"  暂存位: {', '.join(f(c) for c in st['cells'])}")
    print(f"  桌角  : 万{st['fnd']['W']} 条{st['fnd']['B']} 饼{st['fnd']['D']}"
          f"   (槽位 {st['fnd_slot']})")
    print(f"  花牌  : {'已归位' if st['flower'] else '未出现'}")
    c = st['census']
    tag = '✓' if c['ok'] else '✗'
    print(f"  清点  : 牌桌{c['tableau']} + 暂存{c['cells']} + 已收{c['collected']}"
          f" + 花{c['flower']} + 锁定{c['locked_sets']}组 = {c['total']}/40 {tag}")


def main():
    args = [a for a in sys.argv[1:]]
    path = None
    weight = 1.5
    for a in args:
        try:
            weight = float(a)
        except ValueError:
            path = a

    a = grab() if path is None else None
    st = ui.read_state(path if path else a)
    show(st)
    if not st['census']['ok']:
        print('\n✗ 清点不平，读图可能有误，先别执行任何操作。')
        return

    cells = [None if c is None else ('LOCK' if c == 'LOCK' else c)
             for c in st['cells']]
    cells = [S.LOCKED if c == 'LOCK' else c for c in cells]
    start = S.State(st['cols'], cells,
                    (st['fnd']['W'], st['fnd']['B'], st['fnd']['D']))

    print(f'\nA* 求解 (weight={weight}) ...', flush=True)
    path_, nodes, status = S.solve(start, weight=weight, time_limit=240)
    print(f'状态: {status}，展开 {nodes} 节点')
    if not path_:
        print('=> 从当前局面找不到解法。')
        return
    ok, msg, lines = S.verify(start, path_)
    print(f'校验: {"每步合法 ✓" if ok else "✗ " + msg}   共 {len(path_)} 步\n')
    for l in lines:
        print(l)


if __name__ == '__main__':
    main()
