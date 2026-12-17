"use strict";

(() => {
  // ------------------------------------------------------------------ 定数
  const CONFIG = JSON.parse(document.getElementById("app-config").textContent);
  const ROWS = CONFIG.rows;
  const COLS = CONFIG.cols;
  const SIZE = ROWS * COLS;
  const LABELS = { red: "火", green: "木", blue: "水", yellow: "光", purple: "闇", heart: "回" };
  const COLORS = {};
  for (const c of CONFIG.colors) COLORS[c.id] = { ...c, label: LABELS[c.key] || c.name.slice(0, 1) };
  const DIR_ARROW = { UP: "↑", DOWN: "↓", LEFT: "←", RIGHT: "→" };
  const DIR_JA = { UP: "上", DOWN: "下", LEFT: "左", RIGHT: "右" };
  const STEP_MS = 260; // 1 手あたりの基本時間
  const FRAME_MS = { start: 800, move: STEP_MS, match: 760, clear: 380, fall: 560, end: 1200 };
  const RINGS = ["#ffffff", "#ffd27a", "#8fd3ff", "#b8f5a0", "#ffb3d1", "#d6b8ff"];
  const ROUTE_FROM = [255, 255, 255];
  const ROUTE_TO = [255, 140, 30];
  const SETTINGS_KEY = "puzzlesearch.settings.v1";

  const $ = (id) => document.getElementById(id);
  const els = {
    status: $("status"),
    dropzone: $("dropzone"),
    fileInput: $("file-input"),
    dzEmpty: document.querySelector(".dz-empty"),
    dzPreview: document.querySelector(".dz-preview"),
    shot: $("shot"),
    shotRect: $("shot-rect"),
    btnRandom: $("btn-random"),
    btnClear: $("btn-clear"),
    rectPanel: $("rect-panel"),
    rectMode: $("rect-mode"),
    rectInputs: { top: $("rect-top"), bottom: $("rect-bottom"), left: $("rect-left"), right: $("rect-right") },
    btnRectApply: $("btn-rect-apply"),
    btnRectAuto: $("btn-rect-auto"),
    optBeam: $("opt-beam"),
    optMoves: $("opt-moves"),
    optMovesOut: $("opt-moves-out"),
    btnSolve: $("btn-solve"),
    tabSim: $("tab-sim"),
    tabShot: $("tab-shot"),
    btnEdit: $("btn-edit"),
    palette: $("palette"),
    paletteColors: $("palette-colors"),
    btnEditCancel: $("btn-edit-cancel"),
    btnEditApply: $("btn-edit-apply"),
    board: $("board"),
    cells: $("board-cells"),
    shotCanvas: $("board-shot"),
    orbs: $("board-orbs"),
    route: $("board-route"),
    badges: $("board-badges"),
    comboPop: $("combo-pop"),
    boardEmpty: $("board-empty"),
    busy: $("board-busy"),
    busyText: $("busy-text"),
    busyFill: $("busy-fill"),
    busySub: $("busy-sub"),
    plFirst: $("pl-first"),
    plPrev: $("pl-prev"),
    plPlay: $("pl-play"),
    plNext: $("pl-next"),
    plLast: $("pl-last"),
    seek: $("pl-seek"),
    speed: $("pl-speed"),
    frameLabel: $("frame-label"),
    resultEmpty: $("result-empty"),
    result: $("result"),
    rCombos: $("r-combos"),
    rMeter: $("r-meter"),
    rMax: $("r-max"),
    rMoves: $("r-moves"),
    rStart: $("r-start"),
    rTime: $("r-time"),
    rBeam: $("r-beam"),
    rRoute: $("r-route"),
    rCascade: $("r-cascade"),
    btnCopy: $("btn-copy"),
    toast: $("toast"),
  };

  // ------------------------------------------------------------------ 状態
  const state = {
    image: null, // { file, url, el, width, height }
    recognition: null, // /api/recognize の応答
    board: null, // 現在の盤面 (色番号 30 個)
    lowConf: new Set(), // 認識の確信度が低いマス
    result: null, // /api/solve の結果
    frames: [],
    frame: 0,
    playing: false,
    timer: null,
    solveCtrl: null,
    editing: null, // 編集中: { board, lowConf } (取り消し用の元の状態)
    paint: CONFIG.colors[0].id,
    view: "sim",
    speed: 1,
    cellEls: [],
    orbEls: [],
  };

  // ------------------------------------------------------------------ ユーティリティ
  const rowOf = (i) => Math.floor(i / COLS);
  const colOf = (i) => i % COLS;
  const center = (i) => [colOf(i) * 100 + 50, rowOf(i) * 100 + 50];
  const identity = () => Array.from({ length: SIZE }, (_, i) => i);
  const svgEl = (tag, attrs = {}) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    return el;
  };
  const lerpColor = (t) => {
    const c = ROUTE_FROM.map((a, i) => Math.round(a + (ROUTE_TO[i] - a) * t));
    return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
  };
  const fmtPos = (i) => `(x,y)=(${colOf(i)},${rowOf(i)})`;

  function setStatus(text, kind = "") {
    els.status.textContent = text;
    els.status.className = "status" + (kind ? ` is-${kind}` : "");
  }

  let toastTimer = null;
  function toast(message, kind = "error") {
    els.toast.textContent = message;
    els.toast.className = "toast" + (kind === "error" ? "" : ` ${kind}`);
    els.toast.hidden = false;
    clearTimeout(toastTimer);
    const ms = Math.max(kind === "info" ? 1800 : 4000, message.length * 90);  // 長い文は長めに表示
    toastTimer = setTimeout(() => (els.toast.hidden = true), ms);
  }

  async function readJson(res) {
    try {
      return await res.json();
    } catch {
      return {};
    }
  }

  // ------------------------------------------------------------------ 設定
  function loadSettings() {
    let saved = {};
    try {
      saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");
    } catch {
      saved = {};
    }
    const beam = String(saved.beam_width || CONFIG.defaults.beam_width);
    if ([...els.optBeam.options].some((o) => o.value === beam)) els.optBeam.value = beam;
    els.optMoves.value = saved.max_moves || CONFIG.defaults.max_moves;
    els.optMovesOut.textContent = els.optMoves.value;
    if (saved.speed) {
      els.speed.value = String(saved.speed);
      state.speed = Number(els.speed.value) || 1;
    }
    applySpeed();
  }

  function saveSettings() {
    try {
      localStorage.setItem(
        SETTINGS_KEY,
        JSON.stringify({ beam_width: Number(els.optBeam.value), max_moves: Number(els.optMoves.value), speed: state.speed })
      );
    } catch {
      /* 保存できなくても動作には影響しない */
    }
  }

  function applySpeed() {
    els.board.style.setProperty("--step-ms", `${Math.round(STEP_MS / state.speed)}ms`);
  }

  // ------------------------------------------------------------------ 盤面の DOM
  function buildCells() {
    els.cells.innerHTML = "";
    state.cellEls = identity().map((i) => {
      const cell = document.createElement("div");
      cell.className = "cell" + ((rowOf(i) + colOf(i)) % 2 ? " alt" : "");
      cell.addEventListener("click", () => onCellClick(i));
      els.cells.appendChild(cell);
      return cell;
    });
  }

  function paintOrb(el, color) {
    const info = COLORS[color];
    el.className = `orb ${info.key}`;
    el.firstChild.textContent = info.label;
    el.title = info.name;
  }

  function createOrbs(board) {
    els.orbs.innerHTML = "";
    state.orbEls = board.map((color, id) => {
      const orb = document.createElement("div");
      orb.appendChild(document.createElement("div")).className = "gem";
      paintOrb(orb, color);
      orb.style.setProperty("--r", rowOf(id));
      orb.style.setProperty("--c", colOf(id));
      els.orbs.appendChild(orb);
      return orb;
    });
  }

  /** 結果がない (または編集中の) ときに表示する、盤面だけのフレーム */
  const previewFrame = () => ({ kind: "preview", layout: identity(), held: -1, step: 0, combos: 0 });

  function setBoard(board) {
    state.board = board.slice();
    state.result = null;
    createOrbs(state.board);
    state.frames = [previewFrame()];
    renderFrame(0);
    els.boardEmpty.hidden = true;
    els.btnEdit.disabled = false;
    els.btnSolve.disabled = false;
    els.btnClear.disabled = false;
    clearResultPanel();
    updatePlayer();
  }

  // ------------------------------------------------------------------ フレーム生成
  /** 盤面の落下 (layout はマスごとのドロップ ID、-1 は空き) */
  function fall(layout, cleared) {
    const out = new Array(SIZE).fill(-1);
    for (let c = 0; c < COLS; c++) {
      let write = (ROWS - 1) * COLS + c;
      for (let r = ROWS - 1; r >= 0; r--) {
        const i = r * COLS + c;
        if (!cleared.has(i)) {
          out[write] = layout[i];
          write -= COLS;
        }
      }
    }
    return out;
  }

  function buildFrames(result) {
    const route = result.route;
    const last = route.length - 1;
    const colorsOf = (layout) => layout.map((id) => (id < 0 ? 0 : result.board[id]));
    const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
    const frames = [];
    let layout = identity();

    frames.push({ kind: "start", layout: layout.slice(), held: layout[route[0]], step: 0, combos: 0 });
    for (let i = 1; i <= last; i++) {
      const a = route[i - 1];
      const b = route[i];
      [layout[a], layout[b]] = [layout[b], layout[a]];
      frames.push({ kind: "move", layout: layout.slice(), held: layout[b], step: i, combos: 0, dir: result.directions[i - 1] });
    }
    if (!same(colorsOf(layout), result.moved_board)) console.warn("moved board mismatch");

    let combos = 0;
    result.cascade.forEach((stage, k) => {
      const groups = stage.combos.map((g, j) => ({ ...g, no: combos + j + 1, ring: RINGS[j % RINGS.length] }));
      combos += stage.combos.length;
      const cleared = new Set(stage.combos.flatMap((g) => g.cells));
      const base = { held: -1, step: last, combos, stage: k, groups };
      frames.push({ ...base, kind: "match", layout: layout.slice() });
      frames.push({ ...base, kind: "clear", layout: layout.map((id, i) => (cleared.has(i) ? -1 : id)), ghosts: false });
      layout = fall(layout, cleared);
      frames.push({ ...base, kind: "fall", layout: layout.slice(), groups: [] });
      if (!same(colorsOf(layout), stage.after)) console.warn("cascade mismatch at stage", k);
    });
    frames.push({ kind: "end", layout: layout.slice(), held: -1, step: last, combos });
    return frames;
  }

  // ------------------------------------------------------------------ 描画
  function renderFrame(index, { animate = false } = {}) {
    const frame = state.frames[index];
    if (!frame) return;
    state.frame = index;

    const where = new Map();
    frame.layout.forEach((id, cell) => id >= 0 && where.set(id, cell));
    const rings = new Map();
    for (const g of frame.groups || []) for (const cell of g.cells) rings.set(cell, g.ring);
    const showLowConf = frame.kind === "preview" || frame.kind === "start";

    state.orbEls.forEach((el, id) => {
      const cell = where.get(id);
      if (cell === undefined) {
        el.classList.add("gone");
        el.classList.remove("held", "matched", "lowconf");
        return;
      }
      el.classList.remove("gone");
      el.style.setProperty("--r", rowOf(cell));
      el.style.setProperty("--c", colOf(cell));
      el.classList.toggle("held", id === frame.held);
      const ring = rings.get(cell);
      el.classList.toggle("matched", Boolean(ring));
      if (ring) el.style.setProperty("--ring", ring);
      el.classList.toggle("lowconf", showLowConf && id !== frame.held && state.lowConf.has(cell));
    });

    state.cellEls.forEach((cell, i) => cell.classList.toggle("unknown", frame.ghosts !== false && frame.layout[i] < 0));
    renderBadges(frame);
    renderRoute(frame);
    updateComboPop(frame, animate);

    els.frameLabel.innerHTML = frameLabel(frame);
    els.seek.value = String(index);
    updateChips(frame);
    updatePlayer();
  }

  function frameLabel(frame) {
    const r = state.result;
    switch (frame.kind) {
      case "start":
        return `<b>開始</b>　${fmtPos(r.route[0])} のドロップをつかむ`;
      case "move":
        return `<b>${frame.step} / ${r.moves} 手目</b>　${DIR_ARROW[frame.dir]} ${DIR_JA[frame.dir]}へ`;
      case "match":
      case "clear":
        return `<b>${frame.stage + 1} 段目</b>　${frame.groups.length} コンボ消去（累計 ${frame.combos}）`;
      case "fall":
        return `<b>${frame.stage + 1} 段目</b>　ドロップが落下`;
      case "end":
        return `<b>完了</b>　合計 ${frame.combos} コンボ`;
      default:
        return state.editing ? "色を選んでマスをクリックすると修正できます" : "&nbsp;";
    }
  }

  function renderBadges(frame) {
    els.badges.innerHTML = "";
    if (frame.kind !== "match") return;
    for (const g of frame.groups) {
      const avg = (f) => g.cells.reduce((s, c) => s + f(c), 0) / g.cells.length;
      const badge = document.createElement("div");
      badge.className = "badge";
      badge.textContent = g.no;
      badge.style.left = `${((avg(colOf) + 0.5) / COLS) * 100}%`;
      badge.style.top = `${((avg(rowOf) + 0.5) / ROWS) * 100}%`;
      badge.style.background = g.ring;
      els.badges.appendChild(badge);
    }
  }

  /** 消去が始まってからは累計コンボ数を表示し、新しく消えた瞬間だけ弾むように見せる */
  function updateComboPop(frame, animate) {
    const pop = els.comboPop;
    const visible = ["match", "clear", "fall", "end"].includes(frame.kind) && frame.combos > 0 && state.view === "sim";
    pop.classList.toggle("visible", visible);
    pop.classList.remove("bump");
    if (!visible) return;
    pop.textContent = `${frame.combos} COMBO`;
    if (animate && frame.kind === "match") {
      void pop.offsetWidth; // アニメーションを最初から再生させる
      pop.classList.add("bump");
    }
  }

  /** ルートの線を描く。同じ辺を何度も通るときは少しずらして重ならないようにする */
  function routeGeometry(route) {
    const used = new Map();
    const segs = [];
    let prevEnd = null;
    for (let i = 1; i < route.length; i++) {
      const a = route[i - 1];
      const b = route[i];
      const key = a < b ? `${a}-${b}` : `${b}-${a}`;
      const k = used.get(key) || 0;
      used.set(key, k + 1);
      const off = k === 0 ? 0 : (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 13;
      const [x1, y1] = center(a);
      const [x2, y2] = center(b);
      const horizontal = y1 === y2;
      const p1 = [x1 + (horizontal ? 0 : off), y1 + (horizontal ? off : 0)];
      const p2 = [x2 + (horizontal ? 0 : off), y2 + (horizontal ? off : 0)];
      const pts = prevEnd ? [prevEnd, p1, p2] : [p1, p2];
      segs.push({ i, pts, end: p2, dir: [Math.sign(x2 - x1), Math.sign(y2 - y1)] });
      prevEnd = p2;
    }
    return segs;
  }

  function renderRoute(frame) {
    const svg = els.route;
    svg.innerHTML = "";
    const r = state.result;
    const hidden = !r || state.editing || frame.kind === "preview";
    svg.classList.toggle("faded", !hidden && state.view === "sim" && ["match", "clear", "fall", "end"].includes(frame.kind));
    if (hidden) return;

    const route = r.route;
    const n = route.length - 1;
    const progress = frame.kind === "move" || (frame.kind === "start" && state.playing);
    const segs = routeGeometry(route);
    const toPoints = (pts) => pts.map((p) => p.join(",")).join(" ");

    const outlines = svgEl("g");
    const mains = svgEl("g");
    for (const s of segs) {
      const todo = progress && s.i > frame.step;
      outlines.appendChild(svgEl("polyline", { points: toPoints(s.pts), class: `route-seg outline${todo ? " todo" : ""}`, "data-seg": s.i }));
      mains.appendChild(
        svgEl("polyline", {
          points: toPoints(s.pts),
          class: `route-seg main${todo ? " todo" : ""}`,
          stroke: lerpColor(n > 1 ? (s.i - 1) / (n - 1) : 1),
          "data-seg": s.i,
        })
      );
    }
    svg.append(outlines, mains);

    if (n > 0) {
      const tail = segs[segs.length - 1];
      const [ex, ey] = tail.end;
      const [dx, dy] = tail.dir;
      const px = -dy;
      const py = dx;
      const tip = [ex + dx * 20, ey + dy * 20];
      const l = [ex - dx * 10 + px * 17, ey - dy * 10 + py * 17];
      const rr = [ex - dx * 10 - px * 17, ey - dy * 10 - py * 17];
      svg.appendChild(
        svgEl("polygon", {
          points: toPoints([tip, l, rr]),
          class: "route-end",
          fill: lerpColor(1),
          opacity: progress && frame.step < n ? 0.3 : 1,
        })
      );
    }

    const [sx, sy] = center(route[0]);
    const start = svgEl("g", { class: "route-start" });
    start.append(svgEl("circle", { cx: sx, cy: sy, r: 21 }), svgEl("text", { x: sx, y: sy + 1 }));
    start.lastChild.textContent = "S";
    svg.appendChild(start);

    // スクショ表示ではドロップが動かないので、指の位置を丸で示す
    if (state.view === "shot" && frame.kind === "move") {
      const p = frame.step === 0 ? center(route[0]) : segs[frame.step - 1].end;
      svg.appendChild(svgEl("circle", { cx: p[0], cy: p[1], r: 38, class: "route-finger" }));
    }
  }

  function highlightSegment(i, on) {
    els.route.querySelectorAll(`[data-seg="${i}"]`).forEach((el) => el.classList.toggle("hl", on));
  }

  // ------------------------------------------------------------------ 結果パネル
  function clearResultPanel() {
    els.result.hidden = true;
    els.resultEmpty.hidden = false;
    els.resultEmpty.textContent = state.board ? "計算中、または未計算です。" : "まだ結果はありません。";
    els.rRoute.innerHTML = "";
    els.rCascade.innerHTML = "";
  }

  function renderResultPanel(r) {
    els.resultEmpty.hidden = true;
    els.result.hidden = false;
    els.rCombos.textContent = r.combos;
    els.rMax.textContent = r.max_possible;
    els.rMeter.style.width = `${r.max_possible ? (r.combos / r.max_possible) * 100 : 0}%`;
    els.rMoves.innerHTML = `${r.moves} 手<small>上限 ${r.max_moves} 手</small>`;
    els.rStart.innerHTML = `(${r.start.col}, ${r.start.row})<small>${r.start.col + 1}列目・${r.start.row + 1}段目</small>`;
    els.rStart.title = `左から${r.start.col + 1}列目・上から${r.start.row + 1}段目`;
    const early = r.searched_depth < r.max_moves ? "<small>最大コンボに到達して打ち切り</small>" : "";
    els.rTime.innerHTML = `${r.elapsed.toFixed(2)} 秒${early}`;
    els.rBeam.textContent = r.beam_width.toLocaleString();

    els.rRoute.innerHTML = "";
    const addChip = (html, frameIndex, cls, seg) => {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `chip ${cls}`;
      btn.innerHTML = html;
      btn.addEventListener("click", () => jumpTo(frameIndex));
      if (seg) {
        btn.addEventListener("mouseenter", () => highlightSegment(seg, true));
        btn.addEventListener("mouseleave", () => highlightSegment(seg, false));
      }
      li.appendChild(btn);
      els.rRoute.appendChild(li);
    };
    addChip(`S <small>${r.start.col},${r.start.row}</small>`, 0, "start");
    r.directions.forEach((d, j) => addChip(`${DIR_ARROW[d]}<small>${j + 1}</small>`, j + 1, "", j + 1));
    els.btnCopy.disabled = r.moves === 0;

    els.rCascade.innerHTML = "";
    if (!r.cascade.length) {
      const li = document.createElement("li");
      li.textContent = "消えるドロップはありません";
      els.rCascade.appendChild(li);
    }
    r.cascade.forEach((stage, k) => {
      const li = document.createElement("li");
      li.dataset.stage = k;
      li.innerHTML = `<span class="stage">${k + 1}段目</span>`;
      for (const g of stage.combos) {
        const info = COLORS[g.color];
        const mini = document.createElement("span");
        mini.className = `mini ${info.key}`;
        mini.style.setProperty("--o", `var(--orb-${info.key})`);
        mini.innerHTML = `<i></i>×${g.cells.length}`;
        mini.title = `${info.name} ${g.cells.length}個`;
        li.appendChild(mini);
      }
      li.addEventListener("click", () => jumpTo(state.frames.findIndex((f) => f.kind === "match" && f.stage === k)));
      els.rCascade.appendChild(li);
    });
  }

  function updateChips(frame) {
    const chips = els.rRoute.querySelectorAll(".chip");
    const inRoute = frame.kind === "start" || frame.kind === "move";
    chips.forEach((chip, i) => {
      chip.classList.toggle("current", inRoute && i === frame.step && i > 0);
      chip.classList.toggle("done", i > 0 && (inRoute ? i < frame.step : frame.kind !== "preview"));
    });
    els.rCascade.querySelectorAll("li[data-stage]").forEach((li) => {
      li.classList.toggle("current", frame.stage !== undefined && Number(li.dataset.stage) === frame.stage);
    });
  }

  function showResult(result) {
    state.result = result;
    createOrbs(result.board);
    state.frames = buildFrames(result);
    els.seek.max = String(state.frames.length - 1);
    renderResultPanel(result);
    renderFrame(0);
    if (result.moves === 0) {
      setStatus("コンボできるルートが見つかりませんでした", "error");
    } else {
      setStatus(`${result.combos} コンボのルートが見つかりました（${result.moves} 手・${result.elapsed.toFixed(2)} 秒）`, "ok");
    }
  }

  // ------------------------------------------------------------------ 再生
  function frameDuration(frame) {
    return (FRAME_MS[frame.kind] || STEP_MS) / state.speed;
  }

  function play() {
    if (state.frames.length < 2) return;
    if (state.frame >= state.frames.length - 1) renderFrame(0);
    state.playing = true;
    renderFrame(state.frame);
    scheduleNext();
  }

  function scheduleNext() {
    clearTimeout(state.timer);
    state.timer = setTimeout(() => {
      if (!state.playing) return;
      if (state.frame >= state.frames.length - 1) {
        pause();
        return;
      }
      renderFrame(state.frame + 1, { animate: true });
      scheduleNext();
    }, frameDuration(state.frames[state.frame]));
  }

  function pause() {
    clearTimeout(state.timer);
    if (!state.playing) return;
    state.playing = false;
    updatePlayer();
  }

  function jumpTo(index) {
    if (index < 0 || index >= state.frames.length || state.editing) return;
    pause();
    renderFrame(index, { animate: true });
  }

  function updatePlayer() {
    const ready = state.frames.length > 1 && !state.editing && !state.solveCtrl;
    const atStart = state.frame <= 0;
    const atEnd = state.frame >= state.frames.length - 1;
    els.plFirst.disabled = !ready || atStart;
    els.plPrev.disabled = !ready || atStart;
    els.plNext.disabled = !ready || atEnd;
    els.plLast.disabled = !ready || atEnd;
    els.plPlay.disabled = !ready;
    els.seek.disabled = !ready;
    els.plPlay.textContent = state.playing ? "❚❚" : "▶";
    els.plPlay.setAttribute("aria-label", state.playing ? "一時停止" : "再生");
  }

  // ------------------------------------------------------------------ 探索
  function setBusy(on, text = "") {
    els.busy.hidden = !on;
    if (on) {
      els.busyText.textContent = text;
      els.busyFill.style.width = "0%";
      els.busySub.textContent = "";
    }
    updatePlayer();
  }

  function cancelSolve() {
    if (state.solveCtrl) {
      state.solveCtrl.abort();
      state.solveCtrl = null;
    }
  }

  async function solve() {
    if (!state.board) return;
    cancelSolve();
    pause();
    const ctrl = new AbortController();
    state.solveCtrl = ctrl;
    const body = {
      board: state.board,
      beam_width: Number(els.optBeam.value),
      max_moves: Number(els.optMoves.value),
    };
    setBusy(true, "ルートを探索中…");
    setStatus("ルートを探索中…", "busy");
    els.busySub.textContent = `ビーム幅 ${body.beam_width.toLocaleString()} ・ 最大 ${body.max_moves} 手`;

    try {
      const res = await fetch("/api/solve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: ctrl.signal,
      });
      if (!res.ok) throw new Error((await readJson(res)).error || `サーバーエラー (${res.status})`);

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let result = null;
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buffer.indexOf("\n")) >= 0) {
          const line = buffer.slice(0, nl).trim();
          buffer = buffer.slice(nl + 1);
          if (!line) continue;
          const event = JSON.parse(line);
          if (event.type === "progress") {
            els.busyText.textContent = `ルートを探索中… ${event.depth} / ${event.max_moves} 手`;
            els.busyFill.style.width = `${(event.depth / event.max_moves) * 100}%`;
            els.busySub.textContent = `現在の最大 ${event.best_combos} コンボ（${event.best_moves} 手）・ ${event.elapsed.toFixed(1)} 秒`;
          } else if (event.type === "result") {
            result = event;
          } else if (event.type === "error") {
            throw new Error(event.error);
          }
        }
      }
      if (!result) throw new Error("探索結果を受け取れませんでした");
      if (state.solveCtrl !== ctrl) return;
      state.solveCtrl = null;
      setBusy(false);
      showResult(result);
    } catch (err) {
      if (err.name === "AbortError") return;
      if (state.solveCtrl === ctrl) {
        state.solveCtrl = null;
        setBusy(false);
      }
      setStatus("ルートの探索に失敗しました", "error");
      toast(err.message || String(err));
    }
  }

  // ------------------------------------------------------------------ 画像の読み込みと認識
  function loadImageElement(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("画像を表示できませんでした (PNG または JPEG を使用してください)"));
      img.src = url;
    });
  }

  async function loadFile(file) {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      toast("画像ファイル (PNG / JPEG) を選んでください");
      return;
    }
    cancelSolve();
    pause();
    leaveEdit();
    const url = URL.createObjectURL(file);
    let img;
    try {
      img = await loadImageElement(url);
    } catch (err) {
      URL.revokeObjectURL(url);
      toast(err.message);
      return;
    }
    if (state.image) URL.revokeObjectURL(state.image.url);
    state.image = { file, url, el: img, width: img.naturalWidth, height: img.naturalHeight };
    els.shot.src = url;
    els.dzEmpty.hidden = true;
    els.dzPreview.hidden = false;
    els.rectPanel.hidden = false;
    els.tabShot.disabled = false;
    els.btnClear.disabled = false;
    for (const input of Object.values(els.rectInputs)) {
      input.max = String(input === els.rectInputs.left || input === els.rectInputs.right ? img.naturalWidth : img.naturalHeight);
    }
    await recognize(null);
  }

  async function recognize(rect) {
    if (!state.image) return;
    cancelSolve();
    pause();
    setBusy(true, "盤面を認識中…");
    setStatus("盤面を認識中…", "busy");
    const form = new FormData();
    form.append("image", state.image.file);
    if (rect) for (const [k, v] of Object.entries(rect)) form.append(k, String(v));

    let data;
    try {
      const res = await fetch("/api/recognize", { method: "POST", body: form });
      data = await readJson(res);
      if (!res.ok) throw new Error(data.error || `サーバーエラー (${res.status})`);
    } catch (err) {
      setBusy(false);
      setStatus("盤面の認識に失敗しました", "error");
      toast(err.message || String(err));
      return;
    }
    state.recognition = data;
    state.lowConf = new Set(data.low_confidence);
    setBoard(data.board);
    showRect(data.rect, rect ? "manual" : data.auto_detected ? "auto" : "fallback");
    drawShot();
    if (data.low_confidence.length) {
      toast(`認識の確信度が低いマスが ${data.low_confidence.length} 個あります（? 印）。違っていたら「盤面を修正」で直してください。`, "warn");
    }
    await solve();
  }

  function showRect(rect, mode) {
    for (const [k, input] of Object.entries(els.rectInputs)) input.value = rect[k];
    els.rectMode.textContent = { auto: "自動検出", manual: "手動", fallback: "既定の比率" }[mode];
    els.rectMode.classList.toggle("manual", mode !== "auto");
    updateRectOverlay();
  }

  function rectFromInputs() {
    const v = {};
    for (const [k, input] of Object.entries(els.rectInputs)) v[k] = Math.round(Number(input.value));
    return v;
  }

  function updateRectOverlay() {
    if (!state.image) return;
    const r = rectFromInputs();
    const { width: W, height: H } = state.image;
    const valid = [r.left, r.top, r.right, r.bottom].every(Number.isFinite) && r.right > r.left && r.bottom > r.top;
    els.shotRect.hidden = !valid;
    if (!valid) return;
    Object.assign(els.shotRect.style, {
      left: `${(r.left / W) * 100}%`,
      top: `${(r.top / H) * 100}%`,
      width: `${((r.right - r.left) / W) * 100}%`,
      height: `${((r.bottom - r.top) / H) * 100}%`,
    });
  }

  function drawShot() {
    if (!state.image || !state.recognition) return;
    const { left, top, right, bottom } = state.recognition.rect;
    const canvas = els.shotCanvas;
    canvas.width = right - left;
    canvas.height = bottom - top;
    canvas.getContext("2d").drawImage(state.image.el, left, top, right - left, bottom - top, 0, 0, canvas.width, canvas.height);
  }

  function setView(view) {
    if (view === "shot" && !state.image) return;
    state.view = view;
    els.tabSim.classList.toggle("active", view === "sim");
    els.tabShot.classList.toggle("active", view === "shot");
    els.tabSim.setAttribute("aria-selected", String(view === "sim"));
    els.tabShot.setAttribute("aria-selected", String(view === "shot"));
    els.board.classList.toggle("view-shot", view === "shot");
    els.shotCanvas.hidden = view !== "shot";
    renderFrame(state.frame);
  }

  function clearAll() {
    cancelSolve();
    pause();
    leaveEdit();
    if (state.image) URL.revokeObjectURL(state.image.url);
    Object.assign(state, { image: null, recognition: null, board: null, result: null, frames: [], frame: 0, lowConf: new Set() });
    els.shot.removeAttribute("src");
    els.dzEmpty.hidden = false;
    els.dzPreview.hidden = true;
    els.rectPanel.hidden = true;
    els.fileInput.value = "";
    setView("sim");
    els.tabShot.disabled = true;
    els.orbs.innerHTML = "";
    els.route.innerHTML = "";
    els.badges.innerHTML = "";
    state.orbEls = [];
    state.cellEls.forEach((c) => c.classList.remove("unknown"));
    els.boardEmpty.hidden = false;
    els.btnEdit.disabled = true;
    els.btnSolve.disabled = true;
    els.btnClear.disabled = true;
    els.frameLabel.innerHTML = "&nbsp;";
    clearResultPanel();
    updatePlayer();
    setStatus("スクリーンショットをドロップしてください");
  }

  function randomBoard() {
    const b = new Array(SIZE);
    for (let i = 0; i < SIZE; i++) {
      const r = rowOf(i);
      const c = colOf(i);
      let v;
      do {
        v = 1 + Math.floor(Math.random() * 6);
      } while ((c >= 2 && b[i - 1] === v && b[i - 2] === v) || (r >= 2 && b[i - COLS] === v && b[i - 2 * COLS] === v));
      b[i] = v;
    }
    return b;
  }

  // ------------------------------------------------------------------ 盤面の修正
  function buildPalette() {
    els.paletteColors.innerHTML = "";
    for (const c of CONFIG.colors) {
      const info = COLORS[c.id];
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `swatch ${info.key}${c.id === state.paint ? " selected" : ""}`;
      btn.style.background = `var(--orb-${info.key})`;
      btn.textContent = info.label;
      btn.title = info.name;
      btn.setAttribute("aria-label", info.name);
      btn.addEventListener("click", () => {
        state.paint = c.id;
        els.paletteColors.querySelectorAll(".swatch").forEach((s) => s.classList.toggle("selected", s === btn));
      });
      els.paletteColors.appendChild(btn);
    }
  }

  function enterEdit() {
    if (!state.board || state.editing) return;
    cancelSolve();
    setBusy(false);
    pause();
    if (state.view !== "sim") setView("sim");
    state.editing = { board: state.board.slice(), lowConf: new Set(state.lowConf), result: state.result };
    createOrbs(state.board);
    state.frames = [previewFrame()];
    els.palette.hidden = false;
    els.board.classList.add("is-editing");
    els.btnEdit.setAttribute("aria-pressed", "true");
    renderFrame(0);
    setStatus("盤面の修正中: 色を選んでマスをクリックしてください");
  }

  function leaveEdit() {
    if (!state.editing) return null;
    const saved = state.editing;
    state.editing = null;
    els.palette.hidden = true;
    els.board.classList.remove("is-editing");
    els.btnEdit.setAttribute("aria-pressed", "false");
    return saved;
  }

  function onCellClick(i) {
    if (!state.editing) return;
    state.board[i] = state.paint;
    state.lowConf.delete(i);
    paintOrb(state.orbEls[i], state.paint);
    renderFrame(0);
  }

  function applyEdit() {
    leaveEdit();
    setBoard(state.board);
    solve();
  }

  function cancelEdit() {
    const saved = leaveEdit();
    if (!saved) return;
    state.board = saved.board;
    state.lowConf = saved.lowConf;
    if (saved.result) {
      showResult(saved.result);
    } else {
      setBoard(state.board);
      solve();
    }
  }

  // ------------------------------------------------------------------ イベント
  function bindEvents() {
    els.fileInput.addEventListener("change", () => loadFile(els.fileInput.files[0]));
    els.dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        els.fileInput.click();
      }
    });

    // ページのどこにドロップしても読み込む
    let dragDepth = 0;
    window.addEventListener("dragenter", (e) => {
      if (![...(e.dataTransfer?.types || [])].includes("Files")) return;
      dragDepth++;
      els.dropzone.classList.add("is-over");
    });
    window.addEventListener("dragleave", () => {
      dragDepth = Math.max(0, dragDepth - 1);
      if (!dragDepth) els.dropzone.classList.remove("is-over");
    });
    window.addEventListener("dragover", (e) => e.preventDefault());
    window.addEventListener("drop", (e) => {
      e.preventDefault();
      dragDepth = 0;
      els.dropzone.classList.remove("is-over");
      const file = [...(e.dataTransfer?.files || [])].find((f) => f.type.startsWith("image/"));
      if (file) loadFile(file);
      else if (e.dataTransfer?.files?.length) toast("画像ファイル (PNG / JPEG) をドロップしてください");
    });
    window.addEventListener("paste", (e) => {
      const item = [...(e.clipboardData?.items || [])].find((it) => it.kind === "file" && it.type.startsWith("image/"));
      if (item) {
        e.preventDefault();
        loadFile(item.getAsFile());
      }
    });

    els.btnRandom.addEventListener("click", () => {
      clearAll();
      setBoard(randomBoard());
      solve();
    });
    els.btnClear.addEventListener("click", clearAll);

    for (const input of Object.values(els.rectInputs)) input.addEventListener("input", updateRectOverlay);
    els.btnRectApply.addEventListener("click", () => {
      const r = rectFromInputs();
      if (!(r.right - r.left >= COLS && r.bottom - r.top >= ROWS)) {
        toast("範囲が不正です（右端 > 左端、下端 > 上端 にしてください）");
        return;
      }
      leaveEdit();
      recognize(r);
    });
    els.btnRectAuto.addEventListener("click", () => {
      leaveEdit();
      recognize(null);
    });

    els.optMoves.addEventListener("input", () => (els.optMovesOut.textContent = els.optMoves.value));
    els.optMoves.addEventListener("change", saveSettings);
    els.optBeam.addEventListener("change", saveSettings);
    els.btnSolve.addEventListener("click", () => {
      if (state.editing) leaveEdit();
      setBoard(state.board);
      solve();
    });

    els.tabSim.addEventListener("click", () => setView("sim"));
    els.tabShot.addEventListener("click", () => setView("shot"));
    els.btnEdit.addEventListener("click", () => (state.editing ? cancelEdit() : enterEdit()));
    els.btnEditApply.addEventListener("click", applyEdit);
    els.btnEditCancel.addEventListener("click", cancelEdit);

    els.plPlay.addEventListener("click", () => (state.playing ? pause() : play()));
    els.plFirst.addEventListener("click", () => jumpTo(0));
    els.plLast.addEventListener("click", () => jumpTo(state.frames.length - 1));
    els.plPrev.addEventListener("click", () => jumpTo(state.frame - 1));
    els.plNext.addEventListener("click", () => jumpTo(state.frame + 1));
    els.seek.addEventListener("input", () => jumpTo(Number(els.seek.value)));
    els.speed.addEventListener("change", () => {
      state.speed = Number(els.speed.value) || 1;
      applySpeed();
      saveSettings();
      if (state.playing) scheduleNext();
    });

    els.btnCopy.addEventListener("click", async () => {
      const r = state.result;
      if (!r) return;
      const text = `${fmtPos(r.route[0])} ${r.directions.map((d) => DIR_ARROW[d]).join("")}（${r.combos}コンボ）`;
      try {
        await navigator.clipboard.writeText(text);
        toast("ルートをコピーしました", "info");
      } catch {
        toast("クリップボードにコピーできませんでした");
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.target.closest("input, select, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.target.closest("button") && (e.key === " " || e.key === "Enter")) return;
      const actions = {
        " ": () => (state.playing ? pause() : play()),
        ArrowLeft: () => jumpTo(state.frame - 1),
        ArrowRight: () => jumpTo(state.frame + 1),
        Home: () => jumpTo(0),
        End: () => jumpTo(state.frames.length - 1),
      };
      if (actions[e.key] && state.frames.length > 1 && !state.editing) {
        e.preventDefault();
        actions[e.key]();
      }
    });
  }

  // ------------------------------------------------------------------ 起動
  buildCells();
  buildPalette();
  loadSettings();
  bindEvents();
  updatePlayer();
})();
