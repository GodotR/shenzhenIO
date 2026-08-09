"""Is the board still solvable under the STRICT reading of the stash rule:
collection requires a genuinely EMPTY free cell (a dragon already sitting in a
cell does not count as usable space)?"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import solver as S

# --- strict rule patch ---
def dragon_ready_strict(state, d):
    exposed = sum(1 for c in state.cols if c and c[-1][0] == d)
    in_cell = sum(1 for x in state.cells
                  if x is not None and x is not S.LOCKED and x[0] == d)
    if exposed + in_cell != 4:
        return False
    return any(x is None for x in state.cells)      # must have a truly empty cell

_orig_ready = S.dragon_ready
_orig_step = S.step

def step_strict(st, label, n=0):
    if label[0] == 'dragon':
        d = label[1]
        if not any(x is None for x in st.cells):
            raise ValueError(f'step {n}: STRICT — no empty cell, cannot collect '
                             f'{S.DRAGONS[d]}')
    return _orig_step(st, label, n)

S.dragon_ready = dragon_ready_strict
S.step = step_strict

start = S.State(S.BOARD, [None, None, None], S.START_FND)
for w in (1.0, 1.5, 2.5):
    path, nodes, status = S.solve(start, weight=w, time_limit=150)
    if path:
        ok, msg, lines = S.verify(start, path)
        print(f'weight={w}: {status}, {len(path)} steps, verify={ok} ({msg}), '
              f'{nodes} nodes')
        if ok:
            print('\n严格规则下的解法:')
            for l in lines:
                print(l)
            break
    else:
        print(f'weight={w}: {status} after {nodes} nodes')
