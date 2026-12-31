/*
 * Paint this: one painting.
 *
 * Holds everything about the piece on the desk: the picture, the characters they circled, the lines that come from them,
 * where it sits on the thing being painted, and how it's saved. It draws onto canvases it is handed, but knows nothing
 * about buttons or fingers. Those are in paint-desk.js and paint-easel.js.
 *
 * Two sets of units
 *   picture pixels   where things are on the card. "Painting.width" across.
 *   millimetres      where things are on the binder or energy card. "state.scale" is millimetres per picture pixel.
 */
import {
  area,
  blobs,
  blur,
  clamp,
  contour,
  densify,
  detailPaths,
  distanceTo,
  findStrengths,
  isClosed,
  keepWhere,
  simplify,
  smooth,
} from "./paint-lines.js";

export const ENERGY_CARD = { id: "card", name: "Energy card", w: 63, h: 88 };
export const FULL_PAGE = { id: "sheet", name: "One full page", w: 195, h: 240 };

/** Line colours for printing. Grey is first because a gel pen shows up on top of it. */
export const INKS = {
  grey: { name: "Grey", rgb: [150, 152, 158] },
  black: { name: "Black", rgb: [22, 22, 26] },
  blue: { name: "Blue", rgb: [74, 124, 205] },
};
export const THICKNESSES = [
  { name: "Fine", mm: 0.35 },
  { name: "Medium", mm: 0.6 },
  { name: "Bold", mm: 1 },
];
/** Printed pictures look soft below this many of their own dots to the inch. */
export const DETAIL_NEEDED = 100;
const BORDER_RGB = [214, 64, 92];

/** Kinds of line, in drawing order, and how thick each is next to the main outline. */
const LINE_KINDS = { border: 0.8, detail: 0.62, outline: 1, pen: 1 };

/** The lettering map from the helper is this many cells across and down. */
const WORDS_WIDTH = 184;
const WORDS_HEIGHT = 256;
/** The helper's answers come on a square grid this size. */
const EDGE_SIZE = 256;

export function makeCanvas(width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width));
  canvas.height = Math.max(1, Math.round(height));
  return canvas;
}

const readable = (canvas) => canvas.getContext("2d", { willReadFrequently: true });
const round1 = (v) => Math.round(v * 10) / 10;

/** Adds a path to whatever shape a canvas is currently drawing. */
export function addPath(ctx, path) {
  ctx.moveTo(path[0], path[1]);
  if (path.length < 4) ctx.lineTo(path[0] + 0.1, path[1]); // a single dab still leaves a dot
  for (let i = 2; i < path.length; i += 2) ctx.lineTo(path[i], path[i + 1]);
}

function fromBase64(text) {
  const raw = atob(text);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

/* ---------- what gets saved ---------- */

const blankState = () => ({
  characters: [], // { loop, taps: [[x, y, keep]], shape: [paths], brush: [{ add, radius, path }], byHand }
  marks: [], // their own drawing and rubbing out, in order: { kind: "pen" | "rub", radius, path }
  lines: "outline", // "outline", "details", or "picture" for everything
  detail: 50,
  border: 0, // sticker border in millimetres, 0 for none
  borderWidth: 0, // the width they last chose, so turning it off and on again remembers
  surface: keep("paintOn") || ENERGY_CARD.id,
  space: null, // its own copy of that size, so taking a size off the list never changes a painting
  scale: 0,
  x: 0,
  y: 0,
  placed: false, // true once they have moved or resized it themselves, so it stops being fitted automatically
  flip: false,
  ink: "grey",
  thickness: 1,
  faded: false,
  picturePage: false,
  colourPage: true,
  picks: [], // colours they kept: { x, y, hex, marker }
  width: 0, // the picture's width when these positions were saved
});

/** Everything Undo covers, which is all of it apart from the picture's own width. */
const UNDOABLE = Object.keys(blankState()).filter((key) => key !== "width");
const MOST_STEPS = 60;

/** Reads a saved state, filling in anything newer versions added. Paintings from the first version keep their colours. */
function readState(saved) {
  const state = blankState();
  if (!saved) return state;
  if (!Array.isArray(saved.characters)) {
    return Object.assign(state, {
      surface: saved.surface || state.surface,
      flip: !!saved.flip,
      faded: !!saved.faded,
      ink: saved.dark ? "black" : "grey",
      picks: Array.isArray(saved.picks) ? saved.picks : [],
    });
  }
  for (const key in state) if (key in saved) state[key] = saved[key];
  return state;
}

/* ---------- the edge finder's answer ---------- */

/**
 * Turns the helper's coarse grid of soft values into clean paths: no specks, no pinholes, smooth sides.
 * Returns an empty list if there's nothing worth calling a shape.
 */
export function shapeFromEdge(base64, width, height) {
  const coarse = fromBase64(base64);
  const solid = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    const cy = clamp(((y + 0.5) * EDGE_SIZE) / height - 0.5, 0, EDGE_SIZE - 1);
    const y0 = Math.min(EDGE_SIZE - 2, cy | 0);
    const fy = cy - y0;
    for (let x = 0; x < width; x++) {
      const cx = clamp(((x + 0.5) * EDGE_SIZE) / width - 0.5, 0, EDGE_SIZE - 1);
      const x0 = Math.min(EDGE_SIZE - 2, cx | 0);
      const fx = cx - x0;
      const p = y0 * EDGE_SIZE + x0;
      const upper = coarse[p] * (1 - fx) + coarse[p + 1] * fx;
      const lower = coarse[p + EDGE_SIZE] * (1 - fx) + coarse[p + EDGE_SIZE + 1] * fx;
      if (upper * (1 - fy) + lower * fy > 128) solid[y * width + x] = 1;
    }
  }

  // Specks are under 4% of the biggest piece. Holes under 1.2% are lettering or noise, not gaps between limbs.
  const pieces = blobs(solid, width, height, 1);
  const biggest = Math.max(0, ...pieces.found.map((piece) => piece.size));
  if (biggest < solid.length * 0.0004) return [];
  for (let p = 0; p < solid.length; p++) if (solid[p] && pieces.found[pieces.labels[p] - 1].size < biggest * 0.04) solid[p] = 0;
  const holes = blobs(solid, width, height, 0);
  for (let p = 0; p < solid.length; p++) {
    if (solid[p]) continue;
    const hole = holes.found[holes.labels[p] - 1];
    if (!hole.touchesEdge && hole.size < biggest * 0.012) solid[p] = 1;
  }
  return outlinesOf(solid, width, height, Math.max(1.4, width * 0.0036)).map((path) => simplify(path, 0.25).map(round1));
}

