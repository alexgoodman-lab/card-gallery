/*
 * Paint this: the Outline, Size and Colours tabs. (Print has its own file, paint-print.js.)
 * Each function takes the desk and returns what goes in the panel. Changes go through the desk, which redraws and saves.
 */
import { MARKER_SETS, closestMarkers, compare, difference, isLight, look, nameOf, toHex } from "./paint-colour.js";
import { toOklab } from "./paint-lines.js";
import { choosePicture } from "./paint-pictures.js";
import { ENERGY_CARD, save } from "./paint-work.js";
import { centimetres as cm, chip, chipRow, cutOff, heading, hint, slider, switchRow } from "./paint-parts.js";

/* ---------- Outline ---------- */

const TOOL_HINTS = {
  circle: "Draw a rough loop around what you want to paint.",
  add: "Tap a part that's missing, or brush it in.",
  leave: "Tap a part that shouldn't be there, or brush it away.",
  draw: "Draw a missing line. It gets smoothed for you.",
  rub: "Rub over any line you don't want.",
};

const ZOOM_HINT = mouse ? "To zoom, pinch, or hold Control and scroll." : "Pinch to zoom.";

/** The tools change far more often than the rest of the tab, so they redraw on their own. */
export function outlineTools(desk) {
  const { painting, state } = desk;
  const tool = (name, label) => chip(label, () => desk.useTool(name), { pressed: desk.tool === name });

  if (!painting.hasLines) {
    const helperNote = {
      soon: "The edge finder is still setting up, so circle closely for now.",
      off: "The edge finder isn't answering, so circle closely. Your loop will be the outline.",
    }[painting.helper];
    return [
      el("p", { className: "lead", role: "status" }, TOOL_HINTS.circle),
      chipRow(
        chip("Trace the whole picture", () => desk.traceEverything()),
        chip("Use my own picture", () => choosePicture()),
      ),
      hint(helperNote || ZOOM_HINT),
    ];
  }

  let say = "Looks right? Go to Size. If not, fix it with these. " + ZOOM_HINT;
  if (desk.tool) say = TOOL_HINTS[desk.tool];
  else if (state.characters.some((character) => character.byHand)) say = "Your loop is the outline. Add or remove parts to shape it.";
  const status = hint(say);
  status.setAttribute("role", "status");
  const tools = chipRow(
    tool("add", "Add a part"),
    tool("leave", "Remove a part"),
    tool("draw", "Draw a line"),
    tool("rub", "Erase a line"),
  );
  tools.classList.add("tools");
  return [
    tools,
    status,
    chipRow(
      chip("Start over", () => desk.startOver()),
      tool("circle", state.characters.length ? "Add another character" : "Circle a character"),
    ),
  ];
}

export function outlinePanel(desk) {
  const { painting, state } = desk;
  desk.toolbox = el("div", {}, ...outlineTools(desk));
  if (!painting.hasLines) return [desk.toolbox];

  const lines = (which, label) =>
    chip(label, () => desk.showLines(which), { pressed: state.lines === which, disabled: which !== "picture" && !painting.hasShape });
  const parts = [
    desk.toolbox,
    heading("Lines"),
    chipRow(lines("outline", "Outline only"), lines("details", "Outline and details"), lines("picture", "Whole picture")),
  ];

  if (state.lines !== "outline") {
    const ends = el("span", { className: "dim" }, "Fewer lines to more");
    const change = (value) => {
      desk.step("outline", "detail");
      state.detail = value;
      desk.detailsSoon();
    };
    parts.push(slider("Detail", ends, { min: 0, max: 100, value: state.detail }, change, () => desk.settle()));
  }

  if (painting.hasShape) {
    const turnBorder = (on) => {
      desk.step("outline");
      painting.setBorder(on ? state.borderWidth || painting.usualBorder : 0);
      painting.trace();
      save();
      desk.refresh();
    };
    parts.push(list(switchRow("Sticker border", "An even gap all the way around", state.border > 0, turnBorder)));
  }
  if (painting.hasShape && state.border) {
    const width = el("b", {}, state.border + " mm");
    const change = (value) => {
      desk.step("outline", "border");
      state.borderWidth = value;
      painting.setBorder(value);
      width.textContent = value + " mm";
      desk.traceSoon();
    };
    const most = Math.max(10, painting.usualBorder * 3);
    parts.push(slider("Border width", width, { min: 0.5, max: most, step: 0.5, value: state.border }, change, () => desk.settle()));
  }

  const view = (which, label) =>
    chip(
      label,
      () => {
        desk.showing = which;
        desk.refresh();
      },
      { pressed: desk.showing === which },
    );
  const views = chipRow(view("picture", "On the picture"), view("lines", "Just the lines"));
  views.classList.add("look");
  return [...parts, views];
}

