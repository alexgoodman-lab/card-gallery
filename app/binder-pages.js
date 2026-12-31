/*
 * Binder pages: planning how loved and wanted cards look together, on a page of any size.
 * app.js loads this the first time it's needed. Its small parts are shared with Paint this (paint-parts.js).
 */
import { chip, chipRow, closeSheet, hint, openSheet } from "./paint-parts.js";

const LAYOUTS = [
  [2, 2],
  [3, 3],
  [4, 3],
  [4, 4],
]; // [across, down], the pages binders usually come with
const MOST = { across: 8, down: 6 }; // the server allows the same
const DRAG_FROM = 8; // pixels a finger moves before it counts as a drag

const filled = (page) => page.slots.filter(Boolean).length;
const layoutName = ({ across, down }) => `${across} × ${down}`;
/** How wide a page is next to its height, for a style. Cards are 63 × 88 mm. */
const shapeOf = ({ across, down }) => `--across:${across};--shape:${((across * 63) / (down * 88)).toFixed(3)}`;
const failed = (error) => toast((error && error.say) || "That didn't save. Try again.");

/* ---------- all the pages ---------- */

export async function pages() {
  const saved = await api("plans");
  return () =>
    show(
      "back",
      el("h1", {}, "Binder pages"),
      el("p", {}, "Plan how cards look together before you move the real ones."),
      el(
        "div",
        { className: "acts", style: "margin-top:16px" },
        el("button", { className: "btn main", textContent: "New page", onclick: () => go("page/new") }),
      ),
      el(
        "div",
        { className: "tiles plans" },
        ...saved.pages.map((page) =>
          el(
            "button",
            { className: "tile", onclick: () => go("page/" + page.id) },
            el(
              "span",
              { className: "planbox", "aria-hidden": "true", style: shapeOf(page) },
              el(
                "span",
                { className: "miniplan" },
                ...page.slots.map((c) => (c ? pic(el("span", { className: "thumb" }), c, "low") : el("span", { className: "thumb gap" }))),
              ),
            ),
            el("b", {}, page.name),
            el("span", {}, `${layoutName(page)}, ${plural(filled(page), "card")}`),
          ),
        ),
      ),
    );
}

/* ---------- one page ---------- */

export async function page(id) {
  const [saved, lovedNow] = await Promise.all([api("plans"), api("loved")]);
  const plan = id === "new" ? blankPage(saved.pages) : saved.pages.find((p) => p.id === id);
  if (!plan) return () => show("back", el("h1", {}, "Binder page"), note("That page isn't there any more."));
  const planner = new Planner(plan, { Loved: lovedNow, Wanted: saved.wanted });
  return () => planner.show();
}

/** A new page has the same layout as the last one, because a binder's pages match. */
function blankPage(others) {
  const [across, down] = keep("planLayout") || [3, 3];
  const names = new Set(others.map((page) => page.name));
  let n = others.length + 1;
  while (names.has("Page " + n)) n++;
  return { id: "", name: "Page " + n, across, down, slots: Array(across * down).fill(null) };
}

class Planner {
  constructor(plan, sources) {
    this.plan = plan;
    this.sources = sources;
    this.from = sources.Loved.length || !sources.Wanted.length ? "Loved" : "Wanted";
    this.words = "";
    this.chosen = -1; // the pocket that was tapped
    this.saving = Promise.resolve();
  }

  show() {
    this.title = el("h1", { className: "plantitle" }, this.plan.name);
    this.sheet = el("div", { className: "plan", role: "group", "aria-label": "The page" });
    this.bar = el("div", { className: "planbar" });
    this.tray = el("div", { className: "tray", role: "group", "aria-label": "Cards to use" });
    const tabs = el("div", { className: "segs", role: "tablist", style: "--of:2" });
    const names = Object.keys(this.sources);
    const pick = (i) => {
      this.from = names[i];
      tabs.style.setProperty("--n", i);
      [...tabs.children].forEach((tab, k) => tab.setAttribute("aria-selected", k === i));
      this.drawTray();
    };
    tabs.append(...names.map((name, i) => el("button", { role: "tab", textContent: name, onclick: () => pick(i) })));
    this.search = el("input", {
      type: "search",
      placeholder: "Search",
      enterKeyHint: "search",
      autocomplete: "off",
      spellcheck: false,
      "aria-label": "Search these cards",
      oninput: () => {
        this.words = this.search.value;
        this.drawTray();
      },
      onkeydown: (event) => event.key === "Enter" && this.search.blur(),
    });
    this.field = el("div", { className: "field", style: "position:relative;top:0" }, icon("search"), this.search);
    show(
      "back",
      this.title,
      el(
        "div",
        { className: "planner" },
        el("div", { className: "planside" }, this.sheet, this.bar),
        el("div", { className: "trayside" }, el("div", { className: "sources" }, tabs, this.field), this.tray),
      ),
    );
    this.draw();
    pick(names.indexOf(this.from));
  }

  /* ----- what's on the screen ----- */