/** Smooth closed paths around the solid parts of a grid of 0 to 1 values. */
function outlinesOf(solid, width, height, softness) {
  const PAD = 2;
  const w = width + 2 * PAD;
  const h = height + 2 * PAD;
  const padded = new Float32Array(w * h);
  for (let y = 0; y < height; y++) padded.set(solid.subarray(y * width, (y + 1) * width), (y + PAD) * w + PAD);
  // Carry the picture's own edge one pixel outwards, so a character cut off by the frame isn't rounded there.
  for (let x = 0; x < width; x++) {
    padded[w + x + PAD] = padded[2 * w + x + PAD];
    padded[(h - 2) * w + x + PAD] = padded[(h - 3) * w + x + PAD];
  }
  for (let y = 0; y < height; y++) {
    padded[(y + PAD) * w + 1] = padded[(y + PAD) * w + 2];
    padded[(y + PAD) * w + w - 2] = padded[(y + PAD) * w + w - 3];
  }
  const soft = blur(padded, w, h, softness);
  for (let x = 0; x < w; x++) soft[x] = soft[(h - 1) * w + x] = 0;
  for (let y = 0; y < h; y++) soft[y * w] = soft[y * w + w - 1] = 0;
  return contour(soft, w, h, 0.5)
    .filter((path) => area(path) >= Math.max(30, width * height * 0.00005))
    .map((path) => smooth(path, 2).map((v) => v - PAD));
}

/* ---------- the slow picture work, in a worker ---------- */

/** Finds the lines inside a picture. Uses a background worker, or the page itself if the browser won't allow one. */
class LineFinder {
  constructor(painting) {
    this.painting = painting;
    this.waiting = new Map();
    this.number = 0;
    this.ready = null;
  }

  /** Studies the picture once. Everything after that is quick. */
  study() {
    if (this.ready) return this.ready;
    const { pixels, width, height } = this.painting;
    const study = new Promise((resolve, reject) => {
      const onThisPage = () => {
        this.stop();
        this.ready = study;
        setTimeout(() => {
          try {
            this.strengths = findStrengths(pixels.data, width, height);
            resolve();
          } catch (error) {
            reject(error);
          }
        }, 30);
      };
      try {
        this.worker = new Worker("/paint-worker.js", { type: "module" });
      } catch {
        return onThisPage();
      }
      this.worker.onerror = onThisPage;
      this.worker.onmessage = ({ data }) => {
        if (data.job === "strengths") {
          if (data.error) reject(new Error(data.error));
          else resolve();
          return;
        }
        const answer = this.waiting.get(data.number);
        this.waiting.delete(data.number);
        if (answer) answer(data.paths || []);
      };
      this.worker.postMessage({ job: "strengths", pixels: pixels.data, width, height });
    });
    study.catch(() => (this.ready = null)); // so they can try again
    return (this.ready = study);
  }

  /** The detail lines within the allowed area. Resolves to null if a newer request has overtaken this one. */
  async details(allowed, detail) {
    const number = ++this.number;
    await this.study();
    if (number !== this.number) return null;
    const { width, height } = this.painting;
    if (!this.worker) return detailPaths(this.strengths, allowed, width, height, detail);
    const paths = await new Promise((resolve) => {
      this.waiting.set(number, resolve);
      this.worker.postMessage({ job: "details", number, allowed, detail });
    });
    return number === this.number ? paths : null;
  }