/* ---------- Size ---------- */

export function sizePanel(desk) {
  const { painting, state } = desk;
  const { surface } = painting;
  const pickSurface = (id) => () => {
    if (id === surface.id) return;
    desk.step("size");
    painting.paintOn(id);
    save();
    desk.refresh();
  };
  const fit = (fill) => () => {
    desk.step("size");
    painting.fit(fill);
    state.placed = fill;
    desk.placementChanged();
    save();
  };
  const flip = () => {
    desk.step("size");
    state.flip = !state.flip;
    state.x = -state.x;
    save();
    desk.refresh();
  };
  const resize = (value) => {
    desk.step("size", "slider");
    state.scale = Math.exp(value / 100) * (surface.w / painting.width);
    state.placed = true;
    desk.placementChanged();
  };

  // The slider works in steps of the same proportion, so small sizes are as easy to set as big ones.
  const sizeSlider = slider("Size", null, { min: Math.log(0.08) * 100, max: Math.log(12) * 100, value: 0 }, resize, () => desk.settle());
  desk.sizeInput = sizeSlider.querySelector("input");
  desk.sizeLine = hint("");
  desk.edgeLine = cutOff(painting);
  const panel = [
    heading("What are you painting?"),
    chipRow(
      ...painting.surfaces.map(({ id, name }) => chip(name, pickSurface(id), { pressed: id === surface.id })),
      chip("Add a size", () => go("papersizes")),
    ),
    painting.sizes.length ? null : hint("Add your binder once and it stays here. Measure the flat part of the cover."),
    sizeSlider,
    desk.sizeLine,
    desk.edgeLine,
    chipRow(chip("Show it all", fit(false)), chip("Fill the space", fit(true)), chip("Flip", flip, { pressed: state.flip })),
    hint("Drag to move it. It can run off the edge."),
  ];
  desk.showPlacement();
  return panel;
}

/** "The art is 5 × 6 cm on a 6.3 × 8.8 cm card" */
export function placementText({ subject, surface, state }) {
  const art = `${cm(subject.w * state.scale)} × ${cm(subject.h * state.scale)} cm`;
  const kind = surface.id === ENERGY_CARD.id ? "card" : "space";
  return `The art is ${art} on a ${cm(surface.w)} × ${cm(surface.h)} cm ${kind}`;
}

/* ---------- Colours ---------- */

const MOST_COLOURS = 24; // as many as fit on the printed colour page

const samePlace = (a) => (b) => a.x === b.x && a.y === b.y;

export function coloursPanel(desk) {
  const { painting, state, colour } = desk;
  const change = () => {
    save();
    desk.refresh();
  };

  /** Puts a colour on their list with a marker, or changes the marker if it's already there. Tapping the same one clears it. */
  const keepColour = (marker = "") => {
    const kept = state.picks.find(samePlace(colour));
    if (!kept && state.picks.length >= MOST_COLOURS) return toast(`That's ${MOST_COLOURS} colours, which fills the page`);
    desk.step("colours");
    if (kept) kept.marker = kept.marker === marker ? "" : marker;
    else state.picks.push((desk.colour = { ...colour, marker }));
    change();
  };
  const findMain = () => {
    const fresh = mainColours(painting)
      .filter((found) => !state.picks.some((pick) => difference(look(pick.hex), look(found.hex)) < 4))
      .slice(0, MOST_COLOURS - state.picks.length);
    if (fresh.length) desk.step("colours");
    state.picks.push(...fresh.map((found) => ({ ...found, marker: "" })));
    desk.colour = null;
    change();
  };

  const pots = state.picks.map((pick, i) =>
    el(
      "button",
      {
        "aria-label": `Colour ${i + 1}, ${nameOf(pick.hex)}${pick.marker ? ", " + pick.marker : ""}`,
        onclick: () => {
          desk.colour = pick;
          desk.refresh();
        },
      },
      el("i", { style: "background:" + pick.hex }, String(i + 1)),
      el("span", {}, pick.marker || nameOf(pick.hex)),
    ),
  );
  const parts = colour
    ? chosenColour(desk, keepColour, pots, change)
    : [hint("Tap anywhere on the picture to see exactly what colour it is.")];
  if (pots.length) parts.push(heading("For this painting"), el("div", { className: "pots" }, ...pots));
  if (pots.length < 17) parts.push(chipRow(chip("Find the main colours", findMain)));
  return parts;
}

