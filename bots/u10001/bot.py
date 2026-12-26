# SPDX-License-Identifier: Apache-2.0
"""Reference challenger bot (u10001): coordinated packet-sweeper & flag raider."""

from __future__ import annotations

import json
import sys
from collections import deque

DELTAS = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))


def all_pairs_dist(walls: set[tuple[int, int]], w: int, h: int) -> dict[tuple[int, int], dict[tuple[int, int], int]]:
    table: dict[tuple[int, int], dict[tuple[int, int], int]] = {}
    for x in range(w):
        for y in range(h):
            if (x, y) in walls:
                continue
            d = {(x, y): 0}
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
    dmap = all_pairs_dist(walls, w, h)

    def dist(a: tuple[int, int], b: tuple[int, int]) -> int:
        return dmap[a].get(b, 99)

    def on_my_half(x: int) -> bool:
        return x < mid_x if team == 0 else x > mid_x

    def on_opp_half(x: int) -> bool:
        return x > mid_x if team == 0 else x < mid_x

    def legal(pos: tuple[int, int]) -> list[tuple[int, tuple[int, int]]]:
        x, y = pos
        out = []
        for act, (dx, dy) in enumerate(DELTAS):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls:
                out.append((act, (nx, ny)))
        return out

    recent: list[list[tuple[int, int]]] = [[], []]
    for line in sys.stdin:
        if not line.strip():
            continue
        obs = json.loads(line)
        my_fc = obs[5]
        opp_fc = obs[8]
        a0_pos, a0_c = (obs[9], obs[10]), obs[11]
        a1_pos, a1_c = (obs[12], obs[13]), obs[14]
        enemies = [(obs[15], obs[16]), (obs[18], obs[19])]
        n_pkts = obs[21]
        pkts = [(obs[22 + 2 * i], obs[23 + 2 * i]) for i in range(n_pkts)]
        pkt_set = set(pkts)

        def eval_agent(idx: int, pos: tuple[int, int], carry: int, role: str, target_pkt: tuple[int, int] | None) -> float:
            val = 0.0
            if carry:
                if pos == my_base:
                    val += 140.0
                val -= 7.0 * dist(pos, my_base)
            elif role == "intercept":
                threat = enemies[my_fc - 2] if my_fc >= 2 else min(enemies, key=lambda e: dist(e, my_base))
                val -= 4.5 * dist(pos, threat)
                if pos == threat and on_my_half(pos[0]):
                    val += 80.0
                if pos in pkt_set:
                    val += 14.0
            elif role == "flag":
                if opp_fc == -1:
                    if pos == opp_base:
                        val += 75.0
                    val -= 3.6 * dist(pos, opp_base)
                if pos in pkt_set:
                    val += 18.0
                if target_pkt is not None and dist(pos, target_pkt) <= 2:
                    val -= 2.0 * dist(pos, target_pkt)
            else:
                if target_pkt is not None:
                    val -= 3.8 * dist(pos, target_pkt)
                    if pos == target_pkt:
                        val += 22.0
                elif opp_fc == -1:
                    val -= 3.0 * dist(pos, opp_base)
                else:
                    val -= 2.0 * dist(pos, (mid_x, my_base[1]))

            # Danger avoidance against opposing defenders
            for ep in enemies:
                de = dist(pos, ep)
                if on_opp_half(pos[0]):
                    if de == 0:
                        val -= 110.0 if carry else 55.0
                    elif de == 1:
                        val -= 35.0 if carry else 18.0
                elif on_my_half(pos[0]) and on_my_half(ep[0]):
                    if de == 0:
                        val += 30.0
                    elif de == 1:
                        val += 6.0
            if pos in recent[idx]:
                val -= 5.0 if recent[idx][-1] == pos else 2.5
            return val

        intruder = my_fc >= 2 or any(on_my_half(ep[0]) for ep in enemies)
        if intruder and not a0_c and not a1_c:
            t_pos = enemies[my_fc - 2] if my_fc >= 2 else min(
                [ep for ep in enemies if on_my_half(ep[0])],
                key=lambda e: dist(e, my_base),
            )
            r0, r1 = ("intercept", "flag") if dist(a0_pos, t_pos) <= dist(a1_pos, t_pos) else ("flag", "intercept")
        elif pkts:
            r0, r1 = ("packet", "flag") if dist(a0_pos, pkts[0]) <= dist(a1_pos, pkts[0]) else ("flag", "packet")
        else:
            r0, r1 = "flag", "packet"

        p0_tgt = min(pkts, key=lambda p: dist(a0_pos, p)) if pkts else None
        p1_tgt = min(pkts, key=lambda p: dist(a1_pos, p)) if pkts else None
        if p0_tgt is not None and p0_tgt == p1_tgt and len(pkts) > 1:
            alt = sorted(pkts, key=lambda p: dist(a1_pos, p))
            p1_tgt = alt[1]

        best_score = -1e18
        best_pair = (0, 0)
        for act0, p0 in legal(a0_pos):
            for act1, p1 in legal(a1_pos):
                if p0 == p1 or (p0 == a1_pos and p1 == a0_pos):
                    continue
                sc = eval_agent(0, p0, a0_c, r0, p0_tgt) + eval_agent(1, p1, a1_c, r1, p1_tgt)
                if sc > best_score:
                    best_score = sc
                    best_pair = (act0, act1)

        recent[0].append(a0_pos)
        recent[1].append(a1_pos)
        if len(recent[0]) > 4:
            recent[0].pop(0)
        if len(recent[1]) > 4:
            recent[1].pop(0)

        sys.stdout.write(json.dumps([best_pair[0], best_pair[1]], separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