  draw() {
    this.sheet.setAttribute("style", shapeOf(this.plan));
    this.sheet.replaceChildren(
      ...this.plan.slots.map((card, i) => {
        const where = `Pocket ${i + 1}, `;
        const pocket = el("button", {
          className: "thumb pocket" + (card ? "" : " gap"),
          "aria-label": where + (card ? card.name : "empty"),
          "aria-pressed": this.chosen === i,
          onclick: () => this.tapPocket(i),
        });
        pocket.dataset.pocket = i;
        if (card) {
          pic(pocket, card, "low");
          delete pocket.dataset.card; // or going to a card would try to grow it from here
          this.draggable(pocket, card, i);
        }
        return pocket;
      }),
    );
    this.drawBar();
    this.markUsed();
  }

  drawBar() {
    const card = this.plan.slots[this.chosen];
    if (card) {
      this.bar.replaceChildren(
        el("b", {}, card.name),
        chipRow(
          chip("Take it out", () => this.takeOut(this.chosen)),
          chip("See the card", () => go("card/" + enc(card.id))),
        ),
      );
      return;
    }
    const count = filled(this.plan);
    const say =
      this.chosen >= 0
        ? "Now tap a card to put it there."
        : count
          ? "Drag a card to move it, or tap it for more."
          : "Tap a card to add it, or drag it into a pocket.";
    this.bar.replaceChildren(
      hint(say),
      chipRow(
        chip("Layout", () => this.chooseLayout()),
        chip("Rename", () => this.rename()),
        count || this.plan.id ? chip("Remove", () => this.remove()) : null,
      ),
    );
  }

  drawTray() {
    const cards = this.sources[this.from];
    this.field.hidden = cards.length < 12;
    const words = this.field.hidden ? "" : this.words;
    const found = matching(cards, words);
    this.tray.replaceChildren(
      ...found.map((card) => {
        const button = pic(el("button", { className: "thumb", "aria-label": card.name, onclick: () => this.tapCard(card) }), card, "low");
        delete button.dataset.card;
        button.dataset.id = card.id;
        this.draggable(button, card, -1);
        return button;
      }),
    );
    if (!found.length) {
      const none = this.from === "Loved" ? "Cards you love show up here." : "Cards you tap Want it on show up here.";
      this.tray.append(hint(cards.length ? "Nothing here matches that." : none));
    }
    this.markUsed();
  }

  /** A tick on every card that's already on the page. */
  markUsed() {
    const used = new Set(this.plan.slots.filter(Boolean).map((card) => card.id));
    for (const button of this.tray.children) button.classList.toggle("used", used.has(button.dataset.id));
  }

  /* ----- tapping ----- */

  tapPocket(i) {
    const { slots } = this.plan;
    if (this.chosen === i) this.chosen = -1;
    else if (this.chosen >= 0 && slots[this.chosen]) return this.move(this.chosen, i);
    else this.chosen = i;
    this.draw();
    this.sheet.children[i].focus({ preventScroll: true });
  }

  tapCard(card) {
    const { slots } = this.plan;
    const to = this.chosen >= 0 ? this.chosen : slots.indexOf(null);
    if (to < 0) return toast("This page is full. Tap a card on it first to swap it.");
    this.put(card, to);
  }

  /* ----- changing the page ----- */

  /** Makes a change, saves it, and offers a way back if something left the page. */
  change(fn, said) {
    const { across, down, slots } = this.plan;
    const before = { across, down, slots: [...slots] };
    fn(slots);
    this.chosen = -1;
    buzz(8);
    this.draw();
    this.save();
    if (said) {
      toast(said, "Undo", () => {
        Object.assign(this.plan, before);
        this.save();
        if (this.sheet.isConnected) this.draw();
      });
    }
  }

  put(card, to) {
    const old = this.plan.slots[to];
    this.change((slots) => (slots[to] = card), old && old.id !== card.id ? old.name + " swapped out" : "");
  }

  move(from, to) {
    this.change((slots) => {
      [slots[from], slots[to]] = [slots[to], slots[from]];
    });
  }

  takeOut(i) {
    this.change((slots) => (slots[i] = null), this.plan.slots[i].name + " taken out");
  }

  /** Cards keep their row and column. Any that would fall off the edge move to the first free pockets. */
  setLayout(across, down) {
    const { plan } = this;
    if (across === plan.across && down === plan.down) return;
    const fresh = Array(across * down).fill(null);
    const homeless = [];
    plan.slots.forEach((card, i) => {
      if (!card) return;
      const column = i % plan.across;
      const row = Math.floor(i / plan.across);
      if (column < across && row < down) fresh[row * across + column] = card;
      else homeless.push(card);
    });
    while (homeless.length && fresh.includes(null)) fresh[fresh.indexOf(null)] = homeless.shift();
    this.change(
      () => Object.assign(plan, { across, down, slots: fresh }),
      homeless.length ? `${plural(homeless.length, "card")} didn't fit` : "",
    );
  }