/** The big swatch, the closest markers, and what they can do with the colour they tapped. */
function chosenColour(desk, keepColour, pots, change) {
  const { state, colour } = desk;
  const { hex } = colour;
  const code = hex.toUpperCase();
  const wanted = look(hex);
  const kept = state.picks.find(samePlace(colour));

  const parts = [
    el(
      "div",
      { className: "bigcolour", style: `background:${hex};color:${isLight(hex) ? "#111" : "#fff"}` },
      el("b", {}, nameOf(hex)),
      el("button", { "aria-label": "Copy " + code, onclick: () => toast(copy(code) ? "Copied" : "It's " + code) }, code),
    ),
  ];
  for (const { name, brand, markers } of MARKER_SETS) {
    const tries = closestMarkers(hex, markers).map((marker) => {
      const label = `${brand} ${marker.code}`;
      return el(
        "button",
        { className: "try", "aria-pressed": !!kept && kept.marker === label, onclick: () => keepColour(label) },
        el("i", { style: `background:linear-gradient(90deg,${hex} 50%,${marker.hex} 50%)` }),
        el("b", {}, marker.code),
        el("span", {}, compare(wanted, marker.look)),
      );
    });
    parts.push(el("h3", {}, "Closest " + name), el("div", { className: "tries" }, ...tries));
  }
  parts.push(hint("Left half is the picture, right half is the marker. Tap one to keep it."));

  if (!kept) return [...parts, chipRow(chip("Keep the colour only", () => keepColour()))];

  const note = el("input", {
    type: "text",
    className: "markernote",
    value: kept.marker || "",
    maxLength: 30,
    placeholder: "Or type any marker, like ENMY Y3",
    "aria-label": "Marker for this colour",
  });
  note.onchange = () => desk.settle();
  note.oninput = () => {
    desk.step("colours", "note");
    kept.marker = note.value.trim();
    pots[state.picks.indexOf(kept)].querySelector("span").textContent = kept.marker || nameOf(kept.hex);
    save();
  };
  const takeOff = () => {
    desk.step("colours");
    state.picks = state.picks.filter((pick) => pick !== kept);
    desk.colour = null;
    change();
  };
  return [...parts, note, chipRow(chip("Take it off the list", takeOff))];
}

/** Up to ten colours that make up most of the character, biggest first, each at a real spot on the picture. */
function mainColours(painting) {
  const { width, height, inside, pixels } = painting;
  const spots = [];
  for (let y = 4; y < height - 4; y += 5) {
    for (let x = 4; x < width - 4; x += 5) {
      const p = y * width + x;
      if (inside[p]) spots.push({ x, y, look: toOklab(pixels.data[p * 4], pixels.data[p * 4 + 1], pixels.data[p * 4 + 2]) });
    }
  }
  if (spots.length < 20) return [];

  // Start from colours as unlike each other as possible, so a small bright eye isn't lost in a big body.
  let centres = [spots[spots.length >> 1].look];
  while (centres.length < 10) {
    let furthest = null;
    let distance = -1;
    for (let i = 0; i < spots.length; i += 3) {
      const away = Math.min(...centres.map((centre) => difference(spots[i].look, centre)));
      if (away > distance) {
        distance = away;
        furthest = spots[i].look;
      }
    }
    if (distance < 5) break;
    centres.push(furthest);
  }

  // Then settle each centre into the middle of the spots nearest to it (k-means).
  let groups;
  for (let round = 0; round < 8; round++) {
    groups = centres.map(() => []);
    for (const spot of spots) {
      let nearest = 0;
      let closest = Infinity;
      for (let i = 0; i < centres.length; i++) {
        const away = difference(spot.look, centres[i]);
        if (away < closest) {
          closest = away;
          nearest = i;
        }
      }
      groups[nearest].push(spot);
    }
    centres = centres.map((centre, i) =>
      groups[i].length ? [0, 1, 2].map((k) => groups[i].reduce((sum, spot) => sum + spot.look[k], 0) / groups[i].length) : centre,
    );
  }

  const found = groups
    .map((group, i) => ({ group, centre: centres[i] }))
    .filter(({ group }) => group.length > spots.length * 0.012)
    .sort((a, b) => b.group.length - a.group.length)
    .map(({ group, centre }) => {
      const spot = group.reduce((best, next) => (difference(next.look, centre) < difference(best.look, centre) ? next : best));
      const { x, y, rgb } = painting.colourAt(spot.x, spot.y);
      return { x, y, hex: toHex(rgb) };
    });
  return found.filter((a, i) => found.findIndex((b) => difference(look(a.hex), look(b.hex)) < 4) === i);
}
