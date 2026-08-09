"""Audit free-cell occupancy at every dragon collection, and prove the
'stash full => cannot collect' rule is respected throughout the solution."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import solver as S

start = S.State(S.BOARD, [None, None, None], S.START_FND)
path, nodes, status = S.solve(start, weight=1.2, time_limit=300)
assert status == 'solved', status
ok, msg, lines = S.verify(start, path)
print(f'verify: {ok} ({msg}), {len(path)} steps, {nodes} nodes\n')

st = start
max_loose = 0
for n, label in enumerate(path, 1):
    if label[0] == 'dragon':
        d = label[1]
        cells = ['空' if x is None else ('锁定' if x is S.LOCKED else S.cname(x))
                 for x in st.cells]
        exposed = [i + 1 for i, c in enumerate(st.cols) if c and c[-1][0] == d]
        incell = [i + 1 for i, x in enumerate(st.cells)
                  if x is not None and x is not S.LOCKED and x[0] == d]
        free = [i + 1 for i, x in enumerate(st.cells) if x is None]
        print(f'step {n:2d}  收集 {S.DRAGONS[d]}')
        print(f'   暂存位: {cells}  -> 空位 {free if free else "无"}')
        print(f'   4 张分布: 列顶 {exposed}' + (f' + 暂存位 {incell}' if incell else ''))
        assert len(exposed) + len(incell) == 4, 'not all four exposed!'
        assert free or incell, 'RULE VIOLATION: stash full, cannot collect'
        print('   ✓ 有可用暂存格')
    loose = sum(1 for x in st.cells if x is not None and x is not S.LOCKED)
    max_loose = max(max_loose, loose)
    st, _ = S.step(st, label, n)

print(f'\n全程暂存位最多同时占用 {max_loose}/3 个（不含锁定格）')
print(f'终局: 桌角={st.fnd}  列全空={not any(st.cols)}  '
      f'暂存位={["锁定" if x is S.LOCKED else x for x in st.cells]}')
print('所有收集动作均满足“暂存区有空格”约束 ✓')
