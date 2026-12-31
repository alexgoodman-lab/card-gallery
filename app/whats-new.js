/*
 * What's new: shown once on each device, the first time the app is opened after an update.
 *
 * To announce an update, add it to the top of UPDATES. "id" must be higher than the one below it. Each line has an
 * icon (from SVG in app.js), a title, a sentence, and if it helps, the page to open when it's tapped.
 */
export const UPDATES = [
  {
    id: 1,
    lines: [
      ["want", "A Wanted list", "Tap Want it on any card. The list is in Loved.", "loved/wanted"],
      ["plan", "Binder pages", "Plan how your cards look together, in any layout.", "pages"],
      ["search", "Sort and search Loved", "By name, artist or set, once you have 20 cards.", "loved/cards"],
      ["frame", "Straighten a photo", "So you can paint from a photo taken at an angle."],
      ["undo", "Better Undo", "For every change in Paint this. Removed paintings are kept too.", "loved/painting"],
      ["paint", "Printing is quicker", "The button comes first, with a warning if art is cut off."],
    ],
  },
];

const latest = UPDATES[0].id;
const SEEN = "updateSeen";

/** Shows whatever this device hasn't seen yet. Resolves once it's closed. app.js marks a brand new device as "new". */
export function announce() {
  const seen = keep(SEEN) || 0;
  keep(SEEN, latest);
  const unseen = seen === "new" ? [] : UPDATES.filter((update) => update.id > seen);
  return unseen.length ? open(unseen) : Promise.resolve();
}

/** The same thing again, from Options. */
export const again = () => open(UPDATES.slice(0, 1));

function open(updates) {
  const box = $("ask");
  const line = ([symbol, title, words, page]) => {
    const inside = [icon(symbol), el("span", { className: "grow" }, el("b", {}, title), el("span", {}, words))];
    if (!page) return el("div", { className: "item" }, ...inside);
    const leave = () => {
      box.close();
      go(page);
    };
    return el("button", { className: "item", onclick: leave }, ...inside, icon("go"));
  };
  const done = el("button", { className: "btn main", textContent: "Got it", onclick: () => box.close() });
  box.replaceChildren(
    el(
      "div",
      { className: "sheet news" },
      el("h1", { id: "askt", tabIndex: -1, autofocus: true }, "What's new"),
      el("div", { className: "newslist" }, ...updates.map((update) => list(...update.lines.map(line)))),
      el("div", { className: "acts" }, done),
    ),
  );
  if (!box.open) box.showModal();
  return new Promise((resolve) => box.addEventListener("close", resolve, { once: true }));
}
