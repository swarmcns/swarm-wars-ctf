# SPDX-License-Identifier: Apache-2.0
"""Par Bot #3 (Minimax): tactical lookahead evaluator with threat & intercept scoring."""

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


def neighbors(pos: tuple[int, int], walls: set[tuple[int, int]], w: int, h: int) -> list[tuple[int, tuple[int, int]]]:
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
    team = init[1]
    w, h = init[2], init[3]
    mid_x = w // 2
    my_base = (init[5], init[6])
    opp_base = (init[7], init[8])
    n_walls = init[9]
    walls = {(init[10 + 2 * i], init[11 + 2 * i]) for i in range(n_walls)}
    dist_map = build_dist_map(walls, w, h)

    def dist(a: tuple[int, int], b: tuple[int, int]) -> int:
        return dist_map[a].get(b, 99)

    def on_my_half(x: int) -> bool:
        return x < mid_x if team == 0 else x > mid_x

    def on_opp_half(x: int) -> bool:
        return x > mid_x if team == 0 else x < mid_x

    recent: list[list[tuple[int, int]]] = [[], []]
    for line in sys.stdin:
        if not line.strip():
            continue
        obs = json.loads(line)
        turn = obs[0]
        my_fc = obs[5]
        opp_fc = obs[8]
        my_agents = [((obs[9], obs[10]), obs[11]), ((obs[12], obs[13]), obs[14])]
        enemies = [((obs[15], obs[16]), obs[17]), ((obs[18], obs[19]), obs[20])]
        n_pkts = obs[21]
        pkts = [(obs[22 + 2 * i], obs[23 + 2 * i]) for i in range(n_pkts)]
        pkt_set = set(pkts)

        # Precompute legal enemy responses for 1-ply minimax worst-case check
        e0_moves = [p for _, p in neighbors(enemies[0][0], walls, w, h)]
        e1_moves = [p for _, p in neighbors(enemies[1][0], walls, w, h)]

        # Assign roles dynamically: closest defender to threat intercepts; other strikes
        my_flag_carrier_pos = enemies[my_fc - 2][0] if my_fc >= 2 else None
        threat_pos = my_flag_carrier_pos
        if threat_pos is None:
            intruders = [ep for ep, _ in enemies if on_my_half(ep[0])]
            if intruders:
                threat_pos = min(intruders, key=lambda ep: dist(ep, my_base))

        if threat_pos is not None:
            d0 = dist(my_agents[0][0], threat_pos)
            d1 = dist(my_agents[1][0], threat_pos)
            if my_agents[0][1]:
                def_idx = 1
            elif my_agents[1][1]:
                def_idx = 0
            else:
                def_idx = 0 if d0 <= d1 else 1
        else:
            def_idx = 0 if dist(my_agents[0][0], my_base) <= dist(my_agents[1][0], my_base) else 1

        def score_position(
            idx: int,
            pos: tuple[int, int],
            carrying: int,
            other_pos: tuple[int, int],
        ) -> float:
            # Immediate reward for capturing or stealing flag / picking up packet
            sc = 0.0
            if carrying:
                if pos == my_base:
                    sc += 120.0
                sc -= 6.5 * dist(pos, my_base)
            elif idx != def_idx:
                if opp_fc == -1:
                    if pos == opp_base:
                        sc += 95.0
                    sc -= 4.2 * dist(pos, opp_base)
                if pos in pkt_set:
                    sc += 24.0
                if pkts:
                    min_p = min(dist(pos, p) for p in pkts)
                    if opp_fc != -1 or min_p <= 3:
                        sc -= 3.2 * min_p
            else:
                # Defender / tactical midfielder
                if pos in pkt_set and (threat_pos is None or dist(pos, threat_pos) > 2):
                    sc += 22.0
                if threat_pos is not None:
                    d_thr = dist(pos, threat_pos)
                    sc -= 5.0 * d_thr
                    if my_flag_carrier_pos is not None and d_thr == 0 and on_my_half(pos[0]):
                        sc += 80.0
                else:
                    # Patrol high-value midpoint defending flag and contesting center packets
                    guard_pt = (mid_x - (1 if team == 0 else -1), my_base[1])
                    if guard_pt in walls:
                        guard_pt = my_base
                    if pkts:
                        best_center_p = min(pkts, key=lambda p: dist(pos, p))
                        sc -= 3.4 * dist(pos, best_center_p)
                    else:
                        sc -= 2.2 * dist(pos, guard_pt)

            # Worst-case minimax penalty vs opponent's best reply (tagging / danger)
            worst_adj = 0.0
            for e0p in e0_moves:
                for e1p in e1_moves:
                    adj = 0.0
                    for ep in (e0p, e1p):
                        if on_opp_half(pos[0]):
                            de = dist(pos, ep)
                            if de == 0:
                                adj -= 100.0 if carrying else 38.0
                            elif de == 1 and carrying:
                                adj -= 18.0
                        elif on_my_half(pos[0]) and on_my_half(ep[0]):
                            de = dist(pos, ep)
                            if de == 0:
                                adj += 34.0
                            elif de == 1:
                                adj += 6.0
                    if adj < worst_adj:
                        worst_adj = adj
            sc += worst_adj

            # Anti-oscillation penalty breaks center-column stalemates cleanly
            if pos in recent[idx]:
                sc -= 6.0 if recent[idx][-1] == pos else 3.0
            # Slight flank preference when approaching mid column with an enemy nearby
            if pos[0] == mid_x and any(ep[0] == mid_x for ep, _ in enemies):
                sc += 0.25 if ((turn + idx) % 2 == 0 and pos[1] < my_base[1]) else 0.0
            # Slight penalty for overlapping partner or crowding
            if pos == other_pos:
                sc -= 50.0
            return sc

        m0 = neighbors(my_agents[0][0], walls, w, h)
        m1 = neighbors(my_agents[1][0], walls, w, h)
        best_val = -1e18
        best_pair = (0, 0)
        for act0, p0 in m0:
            for act1, p1 in m1:
                if p0 == p1:
                    continue
                if p0 == my_agents[1][0] and p1 == my_agents[0][0]:
                    continue
                val = score_position(0, p0, my_agents[0][1], p1) + score_position(1, p1, my_agents[1][1], p0)
                # Avoid leaving both agents clumped near same non-base packet
                if dist(p0, p1) == 1 and threat_pos is None and not my_agents[0][1] and not my_agents[1][1]:
                    val -= 0.4
                # Deterministic tie-break prefers advancing forward
                if val > best_val:
                    best_val = val
                    best_pair = (act0, act1)

        recent[0].append(my_agents[0][0])
        recent[1].append(my_agents[1][0])
        if len(recent[0]) > 4:
            recent[0].pop(0)
        if len(recent[1]) > 4:
            recent[1].pop(0)

        sys.stdout.write(json.dumps([best_pair[0], best_pair[1]], separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
