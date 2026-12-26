"use strict";

(() => {
  const MAX_REPLAY_BYTES = 512 * 1024;
  const DEFAULT_DURATION_MS = 20000;
  const HANDLE_RE = /^@[A-Za-z0-9][A-Za-z0-9-]{0,38}$/;

  const REASON_LABELS = {
    0: "SCORE LIMIT",
    1: "TURN LIMIT",
    2: "CPU TIMEOUT",
    3: "WALL TIMEOUT",
    4: "INVALID IO",
    5: "CRASH FORFEIT",
    6: "SANDBOX ERROR",
  };

  const EVENT_LABELS = {
    1: "Team A packet +1",
    2: "Team B packet +1",
    3: "Team A stole the flag!",
    4: "Team B stole the flag!",
    5: "TEAM A CAPTURE +5!",
    6: "TEAM B CAPTURE +5!",
    7: "Team A tagged intruder +1",
    8: "Team B tagged intruder +1",
  };

  const PAR_BOT_NAMES = {
    "-1": "Par: Greedy",
    "-2": "Par: Defensive",
    "-3": "Par: Minimax",
  };

  const canvas = document.getElementById("arena-canvas");
  const ctx = canvas.getContext("2d");

  const playBtn = document.getElementById("play-btn");
  const restartBtn = document.getElementById("restart-btn");
  const scrubBar = document.getElementById("scrub-bar");
  const clockLabel = document.getElementById("clock-label");
  const turnCounter = document.getElementById("turn-counter");
  const statusBadge = document.getElementById("status-badge");
  const seedLabel = document.getElementById("seed-label");
  const sizeLabel = document.getElementById("size-label");
  const scoreAEl = document.getElementById("score-a");
  const scoreBEl = document.getElementById("score-b");
  const botALabel = document.getElementById("bot-a-label");
  const botBLabel = document.getElementById("bot-b-label");
  const statsAEl = document.getElementById("stats-a");
  const statsBEl = document.getElementById("stats-b");
  const eventToast = document.getElementById("event-toast");
  const errorBanner = document.getElementById("error-banner");
  const themeToggle = document.getElementById("theme-toggle");
  const fileInput = document.getElementById("replay-file");
  const beatBanner = document.getElementById("beat-banner");
  const beatText = document.getElementById("beat-text");
  const beatCopy = document.getElementById("beat-copy");
  const speedButtons = Array.from(document.querySelectorAll(".speed-btn"));

  let replay = null;
  let replayByteLen = 0;
  let wallSet = new Set();
  let playing = false;
  let speed = 1;
  let progress = 0; // fractional frame index [0, frames.length - 1]
  let lastTickTs = 0;
  let rafId = 0;
  let toastUntil = 0;

  function showError(msg) {
    errorBanner.textContent = String(msg);
    errorBanner.hidden = false;
  }

  function clearError() {
    errorBanner.textContent = "";
    errorBanner.hidden = true;
  }

  function formatBotId(id) {
    const key = String(id);
    if (Object.prototype.hasOwnProperty.call(PAR_BOT_NAMES, key)) {
      return PAR_BOT_NAMES[key];
    }
    return "Bot u" + key;
  }

  function isInt(val) {
    return typeof val === "number" && Number.isInteger(val);
  }

  function validateNumericOnly(value, depth) {
    if (depth > 8) return false;
    if (isInt(value)) return true;
    if (Array.isArray(value)) {
      for (let i = 0; i < value.length; i += 1) {
        if (!validateNumericOnly(value[i], depth + 1)) return false;
      }
      return true;
    }
    if (value && typeof value === "object") {
      const keys = Object.keys(value);
      for (let i = 0; i < keys.length; i += 1) {
        if (!validateNumericOnly(value[keys[i]], depth + 1)) return false;
      }
      return true;
    }
    return false;
  }

  function validateReplay(doc) {
    if (!doc || typeof doc !== "object" || Array.isArray(doc)) {
      throw new Error("Replay root must be a JSON object.");
    }
    if (!validateNumericOnly(doc, 0)) {
      throw new Error("Replay rejected: non-integer leaf value detected.");
    }
    if (!Array.isArray(doc.grid) || doc.grid.length !== 2) {
      throw new Error("Replay missing grid dimensions.");
    }
    if (!Array.isArray(doc.frames) || doc.frames.length < 1) {
      throw new Error("Replay contains no frames.");
    }
    if (!Array.isArray(doc.bases) || doc.bases.length !== 2) {
      throw new Error("Replay missing base coordinates.");
    }
    return doc;
  }

  function cssVar(name, fallback) {
    const val = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return val || fallback;
  }

  function drawArena() {
    if (!replay) return;
    const cols = replay.grid[0];
    const rows = replay.grid[1];
    const pad = 16;
    const cell = Math.floor(Math.min((canvas.width - pad * 2) / cols, (canvas.height - pad * 2) / rows));
    const ox = Math.floor((canvas.width - cell * cols) / 2);
    const oy = Math.floor((canvas.height - cell * rows) / 2);

    const maxIdx = replay.frames.length - 1;
    const idx0 = Math.max(0, Math.min(maxIdx, Math.floor(progress)));
    const idx1 = Math.min(maxIdx, idx0 + 1);
    const alpha = progress - idx0;

    const f0 = replay.frames[idx0];
    const f1 = replay.frames[idx1];

    const colBg = cssVar("--surface", "#FFFFFF");
    const colLine = cssVar("--grid-line", "#DCE4EE");
    const colWall = cssVar("--wall", "#24364E");
    const colCoral = cssVar("--coral", "#E2553F");
    const colBlue = cssVar("--blue-team", "#2563EB");
    const colHalfA = cssVar("--half-a", "rgba(226,85,63,0.06)");
    const colHalfB = cssVar("--half-b", "rgba(15,27,45,0.06)");
    const colPacket = cssVar("--packet", "#D97706");
    const colText = cssVar("--text", "#0F1B2D");

    ctx.fillStyle = colBg;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const midCol = Math.floor(cols / 2);
    // Territory tints
    ctx.fillStyle = colHalfA;
    ctx.fillRect(ox, oy, midCol * cell, rows * cell);
    ctx.fillStyle = colHalfB;
    ctx.fillRect(ox + (midCol + 1) * cell, oy, (cols - midCol - 1) * cell, rows * cell);

    // Grid lines
    ctx.strokeStyle = colLine;
    ctx.lineWidth = 1;
    for (let x = 0; x <= cols; x += 1) {
      ctx.beginPath();
      ctx.moveTo(ox + x * cell + 0.5, oy);
      ctx.lineTo(ox + x * cell + 0.5, oy + rows * cell);
      ctx.stroke();
    }
    for (let y = 0; y <= rows; y += 1) {
      ctx.beginPath();
      ctx.moveTo(ox, oy + y * cell + 0.5);
      ctx.lineTo(ox + cols * cell, oy + y * cell + 0.5);
      ctx.stroke();
    }

    // Center neutral divider
    ctx.strokeStyle = colCoral;
    ctx.globalAlpha = 0.28;
    ctx.lineWidth = 2;
    ctx.strokeRect(ox + midCol * cell + 1, oy + 1, cell - 2, rows * cell - 2);
    ctx.globalAlpha = 1;

    // Walls
    ctx.fillStyle = colWall;
    for (let i = 0; i < replay.walls.length; i += 1) {
      const wx = replay.walls[i][0];
      const wy = replay.walls[i][1];
      ctx.beginPath();
      roundRect(ctx, ox + wx * cell + 3, oy + wy * cell + 3, cell - 6, cell - 6, 8);
      ctx.fill();
    }

    // Home bases
    drawBase(ox, oy, cell, replay.bases[0][0], replay.bases[0][1], colCoral);
    drawBase(ox, oy, cell, replay.bases[1][0], replay.bases[1][1], colBlue);

    // Packets (from current discrete frame f0)
    const pkts = f0[21];
    for (let i = 0; i + 1 < pkts.length; i += 2) {
      const px = ox + (pkts[i] + 0.5) * cell;
      const py = oy + (pkts[i + 1] + 0.5) * cell;
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = colPacket;
      const s = cell * 0.22;
      ctx.fillRect(-s, -s, s * 2, s * 2);
      ctx.restore();
    }

    // Flags (interpolated when moving/carried)
    drawFlag(ox, oy, cell, f0[3], f0[4], f0[5], colCoral);
    drawFlag(ox, oy, cell, f0[6], f0[7], f0[8], colBlue);

    // Interpolate 4 agents smoothly between f0 and f1
    const agentOffsets = [
      { idx: 9, color: colCoral, label: "A0" },
      { idx: 12, color: colCoral, label: "A1" },
      { idx: 15, color: colBlue, label: "B0" },
      { idx: 18, color: colBlue, label: "B1" },
    ];
    for (let i = 0; i < agentOffsets.length; i += 1) {
      const a = agentOffsets[i];
      const x0 = f0[a.idx];
      const y0 = f0[a.idx + 1];
      const carry = f0[a.idx + 2];
      const x1 = f1[a.idx];
      const y1 = f1[a.idx + 1];
      // Snap instead of sliding across map on tag respawn
      const jump = Math.abs(x1 - x0) + Math.abs(y1 - y0) > 1.5;
      const gx = jump ? x0 : x0 + (x1 - x0) * alpha;
      const gy = jump ? y0 : y0 + (y1 - y0) * alpha;
      drawAgent(ox, oy, cell, gx, gy, a.color, a.label, carry === 1, colText);
    }

    // Update numeric HUD from frame f0
    turnCounter.textContent = "Turn " + f0[0] + " / " + replay.max_turns;
    scoreAEl.textContent = String(f0[1]);
    scoreBEl.textContent = String(f0[2]);
    scrubBar.value = String(idx0);

    const durSec = ((replay.duration_ms || DEFAULT_DURATION_MS) / 1000).toFixed(1);
    const curSec = (maxIdx > 0 ? (progress / maxIdx) * ((replay.duration_ms || DEFAULT_DURATION_MS) / 1000) : 0).toFixed(1);
    clockLabel.textContent = curSec + "s / " + durSec + "s";

    if (idx0 >= maxIdx) {
      const winLabel = replay.winner === 0 ? "TEAM A WINS" : replay.winner === 1 ? "TEAM B WINS" : "DRAW";
      const rsn = REASON_LABELS[replay.reason] || "ENDED";
      statusBadge.textContent = winLabel + " · " + rsn;
    } else if (playing) {
      statusBadge.textContent = "PLAYING";
    } else {
      statusBadge.textContent = idx0 === 0 ? "READY" : "PAUSED";
    }

    const evs = f0[22];
    if (Array.isArray(evs) && evs.length > 0) {
      const msg = EVENT_LABELS[evs[evs.length - 1]];
      if (msg) {
        eventToast.textContent = msg;
        eventToast.classList.add("visible");
        toastUntil = performance.now() + 900;
      }
    } else if (performance.now() > toastUntil) {
      eventToast.classList.remove("visible");
    }
  }

  function roundRect(context, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    context.moveTo(x + rad, y);
    context.arcTo(x + w, y, x + w, y + h, rad);
    context.arcTo(x + w, y + h, x, y + h, rad);
    context.arcTo(x, y + h, x, y, rad);
    context.arcTo(x, y, x + w, y, rad);
    context.closePath();
  }

  function drawBase(ox, oy, cell, gx, gy, color) {
    const cx = ox + (gx + 0.5) * cell;
    const cy = oy + (gy + 0.5) * cell;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.arc(cx, cy, cell * 0.4, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }

  function drawFlag(ox, oy, cell, gx, gy, carrier, color) {
    if (carrier !== -1) return;
    const cx = ox + (gx + 0.5) * cell;
    const cy = oy + (gy + 0.5) * cell;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(cx - cell * 0.14, cy + cell * 0.24);
    ctx.lineTo(cx - cell * 0.14, cy - cell * 0.24);
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(cx - cell * 0.12, cy - cell * 0.24);
    ctx.lineTo(cx + cell * 0.24, cy - cell * 0.08);
    ctx.lineTo(cx - cell * 0.12, cy + cell * 0.06);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  function drawAgent(ox, oy, cell, gx, gy, color, label, carrying, textColor) {
    const cx = ox + (gx + 0.5) * cell;
    const cy = oy + (gy + 0.5) * cell;
    const r = cell * 0.31;

    if (carrying) {
      ctx.save();
      ctx.strokeStyle = cssVar("--packet", "#FBBF24");
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.arc(cx, cy, r + 5, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "700 " + Math.max(10, Math.floor(cell * 0.22)) + "px ui-monospace, SFMono-Regular, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, cx, cy + 0.5);

    if (carrying) {
      ctx.fillStyle = textColor;
      ctx.beginPath();
      ctx.arc(cx + r * 0.72, cy - r * 0.72, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function tick(ts) {
    if (!playing || !replay) return;
    if (lastTickTs === 0) lastTickTs = ts;
    const dtMs = Math.max(0, Math.min(100, ts - lastTickTs));
    lastTickTs = ts;

    const maxIdx = Math.max(1, replay.frames.length - 1);
    const totalMs = replay.duration_ms || DEFAULT_DURATION_MS;
    const framesPerMs = maxIdx / totalMs;
    progress += dtMs * speed * framesPerMs;

    if (progress >= maxIdx) {
      progress = maxIdx;
      playing = false;
      playBtn.textContent = "Play";
      drawArena();
      return;
    }
    drawArena();
    rafId = requestAnimationFrame(tick);
  }

  function loadReplayObject(doc, rawBytes) {
    replay = validateReplay(doc);
    replayByteLen = rawBytes;
    wallSet = new Set(replay.walls.map((pair) => pair[0] + "," + pair[1]));
    progress = 0;
    playing = false;
    lastTickTs = 0;
    playBtn.textContent = "Play";
    scrubBar.max = String(Math.max(0, replay.frames.length - 1));
    scrubBar.value = "0";
    botALabel.textContent = formatBotId(replay.bots[0]);
    botBLabel.textContent = formatBotId(replay.bots[1]);
    seedLabel.textContent = "Seed " + replay.seed;
    sizeLabel.textContent = (rawBytes / 1024).toFixed(1) + " KiB";
    if (Array.isArray(replay.stats) && replay.stats.length === 2) {
      statsAEl.textContent =
        "Caps " + replay.stats[0][0] + " · Tags " + replay.stats[0][1] + " · Pkts " + replay.stats[0][2];
      statsBEl.textContent =
        "Caps " + replay.stats[1][0] + " · Tags " + replay.stats[1][1] + " · Pkts " + replay.stats[1][2];
    }
    clearError();
    drawArena();
  }

  function initBeatParam() {
    const params = new URLSearchParams(window.location.search);
    const beat = (params.get("beat") || "").trim();
    if (!beat) return;
    const normalized = beat.startsWith("@") ? beat : "@" + beat;
    if (!HANDLE_RE.test(normalized)) return;
    beatText.textContent = "Try to beat " + normalized + " on this seed!";
    beatBanner.hidden = false;
    beatCopy.addEventListener("click", () => {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(window.location.href).then(() => {
          beatCopy.textContent = "Copied!";
          setTimeout(() => {
            beatCopy.textContent = "Copy Link";
          }, 1200);
        });
      }
    });
  }

  function initThemeToggle() {
    const modes = ["auto", "light", "dark"];
    let idx = 0;
    themeToggle.addEventListener("click", () => {
      idx = (idx + 1) % modes.length;
      const mode = modes[idx];
      document.documentElement.setAttribute("data-theme", mode);
      themeToggle.textContent = "Theme: " + mode[0].toUpperCase() + mode.slice(1);
      drawArena();
    });
  }

  playBtn.addEventListener("click", () => {
    if (!replay) return;
    const maxIdx = replay.frames.length - 1;
    if (progress >= maxIdx) {
      progress = 0;
    }
    playing = !playing;
    playBtn.textContent = playing ? "Pause" : "Play";
    lastTickTs = 0;
    if (playing) {
      rafId = requestAnimationFrame(tick);
    } else {
      cancelAnimationFrame(rafId);
      drawArena();
    }
  });

  restartBtn.addEventListener("click", () => {
    if (!replay) return;
    progress = 0;
    lastTickTs = 0;
    playing = true;
    playBtn.textContent = "Pause";
    cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(tick);
  });

  scrubBar.addEventListener("input", () => {
    if (!replay) return;
    playing = false;
    playBtn.textContent = "Play";
    cancelAnimationFrame(rafId);
    progress = Number(scrubBar.value) || 0;
    drawArena();
  });

  speedButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      speed = Number(btn.getAttribute("data-speed")) || 1;
      speedButtons.forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  fileInput.addEventListener("change", (event) => {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    if (file.size > MAX_REPLAY_BYTES) {
      showError("Replay file exceeds 512 KiB limit.");
      return;
    }
    file.text().then(
      (txt) => {
        try {
          loadReplayObject(JSON.parse(txt), file.size);
        } catch (err) {
          showError(err instanceof Error ? err.message : "Failed to parse replay.");
        }
      },
      () => showError("Failed to read replay file.")
    );
  });

  initBeatParam();
  initThemeToggle();

  fetch("../fixtures/sample_replay.json")
    .then((resp) => {
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      return resp.text();
    })
    .then((txt) => {
      const byteLen = new TextEncoder().encode(txt).length;
      if (byteLen > MAX_REPLAY_BYTES) {
        throw new Error("Fixture replay exceeds 512 KiB limit.");
      }
      loadReplayObject(JSON.parse(txt), byteLen);
    })
    .catch(() => {
      showError("No auto-loaded fixture found. Click 'Load Replay JSON' to open a replay.");
    });
})();
