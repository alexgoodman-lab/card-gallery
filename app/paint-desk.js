/*
 * Paint this: the desk. The big picture, everything their hands can do on it, and the four tabs beside it.
 */
import { isLight, toHex } from "./paint-colour.js";
import { area, clamp, densify, simplify, smooth } from "./paint-lines.js";
import { coloursPanel, outlinePanel, outlineTools, placementText, sizePanel } from "./paint-panels.js";
import { printPanel } from "./paint-print.js";
import { ENERGY_CARD, Painting, addPath, current, flush, makeCanvas, onSaving, save, saveNow } from "./paint-work.js";

const TABS = [
  { id: "outline", name: "Outline", panel: outlinePanel },
  { id: "size", name: "Size", panel: sizePanel },
  { id: "colours", name: "Colours", panel: coloursPanel },
  { id: "print", name: "Print", panel: printPanel },
];
const lastTab = { painting: "", tab: "outline" }; // so coming back from another page lands on the same tab

const RED = "#c81e3a";
const GREEN = "#2f9e5b";
const LINE = [22, 24, 30];
const MOST_ZOOM = 8;
const BRUSH_PX = 12; // half the brush's width on screen, about a fingertip
const TAP_PX = 9; // moving less than this still counts as a tap
const SLOW_MS = 8000; // how long the edge finder gets before Cancel is offered
const PAUSE_MS = 900; // scrolling or pressing keys counts as one step for Undo until it stops for this long

const round1 = (v) => Math.round(v * 10) / 10;
const isTyping = (target) => /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) && target.type !== "range";

class Desk {
  constructor(painting) {
    this.painting = painting;
    this.tab = lastTab.painting === painting.id ? lastTab.tab : "outline";
    lastTab.painting = painting.id;
    this.tool = painting.hasLines ? null : "circle"; // "circle", "add", "leave", "draw", "rub", or null to look around
    this.showing = "picture"; // or "lines", for just the lines
    this.view = { zoom: 1, x: 0, y: 0 };
    this.colour = null; // the colour they last tapped
    this.waiting = false; // true while the edge finder is working
    this.stroke = null; // what a finger is drawing right now
    this.fingers = new Map();
    this.pinch = null;
    this.drag = null;
    this.ratio = Math.min(2, devicePixelRatio || 1); // sharper than 2 can't be seen, and costs a phone a lot
    this.build();
  }

  get state() {
    return this.painting.state;
  }

  /** False once they have gone to another page. */
  get isOpen() {
    return this.stage.isConnected && current === this.painting;
  }

  /* ---------- putting it on the page ---------- */

  build() {
    this.canvas = makeCanvas(10, 10);
    this.canvas.className = "easelcv";
    this.scene = makeCanvas(10, 10); // everything but the stroke in progress, so drawing stays quick
    this.loupe = el("div", { className: "loupe", "aria-hidden": "true" });
    this.notice = el("p", { className: "easelsay", role: "status", hidden: true });
    this.stage = el("div", { className: "easel", tabIndex: 0, role: "img" }, this.canvas, this.loupe, this.notice);
    const travel = (symbol, label, onclick) => el("button", { "aria-label": label, title: label, onclick }, icon(symbol));
    this.undoButton = travel("undo", "Undo", () => this.undo());
    this.redoButton = travel("redo", "Redo", () => this.redo());
    this.panel = el("div", { className: "deskpanel" });
    this.tabs = el(
      "div",
      { className: "segs desksegs", role: "tablist", style: "--of:" + TABS.length },
      ...TABS.map(({ id, name }) => el("button", { role: "tab", textContent: name, onclick: () => this.turnTo(id) })),
    );
    this.saveButton = el("button", { className: "savedraft", onclick: () => this.saveDraft() });
    this.addHands();
    this.addKeys();
  }

