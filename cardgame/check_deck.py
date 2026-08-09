"""Validate that BOARD is a complete, legal Shenzhen Solitaire deal."""
import sys
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')
import solver as S

cards = [c for col in S.BOARD for c in col]
cnt = Counter(cards)
print(f'牌数: {len(cards)}  (列长度: {[len(c) for c in S.BOARD]})')

problems = []
for suit, name in S.SUITS.items():
    for v in range(1, 10):
        n = cnt[(suit, v)]
        placed = 1 if S.START_FND[S.FIDX[suit]] >= v else 0
        if n + placed != 1:
            problems.append(f'{name}{v}: 场上{n} + 已归位{placed} = {n+placed}')
for d, name in S.DRAGONS.items():
    n = cnt[(d, 0)]
    if n != 4:
        problems.append(f'{name}: {n} 张 (应为 4)')
nflower = sum(1 for c in cards if S.is_flower(c))
if nflower > 1:
    problems.append(f'花: {nflower} 张 (最多 1)')

expected = 27 - sum(S.START_FND) + 12 + nflower
print(f'期望场上牌数: {expected}')
if problems:
    print('\n❌ 牌组有问题:')
    for p in problems:
        print('  ', p)
else:
    print('✓ 牌组完整：万/条/饼 各 1-9 齐全，中/发/白 各 4 张')

print('\n盘面（底 → 顶，最右为可动牌）:')
for i, col in enumerate(S.BOARD, 1):
    print(f'  列{i}: ' + ' '.join(S.cname(x) for x in col))
print('顶部可动牌:', ' '.join(S.cname(c[-1]) for c in S.BOARD if c))