  /** Frees the memory. Studying the picture again starts it back up. */
  stop() {
    if (this.worker) this.worker.terminate();
    this.worker = null;
    this.strengths = null;
    this.ready = null;
    for (const answer of this.waiting.values()) answer([]);
    this.waiting.clear();
  }
}

/* ---------- a painting ---------- */

/** What's on the desk now. Kept between visits to other pages, so coming back is instant. */
export let current = null;

export class Painting {
  /** Opens a painting, or carries on with the one already on the desk. */
  static async open(id) {
    await flush();
    const saved = await api("painting?id=" + enc(id));
    const known = current && current.id === id ? current : [...unsaved].find((painting) => painting.id === id);
    if (known) {
      Object.assign(known, { card: saved.card, sizes: saved.sizes, isNew: !saved.state, done: saved.done });
      // Something newer may have been saved from another device.
      if (!unsaved.has(known) && saved.state && JSON.stringify(saved.state) !== JSON.stringify(known.state)) known.load(saved.state);
      return Painting.put(known);
    }
    const picture = await new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject({ say: "This card's picture couldn't be opened for painting. Try another version of the card." });
      image.src = "/paint/art?id=" + enc(id);
    });
    return Painting.put(new Painting(id, saved, picture));
  }

  /** Puts a painting on the desk in place of the last one. */
  static put(painting) {
    if (current && current !== painting) current.finder.stop();
    current = painting;
    return painting;
  }

  static forget(id) {
    for (const painting of unsaved) if (painting.id === id) unsaved.delete(painting);
    if (!current || current.id !== id) return;
    current.finder.stop();
    current = null;
  }

  constructor(id, saved, picture) {
    // Between 820 and 1040 pixels on the longer side: enough for crisp lines, light enough for a phone.
    const longest = Math.max(picture.naturalWidth, picture.naturalHeight);
    const ratio = clamp(longest, 820, 1040) / longest;
    this.id = id;
    this.card = saved.card;
    this.sizes = saved.sizes;
    this.isNew = !saved.state;
    this.done = saved.done;
    this.width = Math.round(picture.naturalWidth * ratio);
    this.height = Math.round(picture.naturalHeight * ratio);
    this.art = makeCanvas(this.width, this.height);
    const ctx = readable(this.art);
    ctx.imageSmoothingQuality = "high";
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, this.width, this.height);
    ctx.drawImage(picture, 0, 0, this.width, this.height);
    this.pixels = ctx.getImageData(0, 0, this.width, this.height);
    this.mask = makeCanvas(this.width, this.height); // solid wherever they have circled something
    this.words = null; // where lettering is printed over the art, from the helper
    this.details = [];
    this.finder = new LineFinder(this);
    this.helper = "unknown"; // "ready", "off", or "soon" while it sets itself up
    this.load(saved.state);
  }

  load(state) {
    this.state = readState(state);
    this.past = []; // steps for Undo: { tab: where the change was made, state: everything as it was }
    this.future = [];
    this.gesture = "";
    this.lostSize = !this.surfaces.some((s) => s.id === this.state.surface);
    if (this.lostSize) Object.assign(this.state, { surface: ENERGY_CARD.id, space: null, placed: false });
    this.active = 0; // the character that Add and Leave out last touched
    this.matchPicture();
    this.reshape();
  }

  /** If a card's picture later comes from another place at another size, their work is resized with it. */
  matchPicture() {
    const state = this.state;
    const ratio = state.width ? this.width / state.width : 1;
    state.width = this.width;
    if (Math.abs(ratio - 1) < 0.001) return;
    const resize = (path) => path.map((v) => round1(v * ratio));
    for (const character of state.characters) {
      character.loop = resize(character.loop);
      character.shape = character.shape.map(resize);
      character.taps = character.taps.map(([x, y, keepIt]) => [x * ratio, y * ratio, keepIt]);
      for (const stroke of character.brush) Object.assign(stroke, { radius: stroke.radius * ratio, path: resize(stroke.path) });
    }
    for (const mark of state.marks) Object.assign(mark, { radius: mark.radius * ratio, path: resize(mark.path) });
    for (const pick of state.picks) Object.assign(pick, { x: Math.round(pick.x * ratio), y: Math.round(pick.y * ratio) });
    state.scale /= ratio;
  }

  /** Have they done anything worth keeping, or only looked around? */
  get hasWork() {
    const { characters, marks, picks, lines } = this.state;
    return characters.length > 0 || marks.length > 0 || picks.length > 0 || lines === "picture";
  }

  get hasLines() {
    const { characters, marks, lines } = this.state;
    return characters.length > 0 || marks.length > 0 || lines === "picture";
  }

  /* ----- undo ----- */

  snapshot() {
    return JSON.stringify(Object.fromEntries(UNDOABLE.map((key) => [key, this.state[key]])));
  }

  /**
   * Call just before any change, with the tab it was made on.
   * A drag or a slider changes things many times. Give it a "gesture" name, and it all counts as one step until endGesture().
   */
  remember(tab = "outline", gesture = "") {
    if (gesture && gesture === this.gesture) return;
    this.gesture = gesture;
    this.past.push({ tab, state: this.snapshot() });
    if (this.past.length > MOST_STEPS) this.past.shift();
    this.future = [];
  }

  endGesture() {
    this.gesture = "";
  }

  restore(snapshot) {
    this.gesture = "";
    Object.assign(this.state, JSON.parse(snapshot));
    this.details = [];
    this.active = clamp(this.active, 0, Math.max(0, this.state.characters.length - 1));
    this.reshape();
  }

  /** Both return the tab the change was made on, or "" if there's nothing left. */
  undo() {
    return this.travel(this.past, this.future);
  }

  redo() {
    return this.travel(this.future, this.past);
  }

  travel(from, to) {
    if (!from.length) return "";
    const { tab, state } = from.pop();
    to.push({ tab, state: this.snapshot() });
    this.restore(state);
    return tab;
  }

  /** Takes back the last remembered step without offering it to Redo. For edges that turned out not to be there. */
  forgetStep() {
    if (this.past.length) this.restore(this.past.pop().state);
  }

  startOver() {
    this.remember();
    Object.assign(this.state, { characters: [], marks: [], lines: "outline", placed: false });
    this.details = [];
    this.reshape();
  }

  /** "outline", "details" or "picture". */
  showLines(which) {
    this.state.lines = which;
    this.allowed = null;
    this.details = [];
    if (!this.state.placed) this.fit();
    this.trace();
  }

  /* ----- characters ----- */

  /** One character as a solid shape: what the edge finder said, then whatever they brushed in or away. */
  solid(character) {
    const canvas = makeCanvas(this.width, this.height);
    const ctx = readable(canvas);
    ctx.beginPath();
    for (const path of character.shape) addPath(ctx, path);
    ctx.fill("evenodd");
    ctx.lineCap = ctx.lineJoin = "round";
    for (const stroke of character.brush) {
      ctx.globalCompositeOperation = stroke.add ? "source-over" : "destination-out";
      ctx.lineWidth = stroke.radius * 2;
      ctx.beginPath();
      addPath(ctx, stroke.path);
      ctx.stroke();
    }
    return canvas;
  }

  /** Which character a tap or brush is meant for: the one under it, or for Add, the nearest. */
  characterAt(x, y, nearest) {
    const all = this.state.characters;
    if (all.length < 2) return 0;
    const px = clamp(Math.round(x), 0, this.width - 1);
    const py = clamp(Math.round(y), 0, this.height - 1);
    for (let i = all.length - 1; i >= 0; i--) {
      if (readable(this.solid(all[i])).getImageData(px, py, 1, 1).data[3] > 127) return i;
    }
    if (!nearest) return this.active;
    let best = this.active;
    let closest = Infinity;
    all.forEach((character, i) => {
      for (const path of character.shape) {
        for (let k = 0; k < path.length; k += 6) {
          const away = (path[k] - x) ** 2 + (path[k + 1] - y) ** 2;
          if (away < closest) {
            closest = away;
            best = i;
          }
        }
      }
    });
    return best;
  }

  /** Lets the helper start on the picture early, so it's ready by the time they have circled something. */
  async warmUp() {
    if (this.helper === "ready") return;
    const answer = await api("edge", { id: this.id }).catch(() => ({ off: true }));
    this.noteHelper(answer);
    if (!answer.words) return;
    const packed = fromBase64(answer.words);
    const words = new Uint8Array(WORDS_WIDTH * WORDS_HEIGHT);
    let count = 0;
    for (let i = 0; i < words.length; i++) count += words[i] = (packed[i >> 3] >> (7 - (i & 7))) & 1;
    this.words = count < words.length * 0.45 ? words : null; // "lettering" over half the art is something else
    this.allowed = null;
  }

  noteHelper(answer) {
    this.helper = !answer.off ? "ready" : answer.soon ? "soon" : "off";
  }

  /**
   * Finds a character's edge from its loop and taps. Returns false if there was nothing clear to find.
   * If the helper isn't running, the loop itself becomes the outline, so they can always carry on.
   */
  async findEdge(character) {
    const fraction = (v, size) => Math.round(clamp(v / size, -0.05, 1.05) * 10000) / 10000;
    const loop = simplify(character.loop, 1).map((v, i) => fraction(v, i % 2 ? this.height : this.width));
    const taps = character.taps.map(([x, y, keepIt]) => [fraction(x, this.width), fraction(y, this.height), keepIt]);
    const answer = await api("edge", { id: this.id, loop, taps }).catch(() => ({ off: true }));
    this.noteHelper(answer);
    if (answer.off) {
      if (character.shape.length && !character.byHand) return false; // a tap needs the helper, and what's there is still good
      character.shape = [smooth([...character.loop, character.loop[0], character.loop[1]], 3).map(round1)];
      character.byHand = true;
      return true;
    }
    const shape = shapeFromEdge(answer.edge, this.width, this.height);
    if (!shape.length) return false;
    character.shape = shape;
    character.byHand = false;
    return true;
  }

  /* ----- from shapes to lines ----- */

  /** Works out everything that depends on the shapes: the solid area, its outlines, and where it fits. */
  reshape() {
    const { width, height, state } = this;
    const ctx = readable(this.mask);
    ctx.globalCompositeOperation = "source-over";
    ctx.clearRect(0, 0, width, height);
    this.outlines = [];

    // Characters that touch share one line, not two side by side. This marks where a line already runs.
    const taken = new Uint8Array(width * height);
    const isFree = (x, y) => !taken[clamp(Math.round(y), 0, height - 1) * width + clamp(Math.round(x), 0, width - 1)];
    for (const character of state.characters) {
      const canvas = this.solid(character);
      ctx.drawImage(canvas, 0, 0);
      const alpha = readable(canvas).getImageData(0, 0, width, height).data;
      const solid = new Float32Array(width * height);
      for (let p = 0; p < solid.length; p++) solid[p] = alpha[p * 4 + 3] / 255;
      const paths = outlinesOf(solid, width, height, 1).flatMap((path) => keepWhere(simplify(path, 0.22), isFree, 6));
      this.outlines.push(...paths);
      if (state.characters.length > 1) for (const path of paths) markAround(taken, width, height, path, 3);
    }
    this.hasShape = this.outlines.length > 0;
    if (!this.hasShape) {
      // Nothing circled yet, so the whole picture counts.
      ctx.fillStyle = "#000";
      ctx.fillRect(0, 0, width, height);
    }

    const alpha = ctx.getImageData(0, 0, width, height).data;
    this.inside = new Uint8Array(width * height);
    const box = { left: width, top: height, right: 0, bottom: 0 };
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        if (alpha[(y * width + x) * 4 + 3] <= 127) continue;
        this.inside[y * width + x] = 1;
        if (x < box.left) box.left = x;
        if (x >= box.right) box.right = x + 1;
        if (y < box.top) box.top = y;
        if (y >= box.bottom) box.bottom = y + 1;
      }
    }
    this.box = { x: box.left, y: box.top, w: box.right - box.left, h: box.bottom - box.top };
    this.version = (this.version || 0) + 1; // lets the screen know its cached pictures are out of date
    this.allowed = null;
    this.borderCache = null;
    this.cutoutCache = null;
    if (!state.placed || !state.scale) this.fit();
    this.trace();
  }

  /** The part that Size and Fit work with. */
  get subject() {
    return this.state.lines === "picture" ? { x: 0, y: 0, w: this.width, h: this.height } : this.box;
  }

  /** Where detail lines may go: a little inside the outline, and never on printed lettering. */
  allowedArea() {
    if (this.allowed) return this.allowed;
    const { width, height } = this;
    const everywhere = this.state.lines === "picture";
    const allowed = new Uint8Array(width * height);
    let depth = null;
    if (!everywhere) {
      const outside = new Uint8Array(width * height);
      for (let p = 0; p < outside.length; p++) outside[p] = this.inside[p] ? 0 : 1;
      depth = distanceTo(outside, width, height);
    }
    const gap = Math.max(5, width * 0.0085);
    for (let y = 0; y < height; y++) {
      const wordRow = Math.floor((y * WORDS_HEIGHT) / height) * WORDS_WIDTH;
      for (let x = 0; x < width; x++) {
        const p = y * width + x;
        if (!everywhere && depth[p] <= gap) continue;
        if (this.words && this.words[wordRow + Math.floor((x * WORDS_WIDTH) / width)]) continue;
        allowed[p] = 1;
      }
    }
    return (this.allowed = allowed);
  }

  /** Finds the detail lines again if they're wanted. Resolves to true if the lines changed. */
  async findDetails() {
    if (this.state.lines === "outline") return false;
    const paths = await this.finder.details(this.allowedArea(), this.state.detail);
    if (!paths) return false;
    this.details = paths;
    this.trace();
    return true;
  }

  /** The sticker border: an even gap all the way round, like the ones they paint. */
  borderPaths() {
    const { state, box, width } = this;
    if (!state.border || !this.hasShape || !state.scale) return [];
    const offset = clamp(state.border / state.scale, 2, width * 0.6);
    const key = offset.toFixed(1);
    if (this.borderCache && this.borderCache.key === key) return this.borderCache.paths;

    // The border is smooth, so half detail is plenty and keeps the slider quick.
    const step = Math.max(1, Math.ceil(Math.max(box.w, box.h) / 520));
    const pad = Math.ceil(offset / step) + 5;
    const w = Math.ceil(box.w / step) + 2 * pad;
    const h = Math.ceil(box.h / step) + 2 * pad;
    const marked = new Uint8Array(w * h);
    for (let y = 0; y < box.h; y += step) {
      for (let x = 0; x < box.w; x += step) {
        if (this.inside[(y + box.y) * width + x + box.x]) marked[(y / step + pad) * w + x / step + pad] = 1;
      }
    }
    const away = distanceTo(marked, w, h);
    for (let i = 0; i < away.length; i++) away[i] = -away[i];
    const paths = contour(blur(away, w, h, 1.6), w, h, -offset / step)
      .filter((path) => area(path) * step * step > offset * offset * 0.5) // no tiny islands in the gaps between limbs
      .map((path) => simplify(smooth(path, 3), 0.2).map((v, i) => (v - pad) * step + (i % 2 ? box.y : box.x)));
    this.borderCache = { key, paths };
    return paths;
  }

  /** Gathers every line in order, with their own drawing and rubbing out applied last. */
  trace() {
    const asLines = (kind, paths) => paths.map((path) => ({ kind, path }));
    let lines = [
      ...asLines("border", this.borderPaths()),
      ...(this.state.lines === "outline" ? [] : asLines("detail", this.details)),
      ...asLines("outline", this.outlines),
    ];
    // Rubbing only affects what was there at the time, so lines drawn afterwards survive.
    let rubs = [];
    for (const mark of this.state.marks) {
      if (mark.kind === "rub") rubs.push(mark);
      else {
        lines = this.rubOut(lines, rubs);
        rubs = [];
        lines.push({ kind: "pen", path: mark.path });
      }
    }
    this.lines = this.rubOut(lines, rubs);
  }

  rubOut(lines, rubs) {
    if (!rubs.length) return lines;
    // The sticker border can lie outside the picture, so leave a margin. Half size is precise enough for a finger.
    const margin = Math.round(this.width * 0.35);
    const canvas = makeCanvas((this.width + 2 * margin) / 2, (this.height + 2 * margin) / 2);
    const ctx = readable(canvas);
    ctx.scale(0.5, 0.5);
    ctx.translate(margin, margin);
    ctx.lineCap = ctx.lineJoin = "round";
    for (const rub of rubs) {
      ctx.lineWidth = rub.radius * 2;
      ctx.beginPath();
      addPath(ctx, rub.path);
      ctx.stroke();
    }
    const { width, height } = canvas;
    const alpha = ctx.getImageData(0, 0, width, height).data;
    const survives = (x, y) => {
      const px = Math.floor((x + margin) / 2);
      const py = Math.floor((y + margin) / 2);
      return px < 0 || py < 0 || px >= width || py >= height || alpha[(py * width + px) * 4 + 3] < 110;
    };
    return lines.flatMap(({ kind, path }) => keepWhere(path, survives, 4).map((piece) => ({ kind, path: piece })));
  }

  /* ----- placing it on the binder or card ----- */

  get surfaces() {
    const { surface, space } = this.state;
    const isListed = this.sizes.some((s) => s.id === surface);
    return [ENERGY_CARD, ...this.sizes, ...(space && !isListed ? [{ id: surface, ...space }] : []), FULL_PAGE];
  }

  get surface() {
    return this.surfaces.find((s) => s.id === this.state.surface) || ENERGY_CARD;
  }

  /** Whether any of the art, border included, runs off the edge. A millimetre over doesn't count. */
  get isCutOff() {
    const { state, surface, subject } = this;
    const extra = (this.hasShape && state.lines !== "picture" ? state.border : 0) - 1;
    const x = (subject.x + subject.w / 2 - this.width / 2) * state.scale * (state.flip ? -1 : 1) + state.x;
    const y = (subject.y + subject.h / 2 - this.height / 2) * state.scale + state.y;
    const over = (middle, length, space) => Math.abs(middle) + (length * state.scale) / 2 + extra > space / 2;
    return over(x, subject.w, surface.w) || over(y, subject.h, surface.h);
  }

  /** How finely the picture itself prints at this size. */
  get dotsPerInch() {
    return 25.4 / this.state.scale;
  }

  /** Centres the art and makes it as large as fits, or fills the whole surface. */
  fit(fill = false) {
    const { state, surface, subject } = this;
    const wholeCard = !this.hasShape || state.lines === "picture";
    const margin = fill || wholeCard ? 0 : Math.min(surface.w, surface.h) * 0.03 + state.border;
    const across = (surface.w - 2 * margin) / subject.w;
    const down = (surface.h - 2 * margin) / subject.h;
    state.scale = fill || (wholeCard && surface.id === ENERGY_CARD.id) ? Math.max(across, down) : Math.min(across, down);
    state.x = -(subject.x + subject.w / 2 - this.width / 2) * state.scale * (state.flip ? -1 : 1);
    state.y = -(subject.y + subject.h / 2 - this.height / 2) * state.scale;
  }

  /** Changes what they're painting on, and fits the art to it. */
  paintOn(id) {
    const { state } = this;
    const { name, w, h } = this.surfaces.find((s) => s.id === id) || ENERGY_CARD;
    state.surface = id;
    state.space = id === ENERGY_CARD.id || id === FULL_PAGE.id ? null : { name, w, h };
    keep("paintOn", id);
    state.placed = false;
    if (state.border && !state.borderWidth) state.border = this.usualBorder;
    this.fit();
    this.trace();
  }

  /** Width of the sticker border in millimetres. Zero turns it off but remembers the width for next time. */
  setBorder(mm) {
    const { state } = this;
    state.border = mm;
    if (!state.placed) this.fit();
  }

  zoomBy(ratio) {
    const base = this.surface.w / this.width;
    this.state.scale = clamp(this.state.scale * ratio, base * 0.08, base * 12);
    this.state.placed = true;
  }

  /** A border that looks right for the size: about 2 mm on an energy card, 7 mm on a binder. */
  get usualBorder() {
    const shortest = Math.min(this.surface.w, this.surface.h);
    return clamp(Math.round(shortest * 0.028 * 2) / 2, 1.5, 8);
  }

  /* ----- drawing ----- */

  get inkRgb() {
    return (INKS[this.state.ink] || INKS.grey).rgb;
  }

  get inkWidth() {
    return (THICKNESSES[this.state.thickness] || THICKNESSES[1]).mm;
  }

  /** Strokes every line on a canvas that is already set up in picture pixels. */
  strokeLines(ctx, thickness, rgb) {
    ctx.lineCap = ctx.lineJoin = "round";
    for (const [kind, share] of Object.entries(LINE_KINDS)) {
      ctx.strokeStyle = `rgb(${colourFor(kind, rgb).join()})`;
      ctx.lineWidth = thickness * share;
      ctx.beginPath();
      for (const line of this.lines) {
        if (line.kind !== kind) continue;
        addPath(ctx, line.path);
        if (isClosed(line.path)) ctx.closePath();
      }
      ctx.stroke();
    }
  }

  /** The art with everything outside the characters removed. */
  get cutout() {
    if (this.state.lines === "picture") return this.art;
    if (!this.cutoutCache) {
      this.cutoutCache = makeCanvas(this.width, this.height);
      const ctx = this.cutoutCache.getContext("2d");
      ctx.drawImage(this.art, 0, 0);
      ctx.globalCompositeOperation = "destination-in";
      ctx.drawImage(this.mask, 0, 0);
    }
    return this.cutoutCache;
  }

  /**
   * Draws the finished layout with the surface's top left corner at the canvas's origin.
   *   perMm     canvas pixels per millimetre
   *   picture   how strongly the art shows, 0 to 1
   *   lines     whether to draw the lines
   *   rgb, mm   override the chosen ink colour and thickness
   */
  drawLayout(ctx, perMm, { picture = 0, lines = true, rgb, mm } = {}) {
    const { state, surface } = this;
    ctx.save();
    ctx.translate((surface.w / 2 + state.x) * perMm, (surface.h / 2 + state.y) * perMm);
    ctx.scale(state.scale * perMm * (state.flip ? -1 : 1), state.scale * perMm);
    ctx.translate(-this.width / 2, -this.height / 2);
    if (picture) {
      ctx.imageSmoothingQuality = "high";
      ctx.globalAlpha = picture;
      ctx.drawImage(this.cutout, 0, 0);
      ctx.globalAlpha = 1;
    }
    if (lines) this.strokeLines(ctx, (mm || this.inkWidth) / state.scale, rgb || this.inkRgb);
    ctx.restore();
  }

  /** The layout as a picture of its own. Leave "transparent" on for Photoshop layers. */
  layoutPicture(perMm, { transparent = false, ...options }) {
    const canvas = makeCanvas(this.surface.w * perMm, this.surface.h * perMm);
    const ctx = canvas.getContext("2d");
    if (!transparent) {
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }
    this.drawLayout(ctx, perMm, options);
    return canvas;
  }

  /** The same lines in millimetres, for printed pages that stay sharp at any size. */
  linesInMm() {
    const { state, surface } = this;
    const across = state.scale * (state.flip ? -1 : 1);
    const left = surface.w / 2 + state.x - (this.width / 2) * across;
    const top = surface.h / 2 + state.y - (this.height / 2) * state.scale;
    return Object.entries(LINE_KINDS)
      .map(([kind, share]) => ({
        rgb: colourFor(kind, this.inkRgb),
        w: Math.round(this.inkWidth * share * 1000) / 1000,
        d: this.lines
          .filter((line) => line.kind === kind)
          .map(({ path }) => path.map((v, i) => Math.round((i % 2 ? top + v * state.scale : left + v * across) * 100) / 100)),
      }))
      .filter((group) => group.d.length);
  }

  /** A small drawing of the lines for the Painting list, as "width height|outline path|border path". */
  tile() {
    const box = this.subject;
    const margin = borderInPixels(this.state);
    const scale = 200 / (Math.max(box.w, box.h) + 2 * margin);
    const size = [box.w, box.h].map((v) => Math.round((v + 2 * margin) * scale) + 16).join(" ");
    const LIMIT = 8400;
    const longestFirst = [...this.lines].sort((a, b) => b.path.length - a.path.length);
    let main = "";
    let border = "";
    // Try fine lines first, and only make them coarser if the drawing would be too big to store.
    for (const tolerance of [0.7, 1.4, 2.6]) {
      main = border = "";
      let complete = true;
      for (const { kind, path } of longestFirst) {
        const points = simplify(path, tolerance / scale);
        let text = "M";
        for (let i = 0; i < points.length; i += 2) {
          const x = (points[i] - box.x + margin) * scale + 8;
          const y = (points[i + 1] - box.y + margin) * scale + 8;
          text += (i ? "L" : "") + x.toFixed(1) + " " + y.toFixed(1);
        }
        if (main.length + border.length + text.length > LIMIT) complete = false;
        else if (kind === "border") border += text;
        else main += text;
      }
      if (complete) break;
    }
    return `${size}|${main}${border ? "|" + border : ""}`;
  }

  /** The colour under a spot, taking the middle value of a small patch so one odd pixel can't mislead anyone. */
  colourAt(x, y) {
    const px = clamp(Math.round(x), 2, this.width - 3);
    const py = clamp(Math.round(y), 2, this.height - 3);
    const channels = [[], [], []];
    for (let dy = -2; dy <= 2; dy++) {
      for (let dx = -2; dx <= 2; dx++) {
        const p = ((py + dy) * this.width + px + dx) * 4;
        channels.forEach((values, k) => values.push(this.pixels.data[p + k]));
      }
    }
    return { x: px, y: py, rgb: channels.map((values) => values.sort((a, b) => a - b)[12]) };
  }
}