  show() {
    show(
      "back",
      el(
        "div",
        { className: "desktop" },
        el("div", { className: "deskart" }, this.stage),
        el("div", { className: "deskside" }, el("h1", { className: "deskname" }, this.painting.card.name), this.tabs, this.panel),
      ),
    );
    main.querySelector(".head").append(el("div", { className: "deskhistory" }, this.undoButton, this.redoButton), this.saveButton);
    this.showSaved(this.painting.isNew ? "" : "saved");
    const stopListening = onSaving((what, painting) => {
      if (!this.isOpen) stopListening();
      else if (painting === this.painting) this.showSaved(what);
    });
    this.turnTo(this.tab);
    const resized = new ResizeObserver(() => {
      if (this.isOpen) this.draw();
      else resized.disconnect();
    });
    resized.observe(this.stage);
    this.refreshDetails();
    this.warmUp();
    if (this.painting.lostSize && !this.painting.isNew) toast("The size this was on is gone, so it's on an energy card now");
    this.painting.lostSize = false;
    setTimeout(stayAwake, 0);
  }

  async warmUp() {
    if (this.painting.helper === "ready") return;
    await this.painting.warmUp();
    if (!this.isOpen) return;
    this.refreshDetails(); // now that lettering can be left out
    if (this.tab === "outline" && !this.stroke) this.refreshTools();
  }

  turnTo(id) {
    this.tab = lastTab.tab = id;
    this.stroke = null;
    const index = TABS.findIndex((tab) => tab.id === id);
    this.tabs.style.setProperty("--n", index);
    [...this.tabs.children].forEach((button, i) => button.setAttribute("aria-selected", i === index));
    this.refresh();
  }

  /** Rebuilds the panel and redraws the picture, after anything that changes what either should show. */
  refresh() {
    const { name, panel } = TABS.find((tab) => tab.id === this.tab);
    this.toolbox = this.sizeInput = this.sizeLine = null;
    this.stage.dataset.mode = this.tab;
    this.stage.dataset.tool = this.tab === "outline" ? this.tool || "" : this.tab;
    this.stage.setAttribute("aria-label", `${this.painting.card.name}, ${name.toLowerCase()}`);
    this.loupe.classList.remove("on");
    this.panel.replaceChildren(...panel(this).filter(Boolean));
    this.showSteps();
    this.draw();
  }

  refreshTools() {
    if (!this.toolbox) return;
    this.stage.dataset.tool = this.tool || "";
    this.toolbox.replaceChildren(...outlineTools(this));
  }

  /** A message over the picture, with a button if there's something to press. */
  say(text, label, action) {
    this.notice.replaceChildren(text);
    if (label) {
      const button = el("button", { textContent: label, onclick: action });
      button.onpointerdown = (event) => event.stopPropagation(); // or the picture would take the press
      this.notice.append(button);
    }
    this.notice.hidden = !text;
  }

  /* ---------- steps for Undo ---------- */

  /** Call just before changing anything. See Painting.remember(). */
  step(tab, gesture) {
    this.painting.remember(tab, gesture);
    this.showSteps();
  }

  /** The end of a drag or a slider: the next one is a new step. */
  settle() {
    clearTimeout(this.pauseTimer);
    this.painting.endGesture();
    save(this.painting);
  }

  settleSoon() {
    clearTimeout(this.pauseTimer);
    this.pauseTimer = setTimeout(() => this.settle(), PAUSE_MS);
  }

  showSteps() {
    this.undoButton.disabled = !this.painting.past.length;
    this.redoButton.disabled = !this.painting.future.length;
  }

  /* ---------- drafts ---------- */

  showSaved(what) {
    const name = this.painting.done ? "Save" : "Save draft";
    this.saveButton.textContent = { saving: "Saving…", saved: "Saved ✓", failed: "Not saved. Try again" }[what] || name;
    this.saveButton.setAttribute("aria-label", what === "saved" ? "Saved. Save again" : this.saveButton.textContent);
  }

  async saveDraft() {
    if (!(await saveNow(this.painting))) return; // it has already said why
    buzz(8);
    toast(this.painting.done ? "Saved in Loved, under Finished" : "Saved in Loved, under Drafts", "Make a copy", () => this.makeCopy());
  }

  /** Another version of this one, so they can try something without losing what they have. */
  async makeCopy() {
    try {
      await flush();
      const { id } = await api("paint", { copy: this.painting.id });
      go("paint/" + enc(id));
      toast("This is the copy. The first one is safe in Loved.");
    } catch (error) {
      toast(error.say || "That didn't copy. Try again.");
    }
  }

  /* ---------- where things are on the screen ---------- */

  get showsSurface() {
    return this.tab === "size" || this.tab === "print";
  }

