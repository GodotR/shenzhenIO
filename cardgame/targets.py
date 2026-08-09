"""Draw every FIXED click target on a real screenshot, for eyeball verification
before any mouse takeover.

Unlike dryrun.py (whose later frames are drawn on a stale board), everything
here is genuinely verifiable against the screenshot: these coordinates do not
depend on game state.

Usage:  python targets.py [screenshot.png]
"""
import sys
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding='utf-8')

import ui
import read_board as R

CY = (80, 230, 255)
MG = (255, 90, 220)
YE = (255, 220, 60)
GR = (60, 255, 120)
WH = (255, 255, 255)


def mark(d, xy, colour, text, r=22):
    x, y = xy
    d.ellipse([x - r, y - r, x + r, y + r], outline=colour, width=5)
    d.line([x - r - 10, y, x + r + 10, y], fill=colour, width=2)
    d.line([x, y - r - 10, x, y + r + 10], fill=colour, width=2)
    for dx, dy in ((2, 2), (-2, -2), (2, -2), (-2, 2)):
        d.text((x + r + 8 + dx, y - 8 + dy), text, fill=(0, 0, 0))
    d.text((x + r + 8, y - 8), text, fill=colour)


def main():
    shot = sys.argv[1] if len(sys.argv) > 1 else 'full_screen.png'
    img = Image.open(shot).convert('RGB')
    d = ImageDraw.Draw(img)

    for i, x in enumerate(ui.CELL_X):
        mark(d, (x, ui.TOP_Y), CY, f'cell{i+1}')
    for dr, xy in ui.DRAGON_BTN.items():
        mark(d, xy, MG, f'btn {R.NAMES[dr]}')
    mark(d, ui.FLOWER_XY, YE, 'flower')
    for i, x in enumerate(ui.FND_X):
        mark(d, (x, ui.TOP_Y), GR, f'fnd {"万条饼"[i]}')

    # tableau: column centre + every card row position, for a 5-card column
    cols = R.read(shot)
    for ci, c in enumerate(cols):
        cx = ui.col_centre_x(ci)
        d.line([cx, ui.TABLEAU_TOP - 14, cx, ui.TABLEAU_TOP + 300],
               fill=(255, 255, 255), width=1)
        for idx in range(len(c)):
            y = ui.card_y(len(c), idx)
            r = 9
            d.ellipse([cx - r, y - r, cx + r, y + r], outline=YE, width=3)
            for dx, dy in ((1, 1), (-1, -1)):
                d.text((cx + 14 + dx, y - 7 + dy), R.cname(c[idx]), fill=(0, 0, 0))
            d.text((cx + 14, y - 7), R.cname(c[idx]), fill=WH)
        dy_ = ui.drop_y(len(c))
        d.rectangle([cx - 26, dy_ - 6, cx + 26, dy_ + 6], outline=(255, 80, 80),
                    width=3)

    out = 'targets_overlay.png'
    img.save(out)
    print(f'已写入 {out}')
    print('\n固定点位:')
    for i, x in enumerate(ui.CELL_X):
        print(f'  暂存位{i+1}   ({x}, {ui.TOP_Y})')
    for dr, xy in ui.DRAGON_BTN.items():
        print(f'  按钮 {R.NAMES[dr]}    {xy}')
    print(f'  花牌格     {ui.FLOWER_XY}')
    for i, x in enumerate(ui.FND_X):
        print(f'  桌角 {"万条饼"[i]}    ({x}, {ui.TOP_Y})')
    print('\n列中心 x:', [ui.col_centre_x(i) for i in range(8)])
    print('第 idx 张牌的 y:', [ui.card_y(5, i) for i in range(5)])


if __name__ == '__main__':
    main()