  chooseLayout() {
    const size = { across: this.plan.across, down: this.plan.down };
    const use = (across, down) => {
      closeSheet();
      this.setLayout(across, down);
    };
    const example = (across, down) =>
      el(
        "button",
        {
          className: "layout",
          "aria-label": `${across} across, ${down} down`,
          "aria-pressed": this.plan.across === across && this.plan.down === down,
          onclick: () => use(across, down),
        },
        el(
          "span",
          { className: "pockets", "aria-hidden": "true", style: `--across:${across}` },
          ...Array.from({ length: across * down }, () => el("i")),
        ),
        el("b", {}, layoutName({ across, down })),
      );
    const stepper = (label, key) => {
      const number = el("b", { role: "status" }, String(size[key]));
      const step = (by, words, sign) =>
        el("button", {
          className: "round",
          "aria-label": words,
          textContent: sign,
          onclick: () => {
            size[key] = Math.min(MOST[key], Math.max(1, size[key] + by));
            number.textContent = size[key];
          },
        });
      return el(
        "div",
        { className: "stepper" },
        el("span", {}, label),
        step(-1, "Fewer " + label.toLowerCase(), "−"),
        number,
        step(1, "More " + label.toLowerCase(), "+"),
      );
    };
    openSheet(
      "Page layout",
      el("div", { className: "layouts" }, ...LAYOUTS.map(([across, down]) => example(across, down))),
      el("h2", {}, "Or your own"),
      stepper("Across", "across"),
      stepper("Down", "down"),
      el(
        "div",
        { className: "acts", style: "margin-top:12px" },
        el("button", { className: "btn", textContent: "Cancel", onclick: closeSheet }),
        el("button", { className: "btn main", textContent: "Use this", onclick: () => use(size.across, size.down) }),
      ),
    );
  }

  /** One at a time and in order, so the last change always wins. A new page gets its id from its first save. */
  save() {
    this.saving = this.saving.then(async () => {
      const { plan } = this;
      try {
        const { id, name, across, down } = plan;
        const slots = plan.slots.map((card) => (card ? card.id : ""));
        keep("planLayout", [across, down]);
        const answer = await api("plans", { page: { id, name, across, down, slots } });
        if (!plan.id) {
          plan.id = answer.id;
          if (here === "page/new") {
            here = "page/" + plan.id;
            history.replaceState(history.state, "", "#" + here);
          }
        }
      } catch (error) {
        failed(error);
      }
    });
    return this.saving;
  }

  rename() {
    const input = el("input", { type: "text", className: "markernote", value: this.plan.name, maxLength: 40, "aria-label": "Page name" });
    const done = () => {
      const name = input.value.trim();
      closeSheet();
      if (!name || name === this.plan.name) return;
      this.plan.name = this.title.textContent = document.querySelector(".head b").textContent = name;
      this.save();
    };
    input.onkeydown = (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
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

  async remove() {
    await this.saving;
    const { id, name } = this.plan;
    try {
      if (id) await api("plans", { remove: id });
    } catch (error) {
      return failed(error);
    }
    goBack();
    toast(name + " removed", "Undo", async () => {
      try {
        await api("plans", { undo: id });
        if (here === "pages") route();
      } catch (error) {
        failed(error);
      }
    });
  }

  /* ----- dragging ----- */

  /** Lets a card be dragged, from the tray (from is -1) or from its pocket. A tap still counts as a tap. */
  draggable(button, card, from) {
    let start = null;
    let ghost = null;
    let over = null;
    const pocketAt = (x, y) => document.elementsFromPoint(x, y).find((node) => node.dataset && node.dataset.pocket);
    const stop = () => {
      if (ghost) ghost.remove();
      if (over) over.classList.remove("over");
      button.classList.remove("lifted");
      start = ghost = over = null;
    };
    button.onpointerdown = (event) => {
      if (!event.button && event.isPrimary) start = [event.clientX, event.clientY];
    };
    button.onpointermove = (event) => {
      if (!start) return;
      const { clientX: x, clientY: y } = event;
      if (!ghost) {
        if (Math.hypot(x - start[0], y - start[1]) < DRAG_FROM) return;
        button.setPointerCapture(event.pointerId);
        ghost = button.cloneNode(true);
        ghost.className = "thumb ghost";
        ghost.setAttribute("aria-hidden", "true");
        delete ghost.dataset.pocket;
        document.body.append(ghost);
        button.classList.add("lifted");
        buzz(8);
      }
      ghost.style.translate = `${x}px ${y}px`;
      const now = pocketAt(x, y);
      if (now === over) return;
      if (over) over.classList.remove("over");
      if (now) now.classList.add("over");
      over = now;
    };
    button.onpointercancel = stop;
    button.onpointerup = (event) => {
      if (!ghost) return stop();
      const target = pocketAt(event.clientX, event.clientY);
      const inTray = event.clientY > 0 && this.tray.contains(document.elementFromPoint(event.clientX, event.clientY));
      stop();
      const notATap = (click) => click.stopPropagation();
      addEventListener("click", notATap, true);
      setTimeout(() => removeEventListener("click", notATap, true), 50);
      if (target) {
        const to = Number(target.dataset.pocket);
        if (from < 0) this.put(card, to);
        else if (from !== to) this.move(from, to);
      } else if (from >= 0 && inTray) this.takeOut(from);
    };
  }
}
