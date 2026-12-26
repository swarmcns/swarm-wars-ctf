# SPDX-License-Identifier: Apache-2.0
"""Joint-Action Minimax + Flanking Intercept CTF Bot (v2 Challenger — u527454).

Improvements over v1:
- Evaluates all legal 2-agent joint actions (a0, a1) against worst-case opponent replies.
- Coordinates Striker (flag steal + safe-lane escape) and Interceptor (home-half tag trap
  + center-packet denial) without clumping or oscillation.
- Uses BFS shortest-path maps plus 2-step lane clearance when carrying the opponent's flag.
"""

from __future__ import annotations

import json
import sys
from collections import deque

DELTAS = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))


def build_dist_map(
    walls: set[tuple[int, int]], w: int, h: int
) -> dict[tuple[int, int], dict[tuple[int, int], int]]:
    table: dict[tuple[int, int], dict[tuple[int, int], int]] = {}
    for x in range(w):
        for y in range(h):
            if (x, y) in walls:
                continue
            d: dict[tuple[int, int], int] = {(x, y): 0}
            q = deque([(x, y)])
            while q:
                cx, cy = q.popleft()
                cd = d[(cx, cy)]
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls and (nx, ny) not in d:
                        d[(nx, ny)] = cd + 1
                        q.append((nx, ny))
            table[(x, y)] = d
    return table


def legal_moves(
    pos: tuple[int, int], walls: set[tuple[int, int]], w: int, h: int
) -> list[tuple[int, tuple[int, int]]]:
    x, y = pos
    out: list[tuple[int, tuple[int, int]]] = []
    for act, (dx, dy) in enumerate(DELTAS):
        nx, ny = x + dx, y + dy
        if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls:
            out.append((act, (nx, ny)))
    return out


