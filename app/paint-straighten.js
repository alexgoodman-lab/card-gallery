/*
 * Paint this: straightening a photo taken at an angle.
 * Four corners are dragged onto the card, and the part between them is flattened out, all on this device.
 */
import { closeSheet, openSheet } from "./paint-parts.js";
import { makeCanvas } from "./paint-work.js";

const CARD_SHAPE = 63 / 88;
const NAMES = ["Top left", "Top right", "Bottom right", "Bottom left"]; // the order corners are kept in, going round
const START = 0.08; // how far in from the edges the corners begin
const LEAN = 0.08; // less than this, and a slightly misplaced corner matters more than the lens
const LOUPE = 104; // the little magnifier, in pixels on the screen
const LOUPE_ZOOM = 2.5;

/**
 * Shows the photo with four corners to drag.
 *   source   a canvas with the photo on it
 *   longest  the most pixels the result may have on its longest side
 * Resolves to a canvas: the straightened part, or the photo itself for "Use as it is". Null if it was closed instead.
 */
export function straighten(source, longest) {
  return new Promise((resolve) => {
    const { width, height } = source;
    const corners = [
      [START, START],
      [1 - START, START],
      [1 - START, 1 - START],
      [START, 1 - START],
    ].map(([u, v]) => [u * width, v * height]);

    source.className = "flatphoto";
    const template = document.createElement("template");
    template.innerHTML = `<svg class="flatlines" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true"><path/></svg>`;
    const lines = template.content.firstChild;
    const loupe = makeCanvas(LOUPE * 2, LOUPE * 2);
    loupe.className = "flatloupe";
    loupe.hidden = true;
    const stage = el("div", { className: "flatstage", style: `aspect-ratio:${width}/${height};--shape:${width / height}` }, source, lines);

    const draw = () => {
      const path = corners.map(([x, y]) => `${x} ${y}`).join("L");
      lines.firstChild.setAttribute("d", `M0 0H${width}V${height}H0ZM${path}Z`);
      handles.forEach((handle, i) => {
        handle.style.left = (corners[i][0] / width) * 100 + "%";
        handle.style.top = (corners[i][1] / height) * 100 + "%";
      });
    };
    const look = ([x, y]) => {
      const ctx = loupe.getContext("2d");
      const across = ((LOUPE / LOUPE_ZOOM) * width) / stage.clientWidth; // how much of the photo it shows
      ctx.fillStyle = "#000";
      ctx.fillRect(0, 0, loupe.width, loupe.height);
      ctx.drawImage(source, x - across / 2, y - across / 2, across, across, 0, 0, loupe.width, loupe.height);
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(LOUPE, LOUPE - 22);
      ctx.lineTo(LOUPE, LOUPE + 22);
      ctx.moveTo(LOUPE - 22, LOUPE);
      ctx.lineTo(LOUPE + 22, LOUPE);
      ctx.stroke();
      loupe.classList.toggle("right", x < width / 2); // never under the finger
    };
    const put = (i, x, y) => {
      corners[i] = [Math.min(width, Math.max(0, x)), Math.min(height, Math.max(0, y))];
      draw();
    };

    const handles = NAMES.map((name, i) => {
      const handle = el("button", { className: "corner", "aria-label": name + " corner. Arrow keys move it." });
      let grip = null; // where on the handle the finger landed, so it doesn't jump
      handle.onpointerdown = (event) => {
        const box = stage.getBoundingClientRect();
        const scale = width / box.width;
        grip = { box, scale, dx: corners[i][0] - event.clientX * scale, dy: corners[i][1] - event.clientY * scale };
        handle.setPointerCapture(event.pointerId);
        loupe.hidden = false;
        look(corners[i]);
      };
      handle.onpointermove = (event) => {
        if (!grip) return;
        put(i, event.clientX * grip.scale + grip.dx, event.clientY * grip.scale + grip.dy);
        look(corners[i]);
      };
      handle.onpointerup = handle.onpointercancel = () => {
        grip = null;
        loupe.hidden = true;
      };
      handle.onkeydown = (event) => {
        const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
        if (!way) return;
        event.preventDefault();
        const step = (event.shiftKey ? 0.02 : 0.004) * Math.max(width, height);
        put(i, corners[i][0] + way[0] * step, corners[i][1] + way[1] * step);
      };
      return handle;
    });
    stage.append(...handles, loupe);

    let answer = null;
    const finish = (canvas) => {
      answer = canvas;
      closeSheet();
    };
    const go = el("button", {
      className: "btn main",
      textContent: "Straighten",
      onclick: () => {
        if (!isFourSided(corners)) return toast("Put one corner of the frame on each corner of the card");
        go.disabled = true;
        go.textContent = "Straightening…";
        setTimeout(() => finish(flatten(source, corners, longest)), 30); // lets the button repaint first
      },
    });
    openSheet(
      "Straighten the photo",
      el("p", {}, "Drag the corners onto the corners of the card. If it's already straight, use it as it is."),
      stage,
      el("div", { className: "acts" }, el("button", { className: "btn", textContent: "Use as it is", onclick: () => finish(source) }), go),
    );
    $("ask").addEventListener("close", () => resolve(answer), { once: true });
    draw();
  });
}

