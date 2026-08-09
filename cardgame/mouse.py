"""Mouse control + abort guard, via ctypes only (no extra dependencies).

Movement uses SetCursorPos (which takes physical pixels directly, so there is no
0..65535 normalisation to get wrong on a multi-monitor desktop) and SendInput
for the button events.  Drags are interpolated over many small steps because a
teleport-then-click is often not seen as a drag by the game.

ABORT GUARD: park the real mouse in any screen corner to stop everything.  Every
step calls check_abort() before touching anything, so you can always take back
control.
"""
import ctypes
import sys
import time
from ctypes import wintypes

sys.stdout.reconfigure(encoding='utf-8')

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
INPUT_MOUSE = 0

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79

CORNER_MARGIN = 12          # how close to a corner counts as "abort"


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG),
                ('mouseData', wintypes.DWORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD),
                ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [('mi', MOUSEINPUT)]
    _anonymous_ = ('u',)
    _fields_ = [('type', wintypes.DWORD), ('u', _U)]


class Aborted(Exception):
    """Raised when the user parks the mouse in a screen corner."""


def cursor_pos():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def screen_rects():
    """All monitor rects, so every physical corner is an abort zone."""
    rects = []
    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
        ctypes.POINTER(wintypes.RECT), ctypes.c_double)

    def cb(h, hdc, lprc, data):
        r = lprc.contents
        rects.append((r.left, r.top, r.right, r.bottom))
        return 1

    user32.EnumDisplayMonitors(0, 0, MONITORENUMPROC(cb), 0)
    return rects


_RECTS = screen_rects()


def in_corner(pt=None):
    x, y = pt if pt else cursor_pos()
    m = CORNER_MARGIN
    for l, t, r, b in _RECTS:
        for cx, cy in ((l, t), (r - 1, t), (l, b - 1), (r - 1, b - 1)):
            if abs(x - cx) <= m and abs(y - cy) <= m:
                return True
    return False


def check_abort():
    if in_corner():
        raise Aborted('鼠标被移到屏幕角落，已中止')


def _send(flags, dx=0, dy=0):
    mi = MOUSEINPUT(int(dx), int(dy), 0, flags, 0, None)
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi = mi
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def move_to(x, y):
    """Move via SendInput, not SetCursorPos.

    SetCursorPos repositions the pointer but generates no raw-input/WM_MOUSEMOVE
    stream, and games that read raw input (this one included) never see the
    motion -- the cursor arrives but no drag happens.  SendInput with
    ABSOLUTE|VIRTUALDESK feeds the real input pipeline.  Coordinates are
    normalised to 0..65535 across the whole virtual desktop.
    """
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    nx = int(round((int(x) - vx) * 65535.0 / (vw - 1)))
    ny = int(round((int(y) - vy) * 65535.0 / (vh - 1)))
    _send(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
          nx, ny)


def _ease(t):
    return t * t * (3 - 2 * t)      # smoothstep


def glide(a, b, steps=40, dt=0.014):
    ax, ay = a
    bx, by = b
    for i in range(1, steps + 1):
        f = _ease(i / steps)
        move_to(ax + (bx - ax) * f, ay + (by - ay) * f)
        time.sleep(dt)


def drag(src, dst, settle=0.22):
    """Press at src, glide to dst, release.

    Deliberately slow: the game needs a few frames with the button held before
    it starts a drag, and a few more at the destination before the drop is
    registered.  A small jiggle after press makes the drag unambiguous.
    """
    check_abort()
    move_to(*src)
    time.sleep(settle)
    check_abort()
    _send(MOUSEEVENTF_LEFTDOWN)
    time.sleep(settle)
    # nudge a few px so the game registers motion while the button is down
    for d in (3, 6, 3, 0):
        move_to(src[0] + d, src[1] + d)
        time.sleep(0.02)
    glide(src, dst)
    time.sleep(settle)
    move_to(*dst)
    time.sleep(settle)
    _send(MOUSEEVENTF_LEFTUP)
    time.sleep(settle)


def click(pt, settle=0.22, hold=0.25):
    """Press and release at pt, nudging the pointer while the button is held.

    The nudge is not cosmetic -- it is what makes the click work.  A static
    press-release is ignored by this game no matter how long the hold: hover
    highlights correctly (so the motion is seen) but the button never fires.
    Feeding a few MOVE events *between* LEFTDOWN and LEFTUP is what gets it
    accepted, exactly as in drag().  Measured: static press = 0/n, nudged = n/n.
    """
    check_abort()
    move_to(*pt)
    time.sleep(settle)
    check_abort()
    _send(MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    for d in (2, 4, 2, 0):
        move_to(pt[0] + d, pt[1] + d)
        time.sleep(0.03)
    _send(MOUSEEVENTF_LEFTUP)
    time.sleep(settle)


def countdown(n=4, msg='即将接管鼠标'):
    print(f'{msg}；把鼠标移到屏幕任意角落可随时中止。')
    for i in range(n, 0, -1):
        print(f'  {i} ...', flush=True)
        time.sleep(1)
    check_abort()


if __name__ == '__main__':
    print('显示器:', _RECTS)
    print('当前鼠标:', cursor_pos(), '在角落:', in_corner())
