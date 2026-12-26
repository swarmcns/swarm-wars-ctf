# SPDX-License-Identifier: Apache-2.0
"""Tactical 2-agent Packet CTF bot (Season 0 Founding Entry — u527454).

Strategy:
- Precomputes all-pairs BFS shortest-path distances over the seeded grid.
- Dynamically assigns Striker (flag capture + opportunistic packet sweep) and
  Interceptor (guards home base, cuts off enemy flag carrier, escorts friendly carrier).
- Uses 1-ply danger avoidance on enemy territory to prevent getting tagged while carrying.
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


def legal_moves(pos: tuple[int, int], walls: set[tuple[int, int]], w: int, h: int) -> list[tuple[int, tuple[int, int]]]:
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

    prev_pos: list[tuple[int, int] | None] = [None, None]
    for line in sys.stdin:
        if not line.strip():
            continue
        obs = json.loads(line)
        my_fc = int(obs[5])
        opp_fc = int(obs[8])
        my_agents = [((int(obs[9]), int(obs[10])), int(obs[11])), ((int(obs[12]), int(obs[13])), int(obs[14]))]
        enemies = [((int(obs[15]), int(obs[16])), int(obs[17])), ((int(obs[18]), int(obs[19])), int(obs[20]))]
        n_pkts = int(obs[21])
        pkts = [(int(obs[22 + 2 * i]), int(obs[23 + 2 * i])) for i in range(n_pkts)]
        pkt_set = set(pkts)

        carrier_enemy = enemies[my_fc - 2][0] if my_fc >= 2 else None
        intruders = [ep for ep, _ in enemies if on_my_half(ep[0])]
        threat = carrier_enemy or (min(intruders, key=lambda ep: dist(ep, my_base)) if intruders else None)

        if my_agents[0][1] and not my_agents[1][1]:
            def_idx = 1
        elif my_agents[1][1] and not my_agents[0][1]:
            def_idx = 0
        elif threat is not None:
            def_idx = 0 if dist(my_agents[0][0], threat) <= dist(my_agents[1][0], threat) else 1
        else:
            def_idx = 0 if dist(my_agents[0][0], my_base) <= dist(my_agents[1][0], my_base) else 1

        chosen: list[int] = [0, 0]
        next_coords: list[tuple[int, int]] = [my_agents[0][0], my_agents[1][0]]

        for idx in (0, 1):
            cur, carrying = my_agents[idx]
            best_act = 0
            best_score = -1e9
            for act, npos in legal_moves(cur, walls, w, h):
                sc = 0.0
                if carrying:
                    if npos == my_base:
                        sc += 200.0
                    sc -= 8.0 * dist(npos, my_base)
                    if on_opp_half(npos[0]):
                        nearest_e = min(dist(npos, ep) for ep, _ in enemies)
                        if nearest_e <= 1:
                            sc -= 90.0
                        elif nearest_e == 2:
                            sc -= 20.0
                elif idx == def_idx and threat is not None:
                    sc -= 6.5 * dist(npos, threat)
                    if npos == threat and on_my_half(npos[0]):
                        sc += 75.0
                else:
                    if opp_fc == -1:
                        sc -= 5.2 * dist(npos, opp_base)
                        if npos == opp_base:
                            sc += 110.0
                    if npos in pkt_set:
                        sc += 28.0
                    elif pkts:
                        sc -= 1.4 * min(dist(npos, pk) for pk in pkts)
                    if on_opp_half(npos[0]):
                        nearest_e = min(dist(npos, ep) for ep, _ in enemies)
                        if nearest_e <= 1:
                            sc -= 45.0
                if prev_pos[idx] == npos and act != 0:
                    sc -= 2.5
                if idx == 1 and npos == next_coords[0]:
                    sc -= 3.0
                if sc > best_score:
                    best_score = sc
                    best_act = act
                    next_coords[idx] = npos
            chosen[idx] = best_act
            prev_pos[idx] = cur

        sys.stdout.write(json.dumps(chosen) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
