/*
 * Paint this: the Print tab, and the files it makes.
 */
import { nameOf } from "./paint-colour.js";
import { DETAIL_NEEDED, INKS, THICKNESSES, save } from "./paint-work.js";
import { centimetres as cm, chip, chipRow, closeSheet, cutOff, heading, hint, openSheet, switchRow } from "./paint-parts.js";

const DOTS_PER_MM = 300 / 25.4; // 300 dots per inch, the usual print quality

/** As sharp as print needs, but never more pixels than a phone's memory can hold. */
const sharpness = (surface, mostPixels) => Math.min(DOTS_PER_MM, Math.sqrt(mostPixels / (surface.w * surface.h)));

export function printPanel(desk) {
  const { painting, state } = desk;
  if (!painting.lines.length) {
    return [
      el("p", { className: "lead" }, "Nothing to print yet."),
      hint("Circle a character first, and its outline shows up here."),
      el(
        "div",
        { className: "acts", style: "margin-top:16px" },
        el("button", { className: "btn main", textContent: "Go to Outline", onclick: () => desk.turnTo("outline") }),
      ),
    ];
  }

  const choose = (key, value) => () => {
    if (state[key] === value) return;
    desk.step("print");
    state[key] = value;
    save();
    desk.refresh();
  };
  const toggle = (key) => (value) => {
    desk.step("print");
    state[key] = value;
    save();
    desk.draw();
    describe();
  };

  const chosen = el("span");
  const soft = hint("The picture will look soft at this size. The lines will still be sharp.");
  const describe = () => {
    chosen.textContent = settingsInWords(state);
    soft.hidden = !(state.faded || state.picturePage) || painting.dotsPerInch >= DETAIL_NEEDED;
  };
  describe();

  return [
    sheetCount(desk),
    cutOff(painting),
    el(
      "div",
      { className: "acts makepages" },
      el("button", { className: "btn main", textContent: "Make the pages to print", onclick: (e) => makePages(desk, e.currentTarget) }),
    ),
    soft,
    hint("Print at 100%, not “Fit to page”. There's a 5 cm line on every sheet to check."),
    el(
      "details",
      { className: "more", open: !!desk.moreOpen, ontoggle: (e) => (desk.moreOpen = e.currentTarget.open) },
      el("summary", {}, el("b", {}, "More options"), chosen),
      ...moreOptions(desk, choose, toggle),
    ),
  ];
}

/** "Grey lines, medium. With a picture page" */
function settingsInWords({ ink, thickness, faded, picturePage, colourPage, picks }) {
  const extras = [faded && "a faded picture", picturePage && "a picture page", colourPage && picks.length && "a colour page"].filter(
    Boolean,
  );
  const lines = `${(INKS[ink] || INKS.grey).name} lines, ${(THICKNESSES[thickness] || THICKNESSES[1]).name.toLowerCase()}`;
  return lines + (extras.length ? ". With " + extras.join(" and ") : "");
}

/** Set once and rarely changed. The painting remembers all of it. */
function moreOptions(desk, choose, toggle) {
  const { state } = desk;
  return [
    heading("Line colour"),
    chipRow(...Object.entries(INKS).map(([id, ink]) => chip(ink.name, choose("ink", id), { pressed: state.ink === id }))),
    state.ink === "grey" ? hint("Light grey shows where your pen has been.") : null,
    heading("Line thickness"),
    chipRow(...THICKNESSES.map(({ name }, i) => chip(name, choose("thickness", i), { pressed: state.thickness === i }))),
    list(
      switchRow("Faded picture underneath", "Helps when the lines miss something", state.faded, toggle("faded")),
      switchRow("Picture page", "The art in colour, to check while you paint", state.picturePage, toggle("picturePage")),
      state.picks.length
        ? switchRow("Colour page", "Your colours, with room to write the marker", state.colourPage, toggle("colourPage"))
        : null,
    ),
    heading("For Photoshop"),
    el("p", {}, "Both open at true size and sit exactly on top of each other."),
    chipRow(
      chip("Lines, see-through", (e) => makePicture(desk, e.currentTarget, " lines", { rgb: [20, 20, 22] })),
      chip("Picture", (e) => makePicture(desk, e.currentTarget, " picture", { picture: 1, lines: false })),
    ),
  ].filter(Boolean);
}

/** "“My binder”, 21 × 27 cm. It takes 4 sheets, with marks to line them up." */
function sheetCount(desk) {
  const { painting } = desk;
  const { name, w, h } = painting.surface;
  const line = el("p", { className: "sum", role: "status" }, `“${name}”, ${cm(w)} × ${cm(h)} cm.`);
  painting
    .findDetails()
    .then(() => api("paintmake", { kind: "count", name: "count", w, h, lines: painting.linesInMm() }))
    .then(({ sheets, blank }) => {
      line.textContent += sheets > 1 ? ` It takes ${sheets} sheets, with marks to line them up.` : " It fits on one sheet.";
      if (blank) line.textContent += ` ${plural(blank, "blank sheet")} left out.`;
    })
    .catch((error) => {
      if (error.say) line.textContent = error.say;
    });
  return line;
}

