# SPDX-License-Identifier: Apache-2.0
"""Par Bot #2 (Defensive): pairs a dedicated home defender with a packet runner."""

from __future__ import annotations

import json
import sys
from collections import deque

DELTAS = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))


def bfs_dist(
    start: tuple[int, int],
    walls: set[tuple[int, int]],
    w: int,
    h: int,
) -> dict[tuple[int, int], int]:
    dist = {start: 0}
    q = deque([start])
    while q:
        cx, cy = q.popleft()
        d = dist[(cx, cy)]
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls and (nx, ny) not in dist:
                dist[(nx, ny)] = d + 1
                q.append((nx, ny))
    return dist


def bfs_step(
    start: tuple[int, int],
    goal: tuple[int, int],
    walls: set[tuple[int, int]],
    w: int,
    h: int,
    avoid: set[tuple[int, int]] | None = None,
) -> int:
    if start == goal:
        return 0
    blocked = walls if not avoid else (walls | (avoid - {start, goal}))
    q = deque([(start, 0)])
    visited = {start}
    while q:
        (cx, cy), first_act = q.popleft()
        for act in (1, 2, 3, 4):
            dx, dy = DELTAS[act]
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in blocked or (nx, ny) in visited:
                continue
            step_act = act if first_act == 0 else first_act
            if (nx, ny) == goal:
                return step_act
            visited.add((nx, ny))
            q.append(((nx, ny), step_act))
    if avoid:
        return bfs_step(start, goal, walls, w, h, None)
    return 0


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
    patrol_spot = (my_base[0] + (2 if team == 0 else -2), my_base[1])
    if patrol_spot in walls:
        patrol_spot = (my_base[0] + (1 if team == 0 else -1), my_base[1])

    prev_positions: list[tuple[int, int] | None] = [None, None]
    for line in sys.stdin:
        if not line.strip():
            continue
        obs = json.loads(line)
        my_fc = obs[5]
        opp_fc = obs[8]
        a0 = (obs[9], obs[10], obs[11])
        a1 = (obs[12], obs[13], obs[14])
        enemies = [(obs[15], obs[16], obs[17]), (obs[18], obs[19], obs[20])]
        n_pkts = obs[21]
        pkts = [(obs[22 + 2 * i], obs[23 + 2 * i]) for i in range(n_pkts)]

        def on_my_half(x: int) -> bool:
            return x < mid_x if team == 0 else x > mid_x

        # Agent 0: dedicated defender / interceptor
        a0_pos = (a0[0], a0[1])
        if a0[2]:
            act0 = bfs_step(a0_pos, my_base, walls, w, h)
        else:
            threats = [e for e in enemies if e[2] or on_my_half(e[0])]
            if my_fc >= 2:
                carrier = enemies[my_fc - 2]
                act0 = bfs_step(a0_pos, (carrier[0], carrier[1]), walls, w, h)
            elif threats:
                target_e = min(
                    threats,
                    key=lambda e: abs(e[0] - my_base[0]) + abs(e[1] - my_base[1]),
                )
                act0 = bfs_step(a0_pos, (target_e[0], target_e[1]), walls, w, h)
            elif pkts:
                home_pkts = [p for p in pkts if abs(p[0] - mid_x) <= 1]
                if home_pkts and abs(a0[0] - patrol_spot[0]) + abs(a0[1] - patrol_spot[1]) <= 3:
                    best_p = min(home_pkts, key=lambda p: abs(p[0] - a0[0]) + abs(p[1] - a0[1]))
                    act0 = bfs_step(a0_pos, best_p, walls, w, h)
                else:
                    act0 = bfs_step(a0_pos, patrol_spot, walls, w, h)
            else:
                act0 = bfs_step(a0_pos, patrol_spot, walls, w, h)

        # Agent 1: evasive raider (collects packets and goes for flag)
        a1_pos = (a1[0], a1[1])
        avoid: set[tuple[int, int]] = set()
        for ex, ey, _ in enemies:
            if not on_my_half(ex):
                avoid.add((ex, ey))
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    nx, ny = ex + dx, ey + dy
                    if 0 <= nx < w and 0 <= ny < h and not on_my_half(nx):
                        avoid.add((nx, ny))

        if a1[2]:
            act1 = bfs_step(a1_pos, my_base, walls, w, h, avoid=avoid)
        elif opp_fc == -1:
            d_a1 = bfs_dist(a1_pos, walls, w, h)
            near_pkt = None
            if pkts:
                p_cand = min(pkts, key=lambda p: d_a1.get(p, 999))
                if d_a1.get(p_cand, 999) <= 3:
                    near_pkt = p_cand
            target1 = near_pkt if near_pkt is not None else opp_base
            act1 = bfs_step(a1_pos, target1, walls, w, h, avoid=avoid)
        elif pkts:
            target1 = min(pkts, key=lambda p: abs(p[0] - a1[0]) + abs(p[1] - a1[1]))
            act1 = bfs_step(a1_pos, target1, walls, w, h, avoid=avoid)
        else:
            act1 = bfs_step(a1_pos, (mid_x, my_base[1]), walls, w, h)

        if prev_positions[1] == a1_pos and act1 != 0:
            for alt in (2, 1, 3, 4):
                if alt == act1:
                    continue
                dx, dy = DELTAS[alt]
                nx, ny = a1_pos[0] + dx, a1_pos[1] + dy
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls:
                    act1 = alt
                    break
        prev_positions[0] = a0_pos
        prev_positions[1] = a1_pos

        sys.stdout.write(json.dumps([act0, act1], separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
