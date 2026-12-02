(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const court = byId("court"), shell = byId("game");
  const keys = new Map(), held = new Set();
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const narrow = matchMedia("(max-width: 640px)");
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const availableBalls = 3;
  let board, newest, current, cells = [], live = [], remaining = 0, brickTotal = 0, lives = 0;
  let paddleX = 0, ball = { x: 0, y: 0, dx: 0, dy: -1 };
  let state = "loading", started = false, interacted = false, frame = 0, lastTime = 0;

  function svg(tag, attributes = {}) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  }

  function dimensions() {
    return narrow.matches
      ? { w: 400, h: 315, edge: 8, top: 6.5, gridY: 13, pitchY: 13, brickH: 10, gap: 2.5, radius: 3.5, padW: 53, floor: 285, speed: 217 }
      : { w: 900, h: 325, edge: 8, top: 6.5, gridY: 19, pitchY: 16, brickH: 12, gap: 3.5, radius: 4.8, padW: 93, floor: 296, speed: 325 };
  }

  function calendar(snapshot) {
    const start = Date.parse(snapshot.days[0].date + "T00:00:00Z");
    const offset = new Date(start).getUTCDay();
    return snapshot.days.map(day => {
      const index = Math.round((Date.parse(day.date + "T00:00:00Z") - start) / 86400000) + offset;
      return { ...day, col: Math.floor(index / 7), row: index % 7, intact: day.count > 0 };
    });
  }

  function drawGrid() {
    const b = board;
    court.setAttribute("viewBox", `0 0 ${b.w} ${b.h}`);
    const left = b.w === 400 ? 12 : 22, right = b.w - left;
    for (const [id, width, height] of [
      ["case-edge", b.w - 6, b.h - 6], ["case-deck", b.w - 6, b.h - 8],
      ["case-glass", b.w - 16, b.h - 18], ["screen-bounds", b.w - 16, b.h - 18],
    ]) {
      byId(id).setAttribute("width", width); byId(id).setAttribute("height", height);
    }
    byId("paddle").setAttribute("width", b.padW);
    byId("paddle").setAttribute("height", b.radius + 1);
    byId("paddle").setAttribute("y", b.floor);
    byId("ball").setAttribute("r", b.radius);
    const cols = cells.length ? cells[cells.length - 1].col + 1 : 26;
    const pitch = (right - left + b.gap) / cols;
    const nodes = document.createDocumentFragment();
    for (const day of cells) {
      day.x = left + day.col * pitch; day.y = b.gridY + day.row * b.pitchY;
      day.w = pitch - b.gap; day.h = b.brickH;
      const box = { x: day.x, y: day.y, width: day.w, height: day.h, rx: 1.5 };
      nodes.append(svg("rect", { ...box, class: "ghost" }));
      if (day.intact) {
        const brick = svg("g", { class: "brick", "data-day": day.date });
        const title = svg("title");
        title.textContent = day.date + " · " + day.count;
        brick.append(title, svg("rect", { ...box, class: "level-" + day.level }),
                     svg("path", { d: `M${day.x + 2} ${day.y + day.h - 2}h${day.w - 4}`, class: "etch" }));
        nodes.append(brick);
        day.node = brick;
      }
    }
    byId("grid").replaceChildren(nodes);
    live = cells.filter(day => day.intact);
    byId("effects").replaceChildren();
  }

  function startingPosition() {
    if (!live.length) return board.w / 2;
    const mean = live.reduce((sum, day) => sum + day.x + day.w / 2, 0) / live.length;
    const low = [...live].sort((a, b) => b.y - a.y || Math.abs(a.x - mean) - Math.abs(b.x - mean))[0];
    return clamp(low.x + low.w / 2 - board.w * .085, board.edge + board.padW / 2,
                 board.w - board.edge - board.padW / 2);
  }

  function positionBall() {
    ball.x = paddleX;
    ball.y = board.floor - board.radius - 1;
    const angle = paddleX < board.w / 2 ? -.30 : .30;
    const nearest = live.reduce((best, day) => {
      const dx = day.x + day.w / 2 - ball.x, dy = day.y + day.h - ball.y;
      const score = Math.abs(dx / -dy - angle) + (ball.y - day.y) / board.h * .35;
      return !best || score < best.score ? { dx, dy, score } : best;
    }, null);
    const dx = nearest ? nearest.dx : board.w * .10, dy = nearest ? nearest.dy : -board.h;
    const angleOut = clamp(Math.atan2(dx, -dy), -1.07, 1.07);
    ball.dx = Math.sin(angleOut); ball.dy = -Math.cos(angleOut);
  }

  function renderActors() {
    const visible = ["ready", "playing", "paused"].includes(state);
    byId("ball").style.display = byId("paddle").style.display = visible ? "" : "none";
    byId("ball").setAttribute("cx", ball.x); byId("ball").setAttribute("cy", ball.y);
    byId("paddle").setAttribute("x", paddleX - board.padW / 2);
    byId("aim").setAttribute("d", state === "ready"
      ? `M${ball.x + ball.dx * 10} ${ball.y + ball.dy * 10}l${ball.dx * 31} ${ball.dy * 31}` : "");
  }

  function meters() {
    byId("remaining").textContent = String(remaining);
    byId("bricks-meter").setAttribute("aria-label", remaining + " bricks left");
    byId("balls-meter").setAttribute("aria-label", lives + " balls remaining");
    byId("lives").replaceChildren(...Array.from({ length: availableBalls }, (_, i) => {
      const dot = document.createElement("i");
      if (i < lives) dot.className = "available";
      return dot;
    }));
  }

  function setState(next, announcement = "") {
    state = shell.dataset.state = next;
    const words = { won: "Cleared.", lost: "Game over.", empty: "No active days.", unavailable: "Calendar unavailable." };
    const action = { ready: "Launch ball", playing: "Pause game", paused: "Resume game", won: "Play again", lost: "Play again" };
    byId("notice").textContent = words[next] || "";
    byId("notice").hidden = !words[next];
    byId("announcement").textContent = announcement || words[next] || action[next] || "";
    byId("play").disabled = !action[next];
    byId("restart").disabled = !cells.length || next === "empty";
    byId("play").setAttribute("aria-label", action[next] || "Launch ball");
    byId("play").title = action[next] || "Launch ball";
    byId("play-symbol").setAttribute("d", next === "playing" ? "M7 5h3.5v14H7zm6.5 0H17v14h-3.5z" : "M8 5.5 19 12 8 18.5Z");
    renderActors();
    if (next === "playing") run();
  }

  function reset(snapshot) {
    current = snapshot;
    cells = calendar(snapshot);
    board = dimensions();
    drawGrid();
    brickTotal = remaining = live.length; lives = remaining ? availableBalls : 0;
    started = false; interacted = false;
    paddleX = startingPosition(); positionBall(); meters();
    setState(remaining ? "ready" : "empty", remaining ? remaining + " bricks. Ready to launch." : "");
  }

  function activate() {
    if (state === "playing") setState("paused", "Game paused.");
    else if (state === "paused") setState("playing", "Game resumed.");
    else if (state === "ready") {
      started = true; setState("playing", "Ball launched.");
    } else if (state === "lost" || state === "won") {
      reset(newest || current);
      if (state === "ready") activate();
    }
  }

  function steer(x) {
    if (state !== "ready" && state !== "playing") return;
    interacted = true;
    paddleX = clamp(x, board.edge + board.padW / 2, board.w - board.edge - board.padW / 2);
    if (state === "ready") positionBall();
    renderActors();
  }

  function spark(x, y) {
    if (reduceMotion.matches) return;
    const burst = svg("g", { transform: `translate(${x} ${y})` });
    for (const [dx, dy] of [[-7,-5],[3,-6],[8,2],[-3,7]]) {
      const shard = svg("path", { d: `M0 0l${dx * .5} ${dy * .5}`, class: "splinter" });
      shard.style.setProperty("--vx", dx + "px"); shard.style.setProperty("--vy", dy + "px");
      burst.append(shard);
    }
    byId("effects").append(burst);
    setTimeout(() => burst.remove(), 230);
  }

  // Sweep the ball against each face and its rounded corner. Distances are in court units.
  function hitBrick(day, limit) {
    const { x, y, dx, dy } = ball, radius = board.radius;
    let best = null;
    function accept(distance, nx, ny) {
      if (distance >= -1e-7 && distance <= limit + 1e-7 && (!best || distance < best.distance))
        best = { distance: Math.max(0, distance), nx, ny, kind: "brick", day };
    }
    const right = day.x + day.w, bottom = day.y + day.h;
    if (Math.abs(dx) > 1e-8) {
      const nx = dx > 0 ? -1 : 1, d = ((dx > 0 ? day.x : right) + nx * radius - x) / dx;
      if (y + d * dy >= day.y && y + d * dy <= bottom) accept(d, nx, 0);
    }
    if (Math.abs(dy) > 1e-8) {
      const ny = dy > 0 ? -1 : 1, d = ((dy > 0 ? day.y : bottom) + ny * radius - y) / dy;
      if (x + d * dx >= day.x && x + d * dx <= right) accept(d, 0, ny);
    }
    for (const [cx, sx] of [[day.x, -1], [right, 1]]) {
      for (const [cy, sy] of [[day.y, -1], [bottom, 1]]) {
        const px = x - cx, py = y - cy, dot = px * dx + py * dy;
        const disc = dot * dot - px * px - py * py + radius * radius;
        if (disc <= 0 || dot >= 0) continue;
        const d = -dot - Math.sqrt(disc), nx = (px + d * dx) / radius, ny = (py + d * dy) / radius;
        if (nx * sx >= 0 && ny * sy >= 0) accept(d, nx, ny);
      }
    }
    return best;
  }

  function nextImpact(limit) {
    const b = board, r = b.radius;
    const { x, y, dx, dy } = ball;
    const events = [];
    function wall(d, nx, ny, kind = "wall") {
      if (d >= -1e-7 && d <= limit + 1e-7) events.push({ distance: Math.max(d, 0), nx, ny, kind });
    }
    if (dx < 0) wall((b.edge + r - x) / dx, 1, 0);
    if (dx > 0) wall((b.w - b.edge - r - x) / dx, -1, 0);
    if (dy < 0) wall((b.top + r - y) / dy, 0, 1);
    if (dy > 0) {
      const d = (b.floor - r - y) / dy;
      if (Math.abs(x + dx * d - paddleX) <= b.padW / 2) wall(d, 0, -1, "paddle");
      wall((b.h - 11.5 + r - y) / dy, 0, -1, "miss");
    }
    // A segment-level bounding box rejects most of the 26-week grid each frame.
    const minX = Math.min(x, x + dx * limit) - r, maxX = Math.max(x, x + dx * limit) + r;
    const minY = Math.min(y, y + dy * limit) - r, maxY = Math.max(y, y + dy * limit) + r;
    for (const day of live) {
      if (!day.intact || day.x > maxX || day.x + day.w < minX || day.y > maxY || day.y + day.h < minY) continue;
      const event = hitBrick(day, limit);
      if (event) events.push(event);
    }
    events.sort((a, b) => a.distance - b.distance);
    return events.filter(ev => ev.distance < events[0].distance + 1e-6);
  }

  function step(distance) {
    for (let impactCount = 0; distance > 1e-6 && impactCount < 12; impactCount++) {
      const hits = nextImpact(distance);
      const travel = hits.length ? hits[0].distance : distance;
      ball.x += ball.dx * travel; ball.y += ball.dy * travel; distance -= travel;
      if (!hits.length) break;
      if (hits.some(h => h.kind === "miss")) {
        lives--; meters();
        if (!lives) setState("lost");
        else { positionBall(); setState("ready", lives + " balls remaining. Launch again."); }
        return;
      }
      for (const hit of hits.filter(h => h.kind === "brick")) {
        hit.day.intact = false; hit.day.node.remove(); remaining--;
        spark(ball.x - hit.nx * board.radius, ball.y - hit.ny * board.radius);
      }
      if (hits.some(h => h.kind === "brick")) {
        live = live.filter(day => day.intact); meters();
        if (!remaining) { setState("won"); return; }
      }
      if (hits.some(h => h.kind === "paddle")) {
        const offset = clamp((ball.x - paddleX) / (board.padW / 2), -1, 1);
        const angle = offset * 1.12;
        ball.dx = Math.sin(angle); ball.dy = -Math.cos(angle);
        if (Math.abs(ball.dx) < .11) {
          ball.dx = ball.dx < 0 ? -.11 : .11; ball.dy = -Math.sqrt(1 - ball.dx ** 2);
        }
      } else {
        let nx = 0, ny = 0;
        hits.forEach(hit => { nx += hit.nx; ny += hit.ny; });
        const magnitude = Math.hypot(nx, ny) || 1;
        nx /= magnitude; ny /= magnitude;
        const dot = ball.dx * nx + ball.dy * ny;
        ball.dx -= 2 * dot * nx; ball.dy -= 2 * dot * ny;
        if (Math.abs(ball.dy) < .27) {
          ball.dy = ball.dy < 0 ? -.27 : .27;
          ball.dx = Math.sign(ball.dx || 1) * Math.sqrt(1 - ball.dy ** 2);
        }
      }
    }
  }

  function moving() {
    let direction = 0;
    for (const item of held) {
      if (item.endsWith(":ArrowLeft") || item.endsWith(":KeyA")) direction -= 1;
      if (item.endsWith(":ArrowRight") || item.endsWith(":KeyD")) direction += 1;
    }
    return Math.sign(direction);
  }
  function tick(now) {
    frame = 0;
    const elapsed = lastTime ? Math.min((now - lastTime) / 1000, .04) : 1 / 60;
    lastTime = now;
    const direction = moving();
    if (direction) steer(paddleX + direction * board.w * 1.04 * elapsed);
    if (state === "playing") {
      step(elapsed * board.speed * (1 + .18 * (1 - remaining / brickTotal)));
      renderActors();
    }
    if (state === "playing" || (state === "ready" && direction)) frame = requestAnimationFrame(tick);
    else lastTime = 0;
  }
  function run() { if (!frame && !document.hidden) frame = requestAnimationFrame(tick); }

  function updateKeys() {
    const codes = new Set([...held].map(item => item.slice(item.lastIndexOf(":") + 1)));
    if (codes.has("ArrowLeft")) codes.add("KeyA");
    if (codes.has("ArrowRight")) codes.add("KeyD");
    for (const [code, button] of keys) button.classList.toggle("is-pressed", codes.has(code));
    for (const button of document.querySelectorAll("[data-steer]"))
      button.classList.toggle("is-pressed", codes.has(button.dataset.steer));
  }

  function keyStart(code, source) {
    const token = source + ":" + code;
    if (held.has(token)) return;
    held.add(token); updateKeys();
    if (code === "Space") activate();
    else {
      steer(paddleX + (code === "ArrowLeft" || code === "KeyA" ? -1 : 1) * board.w * .012);
      run();
    }
  }
  function keyEnd(code, source) { held.delete(source + ":" + code); updateKeys(); }

  function bindPad(button, code) {
    button.addEventListener("pointerdown", event => {
      if (event.button !== 0) return;
      event.preventDefault();
      button.setPointerCapture(event.pointerId);
      keyStart(code, "pointer" + event.pointerId);
    });
    button.addEventListener("lostpointercapture", event => keyEnd(code, "pointer" + event.pointerId));
    button.addEventListener("click", event => {
      if (event.detail === 0) { keyStart(code, "accessible"); keyEnd(code, "accessible"); }
    });
  }
  const keySlots = [
    ["KeyA", 104, 116, 48, "Move left (A)"], ["KeyD", 200, 116, 48, "Move right (D)"],
    ["Space", 200, 212, 300, "Launch or pause (Space)"],
  ];
  for (const [code, x, y, width, name] of keySlots) {
    const button = document.createElement("button");
    button.type = "button"; button.className = "key"; button.dataset.code = code;
    button.setAttribute("aria-label", name); button.title = name;
    Object.assign(button.style, { left: x / 760 * 100 + "%", top: y / 282 * 100 + "%",
      width: width / 760 * 100 + "%", height: 48 / 282 * 100 + "%" });
    byId("keyboard").append(button); keys.set(code, button); bindPad(button, code);
  }
  document.querySelectorAll("[data-steer]").forEach(button => bindPad(button, button.dataset.steer));
  document.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (!(keys.has(event.code) || event.code === "ArrowLeft" || event.code === "ArrowRight")) return;
    if (event.code === "Space" && event.target.closest?.("button")) return;
    event.preventDefault();
    if (!event.repeat) keyStart(event.code, "physical");
  });
  document.addEventListener("keyup", event => keyEnd(event.code, "physical"));
  let pointer = null;
  function courtX(clientX) {
    const box = court.getBoundingClientRect();
    return (clientX - box.left) / box.width * board.w;
  }
  court.addEventListener("pointerdown", event => {
    if (event.button !== 0 || pointer) return;
    pointer = { id: event.pointerId, x: event.clientX, y: event.clientY, state, dragged: false };
    court.setPointerCapture(event.pointerId); court.focus({ preventScroll: true });
    steer(courtX(event.clientX));
  });
  court.addEventListener("pointermove", event => {
    if (pointer && event.pointerId === pointer.id) {
      pointer.dragged ||= Math.hypot(event.clientX - pointer.x, event.clientY - pointer.y) > 4;
      steer(courtX(event.clientX));
    } else if (!pointer && event.pointerType === "mouse") steer(courtX(event.clientX));
  });
  court.addEventListener("pointerup", event => {
    if (!pointer || event.pointerId !== pointer.id) return;
    const tap = !pointer.dragged && pointer.state === state;
    pointer = null;
    if (tap && ["ready", "paused", "won", "lost"].includes(state)) activate();
  });
  court.addEventListener("lostpointercapture", () => { pointer = null; });
  byId("play").addEventListener("click", activate);
  byId("restart").addEventListener("click", () => {
    if (current) { reset(newest || current); court.focus({ preventScroll: true }); }
  });
  byId("help").addEventListener("click", () => {
    const panel = byId("instructions"); panel.hidden = !panel.hidden;
    byId("help").setAttribute("aria-expanded", String(!panel.hidden));
    if (!panel.hidden && state === "playing") setState("paused", "Game paused.");
  });
  function background() {
    held.clear(); updateKeys(); pointer = null; lastTime = 0;
    if (state === "playing") setState("paused", "Game paused.");
  }
  window.addEventListener("blur", background);
  document.addEventListener("visibilitychange", () => { if (document.hidden) background(); });
  narrow.addEventListener("change", () => {
    // Keep the current geometry throughout a rally. SVG scaling preserves the shot
    // on rotation or window resize; the next new game uses the new aspect ratio.
    if (current && !started && state === "ready") reset(current);
  });

  board = dimensions(); drawGrid(); setState("loading");
  const bundled = window.validateContributionSnapshot(window.CONTRIBUTION_SNAPSHOT);
  if (bundled) reset(bundled);
  window.loadContributionSnapshot().then(latest => {
    newest = latest;
    if (!current || (!started && !interacted && JSON.stringify(latest.days) !== JSON.stringify(current.days))) reset(latest);
  }).catch(() => { if (!current) setState("unavailable"); });
})();