/* ---------- making the files ---------- */

/** Shows progress on the button, and puts it back however it goes. */
async function whileBusy(button, work) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Making it…";
  try {
    await new Promise((resolve) => setTimeout(resolve, 30)); // lets the button repaint first
    return await work();
  } catch (error) {
    toast(error.say || "That didn't work. Try again.");
    return null;
  } finally {
    button.disabled = false;
    button.textContent = label;
  }
}

async function makePages(desk, button) {
  const { painting, state } = desk;
  // A new tab has to open straight from the click, or browsers block it. It gets its address once the pages exist.
  const tab = mouse ? window.open("", "_blank") : null;
  const file = await whileBusy(button, async () => {
    await painting.findDetails();
    const { surface } = painting;
    const photo = (most, picture, quality) =>
      painting.layoutPicture(sharpness(surface, most), { picture, lines: false }).toDataURL("image/jpeg", quality);
    return api("paintmake", {
      kind: "pdf",
      name: painting.card.name,
      w: surface.w,
      h: surface.h,
      lines: painting.linesInMm(),
      image: state.faded ? photo(5e6, 0.28, 0.86) : undefined,
      page: state.picturePage ? photo(3e6, 1, 0.9) : undefined,
      colours: state.picks.map(({ hex, marker }) => ({ hex, name: nameOf(hex), marker })),
      swatches: state.colourPage,
    });
  });
  if (!file) {
    if (tab) tab.close();
  } else if (tab) tab.location = file.url;
  else offerFile(file, "Your pages are ready", "Open them, then tap Share and Print.", "application/pdf");
}

async function makePicture(desk, button, label, options) {
  const { painting } = desk;
  const file = await whileBusy(button, async () => {
    await painting.findDetails();
    const { surface } = painting;
    const perMm = sharpness(surface, 14e6);
    const picture = painting.layoutPicture(perMm, { transparent: true, ...options }).toDataURL("image/png");
    return api("paintmake", {
      kind: "png",
      name: painting.card.name + label,
      w: surface.w,
      h: surface.h,
      image: stampSize(picture, perMm),
    });
  });
  if (!file) return;
  if (mouse) {
    const link = el("a", { href: file.url + "?save=1", download: file.name });
    document.body.append(link);
    link.click();
    link.remove();
  } else offerFile(file, "Your picture is ready", "Open it, then tap Share to save it or send it to your Mac.", "image/png");
}

/** Phones won't open a page by themselves, so they get a button. On a secure address it can go to the Share menu too. */
async function offerFile(file, title, say, type) {
  let share = null;
  try {
    if (isSecureContext && navigator.canShare) {
      const copy = new File([await (await fetch(file.url)).blob()], file.name, { type });
      if (navigator.canShare({ files: [copy] })) share = copy;
    }
  } catch {
    // no Share button then
  }

  openSheet(
    title,
    el("p", {}, say),
    el(
      "div",
      { className: "acts", style: "margin-top:16px" },
      share
        ? el("button", {
            className: "btn",
            textContent: "Share",
            onclick: () => navigator.share({ files: [share] }).then(closeSheet, () => {}),
          })
        : el("button", { className: "btn", textContent: "Close", onclick: closeSheet }),
      el("a", {
        className: "btn main",
        href: file.url,
        target: "_blank",
        rel: "noopener",
        textContent: "Open",
        onclick: () => setTimeout(closeSheet, 300),
      }),
    ),
  );
}

/** Writes the real-world size into a PNG (its "pHYs" note), so Photoshop opens it at the right number of centimetres. */
export function stampSize(dataUrl, perMm) {
  const png = atob(dataUrl.split(",")[1]);
  const perMetre = Math.round(perMm * 1000);
  const fourBytes = (n) => [n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
  const noteName = [0x70, 0x48, 0x59, 0x73];
  const note = [...noteName, ...fourBytes(perMetre), ...fourBytes(perMetre), 1];

  // Every part of a PNG ends with a checksum (CRC-32).
  let sum = ~0;
  for (const value of note) {
    sum ^= value;
    for (let bit = 0; bit < 8; bit++) sum = sum & 1 ? (sum >>> 1) ^ 0xedb88320 : sum >>> 1;
  }
  const chunk = String.fromCharCode(0, 0, 0, 9, ...note, ...fourBytes(~sum >>> 0));

  // It goes right after the header, which is always 33 bytes. Any size already there is left out.
  let result = png.slice(0, 33) + chunk;
  for (let at = 33; at < png.length;) {
    const length =
      ((png.charCodeAt(at) << 24) | (png.charCodeAt(at + 1) << 16) | (png.charCodeAt(at + 2) << 8) | png.charCodeAt(at + 3)) >>> 0;
    if (png.slice(at + 4, at + 8) !== "pHYs") result += png.slice(at, at + length + 12);
    at += length + 12;
  }
  return "data:image/png;base64," + btoa(result);
}
