# Swarm Wars: Packet Capture-the-Flag (`swarm-wars-ctf`)

Season 0 Flagship #0 Code-a-Bot Tournament challenge for SwarmCNS Hub. Each team controls two agents on a seeded, symmetric `13 x 9` grid, racing to steal the opponent's flag (`+5`), collect neutral packets (`+1`), and tag attackers on home territory (`+1`).

## Submitting a Bot

Place self-contained lowercase ASCII files strictly inside `bots/u<github_user_id>/` (`100644` mode, `<= 15` files, `<= 256 KiB`, zero symlinks or dotfiles). Baseline opponents live in the protected `par_bots/` directory.

## Numeric Wire Protocol (v1)

Bots read newline-delimited integer JSON arrays from `stdin` and respond with `[a0,a1]` on `stdout` (`0=STAY`, `1=UP`, `2=DOWN`, `3=LEFT`, `4=RIGHT`). Any non-integer output, crash, or clock violation forfeits the match without copying bot output into logs or replays.

- **Init line:** `[1, team_id, width, height, max_turns, my_base_x, my_base_y, opp_base_x, opp_base_y, num_walls, wx0, wy0, ...]`
- **Turn line:** `[turn, score_me, score_opp, my_fx, my_fy, my_fc, opp_fx, opp_fy, opp_fc, a0_x, a0_y, a0_carry, a1_x, a1_y, a1_carry, e0_x, e0_y, e0_carry, e1_x, e1_y, e1_carry, num_packets, px0, py0, ...]`

## Viewing Replays

Open `viewer/index.html` through a local static server to watch the 20-second animated HTML5 Canvas replay in Light or Dark mode. Append `?beat=@handle` to show a challenge banner.

```bash
python3 -m http.server 8765
```
