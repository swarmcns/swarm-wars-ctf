# SPDX-License-Identifier: Apache-2.0
"""Par Bot #1 (Greedy): races straight for the closest packet or enemy flag."""

from __future__ import annotations

import json
import sys
from collections import deque

DELTAS = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))


def bfs_step(
    start: tuple[int, int],
    goal: tuple[int, int],
    walls: set[tuple[int, int]],
    w: int,
    h: int,
) -> int:
    if start == goal:
        return 0
    q = deque([(start, 0)])
    visited = {start}
    while q:
        (cx, cy), first_act = q.popleft()
        for act in (1, 2, 3, 4):
            dx, dy = DELTAS[act]
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in walls or (nx, ny) in visited:
                continue
            step_act = act if first_act == 0 else first_act
            if (nx, ny) == goal:
                return step_act
            visited.add((nx, ny))
            q.append(((nx, ny), step_act))
    return 0


def main() -> None:
    init_line = sys.stdin.readline()
    if not init_line:
        return
    init = json.loads(init_line)
    w, h = init[2], init[3]
    my_base = (init[5], init[6])
    opp_base = (init[7], init[8])
    n_walls = init[9]
    walls = {(init[10 + 2 * i], init[11 + 2 * i]) for i in range(n_walls)}

    last_pos: list[tuple[int, int] | None] = [None, None]
    for line in sys.stdin:
        if not line.strip():
            continue
        obs = json.loads(line)
        opp_flag_carrier = obs[8]
        a0 = (obs[9], obs[10], obs[11])
        a1 = (obs[12], obs[13], obs[14])
        n_pkts = obs[21]
        pkts = [(obs[22 + 2 * i], obs[23 + 2 * i]) for i in range(n_pkts)]

        actions = []
        for idx, (ax, ay, carry) in enumerate((a0, a1)):
            pos = (ax, ay)
            if carry:
                target = my_base
            elif idx == 0 and opp_flag_carrier == -1:
                target = opp_base
            elif pkts:
                target = min(pkts, key=lambda p: (abs(p[0] - ax) + abs(p[1] - ay), p[1], p[0]))
            else:
                target = opp_base if opp_flag_carrier == -1 else my_base
            act = bfs_step(pos, target, walls, w, h)
            # Break 2-step center-lane bounce deadlocks deterministically
            if last_pos[idx] == pos and act != 0:
                for alt in (1, 2, 3, 4):
                    if alt == act:
                        continue
                    dx, dy = DELTAS[alt]
                    nx, ny = ax + dx, ay + dy
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls:
                        act = alt
                        break
            last_pos[idx] = pos
            actions.append(act)

        sys.stdout.write(json.dumps(actions, separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