  /** Where the picture (or the thing being painted) sits, in screen pixels. "scale" is pixels per unit of its size. */
  frame() {
    const width = this.stage.clientWidth;
    const height = this.stage.clientHeight;
    const inner = this.showsSurface ? this.painting.surface : { w: this.painting.width, h: this.painting.height };
    const { zoom, x, y } = this.showsSurface ? { zoom: 1, x: 0, y: 0 } : this.view;
    const scale = Math.min((width - 20) / inner.w, (height - 20) / inner.h) * zoom;
    const w = inner.w * scale;
    const h = inner.h * scale;
    return { x: width / 2 + x - w / 2, y: height / 2 + y - h / 2, w, h, scale };
  }

  /** A finger's place on the picture, in picture pixels. */
  toPicture(event) {
    const bounds = this.stage.getBoundingClientRect();
    const frame = this.frame();
    return [(event.clientX - bounds.left - frame.x) / frame.scale, (event.clientY - bounds.top - frame.y) / frame.scale];
  }

  isOnPicture(x, y) {
    return x >= 0 && y >= 0 && x <= this.painting.width && y <= this.painting.height;
  }

  /** Zooms while keeping the spot at (x, y) on the stage where it is. */
  zoomAt(ratio, x, y) {
    const { view, stage } = this;
    const zoom = clamp(view.zoom * ratio, 1, MOST_ZOOM);
    const change = zoom / view.zoom;
    const fromMiddleX = x - stage.clientWidth / 2;
    const fromMiddleY = y - stage.clientHeight / 2;
    view.x = (view.x - fromMiddleX) * change + fromMiddleX;
    view.y = (view.y - fromMiddleY) * change + fromMiddleY;
    view.zoom = zoom;
    this.pan(0, 0);
  }

  pan(dx, dy) {
    const { view, stage } = this;
    const spare = (size) => (view.zoom > 1 ? (size * (view.zoom - 1)) / 2 + 40 : 0);
    view.x = clamp(view.x + dx, -spare(stage.clientWidth), spare(stage.clientWidth));
    view.y = clamp(view.y + dy, -spare(stage.clientHeight), spare(stage.clientHeight));
    this.draw();
  }

  /* ---------- drawing ---------- */

  /** Redraws at the screen's next chance. With "strokeOnly", everything under their finger's line is reused. */
  draw(strokeOnly = false) {
    if (!strokeOnly) this.sceneIsOld = true;
    if (this.drawing) return;
    this.drawing = requestAnimationFrame(() => {
      this.drawing = 0;
      if (!this.isOpen || !this.stage.clientWidth) return;
      const width = Math.round(this.stage.clientWidth * this.ratio);
      const height = Math.round(this.stage.clientHeight * this.ratio);
      if (this.scene.width !== width || this.scene.height !== height) this.sceneIsOld = true;
      if (this.sceneIsOld) {
        Object.assign(this.scene, { width, height }); // setting the size also clears it
        this.drawScene(this.onScreen(this.scene));
        this.sceneIsOld = false;
      }
      Object.assign(this.canvas, { width, height });
      this.canvas.getContext("2d").drawImage(this.scene, 0, 0);
      if (this.stroke || this.ping) this.drawStroke(this.onScreen(this.canvas));
    });
  }

  onScreen(canvas) {
    const ctx = canvas.getContext("2d");
    ctx.scale(this.ratio, this.ratio);
    ctx.imageSmoothingQuality = "high";
    return ctx;
  }

  drawScene(ctx) {
    const frame = this.frame();
    if (this.showsSurface) this.drawSurface(ctx, frame);
    else if (this.tab === "colours") this.drawColours(ctx, frame);
    else this.drawOutline(ctx, frame);
  }

  /** The card or binder at its real proportions, with the art placed on it. */
  drawSurface(ctx, frame) {
    const { painting, state } = this;
    const corner = painting.surface.id === ENERGY_CARD.id ? frame.scale * 3 : 6;
    ctx.save();
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(frame.x, frame.y, frame.w, frame.h, corner);
    else ctx.rect(frame.x, frame.y, frame.w, frame.h);
    ctx.fillStyle = "#fff";
    Object.assign(ctx, { shadowColor: "#0004", shadowBlur: 14, shadowOffsetY: 3 });
    ctx.fill();
    ctx.shadowColor = "transparent";
    ctx.clip();
    ctx.translate(frame.x, frame.y);
    // Lines are never thinner than the screen can show, whatever they'll be on paper.
    const mm = Math.max(painting.inkWidth, 1 / frame.scale);
    if (this.tab === "size") painting.drawLayout(ctx, frame.scale, { picture: 0.4, rgb: LINE, mm: Math.max(0.6, 1.6 / frame.scale) });
    else painting.drawLayout(ctx, frame.scale, { picture: state.faded ? 0.28 : 0, mm });
    ctx.restore();
  }