/** Whether the corners still go round in order, without the shape crossing itself or folding in. */
function isFourSided(corners) {
  return corners.every(([x, y], i) => {
    const [ax, ay] = corners[(i + 1) % 4];
    const [bx, by] = corners[(i + 2) % 4];
    return (ax - x) * (by - ay) - (ay - y) * (bx - ax) > 1;
  });
}

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/**
 * How wide the real thing is next to its height. A card photographed at an angle looks shorter than it is, so this
 * works out the camera's view from the way its sides lean (Zhang and He, "Whiteboard scanning", 2006).
 */
export function realShape(corners, width, height) {
  const [tl, tr, br, bl] = corners.map(([x, y]) => [x - width / 2, y - height / 2, 1]);
  const length = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const seen = (length(tl, tr) + length(bl, br)) / (length(tl, bl) + length(tr, br));
  const k2 = dot(cross(tl, br), bl) / dot(cross(tr, br), bl);
  const k3 = dot(cross(tl, br), tr) / dot(cross(bl, br), tr);
  const across = tr.map((v, i) => k2 * v - tl[i]);
  const down = bl.map((v, i) => k3 * v - tl[i]);

  // The lens: worked out when the card clearly leans both ways, otherwise a phone's usual one.
  const long = Math.max(width, height);
  const leansBothWays = Math.min(Math.abs(across[2]), Math.abs(down[2])) > LEAN;
  let lens = Math.sqrt(-(across[0] * down[0] + across[1] * down[1]) / (across[2] * down[2]));
  if (!leansBothWays || !(lens > 0.5 * long && lens < 3 * long)) lens = 0.75 * long;
  const size = (v) => Math.hypot(v[0] / lens, v[1] / lens, v[2]);
  let shape = size(across) / size(down);
  if (!(shape > seen * 0.6 && shape < seen * 1.7)) shape = seen;

  // Nearly the shape of a card, either way up, means it is one.
  for (const card of [CARD_SHAPE, 1 / CARD_SHAPE]) if (Math.abs(shape / card - 1) < 0.05) return card;
  return shape;
}

/** Flattens the part of the photo between the corners. */
export function flatten(source, corners, longest) {
  const { width, height } = source;
  const [tl, tr, br, bl] = corners;
  const shape = realShape(corners, width, height);
  const length = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  let h = Math.max(length(tl, bl), length(tr, br), Math.max(length(tl, tr), length(bl, br)) / shape); // no detail is lost
  h *= Math.min(1, longest / Math.max(h, h * shape));
  const flat = makeCanvas(Math.max(1, h * shape), Math.max(1, h));

  // Where each spot of the flat picture is on the photo (a projective map from the unit square to the corners).
  const dx1 = tr[0] - br[0];
  const dx2 = bl[0] - br[0];
  const dx3 = tl[0] - tr[0] + br[0] - bl[0];
  const dy1 = tr[1] - br[1];
  const dy2 = bl[1] - br[1];
  const dy3 = tl[1] - tr[1] + br[1] - bl[1];
  const under = dx1 * dy2 - dx2 * dy1;
  const g = (dx3 * dy2 - dx2 * dy3) / under;
  const k = (dx1 * dy3 - dx3 * dy1) / under;
  const a = tr[0] - tl[0] + g * tr[0];
  const b = bl[0] - tl[0] + k * bl[0];
  const d = tr[1] - tl[1] + g * tr[1];
  const e = bl[1] - tl[1] + k * bl[1];

  const from = source.getContext("2d").getImageData(0, 0, width, height).data;
  const ctx = flat.getContext("2d");
  const picture = ctx.createImageData(flat.width, flat.height);
  const to = picture.data;
  for (let y = 0, at = 0; y < flat.height; y++) {
    const v = (y + 0.5) / flat.height;
    for (let x = 0; x < flat.width; x++, at += 4) {
      const u = (x + 0.5) / flat.width;
      const w = g * u + k * v + 1;
      const sx = Math.min(width - 1.001, Math.max(0, (a * u + b * v + tl[0]) / w - 0.5));
      const sy = Math.min(height - 1.001, Math.max(0, (d * u + e * v + tl[1]) / w - 0.5));
      const left = sx | 0;
      const top = sy | 0;
      const fx = sx - left;
      const fy = sy - top;
      const p = (top * width + left) * 4;
      const q = p + width * 4;
      for (let c = 0; c < 3; c++) {
        const upper = from[p + c] * (1 - fx) + from[p + 4 + c] * fx;
        const lower = from[q + c] * (1 - fx) + from[q + 4 + c] * fx;
        to[at + c] = upper * (1 - fy) + lower * fy + 0.5;
      }
      to[at + 3] = 255;
    }
  }
  ctx.putImageData(picture, 0, 0);
  return flat;
}