const borderInPixels = (state) => (state.border && state.scale ? state.border / state.scale : 0);

/** Details print paler than the outline, and the sticker border has a colour of its own. */
function colourFor(kind, rgb) {
  if (kind === "border") return BORDER_RGB;
  if (kind === "detail" && rgb[0] < 140) return rgb.map((v) => Math.round(v + (255 - v) * 0.42));
  return rgb;
}

/** Marks every pixel within "radius" of a path. */
function markAround(marked, width, height, path, radius) {
  const points = densify(path, 1);
  for (let i = 0; i < points.length; i += 2) {
    const cx = Math.round(points[i]);
    const cy = Math.round(points[i + 1]);
    for (let dy = -radius; dy <= radius; dy++) {
      for (let dx = -radius; dx <= radius; dx++) {
        const x = cx + dx;
        const y = cy + dy;
        if (dx * dx + dy * dy <= radius * radius + 1 && x >= 0 && y >= 0 && x < width && y < height) marked[y * width + x] = 1;
      }
    }
  }
}

/* ---------- saving ---------- */

const unsaved = new Set(); // paintings with changes still to send
const listeners = new Set();
let saveTimer = 0;
let sending = Promise.resolve();
let warned = false; // so a long outage doesn't repeat the same message

/** Tells the screen when saving starts, finishes or fails: "saving", "saved" or "failed". */
export function onSaving(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
const announce = (what, painting) => listeners.forEach((listener) => listener(what, painting));

/** Saves in a moment. Looking around isn't a painting, so a card is only kept once there's an outline or a colour. */
export function save(painting = current) {
  if (!painting || (painting.isNew && !painting.hasWork)) return;
  unsaved.add(painting);
  announce("saving", painting);
  clearTimeout(saveTimer);
  saveTimer = setTimeout(flush, 700);
}

/** The Save draft button: keeps it even if there's nothing on it yet. Resolves to true if it was saved. */
export async function saveNow(painting) {
  unsaved.add(painting);
  warned = false;
  announce("saving", painting);
  await flush();
  return !unsaved.has(painting);
}

/** Sends anything unsaved right now, one at a time and in order, so an old save can't land on top of a newer one. */
export function flush() {
  clearTimeout(saveTimer);
  for (const painting of unsaved) sending = sending.then(() => send(painting));
  return sending;
}

async function send(painting) {
  if (!unsaved.has(painting)) return; // an earlier turn already sent it
  const { id, card, state } = painting;
  const sent = JSON.stringify(state);
  try {
    await api("paint", { work: { id, card, state, tile: painting.lines.length ? painting.tile() : "" } });
    painting.isNew = warned = false;
    if (JSON.stringify(state) !== sent) return; // they have changed something since, and that save is on its way
    unsaved.delete(painting);
    announce("saved", painting);
  } catch (error) {
    announce("failed", painting);
    if (!warned) toast(error.say || "That didn't save. It's still here, and it'll try again.");
    warned = true;
    if (!error.say) saveTimer = setTimeout(flush, 8000);
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) flush();
});