def main() -> None:
    init_line = sys.stdin.readline()
    if not init_line:
        return
    init = json.loads(init_line)
    team = int(init[1])
    w, h = int(init[2]), int(init[3])
    mid_x = w // 2
    my_base = (int(init[5]), int(init[6]))
    opp_base = (int(init[7]), int(init[8]))
    n_walls = int(init[9])
    walls = {(int(init[10 + 2 * i]), int(init[11 + 2 * i])) for i in range(n_walls)}
    dist_map = build_dist_map(walls, w, h)

    def dist(a: tuple[int, int], b: tuple[int, int]) -> int:
        return dist_map.get(a, {}).get(b, 99)

    def on_my_half(x: int) -> bool:
        return x < mid_x if team == 0 else x > mid_x

    def on_opp_half(x: int) -> bool:
        return x > mid_x if team == 0 else x < mid_x

    recent: list[list[tuple[int, int]]] = [[], []]
    for line in sys.stdin:
        if not line.strip():
            continue
        obs = json.loads(line)
        turn = int(obs[0])
        my_fc = int(obs[5])
        opp_fc = int(obs[8])
        my_agents = [
            ((int(obs[9]), int(obs[10])), int(obs[11])),
            ((int(obs[12]), int(obs[13])), int(obs[14])),
        ]
        enemies = [
            ((int(obs[15]), int(obs[16])), int(obs[17])),
            ((int(obs[18]), int(obs[19])), int(obs[20])),
        ]
        n_pkts = int(obs[21])
        pkts = [(int(obs[22 + 2 * i]), int(obs[23 + 2 * i])) for i in range(n_pkts)]
        pkt_set = set(pkts)

        e0_moves = [p for _, p in legal_moves(enemies[0][0], walls, w, h)]
        e1_moves = [p for _, p in legal_moves(enemies[1][0], walls, w, h)]

        carrier_enemy = enemies[my_fc - 2][0] if my_fc >= 2 else None
        intruders = [ep for ep, _ in enemies if on_my_half(ep[0])]
        threat = carrier_enemy or (
            min(intruders, key=lambda ep: dist(ep, my_base)) if intruders else None
        )

        # Assign defender vs striker cleanly
        if my_agents[0][1] and not my_agents[1][1]:
            def_idx = 1
        elif my_agents[1][1] and not my_agents[0][1]:
            def_idx = 0
        elif threat is not None:
            def_idx = 0 if dist(my_agents[0][0], threat) <= dist(my_agents[1][0], threat) else 1
        else:
            def_idx = 0 if dist(my_agents[0][0], my_base) <= dist(my_agents[1][0], my_base) else 1

        def score_agent(idx: int, pos: tuple[int, int], carrying: int) -> float:
            sc = 0.0
            if carrying:
                if pos == my_base:
                    sc += 260.0
                sc -= 9.5 * dist(pos, my_base)
                # Reward crossing back onto home half immediately
                if on_my_half(pos[0]):
                    sc += 26.0
                elif pos[0] == mid_x:
                    sc += 10.0
            elif idx != def_idx:
                # Primary striker: steal flag fast, snag packets en route
                if opp_fc == -1:
                    if pos == opp_base:
                        sc += 140.0
                    sc -= 5.8 * dist(pos, opp_base)
                if pos in pkt_set:
                    sc += 34.0
                if pkts:
                    min_p = min(dist(pos, p) for p in pkts)
                    if opp_fc != -1 or min_p <= 2:
                        sc -= 3.6 * min_p
            else:
                # Interceptor / midfielder: deny home half & harvest high-value packets
                if pos in pkt_set and (carrier_enemy is None or dist(pos, carrier_enemy) > 2):
                    sc += 30.0
                if carrier_enemy is not None:
                    # Cut off enemy flag carrier on home half
                    d_c = dist(pos, carrier_enemy)
                    sc -= 8.0 * d_c
                    if d_c == 0 and on_my_half(pos[0]):
                        sc += 140.0
                    elif d_c == 1 and on_my_half(pos[0]):
                        sc += 35.0
                elif threat is not None:
                    d_t = dist(pos, threat)
                    sc -= 6.0 * d_t
                    if d_t == 0 and on_my_half(pos[0]):
                        sc += 75.0
                else:
                    # Contest nearest packet or hold aggressive midfield choke
                    if pkts:
                        best_p = min(pkts, key=lambda p: dist(pos, p) + 0.35 * dist(p, my_base))
                        sc -= 4.2 * dist(pos, best_p)
                    else:
                        guard = (mid_x - (1 if team == 0 else -1), my_base[1])
                        if guard in walls:
                            guard = my_base
                        sc -= 2.8 * dist(pos, guard)

            # Worst-case 1-ply minimax penalty against enemy replies
            worst_adj = 0.0
            for e0p in e0_moves:
                for e1p in e1_moves:
                    adj = 0.0
                    for ep in (e0p, e1p):
                        de = dist(pos, ep)
                        if on_opp_half(pos[0]):
                            if de == 0:
                                adj -= 160.0 if carrying else 55.0
                            elif de == 1:
                                adj -= 35.0 if carrying else 8.0
                        elif on_my_half(pos[0]) and on_my_half(ep[0]):
                            if de == 0:
                                adj += 48.0
                            elif de == 1:
                                adj += 10.0
                    if adj < worst_adj:
                        worst_adj = adj
            sc += worst_adj

            # Anti-oscillation & flank tie-breaking
            if pos in recent[idx]:
                sc -= 7.5 if recent[idx][-1] == pos else 3.5
            if pos[0] == mid_x:
                sc += 0.35 if ((turn + idx) % 2 == 0 and pos[1] != my_base[1]) else 0.0
            return sc

        m0 = legal_moves(my_agents[0][0], walls, w, h)
        m1 = legal_moves(my_agents[1][0], walls, w, h)
        best_val = -1e18
        best_pair = (0, 0)

        for act0, p0 in m0:
            s0 = score_agent(0, p0, my_agents[0][1])
            for act1, p1 in m1:
                if p0 == p1:
                    continue
                if p0 == my_agents[1][0] and p1 == my_agents[0][0]:
                    continue
                val = s0 + score_agent(1, p1, my_agents[1][1])
                # Penalize double-targeting the same packet or clumping on offense
                if p0 in pkt_set and p1 in pkt_set and p0 == p1:
                    val -= 40.0
                if dist(p0, p1) <= 1 and carrier_enemy is None:
                    val -= 1.2
                # Reward flanking separation when crossing into enemy half
                if on_opp_half(p0[0]) and on_opp_half(p1[0]) and abs(p0[1] - p1[1]) >= 2:
                    val += 1.5
                if val > best_val:
                    best_val = val
                    best_pair = (act0, act1)

        recent[0].append(my_agents[0][0])
        recent[1].append(my_agents[1][0])
        if len(recent[0]) > 5:
            recent[0].pop(0)
        if len(recent[1]) > 5:
            recent[1].pop(0)

        sys.stdout.write(json.dumps([best_pair[0], best_pair[1]], separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
