/*
 * Paint this: the Painting list in Loved (drafts and finished pieces), and the page for sizes to paint on.
 */
import { acceptPictures, choosePicture } from "./paint-pictures.js";
import { Painting, current, flush, save } from "./paint-work.js";
import { centimetres as cm, chip, chipRow, closeSheet, heading, hint, openSheet } from "./paint-parts.js";

const HOLD_MS = 480; // how long a press counts as "hold"

class Easel {
  constructor(works) {
    this.works = works;
    this.chosen = null; // a Set of ids while they're selecting several, otherwise null
    this.box = el("div", { className: "works" });
    this.bar = el("div", { className: "dock workbar", hidden: true });
    this.render();
    acceptPictures(this.box);
    this.catchUp();
  }

  /** Anything still being saved when the list opened shows up a moment later. */
  async catchUp() {
    try {
      await flush();
      const { works } = await api("paint");
      if (!this.box.isConnected || this.chosen || JSON.stringify(works) === JSON.stringify(this.works)) return;
      this.works = works;
      this.render();
    } catch {
      // the list they have is fine
    }
  }

  render() {
    const drafts = this.works.filter((work) => !work.done);
    const finished = this.works.filter((work) => work.done);
    const group = (title, works) =>
      works.length ? [heading(title), el("div", { className: "grid" }, ...works.map((work) => this.tile(work)))] : [];
    this.box.replaceChildren(
      chipRow(
        el("button", { className: "chip", onclick: () => choosePicture() }, icon("paint"), "Use my own picture"),
        chip("My sizes", () => go("papersizes")),
        this.works.length > 1 ? chip(this.chosen ? "Cancel" : "Select", () => this.select(!this.chosen), { pressed: !!this.chosen }) : null,
      ),
      ...[
        this.works.length ? null : hint("Tap Paint this on any card, or start from a picture of your own."),
        mouse ? hint("You can also paste a picture, or drop one anywhere on this page.") : null,
      ].filter(Boolean),
      ...group("Drafts", drafts),
      ...group("Finished", finished),
      this.bar,
    );
    this.renderBar();
  }

  /* ----- one painting ----- */

  tile(work) {
    const { name } = work.card;
    const button = el("button", { className: "thumb work", "aria-label": `${name}, ${work.done ? "finished" : "draft"}` });
    if (work.photo) {
      button.append(el("img", { src: work.photo, alt: "", loading: "lazy", draggable: false }));
      button.classList.add("photo");
    } else {
      const drawing = drawingOf(work.tile);
      if (drawing) {
        button.append(drawing);
        button.classList.add("drawn");
      } else pic(button, work.card, "low");
    }
    if (this.chosen) button.setAttribute("aria-pressed", this.chosen.has(work.id));

    // Holding a finger on it, or a right-click, opens the same menu as the dots.
    let timer = 0;
    let held = false;
    let start = null;
    const letGo = () => clearTimeout(timer);
    button.onpointerdown = (event) => {
      held = false;
      if (this.chosen || event.button) return;
      start = [event.clientX, event.clientY];
      letGo();
      timer = setTimeout(() => {
        held = true;
        buzz(15);
        this.menu(work);
      }, HOLD_MS);
    };
    button.onpointermove = (event) => {
      if (start && Math.hypot(event.clientX - start[0], event.clientY - start[1]) > 9) letGo();
    };
    button.onpointerup = button.onpointercancel = button.onpointerleave = letGo;
    button.oncontextmenu = (event) => {
      event.preventDefault();
      if (this.chosen || $("ask").open) return;
      letGo();
      held = event.pointerType === "touch";
      this.menu(work);
    };
    button.onclick = () => {
      if (held) held = false;
      else if (this.chosen) this.toggle(work, button);
      else if (work.done && work.photo) showPhoto(work);
      else go("paint/" + enc(work.id));
    };

    const dots = el("button", { className: "dots", "aria-label": "More for " + name, onclick: () => this.menu(work) }, "•••");
    return el(
      "div",
      { className: "workbox" },
      button,
      el("div", { className: "workname" }, el("span", {}, name), this.chosen ? null : dots),
    );
  }

  menu(work) {
    const row = (symbol, title, detail, action, className = "item") =>
      el(
        "button",
        {
          className,
          onclick: () => {
            closeSheet();
            action();
          },
        },
        icon(symbol),
        el("span", { className: "grow" }, el("b", {}, title), detail ? el("span", {}, detail) : null),
      );
    const mark = (done) => ({ mark: { id: work.id, done } });
    openSheet(
      work.card.name,
      list(
        row("paint", "Open", "Carry on with the outline or colours", () => go("paint/" + enc(work.id))),
        work.photo ? row("search", "See the finished photo", "", () => showPhoto(work)) : null,
        work.done
          ? row("back", "Move back to Drafts", "", () => this.send(mark(false), "Back in Drafts"))
          : row("love", "Mark as finished", "", () => this.send(mark(true), "Finished. Nice work!", mark(false))),
        row("all", work.photo ? "Change the photo" : "Add a photo of the real thing", "Shows in Finished", () => this.addPhoto(work)),
        row("copy", "Make a copy", "Try another version and keep this one", () => this.send({ copy: work.id }, "Copy made")),
        row("note", "Rename", "", () => this.rename(work)),
        row("x", "Remove", "You can undo it", () => this.remove([work.id]), "item red"),
      ),
      el(
        "div",
        { className: "acts", style: "margin-top:14px" },
        el("button", { className: "btn", textContent: "Close", onclick: closeSheet }),
      ),
    );
  }