  drawColours(ctx, frame) {
    ctx.drawImage(this.painting.art, frame.x, frame.y, frame.w, frame.h);
    ctx.font = "700 12px system-ui,sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const ring = (x, y, radius, width, colour) => {
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, Math.PI * 2);
      ctx.lineWidth = width;
      ctx.strokeStyle = colour;
      ctx.stroke();
    };
    this.state.picks.forEach((pick, i) => {
      const x = frame.x + pick.x * frame.scale;
      const y = frame.y + pick.y * frame.scale;
      ctx.beginPath();
      ctx.arc(x, y, 12, 0, Math.PI * 2);
      ctx.fillStyle = pick.hex;
      ctx.fill();
      ring(x, y, 12, 2.5, "#fff");
      ring(x, y, 13.5, 1, "#0007");
      ctx.fillStyle = isLight(pick.hex) ? "#111" : "#fff";
      ctx.fillText(i + 1, x, y + 0.5);
    });
  }

  /** The picture with its lines. The rest of the card stays faintly visible, so nothing feels lost. */
  drawOutline(ctx, frame) {
    const { painting, state } = this;
    const { hasShape } = painting;
    const place = [frame.x, frame.y, frame.w, frame.h];
    const showArt = this.showing === "picture" || !painting.hasLines;
    ctx.fillStyle = "#fff";
    ctx.fillRect(...place);
    if (showArt) ctx.drawImage(painting.art, ...place);
    if (showArt && hasShape) {
      ctx.globalAlpha = 0.78;
      ctx.drawImage(this.veil(), ...place);
      ctx.globalAlpha = 1;
    } else if (showArt && state.lines === "picture") {
      ctx.fillStyle = "#fff9";
      ctx.fillRect(...place);
    }
    ctx.save();
    ctx.translate(frame.x, frame.y);
    ctx.scale(frame.scale, frame.scale);
    if (showArt && hasShape) {
      // A pale glow keeps the outline readable on dark art.
      ctx.lineJoin = "round";
      ctx.strokeStyle = "#fffc";
      ctx.lineWidth = 5 / frame.scale;
      ctx.beginPath();
      for (const { kind, path } of painting.lines) if (kind === "outline") addPath(ctx, path);
      ctx.stroke();
    }
    painting.strokeLines(ctx, 2.3 / frame.scale, LINE);
    ctx.restore();
  }

  /** White everywhere except the characters. Half size is plenty under a soft fade. */
  veil() {
    const { painting } = this;
    if (this.veilVersion !== painting.version) {
      this.veilVersion = painting.version;
      this.veilCanvas = makeCanvas(painting.width / 2, painting.height / 2);
      const { width, height } = this.veilCanvas;
      const ctx = this.veilCanvas.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, width, height);
      ctx.globalCompositeOperation = "destination-out";
      ctx.drawImage(painting.mask, 0, 0, width, height);
    }
    return this.veilCanvas;
  }

  /** What their finger is drawing, and a ring where they tapped while the edge is being found. */
  drawStroke(ctx) {
    const frame = this.frame();
    ctx.translate(frame.x, frame.y);
    ctx.scale(frame.scale, frame.scale);
    ctx.lineCap = ctx.lineJoin = "round";
    if (this.stroke) {
      const { tool, path, radius, moved } = this.stroke;
      const isBrush = tool === "rub" || ((tool === "add" || tool === "leave") && moved);
      if (isBrush) {
        ctx.strokeStyle = tool === "add" ? GREEN + "66" : RED + "55";
        ctx.lineWidth = radius * 2;
      } else {
        ctx.strokeStyle = tool === "draw" ? "#16181e" : RED;
        ctx.lineWidth = (tool === "draw" ? 2.3 : 3) / frame.scale;
        if (tool === "circle") ctx.setLineDash([9 / frame.scale, 7 / frame.scale]);
      }
      if (isBrush || tool === "draw" || tool === "circle") {
        ctx.beginPath();
        addPath(ctx, path);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }
    if (this.ping) {
      ctx.beginPath();
      ctx.arc(this.ping.x, this.ping.y, 11 / frame.scale, 0, Math.PI * 2);
      ctx.lineWidth = 3 / frame.scale;
      ctx.strokeStyle = this.ping.keep ? GREEN : RED;
      ctx.stroke();
    }
  }

  /* ---------- lines that take a moment ---------- */

  /**
   * The lines inside take a second to find on a new picture, so that only happens when they're wanted.
   * "isChange" is for when they changed something: it's saved again, so the drawing in the list matches.
   */
  async refreshDetails(isChange = false) {
    const { painting, state } = this;
    if (state.lines === "outline") return;
    const isFirst = !painting.finder.ready;
    if (isFirst) this.say("Finding the lines…");
    let changed = false;
    try {
      changed = await painting.findDetails();
    } catch {
      if (this.isOpen) toast("The lines couldn't be found on this picture.");
    }
    if (!this.isOpen) return;
    if (isFirst && !this.waiting) this.say("");
    if (!changed) return;
    this.draw();
    if (isChange) save(painting);
  }

  detailsSoon() {
    clearTimeout(this.detailsTimer);
    this.detailsTimer = setTimeout(() => this.refreshDetails(true), 70);
  }

  traceSoon() {
    clearTimeout(this.traceTimer);
    this.traceTimer = setTimeout(() => {
      if (!this.isOpen) return;
      this.painting.trace();
      this.draw();
    }, 40);
  }

  /** After anything that changes the characters or marks. */
  changed() {
    save(this.painting); // by name, because Undo can still be tapped after they have gone to another page
    this.refresh();
    this.refreshDetails(true);
  }

  /* ---------- what the Outline tab can do ---------- */

  useTool(name) {
    if (this.waiting) return;
    this.tool = this.tool === name ? null : name;
    buzz(5);
    this.refreshTools();
  }

  showLines(which) {
    if (this.waiting || this.state.lines === which) return;
    this.painting.remember();
    this.painting.showLines(which);
    this.changed();
  }

  traceEverything() {
    this.tool = null;
    this.showLines("picture");
  }

  undo() {
    if (!this.waiting) this.afterUndo(this.painting.undo(), "Undid");
  }

  redo() {
    if (!this.waiting) this.afterUndo(this.painting.redo(), "Put back");
  }

  /** "tab" is where the change was made. If that's not the one that's open, it says so, because it may not show here. */
  afterUndo(tab, did) {
    if (!tab) return;
    clearTimeout(this.pauseTimer);
    buzz(5);
    if (tab !== this.tab) toast(`${did} a change in ${TABS.find(({ id }) => id === tab).name}`);
    if (!this.painting.hasLines) this.tool = "circle";
    else if (this.tool === "circle") this.tool = null; // or their next touch would start another character
    this.changed();
  }

  startOver() {
    if (this.waiting) return;
    this.painting.startOver();
    this.tool = "circle";
    this.view = { zoom: 1, x: 0, y: 0 };
    this.changed();
    toast("Started over", "Undo", () => {
      if (this.isOpen) this.turnTo("outline");
      this.undo();
    });
  }

  /** Runs the edge finder for one character, and puts everything back if it finds nothing. */
  async findEdge(character) {
    const { painting } = this;
    this.waiting = true;
    this.panel.inert = true; // so nothing else changes until this is settled
    this.stage.classList.add("wait");
    this.say(painting.helper === "ready" ? "Finding the edge…" : "Looking at the picture…");
    let found;
    let cancelled = false;
    let slowTimer;
    const cancel = new Promise((resolve) => {
      const stop = () => {
        cancelled = true;
        resolve(false);
      };
      slowTimer = setTimeout(() => this.say("Still looking…", "Cancel", stop), SLOW_MS);
    });
    try {
      found = await Promise.race([painting.findEdge(character), cancel]);
    } finally {
      clearTimeout(slowTimer);
      this.waiting = false;
      this.panel.inert = false;
      this.ping = null;
      this.stage.classList.remove("wait");
    }
    if (found) painting.reshape();
    else painting.forgetStep();
    if (!this.isOpen) return found ? save(painting) : undefined;

    this.say("");
    if (!found) {
      if (cancelled) toast("Stopped looking");
      else if (painting.helper === "ready") toast("No clear edge there. Try a closer loop.");
      else toast("The edge finder isn't answering. Brush over that part instead.");
      return this.refresh();
    }
    buzz([8, 30, 8]);
    if (this.tool === "circle") this.tool = null;
    if (character.byHand && !this.toldAboutHelper) {
      this.toldAboutHelper = true;
      const why = painting.helper === "soon" ? "is still setting up" : "isn't answering";
      toast(`The edge finder ${why}, so your loop is the outline for now.`);
    }
    this.changed();
  }

  circled(path) {
    const { painting, state } = this;
    if (path.length < 16 || area([...path, path[0], path[1]]) < painting.width * painting.height * 0.0008) {
      return toast("Draw a loop all the way around the character");
    }
    painting.remember();
    const character = { loop: simplify(path, 0.8).map(round1), taps: [], shape: [], brush: [], byHand: false };
    state.characters.push(character);
    painting.active = state.characters.length - 1;
    this.findEdge(character);
  }

  tapped(x, y, keepIt) {
    const { painting, state } = this;
    if (!state.characters.length) return toast("Circle a character first");
    if (!this.isOnPicture(x, y)) return;
    painting.active = painting.characterAt(x, y, keepIt);
    const character = state.characters[painting.active];
    if (character.byHand && painting.helper !== "ready") return toast("Brush over it instead. The edge finder isn't answering.");
    painting.remember();
    character.taps.push([round1(x), round1(y), keepIt ? 1 : 0]);
    this.ping = { x, y, keep: keepIt };
    this.draw(true);
    this.findEdge(character);
  }

  brushed({ path, radius }, add) {
    const { painting, state } = this;
    if (!state.characters.length) return toast("Circle a character first");
    painting.remember();
    painting.active = painting.characterAt(path[0], path[1], add);
    state.characters[painting.active].brush.push({ add, radius: round1(radius), path: simplify(path, 0.4) });
    painting.reshape();
    buzz(8);
    this.changed();
  }

  /** A line they drew, or a stretch they rubbed out. */
  marked({ path, radius }, kind) {
    this.painting.remember();
    const smoothed = kind === "pen" ? simplify(smooth(densify(path, 2), 6), 0.25).map(round1) : simplify(path, 0.4);
    this.state.marks.push({ kind, radius: round1(radius), path: smoothed });
    this.painting.trace();
    buzz(6);
    save();
    this.refresh();
  }

  finishStroke(stroke) {
    const { tool, path, moved } = stroke;
    if (tool === "circle") this.circled(path);
    else if (tool === "draw") this.marked(stroke, "pen");
    else if (tool === "rub") this.marked(stroke, "rub");
    else if (moved) this.brushed(stroke, tool === "add");
    else this.tapped(path[0], path[1], tool === "add");
  }

  /* ---------- what the Size tab can do ---------- */

  placementChanged() {
    this.showPlacement();
    if (this.state.border) this.traceSoon(); // its width is in millimetres, so it depends on the size
    this.draw();
  }

  showPlacement() {
    if (!this.sizeLine) return;
    const { painting } = this;
    this.sizeLine.textContent = placementText(painting);
    this.edgeLine.check();
    this.sizeInput.value = Math.log(this.state.scale / (painting.surface.w / painting.width)) * 100;
  }

  grow(ratio) {
    this.painting.zoomBy(ratio);
    this.placementChanged();
  }

  nudge(dx, dy) {
    this.state.x += dx;
    this.state.y += dy;
    this.state.placed = true;
    this.placementChanged();
  }

  /* ---------- the Colours tab ---------- */

  /** Shows the colour under a finger in a bubble just above it. */
  aim(event) {
    const [x, y] = this.toPicture(event);
    this.loupe.classList.toggle("on", this.isOnPicture(x, y));
    if (!this.isOnPicture(x, y)) return null;
    const found = this.painting.colourAt(x, y);
    const colour = { x: found.x, y: found.y, hex: toHex(found.rgb) };
    const bounds = this.stage.getBoundingClientRect();
    this.loupe.style.background = colour.hex;
    this.loupe.style.left = clamp(event.clientX - bounds.left, 44, bounds.width - 44) + "px";
    this.loupe.style.top = Math.max(48, event.clientY - bounds.top - 70) + "px";
    return colour;
  }

  /* ---------- hands ---------- */

  addHands() {
    const { stage } = this;
    stage.onpointerdown = (event) => this.fingerDown(event);
    stage.onpointermove = (event) => this.fingerMove(event);
    stage.onpointerup = (event) => this.fingerUp(event, true);
    stage.onpointercancel = (event) => this.fingerUp(event, false);
    stage.onpointerleave = () => {
      if (!this.fingers.size) this.loupe.classList.remove("on");
    };
    stage.addEventListener("wheel", (event) => this.wheel(event), { passive: false });
  }

  fingerDown(event) {
    if (event.button || (this.waiting && this.tab === "size")) return;
    this.stage.classList.add("touched"); // no focus ring for fingers and mice
    this.stage.focus({ preventScroll: true });
    try {
      this.stage.setPointerCapture(event.pointerId);
    } catch {
      // the finger has already lifted
    }
    this.fingers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (this.fingers.size === 2) {
      // A second finger means pinching, so whatever the first one started doesn't count.
      this.stroke = this.drag = null;
      this.loupe.classList.remove("on");
      this.pinch = this.measurePinch();
      return this.draw();
    }
    if (this.fingers.size > 2) return;

    const at = { x: event.clientX, y: event.clientY };
    if (this.tab === "colours") this.drag = { colour: this.aim(event) };
    else if (this.tab === "outline" && this.tool) {
      if (this.waiting) return;
      const radius = clamp(BRUSH_PX / this.frame().scale, 2, 60);
      this.stroke = { tool: this.tool, path: this.toPicture(event).map(round1), radius, from: at, moved: false };
      if (this.tool !== "add" && this.tool !== "leave") this.draw(true);
    } else this.drag = { from: at, last: at, moved: false };
  }

  fingerMove(event) {
    if (!this.fingers.has(event.pointerId)) {
      if (this.tab === "colours" && event.pointerType === "mouse" && !this.fingers.size) this.aim(event);
      return;
    }
    this.fingers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (this.pinch) this.movePinch();
    else if (this.stroke) this.extendStroke(event);
    else if (this.drag) this.moveDrag(event);
  }

  fingerUp(event, isLift) {
    if (!this.fingers.delete(event.pointerId)) return;
    if (this.pinch) {
      if (this.fingers.size >= 2) return;
      this.pinch = null;
      if (this.tab === "size") this.settle();
      return;
    }
    const { stroke, drag } = this;
    this.stroke = this.drag = null;
    if (stroke) {
      if (isLift) this.finishStroke(stroke);
      this.draw(true);
    } else if (drag && this.tab === "colours") {
      if (event.pointerType !== "mouse") this.loupe.classList.remove("on");
      if (!drag.colour || !isLift) return;
      this.colour = drag.colour;
      buzz(8);
      this.refresh();
    } else if (drag && drag.moved && this.tab === "size") this.settle();
  }

  measurePinch() {
    const [a, b] = this.fingers.values();
    return { distance: Math.hypot(a.x - b.x, a.y - b.y) || 1, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  }

  movePinch() {
    if (this.fingers.size !== 2) return;
    const before = this.pinch;
    const now = (this.pinch = this.measurePinch());
    const ratio = now.distance / before.distance;
    if (this.tab === "size") {
      const { scale } = this.frame();
      this.step("size", "pinch");
      this.painting.zoomBy(ratio);
      this.nudge((now.x - before.x) / scale, (now.y - before.y) / scale);
    } else if (this.tab !== "print") {
      const bounds = this.stage.getBoundingClientRect();
      this.zoomAt(ratio, now.x - bounds.left, now.y - bounds.top);
      this.pan(now.x - before.x, now.y - before.y);
    }
  }

  extendStroke(event) {
    const { stroke } = this;
    const { scale } = this.frame();
    const { width, height } = this.painting;
    // Phones bundle several positions into one event. Using them all keeps quick curves smooth.
    const bundled = event.getCoalescedEvents ? event.getCoalescedEvents() : [];
    for (const point of bundled.length ? bundled : [event]) {
      if (Math.hypot(point.clientX - stroke.from.x, point.clientY - stroke.from.y) > TAP_PX) stroke.moved = true;
      const [x, y] = this.toPicture(point);
      const { path } = stroke;
      if (Math.hypot(x - path.at(-2), y - path.at(-1)) * scale < 2.5) continue;
      path.push(round1(clamp(x, -width * 0.3, width * 1.3)), round1(clamp(y, -height * 0.3, height * 1.3)));
    }
    this.draw(true);
  }

  moveDrag(event) {
    const { drag } = this;
    if (this.tab === "colours") {
      drag.colour = this.aim(event);
      return;
    }
    if (!drag.moved && Math.hypot(event.clientX - drag.from.x, event.clientY - drag.from.y) < 4) return;
    drag.moved = true;
    if (this.tab === "size") this.step("size", "drag");
    const dx = event.clientX - drag.last.x;
    const dy = event.clientY - drag.last.y;
    drag.last = { x: event.clientX, y: event.clientY };
    if (this.tab === "size") {
      const { scale } = this.frame();
      this.nudge(dx / scale, dy / scale);
    } else if (this.tab === "outline" && this.view.zoom > 1) this.pan(dx, dy);
  }

  /** Trackpads send a pinch as a wheel turn with Control held. */
  wheel(event) {
    if (this.tab === "print" || (this.waiting && this.tab === "size")) return;
    const isPinch = event.ctrlKey;
    if (this.tab === "size") {
      event.preventDefault();
      this.step("size", "wheel");
      this.grow(Math.exp(-event.deltaY * (isPinch ? 0.01 : 0.0016)));
      this.settleSoon();
    } else if (isPinch) {
      event.preventDefault();
      const bounds = this.stage.getBoundingClientRect();
      this.zoomAt(Math.exp(-event.deltaY * 0.01), event.clientX - bounds.left, event.clientY - bounds.top);
    } else if (this.view.zoom > 1) {
      event.preventDefault();
      this.pan(-event.deltaX, -event.deltaY);
    }
  }

  /* ---------- keyboard ---------- */

  addKeys() {
    const shortcuts = (event) => {
      if (!this.isOpen) return removeEventListener("keydown", shortcuts);
      if (!(event.metaKey || event.ctrlKey) || $("ask").open) return;
      const key = event.key.toLowerCase();
      if (key === "s") {
        event.preventDefault();
        this.saveDraft();
      } else if (isTyping(event.target)) return;
      else if (key === "z") {
        event.preventDefault();
        if (event.shiftKey) this.redo();
        else this.undo();
      } else if (key === "y") {
        event.preventDefault();
        this.redo();
      }
    };
    addEventListener("keydown", shortcuts);

    this.stage.onkeydown = (event) => {
      this.stage.classList.remove("touched");
      if (event.metaKey || event.ctrlKey || (this.waiting && this.tab === "size")) return;
      const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
      const arrow = arrows[event.key];
      const isPlus = event.key === "+" || event.key === "=";
      if (arrow && this.tab === "size") {
        const step = event.shiftKey ? 5 : 1;
        this.step("size", "keys");
        this.nudge(arrow[0] * step, arrow[1] * step);
        this.settleSoon();
      } else if (isPlus || event.key === "-") {
        const ratio = isPlus ? 1.1 : 1 / 1.1;
        if (this.tab === "size") {
          this.step("size", "keys");
          this.grow(ratio);
          this.settleSoon();
        } else if (this.tab !== "print") this.zoomAt(ratio ** 2, this.stage.clientWidth / 2, this.stage.clientHeight / 2);
      } else return;
      event.preventDefault();
    };
  }
}

/** Opens the desk for a card, a picture of theirs, or a copy. Resolves to a function that puts it on the page. */
export async function page(id) {
  const painting = await Painting.open(id);
  return () => new Desk(painting).show();
}

/* ---------- keeping the screen on ---------- */

/* So their phone doesn't lock while they trace. Phones only allow it on a secure address; elsewhere this does nothing. */
let awake = null;

async function stayAwake() {
  if (!isSecureContext || !navigator.wakeLock || document.hidden || awake || !here.startsWith("paint/")) return;
  try {
    awake = await navigator.wakeLock.request("screen");
    awake.addEventListener("release", () => (awake = null));
  } catch {
    // low battery, usually
  }
}

document.addEventListener("visibilitychange", stayAwake);
addEventListener("hashchange", () => {
  if (awake && !location.hash.startsWith("#paint/")) awake.release().catch(() => {});
});
