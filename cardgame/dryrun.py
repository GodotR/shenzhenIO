"""Dry run: draw every planned move onto the screenshot instead of moving the
mouse.  Nothing is clicked -- this only produces images to eyeball.

Output: dryrun/step_NN.png, each showing the grab point, the drop point and an
arrow between them, plus a caption.

Usage:  python dryrun.py [screenshot.png] [weight] [time_limit]
"""
import os
import sys
import shutil
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding='utf-8')

import solver as S
import ui
import read_board as R

OUT = 'dryrun'
GREEN = (60, 255, 120)
RED = (255, 70, 70)
YELLOW = (255, 220, 60)
WHITE = (255, 255, 255)


def ring(d, xy, colour, r=26, w=5):
    x, y = xy
    d.ellipse([x - r, y - r, x + r, y + r], outline=colour, width=w)


def arrow(d, p, q, colour, w=6):
    d.line([p, q], fill=colour, width=w)
    # arrowhead
    import math
    ang = math.atan2(q[1] - p[1], q[0] - p[0])
    for s in (2.6, -2.6):
        d.line([q, (q[0] + 30 * math.cos(ang + s),
                    q[1] + 30 * math.sin(ang + s))], fill=colour, width=w)


def banner(d, text, y=40):
    # crude shadowed text so it reads over any background
    for dx, dy in ((2, 2), (-2, -2), (2, -2), (-2, 2)):
        d.text((40 + dx, y + dy), text, fill=(0, 0, 0))
    d.text((40, y), text, fill=WHITE)


def main():
    shot = sys.argv[1] if len(sys.argv) > 1 else 'full_screen.png'
    weight = float(sys.argv[2]) if len(sys.argv) > 2 else 1.2
    tl = float(sys.argv[3]) if len(sys.argv) > 3 else 260.0

    cols = R.read(shot)
    start = S.State(cols, [None, None, None], (0, 0, 0))
    print('读到的盘面:')
    for i, c in enumerate(cols, 1):
        print(f'  列{i}: ' + ' '.join(R.cname(x) for x in c))

    print(f'\n求解 (weight={weight}) ...', flush=True)
    path, nodes, status = S.solve(start, weight=weight, time_limit=tl)
    if not path:
        print(f'未找到解法: {status}')
        return
    ok, msg, lines = S.verify(start, path)
    print(f'{status}, {len(path)} 步, 校验={"✓" if ok else "✗ " + msg}\n')
    if not ok:
        return

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    base = Image.open(shot).convert('RGB')
    st = start
    real = 0
    for n, label in enumerate(path, 1):
        kind, pts, note = ui.move_coords(st, label)
        st, desc = S.step(st, label, n)

        img = base.copy()
        d = ImageDraw.Draw(img)
        if kind == 'drag':
            ring(d, pts[0], GREEN)
            ring(d, pts[1], RED)
            arrow(d, pts[0], pts[1], YELLOW)
            real += 1
        elif kind == 'click':
            ring(d, pts[0], RED, r=40, w=7)
            real += 1
        else:
            ring(d, pts[0], YELLOW, r=34, w=4)
        tag = {'drag': '拖动', 'click': '点击', 'auto': '自动'}[kind]
        cap = f'{n:2d}/{len(path)}  [{tag}] {desc}'
        if note:
            cap += f'   ({note})'
        banner(d, cap)
        img.save(os.path.join(OUT, f'step_{n:02d}.png'))
        print(f'{n:2d}. [{tag}] {desc}'
              + (f'   ({note})' if note else '')
              + f'   {pts[0]}' + (f' -> {pts[1]}' if len(pts) > 1 else ''))

    print(f'\n{len(path)} 步中需要真实操作 {real} 步，其余是游戏自动完成。')
    print(f'预览图已写入 {OUT}/')


if __name__ == '__main__':
    main()