  /** Sends a change and shows the new list. "undo" is the change that would put it back. */
  async send(change, said, undo) {
    try {
      await flush();
      const { works } = await api("paint", change);
      this.works = works;
      this.render();
      if (undo) toast(said, "Undo", () => this.send(undo, "Back again"));
      else toast(said);
    } catch (error) {
      toast(error.say || "That didn't save. Try again.");
    }
  }

  addPhoto(work) {
    choosePicture(work.id, ({ works }) => {
      this.works = works;
      this.render();
      toast("It's in Finished now");
    });
  }

  rename(work) {
    const input = el("input", { type: "text", className: "markernote", value: work.card.name, maxLength: 60, "aria-label": "Name" });
    const done = () => {
      const name = input.value.trim();
      closeSheet();
      if (name && name !== work.card.name) this.send({ mark: { id: work.id, name } }, "Renamed");
    };
    input.onkeydown = (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault(); // or the same press lands on the button behind the pop-up
      done();
    };
    openSheet(
      "Rename",
      input,
      el(
        "div",
        { className: "acts", style: "margin-top:16px" },
        el("button", { className: "btn", textContent: "Cancel", onclick: closeSheet }),
        el("button", { className: "btn main", textContent: "Save", onclick: done }),
      ),
    );
    input.focus();
    input.select();
  }

  remove(ids) {
    ids.forEach(Painting.forget); // or its last save could bring it back
    this.chosen = null;
    this.send({ remove: ids }, ids.length === 1 ? "Painting removed" : `${ids.length} paintings removed`, { undo: ids });
  }

  /* ----- choosing several ----- */

  select(on) {
    this.chosen = on ? new Set() : null;
    this.render();
  }

  toggle(work, button) {
    if (!this.chosen.delete(work.id)) this.chosen.add(work.id);
    button.setAttribute("aria-pressed", this.chosen.has(work.id));
    this.renderBar();
  }

  renderBar() {
    this.bar.hidden = !this.chosen;
    if (!this.chosen) return;
    const { size } = this.chosen;
    this.bar.replaceChildren(
      el("button", { className: "btn", textContent: "Cancel", onclick: () => this.select(false) }),
      el("button", {
        className: "btn danger",
        textContent: size ? "Remove " + size : "Remove",
        disabled: !size,
        onclick: () => this.remove([...this.chosen]),
      }),
    );
  }
}

export const easel = (works) => new Easel(works).box;

/** The small line drawing saved with a painting: "width height|outline path|border path". */
function drawingOf(tile) {
  const [size, outline, border] = (tile || "").split("|");
  const [width, height] = (size || "").split(" ").map(Number);
  if (!width || !height || !(outline || border)) return null;
  const template = document.createElement("template");
  template.innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true"><path class="r"/><path class="a"/></svg>`;
  const svg = template.content.firstChild;
  svg.querySelector(".a").setAttribute("d", outline || "");
  svg.querySelector(".r").setAttribute("d", border || "");
  return svg;
}

const showPhoto = (work) => zoom({ name: work.card.name }, el("div", {}, el("img", { src: work.photo })));

/* ---------- sizes to paint on ---------- */

export async function papersizes() {
  const cameFromDesk = here.startsWith("paint/") && !!current;
  const { sizes } = await api("paint");

  const saveSize = async (size, said) => {
    try {
      const answer = await api("paint", { size });
      if (current) current.sizes = answer.sizes;
      toast(said);
      return answer.sizes;
    } catch (error) {
      toast(error.say || "That didn't save. Try again.");
      return null;
    }
  };

  const field = (label, extra) => el("input", { type: "text", placeholder: label, "aria-label": label, ...extra });
  const name = el("input", { type: "text", placeholder: "Name, like My binder", "aria-label": "Name", maxLength: 40 });
  const width = field("Width", { inputMode: "decimal" });
  const height = field("Height", { inputMode: "decimal" });
  const unit = el(
    "select",
    { "aria-label": "Unit" },
    el("option", { value: 10, textContent: "cm" }),
    el("option", { value: 25.4, textContent: "inches" }),
  );
  const inMm = (input) => parseFloat(input.value.replace(",", ".")) * Number(unit.value);

  const add = async () => {
    if (!(inMm(width) > 0 && inMm(height) > 0)) return toast("Fill in the width and the height");
    const saved = await saveSize({ name: name.value, w: inMm(width), h: inMm(height) }, "Saved");
    if (!saved) return;
    if (!cameFromDesk) return route();
    // They came here to paint on it, so choose it and go straight back.
    current.paintOn(saved.at(-1).id);
    save();
    history.back();
  };
  const remove = async (size) => {
    if (await saveSize({ id: size.id, off: true }, size.name + " removed")) route();
  };

  return () =>
    show(
      "back",
      el("h1", {}, "Sizes to paint on"),
      el("p", {}, "Measure only the part you'll paint, inside any stitching."),
      el(
        "div",
        { className: "plate", style: "margin-top:16px" },
        name,
        el("div", { className: "trio3" }, width, height, unit),
        el("button", { className: "btn main", textContent: "Save this size", onclick: add }),
      ),
      ...sizes.map((size) =>
        el(
          "div",
          { className: "row" },
          el("div", { className: "grow" }, el("b", {}, size.name), el("p", {}, `${cm(size.w)} × ${cm(size.h)} cm`)),
          chip("Remove", () => remove(size)),
        ),
      ),
    );
}
