"use strict";
/*
 * Card Gallery: every page except painting, which is in the paint-*.js files.
 *
 * How it fits together
 *   route()    runs whenever the part of the address after # changes, like #card/base1-4
 *   pages      one function for each page. It fetches what it needs and returns a function that draws it
 *   show()     puts a page on screen with the bar at the top
 *   el()       makes an element:  el("button", {className: "btn", onclick: fn}, "Words or more elements")
 *   api()      asks the server (server.py) for something, or sends it a change
 *   toast()    the short message at the bottom, with an optional button like Undo
 *   keep()     remembers something small on this device
 */
const $ = (id) => document.getElementById(id),
  main = $("main"),
  setsTab = { hidden: true },
  full = $("full"),
  TYPES = ["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Dragon", "Colorless"];
let loved = [],
  wanted = [],
  turn = 0,
  timer,
  admin = false;
try {
  admin = localStorage.admin === "1";
} catch {}
function el(tag, props, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k in n && k !== "style") n[k] = v;
    else n.setAttribute(k, v);
  }
  n.append(...kids.filter((k) => k != null && k !== false));
  return n;
}
async function api(path, body, type) {
  const r = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": type || "application/json" },
          body: type || body instanceof Blob ? body : JSON.stringify(body),
        },
  );
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(Error(j.error), { code: r.status, say: r.status === 400 || r.status === 413 ? j.error : "" });
  return j;
}
const enc = encodeURIComponent,
  go = (h) => {
    location.hash = h;
  },
  plural = (n, w) => n.toLocaleString() + " " + w + (n === 1 ? "" : "s");
/* The whole app keeps the colour of the last card on screen. */
const tint = (t) => {
  if (t) {
    document.documentElement.dataset.type = t;
    keep("tint", t);
  }
};
const calm = matchMedia("(prefers-reduced-motion:reduce)"),
  buzz = (p) => {
    try {
      navigator.vibrate && !calm.matches && navigator.vibrate(p);
    } catch {}
  };
const keep = (k, v) => {
  try {
    if (v === undefined) return JSON.parse(localStorage.getItem(k));
    localStorage.setItem(k, JSON.stringify(v));
  } catch {
    return null;
  }
};
if (!keep("tint") && !keep("updateSeen")) keep("updateSeen", "new"); // nothing here is old to someone brand new
{
  const t = keep("tint");
  if (TYPES.includes(t)) document.documentElement.dataset.type = t;
}
let toastTimer;
function toast(text, label, fn) {
  const t = $("toast");
  clearTimeout(toastTimer);
  t.replaceChildren(el("span", {}, text));
  if (label)
    t.append(
      el("button", {
        textContent: label,
        onclick: () => {
          t.classList.remove("on");
          fn();
        },
      }),
    );
  t.classList.add("on");
  toastTimer = setTimeout(() => t.classList.remove("on"), label ? 5000 : 2600);
}
/* A few sparks from the middle of something. */
function sparks(box, n) {
  if (calm.matches) return;
  const s = el("div", { className: "sparks", "aria-hidden": "true" });
  for (let k = 0; k < n; k++) {
    const a = (k / n) * 6.283 + Math.random() * 0.4,
      r = 52 + Math.random() * 26;
    s.append(
      el("i", {
        style: `--x:${Math.cos(a) * r}cqw;--y:${Math.sin(a) * r}cqw;--d:${(Math.random() * 0.15).toFixed(2)}s;--s:${(6 + Math.random() * 9).toFixed(0)}px`,
      }),
    );
  }
  box.append(s);
  setTimeout(() => s.remove(), 1300);
}
const src = (c, size) => {
  const p = c.image.split("|");
  return p.length === 2 ? p[size === "low" ? 0 : 1] : c.image + "/" + size + ".webp";
};
const SVG = {
  love: '<path d="M12 20S4 15 4 9a4.2 4.2 0 0 1 8-2 4.2 4.2 0 0 1 8 2c0 6-8 11-8 11Z"/>',
  similar:
    '<rect x="3" y="7" width="10" height="13.500" rx="1.800"/><path d="M8 4.500 17.500 3a1.800 1.800 0 0 1 2 1.500l1.600 10a1.800 1.800 0 0 1-1.500 2L17 17"/><circle cx="8" cy="13.700" r="1.600"/>',
  next: '<path d="M5 12h13M12.500 6l6 6-6 6"/>',
  join: '<rect x="3" y="5" width="9" height="14" rx="1.500"/><rect x="12" y="5" width="9" height="14" rx="1.500"/><path d="M3 15c4-5 6-5 9-2s5 1 9-3"/>',
  paint:
    '<path d="M12 3a9 9 0 1 0 0 18c2 0 2-1.500 1.500-2.500-.800-1.500.300-3 2-3H18a3 3 0 0 0 3-3C21 7 17 3 12 3Z"/><circle cx="8" cy="10" r="1"/><circle cx="12.500" cy="7.500" r="1"/><circle cx="16.500" cy="10" r="1"/>',
  all: '<rect x="4" y="3" width="7" height="8" rx="1.500"/><rect x="13" y="3" width="7" height="8" rx="1.500"/><rect x="4" y="13" width="7" height="8" rx="1.500"/><rect x="13" y="13" width="7" height="8" rx="1.500"/>',
};
SVG.back = '<path d="M14.500 5 7.500 12l7 7"/>';
SVG.want = '<path d="M7.500 4h9A1.500 1.500 0 0 1 18 5.500V20l-6-4.500L6 20V5.500A1.500 1.500 0 0 1 7.500 4Z"/>';
SVG.go = '<path d="m9.500 6 6 6-6 6"/>';
SVG.new = '<path d="M12 3.500 13.900 9l5.600 2-5.600 2L12 18.500 10.100 13l-5.600-2 5.600-2ZM19 16.500v4M17 18.500h4"/>';
SVG.frame =
  '<path d="M6.500 6 17 3.500l2.500 15L4 17Z"/><circle cx="6.500" cy="6" r="1.400"/><circle cx="17" cy="3.500" r="1.400"/><circle cx="19.500" cy="18.500" r="1.400"/><circle cx="4" cy="17" r="1.400"/>';
SVG.plan = '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9.300 3v18M14.700 3v18M4 9h16M4 15h16"/>';
SVG.search = '<circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.500 15.500 21 21"/>';
SVG.x = '<path d="m7 7 10 10M17 7 7 17"/>';
SVG.gear = '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.200"/><circle cx="9" cy="17" r="2.200"/>';
SVG.down = '<path d="M12 4v11M7.500 11l4.500 4.500 4.500-4.500M5 20h14"/>';
SVG.undo = '<path d="M8.500 5 4 9.500 8.500 14M4 9.500h10a5 5 0 0 1 0 10h-3.500"/>';
SVG.redo = '<path d="M15.500 5 20 9.500 15.500 14M20 9.500H10a5 5 0 0 0 0 10h3.500"/>';
SVG.bulb = '<path d="M9 18h6M10 21h4M8.500 14.500a6 6 0 1 1 7 0c-.600.500-1 1.200-1 2h-5c0-.800-.400-1.500-1-2Z"/>';
SVG.set = '<path d="M5.500 3h13v18h-13zM5.500 7h13"/>';
SVG.note = '<path d="M4 20h4L19 9l-4-4L4 16zM13 7l4 4"/>';
SVG.copy =
  '<rect x="8.500" y="8.500" width="11" height="12" rx="2"/><path d="M15.500 5.500v-.500a1.500 1.500 0 0 0-1.500-1.500H6A1.500 1.500 0 0 0 4.500 5v9A1.500 1.500 0 0 0 6 15.500"/>';
SVG.mix =
  '<path d="M4 7h3.500L16 17h4M4 17h3.500l2.500-3M13.500 10 16 7h4M17.500 4.500 20 7l-2.500 2.500M17.500 14.500 20 17l-2.500 2.500"/>';
SVG.wall =
  '<rect x="4" y="4" width="4.200" height="6.500" rx="1"/><rect x="9.900" y="4" width="4.200" height="6.500" rx="1"/><rect x="15.800" y="4" width="4.200" height="6.500" rx="1"/><rect x="4" y="13.500" width="4.200" height="6.500" rx="1"/><rect x="9.900" y="13.500" width="4.200" height="6.500" rx="1"/><rect x="15.800" y="13.500" width="4.200" height="6.500" rx="1"/>';
SVG.bell = '<path d="M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 1.500h-15zM10 21h4"/>';
SVG.globe = '<circle cx="12" cy="12" r="8.500"/><path d="M3.500 12h17M12 3.500c5 5 5 12 0 17M12 3.500c-5 5-5 12 0 17"/>';
const icon = (n) => {
  const t = document.createElement("template");
  t.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + SVG[n] + "</svg>";
  return t.content.firstChild;
};
/* If a picture is missing or its link is dead, try the two backup sources before giving up. */
function pic(box, c, size) {
  box.dataset.name = c.name + (c.code || c.number ? " " + (c.code || "#" + c.number) : "");
  const alt = (n) => "/alt/" + n + "/",
    tries = [c.image && src(c, size), alt(0) + size + "/" + enc(c.id), alt(1) + size + "/" + enc(c.id), alt(0) + "low/" + enc(c.id)].filter(
      Boolean,
    );
  const i = el("img", { alt: c.name, loading: size === "low" ? "lazy" : "eager", draggable: false, className: "wait" });
  i.onload = () => i.classList.remove("wait");
  i.onerror = () => {
    if (tries.length) i.src = tries.shift();
    else {
      i.remove();
      box.classList.add("no");
    }
  };
  i.src = tries.shift();
  if (i.complete && i.naturalWidth) i.classList.remove("wait");
  box.dataset.card = c.id;
  box.append(i);
  return box;
}
/* Long lists are drawn a screenful at a time, so 1,700 cards by one artist still scroll smoothly. */
const spots = {},
  shown = {};
let here = ""; // the page on screen, without the #
function grid(cs, o = {}) {
  const box = el("div", { className: "grid" + (o.small ? " small" : "") }),
    wrap = el("div", {}, box),
    key = here + (o.key || "");
  let n = 0;
  const one = (c) => {
    const b = pic(
      el("button", {
        className: "thumb" + (o.track && !c.have ? " miss" : ""),
        "aria-label": c.name + (c.number ? " " + c.number : "") + (c.have ? ", collected" : o.track ? ", missing" : ""),
        onclick: () => go("card/" + enc(c.id)),
      }),
      c,
      "low",
    );
    if (c.have && !o.track) b.append(el("i", { "aria-hidden": "true" }, "✓"));
    if (o.track && c.have > 1) b.append(el("i", {}, "×" + c.have));
    if (o.fresh && c.new) b.append(el("i", {}, "New"));
    return b;
  };
  const more = (k) => {
    box.append(...cs.slice(n, n + k).map(one));
    n += k;
    shown[key] = Math.max(shown[key] || 0, n);
    if (n >= cs.length) end.remove();
  };
  const end = el("div", { style: "height:1px" });
  wrap.append(end);
  more(Math.max(60, shown[key] || 0));
  if (n < cs.length) {
    const w = new IntersectionObserver(
      (e) => {
        if (e[0].isIntersecting) {
          more(60);
          if (n >= cs.length) w.disconnect();
          else {
            w.unobserve(end);
            w.observe(end);
          }
        }
      },
      { rootMargin: "1200px" },
    );
    w.observe(end);
  }
  return wrap;
}
const chips = (ns) =>
  el(
    "div",
    { className: "chips" },
    ...ns.map((n) => el("button", { className: "chip", textContent: n, onclick: () => go("artist/" + enc(n)) })),
  );
const goBack = () => (depth > 0 ? history.back() : location.replace("#" + home));
const back = () => "back";
function note(text, label, fn) {
  return el(
    "div",
    { className: "note" },
    el("p", {}, text),
    label ? el("button", { className: "btn main", textContent: label, onclick: fn }) : null,
  );
}
/* Every page gets the same top bar: Back when there is somewhere to go back to, and the title once the big one scrolls away. */
let eye;
function show(...k) {
  k = k.filter((x) => x != null && x !== false);
  const deep = k[0] === "back";
  if (deep) k.shift();
  main.className = "page" + (deep ? "" : " root");
  const h = k.find((x) => x.tagName === "H1") || k.map((x) => x.querySelector && x.querySelector("h1")).find(Boolean),
    head = el(
      "header",
      { className: "head" },
      deep ? el("button", { className: "round", "aria-label": "Back", onclick: goBack }, icon("back")) : null,
      el("b", { "aria-hidden": "true" }, h ? h.textContent : ""),
      deep ? null : el("button", { className: "round gear", "aria-label": "Options", onclick: () => go("options") }, icon("gear")),
    );
  main.replaceChildren(head, ...k);
  if (eye) eye.disconnect();
  if (h) {
    eye = new IntersectionObserver((e) => head.classList.toggle("stuck", !e[0].isIntersecting && e[0].boundingClientRect.top < 80), {
      rootMargin: (deep ? "-56px" : "0px") + " 0px 0px",
    });
    eye.observe(h);
  }
}
/* Shown only if a page takes a moment, in the shape of what is coming. */
function skeleton(page) {
  const one = () => el("div", { className: "thumb bone" });
  if (["discover", "card"].includes(page)) {
    main.className = "";
    main.replaceChildren(
      el(
        "div",
        { className: "piece", "aria-label": "Loading" },
        el("div", { className: "deck" }, el("div", { className: "frame bone" })),
        el("div", { className: "info" }, el("div", { className: "line bone" }), el("div", { className: "line short bone" })),
      ),
    );
    return;
  }
  show(
    HOME[page] === page ? null : "back",
    el("div", { className: "line big bone", "aria-label": "Loading" }),
    el("div", { className: "line short bone" }),
    el("div", { className: "grid" }, ...Array.from({ length: 6 }, one)),
  );
}
const bar = (s) => {
  const i = el("i");
  i.style.width = Math.min(100, Math.max(s.have ? 2 : 0, Math.round((100 * s.have) / Math.max(1, s.of)))) + "%";
  return el("div", { className: "bar" }, i);
};
const count = (s) => s.have.toLocaleString() + " of " + s.of.toLocaleString() + (s.extra ? " + " + plural(s.extra, "extra") : "");
const list = (...rows) => el("div", { className: "list" }, ...rows.filter(Boolean));
const setRow = (s, h) =>
  el(
    "button",
    { className: "item" + (s.have >= s.of ? " full" : ""), onclick: () => go(h + enc(s.id)) },
    "logo" in s
      ? el(
          "span",
          { className: "crest" },
          s.cover
            ? el("img", { src: s.cover, alt: "", loading: "lazy" })
            : s.logo
              ? el("img", {
                  src: s.logo + ".webp",
                  alt: "",
                  loading: "lazy",
                  onerror() {
                    this.replaceWith(icon("set"));
                  },
                })
              : icon("set"),
        )
      : null,
    el("span", { className: "grow" }, el("b", {}, s.name), bar(s)),
    el("span", { className: "num" }, s.have >= s.of ? "Complete" : count(s)),
  );
/* ---- full screen: drag to tilt the card in the light, pinch or double-tap to look closer, tap to close ---- */
let zoomed = 0;
function zoom(c, from) {
  const now = from && from.querySelector("img");
  if (!now) return;
  const card = el(
      "div",
      { className: "held" },
      el("img", { src: now.currentSrc || now.src, alt: c.name, draggable: false }),
      el("i", { className: "glare" }),
    ),
    stage = el(
      "div",
      { className: "stage" },
      card,
      el("p", {}, mouse ? "Drag to tilt, double-click to zoom, click to close" : "Drag to tilt, pinch to zoom, tap to close"),
    ),
    on = new Map();
  let s = 1,
    x = 0,
    y = 0,
    far = 0,
    start = null,
    last = 0,
    shut;
  const draw = (rx = 0, ry = 0) => {
    card.style.transform = `translate(${x}px,${y}px) scale(${s}) rotateX(${rx}deg) rotateY(${ry}deg)`;
    card.style.setProperty("--g", ry * 3 + 50 + "%");
    card.style.setProperty("--o", Math.min(1, (Math.abs(rx) + Math.abs(ry)) / 16));
  };
  const span = () => {
    const [a, b] = [...on.values()];
    return { d: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  };
  stage.onpointerdown = (e) => {
    on.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try {
      stage.setPointerCapture(e.pointerId);
    } catch {}
    card.classList.add("live");
    if (on.size === 1) {
      far = 0;
      start = { x: e.clientX, y: e.clientY, ox: x, oy: y };
    } else if (on.size === 2) start = { ...span(), s, ox: x, oy: y };
  };
  stage.onpointermove = (e) => {
    if (!on.has(e.pointerId) || !start) return;
    on.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (on.size === 2 && start.d) {
      const p = span();
      s = Math.max(1, Math.min(5, (start.s * p.d) / start.d));
      x = start.ox + p.x - start.x;
      y = start.oy + p.y - start.y;
      far = 99;
      return draw();
    }
    if (start.d) return;
    const dx = e.clientX - start.x,
      dy = e.clientY - start.y;
    far = Math.max(far, Math.hypot(dx, dy));
    if (s > 1) {
      x = start.ox + dx;
      y = start.oy + dy;
      draw();
    } else draw(Math.max(-22, Math.min(22, -dy / 7)), Math.max(-26, Math.min(26, dx / 7)));
  };
  stage.onpointerup = stage.onpointercancel = (e) => {
    if (!on.delete(e.pointerId)) return;
    if (on.size) return;
    start = null;
    card.classList.remove("live");
    if (s < 1.08) {
      s = 1;
      x = y = 0;
    }
    draw();
    if (e.type !== "pointerup" || far > 9 || Date.now() - zoomed < 350) return;
    if (e.timeStamp - last < 300) {
      clearTimeout(shut);
      last = 0;
      s = s > 1 ? 1 : 2.4;
      x = y = 0;
      return draw();
    }
    last = e.timeStamp;
    shut = setTimeout(() => full.close(), s > 1 ? 320 : 260);
  };
  full.replaceChildren(stage);
  full.showModal();
  zoomed = Date.now();
}

/* ---- the slim row under a card ---- */
function info(c, o = {}) {
  tint(c.type);
  const isOn = () => loved.some((x) => x.id === c.id);
  const lab = el("span"),
    love = el("button", { className: "ic love" }, icon("love"), lab),
    paint = (on) => {
      love.setAttribute("aria-pressed", on);
      lab.textContent = on ? "Loved" : "Love";
    };
  paint(isOn());
  love.onclick = async () => {
    const on = !isOn();
    paint(on);
    buzz(on ? 14 : 6);
    if (on) {
      love.classList.remove("burst");
      void love.offsetWidth;
      love.classList.add("burst");
    }
    love.disabled = true;
    try {
      loved = await api("loved", { id: c.id, on });
      if (!on)
        toast(c.name + " removed from Loved", "Undo", async () => {
          try {
            loved = await api("loved", { id: c.id, on: true });
            paint(true);
          } catch {
            toast("That didn't save. Try again.");
          }
        });
    } catch {
      paint(!on);
      toast("That didn't save. Check your connection and try again.");
    }
    love.disabled = false;
  };
  return el(
    "div",
    { className: "info" },
    c.note ? el("div", { className: "letter" }, "“" + c.note + "”") : null,
    el(
      "div",
      { className: "top" },
      el(
        "div",
        { className: "names" },
        el("h1", { className: c.name.length > 13 ? "long" : "" }, c.name),
        c.artist
          ? el(
              "button",
              { "aria-label": "Art by " + c.artist + ", see their profile", onclick: () => go("artist/" + enc(c.artist)) },
              el("span", {}, "Art by " + c.artist),
              icon("go"),
            )
          : null,
      ),
      love,
      el("button", { className: "ic", onclick: () => go("similar/" + enc(c.id)) }, icon("similar"), "Similar"),
      o.next ? el("button", { className: "ic", onclick: o.next }, icon("next"), "Next") : null,
    ),
    number(c, o.wall),
    el(
      "div",
      { className: "chips paintrow" },
      c.image ? el("button", { className: "chip", onclick: () => go("paint/" + enc(c.id)) }, icon("paint"), "Paint this") : null,
      wantChip(c),
    ),
    el(
      "div",
      { className: "facts-line" },
      ...[
        o.line || c.why,
        c.printed && c.printed + (c.native && c.native !== c.name ? ", " + c.native : ""),
        c.rarity && c.rarity !== "None" && c.rarity,
        c.have && "In your real collection" + (c.have > 1 ? " ×" + c.have : ""),
      ]
        .filter(Boolean)
        .map((t, i) => el("span", { className: !i && (o.line || c.why) ? "why" : "" }, t)),
    ),
    admin ? gift(c) : null,
  );
}
/* For a card to look for, kept apart from the ones that are simply loved. */
function wantChip(c) {
  const isOn = () => wanted.some((x) => x.id === c.id);
  const label = el("span"),
    b = el("button", { className: "chip want" }, icon("want"), label);
  const paint = (on) => {
    b.setAttribute("aria-pressed", on);
    label.textContent = on ? "Wanted" : "Want it";
  };
  const set = async (on) => {
    paint(on);
    b.disabled = true;
    try {
      wanted = (await api("plans", { want: { id: c.id, on } })).wanted;
      if (!on) toast(c.name + " is off your Wanted list", "Undo", () => set(true));
      else if (!keep("wantTold")) {
        keep("wantTold", 1);
        toast("Your Wanted list is in Loved");
      }
    } catch {
      paint(!on);
      toast("That didn't save. Check your connection and try again.");
    }
    b.disabled = false;
  };
  paint(isOn());
  b.onclick = () => {
    buzz(isOn() ? 6 : 14);
    set(!isOn());
  };
  return b;
}
/* The number as Collectr and TCGplayer show it. Tapping copies "Latios 203/191", ready to paste there. */
function number(c, wallToo) {
  const code = c.code || c.number || "No number";
  return el(
    "div",
    { className: "code" },
    el(
      "button",
      {
        "aria-label": "Copy " + c.name + " " + code,
        onclick: () => {
          const t = c.name + " " + code;
          buzz(8);
          toast(copy(t) ? "Copied “" + t + "”" : "Couldn't copy. The number is " + code);
        },
      },
      el("b", {}, code),
      icon("copy"),
    ),
    c.setId
      ? el("button", { className: "inset", onclick: () => go("set/" + enc(c.setId)) }, el("span", {}, c.set), icon("go"))
      : el("span", {}, c.set),
    wallToo
      ? el(
          "button",
          {
            className: "many",
            "aria-label": "See lots of cards at once",
            onclick: () => {
              tip("wall");
              go("wall");
            },
          },
          icon("wall"),
        )
      : null,
  );
}
function copy(t) {
  const a = el("textarea", { value: t, readOnly: true, style: "position:fixed;top:0;opacity:0;font-size:16px" });
  document.body.append(a);
  a.select();
  a.setSelectionRange(0, t.length);
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {}
  a.remove();
  return ok;
}
function gift(c) {
  const box = el("div"),
    b = el("button", {
      className: "quiet",
      textContent: "Pick this one as a surprise",
      onclick: () => {
        const t = el("textarea", { rows: 2, maxLength: 300, placeholder: "Add a note (optional)", "aria-label": "Note to go with it" }),
          s = el("button", { className: "btn main", textContent: "Save the surprise" });
        s.onclick = async () => {
          s.disabled = true;
          try {
            await api("gift", { id: c.id, note: t.value.trim() });
            box.replaceChildren(el("p", { className: "meta why" }, "Saved. It comes up first, next time the gallery is opened."));
          } catch {
            s.disabled = false;
            s.textContent = "Didn't save, try again";
          }
        };
        box.replaceChildren(t, el("div", { className: "acts", style: "margin-top:10px" }, s));
        t.focus();
      },
    });
  box.append(
    b,
    el("button", {
      className: "quiet",
      textContent: "Never show this card in Discover",
      onclick() {
        this.disabled = true;
        api("admin", { hide: { id: c.id, name: c.name, image: c.image, code: c.code || c.number, on: true } })
          .then(() => {
            this.textContent = "Hidden from Discover and Browse";
          })
          .catch(() => {
            this.disabled = false;
            toast("That didn't save. Try again.");
          });
      },
    }),
  );
  return box;
}

/* ---- a pile of cards: swipe right for the next, left to put the last one back ---- */
function deck(o) {
  const box = el("div", {
    className: "deck deal",
    tabIndex: 0,
    role: "group",
    "aria-label": "Cards. Right arrow for the next card, left arrow for the previous one.",
  });
  const at = () => o.list[o.i],
    W = () => box.clientWidth || 300;
  let top,
    under,
    prevL,
    d = null,
    gone = false;
  const put = (n, x, r, s) => {
    n.style.transform = `translate3d(${x}px,${Math.abs(x) * 0.04}px,0) rotate(${r}deg) scale(${s})`;
  };
  const layer = (c) => {
    const f = el("div", { className: "frame" });
    if (!c) {
      f.classList.add("back");
      return f;
    }
    pic(f, c, "high");
    if (o.badge && c.new) f.append(el("span", { className: "badge" }, "New"));
    if (o.badge) f.append(el("span", { className: "badge n" }, o.list.indexOf(c) + 1 + " / " + o.list.length));
    if ("note" in c) f.append(el("span", { className: "badge" }, "♥ Picked for you"));
    if (o.hide && o.hide(c)) f.append(el("div", { className: "cover" }, icon("love")));
    return f;
  };
  const covered = () => top.querySelector(".cover");
  /* The last card in a good pack arrives face down. */
  function flipOver() {
    const v = covered();
    if (!v || v.dataset.busy) return;
    v.dataset.busy = 1;
    at().shown = true;
    top.classList.add("turn");
    buzz([12, 60, 30]);
    setTimeout(
      () => {
        v.remove();
        top.classList.remove("turn");
        tell();
      },
      calm.matches ? 0 : 210,
    );
  }
  const hasNext = () => o.i + 1 < o.list.length;
  function lay() {
    under = null;
    if (hasNext() || o.more) {
      under = layer(o.list[o.i + 1]);
      put(under, 0, 0, 0.95);
      box.prepend(under);
    }
  }
  function tell() {
    box.classList.remove("hit");
    top.classList.remove("shine");
    void box.offsetWidth;
    top.classList.add("shine");
    if (covered()) {
      box.classList.add("hit");
      o.show(null, o.i);
      return;
    }
    if (o.badge && at().tier >= 3) {
      box.classList.add("hit");
      if (!at().lit) {
        at().lit = true;
        sparks(box, at().tier >= 4 ? 22 : 12);
        buzz([20, 40, 50]);
      }
    }
    o.show(at(), o.i);
    for (const c of o.list.slice(o.i + 1, o.i + 4)) if (c.image) new Image().src = src(c, "high");
    if (o.more && o.list.length - o.i < 4)
      o.more()
        .then(() => {
          if (!gone && under && under.classList.contains("back") && hasNext()) {
            const u = layer(o.list[o.i + 1]);
            u.style.transform = under.style.transform;
            under.replaceWith(u);
            under = u;
          }
        })
        .catch(() => {});
  }
  function next() {
    if (covered()) {
      put(top, 0, 0, 1);
      flipOver();
      return;
    }
    buzz(5);
    if (o.moved) o.moved("next");
    if (!hasNext()) {
      if (o.end && !gone) {
        gone = true;
        const g = top;
        put(g, innerWidth * 1.15, 16, 1);
        setTimeout(o.end, 240);
      } else put(top, 0, 0, 1);
      return;
    }
    const g = top;
    g.style.zIndex = 3;
    g.style.pointerEvents = "none";
    put(g, innerWidth * 1.15, 16, 1);
    setTimeout(() => g.remove(), 360);
    o.i++;
    top = under;
    put(top, 0, 0, 1);
    lay();
    tell();
  }
  function prev() {
    if (!o.i) {
      put(top, 0, 0, 1);
      return;
    }
    if (o.moved) o.moved("prev");
    const p = prevL || place();
    prevL = null;
    void p.offsetWidth;
    if (under) under.remove();
    under = top;
    put(under, 0, 0, 0.95);
    top = p;
    o.i--;
    requestAnimationFrame(() => put(p, 0, 0, 1));
    tell();
  }
  const place = () => {
    const p = layer(o.list[o.i - 1]);
    put(p, W() * 1.25, 14, 1);
    box.append(p);
    return p;
  };
  box.onpointerdown = (e) => {
    if (e.button || d || gone) return;
    d = { x: e.clientX, y: e.clientY, id: e.pointerId, lx: e.clientX, lt: e.timeStamp, v: 0 };
  };
  box.onpointermove = (e) => {
    if (!d || e.pointerId !== d.id) return;
    const dx = e.clientX - d.x,
      dy = e.clientY - d.y;
    if (!d.on) {
      if (Math.abs(dx) > 7 && Math.abs(dx) > Math.abs(dy)) {
        d.on = true;
        box.classList.remove("deal");
        box.classList.add("drag");
        try {
          box.setPointerCapture(e.pointerId);
        } catch {}
      } else {
        if (Math.abs(dy) > 12) d = null;
        return;
      }
    }
    const dt = e.timeStamp - d.lt;
    if (dt > 0) {
      d.v = (0.6 * (e.clientX - d.lx)) / dt + 0.4 * d.v;
      d.lx = e.clientX;
      d.lt = e.timeStamp;
    }
    const w = W(),
      p = Math.min(1, Math.abs(dx) / w);
    if (dx >= 0) {
      if (prevL) {
        prevL.remove();
        prevL = null;
      }
      const free = hasNext() || o.end;
      put(top, free ? dx : dx * 0.25, free ? dx * 0.035 : 0, 1);
      if (under) put(under, 0, 0, 0.95 + 0.05 * p);
    } else if (o.i) {
      if (!prevL) prevL = place();
      put(prevL, w * 1.25 * (1 - Math.min(1, (-dx * 1.35) / w)), 14 * (1 - p), 1);
      put(top, 0, 0, 1 - 0.05 * p);
    } else put(top, dx * 0.25, 0, 1);
  };
  const up = (e) => {
    if (!d || e.pointerId !== d.id) return;
    const g = d,
      dx = e.clientX - g.x;
    d = null;
    box.classList.remove("drag");
    if (!g.on) {
      if (e.type === "pointerup" && !gone) {
        if (covered()) flipOver();
        else {
          zoom(at(), top);
          if (o.moved) o.moved("tap");
        }
      }
      return;
    }
    const w = W(),
      fast = e.timeStamp - g.lt < 80 ? g.v : 0,
      ok = e.type === "pointerup";
    if (ok && (dx > w * 0.24 || (dx > 20 && fast > 0.45))) return next();
    if (ok && (dx < -w * 0.24 || (dx < -20 && fast < -0.45))) return prev();
    put(top, 0, 0, 1);
    if (under) put(under, 0, 0, 0.95);
    if (prevL) {
      const p = prevL;
      prevL = null;
      put(p, w * 1.25, 14, 1);
      setTimeout(() => p.remove(), 320);
    }
  };
  box.onpointerup = box.onpointercancel = up;
  box.onkeydown = (e) => {
    if (e.key === "ArrowRight") {
      box.classList.remove("deal");
      next();
      e.preventDefault();
    } else if (e.key === "ArrowLeft") {
      box.classList.remove("deal");
      prev();
      e.preventDefault();
    } else if (e.key === "Enter") {
      if (covered()) flipOver();
      else zoom(at(), top);
    }
  };
  top = layer(at());
  box.append(top);
  lay();
  box.next = () => {
    box.classList.remove("deal");
    next();
  };
  box.start = tell;
  return box;
}

/* ---- Discover ---- */
let disc = null,
  getting = null;
const abroad = () => keep("abroad") !== false;
const more = () =>
  getting ||
  (getting = (async () => {
    try {
      for (let k = 0; k < 3; k++) disc.list.push(await api("next", { admin, abroad: abroad() }));
    } finally {
      getting = null;
    }
  })());
const mouse = matchMedia("(hover:hover) and (pointer:fine)").matches,
  TIPS = mouse
    ? [
        ["next", "Drag right, or press →, for the next card"],
        ["prev", "Press ← to bring the last one back"],
        ["tap", "Click a card to see it full screen"],
        ["wall", "Click the little squares to see lots at once"],
      ]
    : [
        ["next", "Swipe right for the next card"],
        ["prev", "Swipe left to bring the last one back"],
        ["tap", "Tap a card to see it full screen"],
        ["wall", "Tap the little squares to see lots at once"],
      ];
function tip(did) {
  const seen = keep("tips") || [];
  if (did && !seen.includes(did)) {
    seen.push(did);
    keep("tips", seen);
  }
  const t = TIPS.find(([k]) => !seen.includes(k));
  return t ? t[1] : "";
}
async function discover() {
  if (!disc) disc = { list: [await api("next", { first: true, admin, abroad: abroad() })], i: 0 };
  const mine = disc;
  return () => {
    main.className = "";
    const holder = el("div");
    mine.more = more;
    mine.show = (c) => {
      d.parentNode && d.parentNode.classList.toggle("gift", "note" in c);
      holder.replaceChildren(info(c, { next: () => d.next(), wall: true }));
    };
    const say = el("p", { className: "tip", "aria-hidden": "true" }, tip());
    mine.moved = (k) => {
      const t = tip(k);
      if (t !== say.textContent) {
        say.textContent = t;
      }
    };
    const d = deck(mine);
    d.append(say);
    main.replaceChildren(el("div", { className: "piece" }, d, holder));
    d.start();
  };
}

/* ---- Packs ---- */
let pack = null;
let shelfArt = [];
async function packs() {
  if (pack) {
    return () => {
      if (!pack) return route(); // tapping the Packs tab put it away while this page was still sliding in
      if (!pack.open) sealed();
      else if (pack.done) pulls();
      else flip();
    };
  }
  const [b, shelf] = await Promise.all([api("binder"), api("shelf").catch(() => [])]);
  if (shelf.length) shelfArt = shelf;
  return () => {
    const go1 = el("button", { className: "btn main", textContent: "Open a random pack", onclick: () => deal(go1) }),
      fan = el(
        "button",
        { className: "fan", "aria-label": "Open a random pack", onclick: () => deal(go1) },
        ...shelfArt.slice(0, 3).map((a) => el("img", { src: a.src, alt: "", draggable: false, style: "aspect-ratio:" + a.w + "/" + a.h })),
      );
    show(
      el("h1", {}, "Packs"),
      el("p", {}, "Ten cards from a surprise set, best one last."),
      shelfArt.length ? fan : null,
      el("div", { className: "acts wide" }, go1),
      b.packs
        ? list(
            el(
              "button",
              { className: "item", onclick: () => go("binder") },
              el(
                "span",
                { className: "grow" },
                el("b", { className: "count" }, b.cards.toLocaleString()),
                el("span", {}, (b.cards === 1 ? "card" : "cards") + " collected from " + plural(b.packs, "pack")),
              ),
              icon("go"),
            ),
          )
        : null,
      b.recent.length ? el("h2", {}, "Latest pulls") : null,
      b.recent.length ? grid(b.recent.slice(0, 30), { small: true }) : null,
    );
  };
}
async function deal(btn) {
  const was = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Finding a pack…";
  buzz(10);
  try {
    let p = await api("pack", {});
    if (pack && p.id === pack.id) {
      await api("open", { id: p.id });
      p = await api("pack", {});
    }
    pack = { ...p, i: 0, fresh: true };
    if (location.hash === "#packs") {
      swap(sealed, "fade");
      scrollTo(0, 0);
    }
  } catch (e) {
    btn.disabled = false;
    btn.textContent = was;
    toast(e.say || "No pack came through. Try again.");
  }
}
function sealed() {
  tint("");
  const p = pack,
    face = () => el("img", { src: p.art.src, alt: "", draggable: false });
  const cut = el("div", { className: "cut" }),
    guide = el("div", { className: "guide" }),
    box = el(
      "div",
      {
        className: "packwrap",
        tabIndex: 0,
        role: "button",
        "aria-label": "Sealed " + p.set.name + " pack. Swipe across the top, or press Enter, to open it.",
      },
      el("div", { className: "flash" }),
      el("div", { className: "half rest" }, face()),
      el("div", { className: "half strip" }, face()),
      guide,
      cut,
    );
  box.style.setProperty("--r", p.art.w / p.art.h);
  for (const c of p.cards) if (c.image) new Image().src = src(c, "high");
  let d = null,
    done = false,
    wait = false;
  const open = () => {
    if (done || wait) return;
    done = true;
    d = null;
    buzz([10, 20, 40]);
    guide.remove();
    cut.remove();
    box.classList.add("open");
    p.open = true;
    save();
    setTimeout(() => {
      if (pack === p && location.hash === "#packs") flip();
    }, 720);
  };
  const save = (n = 0) =>
    api("open", { id: p.id })
      .then((b) => {
        p.total = b.cards;
      })
      .catch(() => {
        if (n < 4) setTimeout(() => save(n + 1), 2000 * (n + 1));
      });
  box.onpointerdown = (e) => {
    if (done || wait || e.button) return;
    const r = box.getBoundingClientRect();
    if (e.clientY - r.top > r.height * 0.42) return;
    d = { x: Math.min(r.right, Math.max(r.left, e.clientX)), r, id: e.pointerId };
    try {
      box.setPointerCapture(e.pointerId);
    } catch {}
    guide.hidden = true;
  };
  box.onpointermove = (e) => {
    if (!d || e.pointerId !== d.id) return;
    const x = Math.min(d.r.right, Math.max(d.r.left, e.clientX));
    cut.style.left = Math.min(x, d.x) - d.r.left + "px";
    cut.style.width = Math.abs(x - d.x) + "px";
    cut.style.opacity = 1;
    const was = d.far || 0;
    d.far = Math.abs(x - d.x) / d.r.width;
    if (Math.floor(d.far * 8) > Math.floor(was * 8)) buzz(4);
    if (d.far > 0.72) open();
  };
  box.onpointerup = box.onpointercancel = () => {
    if (done || !d) return;
    if (d.far > 0.5) return open();
    d = null;
    cut.style.width = 0;
    cut.style.opacity = 0;
    guide.hidden = false;
  };
  box.onkeydown = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      open();
    }
  };
  const title = el("h1", {}, p.set.name),
    say = el("p", {}, (p.set.year ? p.set.year + ". " : "") + "Swipe across the top to open it"),
    words = el("div", { className: "packname" }, title, say);
  main.className = "";
  main.replaceChildren(el("div", { className: "counter" }, box, words));
  /* A quick shuffle through other packs before landing on the real one. */
  if (p.fresh && !calm.matches && shelfArt.length > 2) {
    p.fresh = false;
    wait = true;
    box.classList.add("spin");
    words.classList.add("hush");
    const imgs = [...box.querySelectorAll(".half img")];
    let n = 0;
    const set = (a) => {
        imgs.forEach((i) => (i.src = a.src));
        box.style.setProperty("--r", a.w / a.h);
      },
      step = () => {
        if (pack !== p || !box.isConnected) return;
        if (n < 9) {
          set(shelfArt[n % shelfArt.length]);
          buzz(4);
          setTimeout(step, 55 + n * n * 2.6);
          n++;
        } else {
          set(p.art);
          wait = false;
          box.classList.remove("spin");
          box.classList.add("land");
          words.classList.remove("hush");
          sparks(box, 10);
          buzz(25);
        }
      };
    step();
  } else p.fresh = false;
}
function flip() {
  const p = pack,
    holder = el("div"),
    last = p.cards.length - 1;
  const o = {
    list: p.cards,
    i: p.i,
    badge: true,
    hide: (c) => c === p.cards[last] && c.tier >= 3 && !c.shown,
    show: (c, i) => {
      p.i = i;
      holder.replaceChildren(
        c
          ? info(c, { next: () => d.next(), line: c.new ? "New to your collection" : null })
          : el("div", { className: "info secret" }, el("h1", {}, "Ooh, what's this one?"), el("p", {}, "Tap to turn it over")),
      );
    },
    end: () => {
      p.done = true;
      if (location.hash === "#packs") swap(pulls, "fade");
    },
  };
  const d = deck(o);
  main.className = "";
  main.replaceChildren(el("div", { className: "piece" }, d, holder));
  d.start();
  scrollTo(0, 0);
}
function pulls() {
  const p = pack,
    fresh = p.cards.filter((c) => c.new).length,
    best = p.cards.at(-1);
  tint(best.type);
  const again = el("button", { className: "btn main", textContent: "Open another pack", onclick: () => deal(again) }),
    total = el("b", {}, ""),
    to = p.total || 0,
    from = Math.max(0, to - fresh);
  show(
    el("h1", {}, p.set.name),
    el("p", {}, fresh ? plural(fresh, "new card") + " for your collection" : "No new ones this time, but the next pack could be the one"),
    el(
      "div",
      { className: "best" },
      pic(el("button", { className: "thumb", "aria-label": best.name, onclick: () => go("card/" + enc(best.id)) }), best, "high"),
      el(
        "div",
        {},
        el("span", {}, "Best pull"),
        el("b", {}, best.name),
        el("span", {}, [best.code, best.rarity !== "None" && best.rarity].filter(Boolean).join(", ")),
        to ? el("div", { className: "tally" }, total, el("span", {}, "cards collected")) : null,
      ),
    ),
    grid(
      [...p.cards]
        .reverse()
        .slice(1)
        .map((c) => ({ ...c, have: 0 })),
      { small: true, fresh: true },
    ),
    el("button", {
      className: "quiet",
      textContent: "See your whole pack collection",
      onclick: () => {
        pack = null;
        go("binder");
      },
    }),
    el("div", { className: "dock" }, again),
  );
  scrollTo(0, 0);
  if (calm.matches || !fresh || p.counted) total.textContent = to.toLocaleString();
  else {
    p.counted = true;
    const t0 = performance.now(),
      run = (t) => {
        const k = Math.min(1, (t - t0) / 900);
        total.textContent = Math.round(from + (to - from) * (1 - (1 - k) ** 3)).toLocaleString();
        if (k < 1 && total.isConnected) requestAnimationFrame(run);
      };
    requestAnimationFrame(run);
  }
}

/* ---- erasing, always with a second look first ---- */
function ask(title, lines, stay, yes, run) {
  const box = $("ask"),
    no = el("button", { className: "btn", textContent: stay, onclick: () => box.close() }),
    ok = el("button", { className: "btn danger", textContent: yes }),
    msg = el("p", { role: "status" });
  ok.onclick = async () => {
    ok.disabled = no.disabled = true;
    try {
      await run();
      box.close();
      buzz(20);
    } catch {
      ok.disabled = no.disabled = false;
      msg.textContent = "That didn't work, and nothing was erased. Try again.";
    }
  };
  box.replaceChildren(
    el(
      "div",
      { className: "sheet" },
      el("h1", { id: "askt" }, title),
      ...lines.map((t) => el("p", {}, t)),
      msg,
      el("div", { className: "acts" }, no, ok),
    ),
  );
  box.showModal();
  no.focus();
}

/* ---- the other pages ---- */
const COLOURS = [
  ["Red", "d23c34"],
  ["Orange", "ee8434"],
  ["Yellow", "f3cf46"],
  ["Lime", "a7cf4a"],
  ["Green", "3f8f4c"],
  ["Teal", "2f9c95"],
  ["Sky", "83c6ec"],
  ["Blue", "2f62c0"],
  ["Purple", "7a4fb0"],
  ["Lilac", "c3a6e0"],
  ["Pink", "f09cb8"],
  ["Magenta", "c93a85"],
  ["Brown", "8a5a3a"],
  ["Cream", "f1e3c4"],
  ["Night", "1e2745"],
];
function segments(parts, holder, key) {
  const box = el("div", { className: "segs", role: "tablist" });
  const pick = (n) => {
    [...box.children].forEach((b, i) => b.setAttribute("aria-selected", i === n));
    box.style.setProperty("--n", n);
    segs[key] = n;
    holder.replaceChildren(parts[n][1]());
  };
  box.style.setProperty("--of", parts.length);
  box.classList.toggle("tight", parts.length > 4);
  box.append(...parts.map(([t], i) => el("button", { role: "tab", textContent: t, onclick: () => pick(i) })));
  pick(Math.min(segs[key] || 0, parts.length - 1));
  return box;
}
const segs = {};
/* The first few of a kind, and a button for the rest. With "tucked", everything starts behind the button. */
const unfolded = new Set();
function firstFew(what, items, toChip, key, tucked) {
  const box = el("div", { className: "chips" }),
    all = () => box.replaceChildren(...items.map(toChip)),
    few = tucked ? 0 : 3;
  key += what;
  if (unfolded.has(key) || items.length <= few + 1) all();
  else
    box.append(
      ...items.slice(0, few).map(toChip),
      el(
        "button",
        {
          className: "chip rest",
          "aria-expanded": "false",
          onclick: () => {
            unfolded.add(key);
            all();
            box.children[few].focus({ preventScroll: true });
          },
        },
        tucked ? items.length + " " + what : "More " + what,
      ),
    );
  return box;
}
const plain = (t) => (t || "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
/* The cards that have every one of these words in their name, artist, set or number. */
function matching(cards, words) {
  const all = plain(words).split(/\s+/).filter(Boolean);
  return cards.filter((c) => {
    const about = plain([c.name, c.native, c.artist, c.set, c.number, c.code].join(" "));
    return all.every((w) => about.includes(w));
  });
}
/* A list of saved cards, with a search box and an order once there are enough of them to get lost in. */
const MANY = 20,
  ORDERS = { new: "Newest", name: "Name", artist: "Artist", set: "Set" };
let lookingFor = {}; // what was typed in each list
function savedCards(cards, which) {
  if (cards.length < MANY) return grid(cards, { key: which });
  const remembered = which + "Order";
  let order = ORDERS[keep(remembered)] ? keep(remembered) : "new",
    typed = lookingFor[which] || "";
  const by =
    (...keys) =>
    (a, b) => {
      for (const k of keys) {
        const [x, y] = [a[k] || "", b[k] || ""];
        if (!x !== !y) return x ? -1 : 1; // whatever is missing goes last
        const d = x.localeCompare(y, undefined, { numeric: true, sensitivity: "base" });
        if (d) return d;
      }
      return 0;
    };
  const sorts = { name: by("name", "set", "number"), artist: by("artist", "name"), set: by("set", "number") };
  const out = el("div");
  const draw = () => {
    const found = matching(cards, typed),
      say = found.length ? plural(found.length, "card") : "None of your " + which + " cards match that.";
    if (sorts[order]) found.sort(sorts[order]);
    lookingFor[which] = typed;
    clear.hidden = !typed;
    out.replaceChildren(
      ...(typed.trim() ? [el("p", { className: "sum", role: "status" }, say)] : []),
      grid(found, { key: which + order + typed }),
    );
  };
  const box = el("input", {
      type: "search",
      placeholder: "Name, artist or set",
      value: typed,
      enterKeyHint: "search",
      autocapitalize: "off",
      autocomplete: "off",
      spellcheck: false,
      "aria-label": "Search your " + which + " cards",
      oninput: () => {
        typed = box.value;
        draw();
      },
      onkeydown: (e) => e.key === "Enter" && box.blur(),
    }),
    clear = el(
      "button",
      {
        className: "clear",
        "aria-label": "Clear search",
        onclick: () => {
          box.value = typed = "";
          draw();
          box.focus();
        },
      },
      icon("x"),
    );
  const chips = Object.entries(ORDERS).map(([id, name]) =>
    el("button", {
      className: "chip",
      textContent: name,
      "aria-pressed": id === order,
      onclick: () => {
        keep(remembered, (order = id));
        chips.forEach((b, i) => b.setAttribute("aria-pressed", Object.keys(ORDERS)[i] === id));
        draw();
      },
    }),
  );
  draw();
  return el(
    "div",
    {},
    el("div", { className: "field", style: "position:relative;top:0" }, icon("search"), box, clear),
    el("div", { className: "chips orders", role: "group", "aria-label": "Order" }, ...chips),
    out,
  );
}
/* English cards first, with the other languages one tap away. */
function tongues(en, more, counts, key) {
  const parts = [];
  if (en.length) parts.push(["English", en, en.length]);
  for (const [k, t] of [
    ["jp", "Japanese"],
    ["cn", "Chinese"],
    ["tw", "Taiwan"],
  ])
    if (more && more[k] && more[k].length) parts.push([t, more[k], counts ? counts[k] : more[k].length]);
  const view = ([t, cs, n]) =>
    el(
      "div",
      {},
      el("p", { className: "sum" }, n > cs.length ? "The first " + cs.length + " of " + n.toLocaleString() + " cards" : plural(n, "card")),
      grid(cs, { key: key + t }),
    );
  if (!parts.length) return [];
  if (parts.length === 1 && parts[0][0] === "English") return [el("h2", {}, plural(en.length, "card")), grid(en)];
  const holder = el("div");
  return [
    segments(
      parts.map((p) => [p[0], () => view(p)]),
      holder,
      key,
    ),
    holder,
  ];
}
const swatches = () => {
  const p = el("input", { type: "color", value: "#2f9c95", "aria-label": "Pick any colour" });
  p.onchange = () => go("colour/" + p.value.slice(1));
  return el(
    "div",
    { className: "swatches" },
    ...COLOURS.map(([n, h]) => el("button", { "aria-label": n, title: n, style: "background:#" + h, onclick: () => go("colour/" + h) })),
    el("label", { title: "Any colour" }, p),
  );
};
const tile = (i, t, d, h) =>
  el(
    "button",
    { className: "item", onclick: () => go(h) },
    icon(i),
    el("span", { className: "grow" }, el("b", {}, t), el("span", {}, d)),
    icon("go"),
  );
async function setPage(id, what) {
  const s = await api(what + "?id=" + enc(id));
  const bell = () =>
    el(
      "div",
      { className: "chips", style: "margin-top:12px" },
      trackBtn({ name: s.name, lang: /^(jp|cn|tw)_/.test(id) ? id.slice(0, 2) : "en", set: id, kind: "set" }),
    );
  return () => {
    const track = what === "binderset" || s.cards.some((c) => c.have);
    if (!track)
      return show(
        back(),
        el("h1", {}, s.name),
        el(
          "p",
          {},
          [s.native !== s.name && s.native, s.printed, s.code, s.year, plural(s.cards.length, "card")].filter(Boolean).join(", "),
        ),
        bell(),
        grid(s.cards),
      );
    const holder = el("div"),
      part = (only) => () => {
        const cs = only ? s.cards.filter((c) => !c.have) : s.cards;
        return cs.length ? grid(cs, { track: true, small: true, key: only }) : note("You have every card in this set!");
      };
    show(
      back(),
      el("h1", {}, s.name),
      el("p", {}, count(s) + (what === "binderset" ? " pulled from packs" : "")),
      bar(s),
      segments(
        [
          ["All cards", part(false)],
          ["Missing", part(true)],
        ],
        holder,
        what,
      ),
      holder,
    );
  };
}
/* ---- The wall: lots of cards at once, in a new order each time it is opened. Only the rows near the screen exist, so it can go on
   for thousands of cards. When they stop scrolling, the ones in view sharpen. Coming back from a card keeps their place. ---- */
const LANGS = [
    ["en", "English"],
    ["jp", "Japanese"],
    ["cn", "Chinese"],
  ],
  SEC = 30;
let came = "",
  walls = null;
const choice = () => {
  const w = keep("wall") || {};
  return { kind: w.kind === "all" ? "all" : "art", lang: LANGS.some((l) => l[0] === w.lang) ? w.lang : "en" };
};
async function moreWall(w) {
  const r = await api("wall?seed=" + w.seed + "&kind=" + w.kind + "&lang=" + w.lang + "&at=" + w.at);
  w.total = r.total;
  w.at += 60;
  w.cards.push(...r.cards.filter((c) => !w.ids.has(c.id)));
  r.cards.forEach((c) => w.ids.add(c.id));
  w.done = w.at >= w.total;
}
const newWall = (o) => ({
  ...o,
  seed: Math.random().toString(36).slice(2) + Date.now().toString(36),
  cards: [],
  ids: new Set(),
  at: 0,
  total: 0,
  done: false,
  near: 0,
});
async function wall() {
  const o = choice();
  if (!walls || came === "fwd") {
    walls = newWall(o);
    spots.wall = 0;
    await moreWall(walls);
  }
  const w = walls;
  return () => {
    const box = el("div", { className: "wall" }),
      end = el("div", { className: "wallend" }),
      secs = [];
    const tile = (c, k) => {
      const b = pic(
        el("button", {
          className: "thumb",
          "aria-label": c.name,
          style: c.tone ? "background:" + c.tone : "",
          onclick: () => {
            w.near = k;
            go("card/" + enc(c.id));
          },
        }),
        c,
        "low",
      );
      b.card = c;
      if (loved.some((x) => x.id === c.id)) b.append(el("i", { className: "heart" }, icon("love")));
      return b;
    };
    const fill = (k) => {
      const s = secs[k];
      if (!s || s.childElementCount) return;
      s.append(...w.cards.slice(k * SEC, (k + 1) * SEC).map((c) => tile(c, k)));
    };
    const see = new IntersectionObserver(
      (es) => {
        for (const e of es) {
          const k = +e.target.dataset.k;
          if (e.isIntersecting) fill(k);
          else if (!e.target.contains(document.activeElement) && !e.target.classList.contains("part")) e.target.replaceChildren();
        }
      },
      { rootMargin: "1100px 0px" },
    );
    const lay = () => {
      const need = Math.ceil(w.cards.length / SEC);
      for (let k = 0; k < need; k++) {
        const part = (k + 1) * SEC > w.cards.length;
        if (!secs[k]) {
          secs[k] = el("div", { className: "sec" });
          secs[k].dataset.k = k;
          box.append(secs[k]);
          see.observe(secs[k]);
        }
        if (part || secs[k].classList.contains("part")) {
          secs[k].classList.toggle("part", part);
          secs[k].replaceChildren();
          fill(k);
        }
      }
      end.replaceChildren(
        ...(w.done
          ? [
              el("p", {}, w.kind === "art" ? "That's all of them." : "You saw every single one!"),
              w.kind === "art"
                ? el("button", { className: "btn main", textContent: "See every card", onclick: () => change({ kind: "all" }) })
                : el("button", { className: "btn main", textContent: "Shuffle again", onclick: shuffle }),
            ]
          : []),
      );
    };
    let busy = false;
    const tail = new IntersectionObserver(
      async (e) => {
        if (!e[0].isIntersecting || busy || w.done) return;
        busy = true;
        try {
          await moreWall(w);
          if (walls === w) lay();
        } catch {
          end.replaceChildren(
            note("The next cards didn't load.", "Try again", () => {
              end.replaceChildren();
              tail.unobserve(end);
              tail.observe(end);
            }),
          );
          busy = false;
          return;
        }
        busy = false;
        if (!w.done) {
          tail.unobserve(end);
          tail.observe(end);
        }
      },
      { rootMargin: "1800px 0px" },
    );
    let rest;
    const sharpen = () => {
      for (const b of box.querySelectorAll(".thumb:not(.sharp)")) {
        const r = b.getBoundingClientRect();
        if (r.bottom < 0 || r.top > innerHeight || !b.card.image) continue;
        const i = b.querySelector("img");
        if (!i || !i.naturalWidth) continue;
        b.classList.add("sharp");
        const h = new Image();
        h.src = src(b.card, "high");
        h.decode()
          .then(() => {
            if (i.isConnected) i.src = h.src;
          })
          .catch(() => {});
      }
    };
    const settle = () => {
      if (!box.isConnected) {
        removeEventListener("scroll", settle);
        see.disconnect();
        tail.disconnect();
        return;
      }
      clearTimeout(rest);
      rest = setTimeout(sharpen, 320);
    };
    addEventListener("scroll", settle, { passive: true });
    const again = async (o) => {
      const n = newWall(o);
      buzz([8, 30, 8]);
      box.classList.add("dim");
      try {
        await moreWall(n);
        if (!box.isConnected) return;
        walls = n;
        spots.wall = 0;
        came = "";
        const draw = await wall();
        swap(() => {
          draw();
          scrollTo(0, 0);
        }, "fade");
      } catch {
        box.classList.remove("dim");
        toast("That didn't load. Try again.");
      }
    };
    const shuffle = () => again(choice()),
      change = (o) => {
        const c = { ...choice(), ...o };
        keep("wall", c);
        again(c);
      };
    const pick = (list, key, label) =>
      el(
        "div",
        {
          className: "segs",
          role: "group",
          "aria-label": label,
          style: "--of:" + list.length + ";--n:" + list.findIndex((l) => l[0] === w[key]),
        },
        ...list.map(([v, t]) =>
          el("button", {
            "aria-pressed": v === w[key],
            textContent: t,
            onclick: () => v !== w[key] && change({ [key]: v }),
          }),
        ),
      );
    show(
      "back",
      el("h1", {}, "Browse"),
      el(
        "div",
        { className: "picks" },
        pick(
          [
            ["art", "Special art"],
            ["all", "Every card"],
          ],
          "kind",
          "Which cards",
        ),
        pick(LANGS, "lang", "Language"),
      ),
      el("p", { className: "sum" }, plural(w.total, "card")),
      box,
      end,
    );
    const mix = el("button", { className: "round mix", "aria-label": "Shuffle", onclick: shuffle }, icon("mix"));
    main.querySelector(".head").append(mix);
    lay();
    for (let k = Math.max(0, w.near - 1); k <= w.near + 1; k++) fill(k);
    tail.observe(end);
    settle();
  };
}

/* ---- News: sets on their way and sets just out ---- */
const flag = (l) => ({ en: "English", jp: "Japanese", cn: "Chinese", tw: "Chinese (Taiwan)" })[l] || "";
const day = (d) => {
    const [y, m, x] = d.split("-").map(Number);
    return new Date(y, m - 1, x);
  },
  days = (a, b) => Math.round((day(b) - day(a)) / 864e5);
const fresh = (n) =>
  [...n.coming.filter((x) => days(n.today, x.date) <= 7), ...n.out.filter((x) => days(x.date, n.today) <= 14)]
    .map((x) => x.lang + x.name + x.date)
    .concat(n.restocks.filter((e) => n.now - e.at < 2 * 86400).map((e) => e.id));
const away = (n) =>
    n === 0
      ? "Today"
      : n === 1
        ? "Tomorrow"
        : n < 14
          ? "In " + n + " days"
          : n < 60
            ? "In " + Math.round(n / 7) + " weeks"
            : "In " + Math.round(n / 30.4) + " months",
  ago = (n) => (n <= 1 ? (n ? "Yesterday" : "Today") : n < 14 ? n + " days ago" : Math.round(n / 7) + " weeks ago");
const why = { news: false, stock: false },
  showDot = () => {
    $("newsDot").hidden = !(why.news || why.stock);
  };
function dot(n) {
  const seen = keep("newsSeen") || [];
  why.news = fresh(n).some((k) => !seen.includes(k));
  showDot();
}
/* ---- What they track, checked in their stores each time they open the app. ---- */
let stock = null,
  stockAt = 0,
  bannerTimer;
const sig = (x) => x.id + (x.was ? "|sale" : ""),
  told = (l) => keep("told", [...new Set([...(keep("told") || []), ...l.map(sig)])]);
function inStock(more) {
  if (more || !stock || Date.now() - stockAt > 54e4) {
    stockAt = Date.now();
    const p = (stock = api("instock")
      .then((r) => {
        if (stock === p) {
          const l = r.items.map(sig),
            lost = r.trouble.map((t) => t.host + ":"); /* forget what has sold out, so it counts as news when it returns */
          const old = keep("told") || [],
            still = (k) => l.includes(k) || l.includes(k + "|sale") || r.left || lost.some((h) => k.startsWith(h));
          keep("told", old.filter(still));
          keep("stockSeen", (keep("stockSeen") || []).filter(still));
          const s = keep("stockSeen") || [];
          why.stock = l.some((k) => !s.includes(k));
          showDot();
        }
        return r;
      })
      .catch((e) => {
        if (stock === p) stock = null;
        throw e;
      }));
  }
  return stock;
}
const stockSeen = (r) => {
  keep("stockSeen", [...new Set([...(keep("stockSeen") || []), ...r.items.map(sig)])]);
  told(r.items);
  why.stock = false;
  showDot();
};
/* What's new, once after each update (whats-new.js). Only on the main pages, so a tapped alert goes straight where it should. */
async function announce() {
  if (HOME[here] !== here) return;
  try {
    await (await import("/whats-new.js")).announce();
  } catch {
    // next time, then
  }
}
const names = (l) => (l.length < 2 ? l[0] || "" : l.slice(0, -1).join(", ") + " and " + l.at(-1));
async function lookOnOpen() {
  if (!tracked.length) return;
  let r;
  try {
    r = await inStock();
  } catch {
    return;
  }
  const known = keep("told") || [],
    l = r.items.filter((x) => !known.includes(sig(x)));
  if (!l.length) return;
  if (
    ["news", "alerts", "instock", "store", "admin"].includes(here.split("/")[0]) ||
    document.hidden ||
    $("full").open ||
    $("ask").open ||
    here.startsWith("packs")
  )
    return;
  told(l);
  const one = l.length === 1 ? l[0] : null,
    cuts = l.filter((x) => x.was).length,
    b = $("banner"),
    hide = () => {
      clearTimeout(bannerTimer);
      b.classList.remove("on");
      b.inert = true;
    };
  b.replaceChildren(
    el(
      "button",
      {
        className: "open",
        onclick: () => {
          hide();
          one ? go("news") : go("instock");
        },
      },
      el(
        "span",
        { className: "shot" },
        l[0].image
          ? el("img", {
              src: l[0].image,
              alt: "",
              onerror() {
                this.replaceWith(icon("bell"));
              },
            })
          : icon("bell"),
      ),
      el(
        "span",
        { className: "grow" },
        el("b", {}, one ? one.title : l.length + " things you track are in stock"),
        el(
          "span",
          {},
          one
            ? (one.was ? "On sale at " : "In stock at ") + one.shop + ", " + cash(one.price)
            : "At " + names([...new Set(l.map((x) => x.shop))]) + (cuts ? ", " + cuts + " on sale" : ""),
        ),
      ),
    ),
    el("button", { className: "shut", "aria-label": "Close", onclick: hide }, icon("x")),
  );
  b.inert = false;
  b.classList.add("on");
  buzz(12);
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(hide, 9000);
}
function mineBlock() {
  const box = el("section", { className: "store" }),
    head = (t) =>
      el(
        "button",
        { className: "storehead", onclick: () => go("instock") },
        el("span", { className: "grow" }, el("h2", {}, "In stock from your list"), el("span", {}, t)),
        icon("go"),
      );
  if (!tracked.length) return null;
  box.append(
    el(
      "div",
      { className: "storehead" },
      el("span", { className: "grow" }, el("h2", {}, "In stock from your list"), el("span", {}, "Checking your stores…")),
    ),
    el("div", { className: "strip-row" }, ...Array.from({ length: 3 }, () => el("div", { className: "goods bone" }))),
  );
  inStock()
    .then((r) => {
      const l = r.items,
        cuts = l.filter((x) => x.was).length;
      box.replaceChildren(
        ...(l.length
          ? [
              head(plural(l.length, "product") + (cuts ? ", " + cuts + " on sale" : "")),
              el(
                "div",
                { className: "strip-row" },
                ...l.slice(0, 10).map(goods),
                l.length > 10
                  ? el("button", { className: "goods all", onclick: () => go("instock") }, icon("go"), el("b", {}, "See all " + l.length))
                  : null,
              ),
            ]
          : [
              el("h2", {}, "In stock from your list"),
              el("p", {}, r.stores ? "Nothing you track is in stock right now." : "Add a store below, and this looks there for you."),
            ]),
        ...missed(r, () => box.replaceWith(mineBlock())),
      );
      if (box.isConnected) stockSeen(r);
    })
    .catch(() => box.replaceChildren(el("h2", {}, "In stock from your list"), el("p", {}, "Your stores couldn't be checked just now.")));
  return box;
}
const missed = (r, again) =>
  [
    r.trouble.length
      ? el("p", { className: "sum" }, names(r.trouble.map((t) => t.name)) + " didn't answer in full, so something could be missing.")
      : null,
    r.left
      ? el("button", {
          className: "chip",
          style: "margin-top:12px",
          textContent: "Check " + plural(r.left, "more thing") + " you track",
          onclick() {
            this.disabled = true;
            this.textContent = "Checking…";
            inStock(true).then(again, again);
          },
        })
      : null,
  ].filter(Boolean);
const newsAt = () => "news?tz=" + new Date().getTimezoneOffset();
/* ---- Track: a bell on anything they want to hear about. ---- */
let tracked = [];
const plainName = (t) =>
    t
      .normalize("NFKD")
      .replace(/[^\x00-\x7f]/g, "")
      .toLowerCase()
      .match(/[a-z0-9]+/g) || [],
  SMALLWORDS = ["pokemon", "the", "and", "of", "a", "tcg", "trading", "card", "game", "cards"],
  trackId = (x) =>
    (x.kind === "product" ? "en" : x.lang || "en") +
    ":" +
    plainName(x.name)
      .filter((w) => !SMALLWORDS.includes(w))
      .join("-")
      .slice(0, 120),
  isTracked = (x) => tracked.some((t) => t.id === trackId(x));
function trackBtn(x, small) {
  const lab = el("span"),
    b = el("button", { className: small ? "bell" : "chip trk" }, icon("bell"), small ? null : lab),
    paint = () => {
      const on = isTracked(x);
      b.setAttribute("aria-pressed", on);
      b.setAttribute("aria-label", (on ? "Stop tracking " : "Track ") + x.name);
      lab.textContent = on ? "Tracking" : "Track";
    };
  paint();
  b.onclick = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    const on = !isTracked(x);
    b.setAttribute("aria-pressed", on);
    buzz(on ? 14 : 6);
    b.disabled = true;
    try {
      tracked = await api("track", { ...x, on });
      stock = null;
      if (on) {
        const a = await api("alerts");
        !a.restocks && x.kind === "product"
          ? toast("Tracking. You'll see it in News when it's in stock", here === "alerts" ? null : "Manage", () => go("alerts"))
          : a.on
            ? toast("Tracking " + x.name, here === "alerts" ? null : "Manage", () => go("alerts"))
            : keep("buzzhint")
              ? toast("Tracking " + x.name, here === "alerts" ? null : "Manage", () => go("alerts"))
              : (keep("buzzhint", true), toast("Tracking. Want a buzz on your phone?", "Set up", () => go("phone")));
      } else
        toast("Stopped tracking " + x.name, "Undo", async () => {
          try {
            tracked = await api("track", { ...x, on: true });
            stock = null;
            paint();
            if (b.after) b.after();
          } catch {
            toast("That didn't save. Try again.");
          }
        });
    } catch (err) {
      toast(err.say || "That didn't save. Try again.");
    }
    b.disabled = false;
    paint();
    if (b.after) b.after();
  };
  b.paint = paint;
  return b;
}
const cash = (p) => (p ? new Intl.NumberFormat("en-CA", { style: "currency", currency: p.in }).format(p.cents / 100) : "");
/* A product as the store shows it right now. */
const worth = (x) => [
    (x.more ? "From " : "") + (cash(x.price) || "See price"),
    x.was ? el("s", { "aria-label": "was " + cash(x.was) }, cash(x.was)) : "",
  ],
  saleTag = (x) => (x.was && x.in ? el("i", { className: "sale" }, "On sale") : null);
const goods = (x) => {
  const bell = trackBtn({ name: x.title, kind: "product" }, true);
  bell.after = () => {
    if (x.in) told([x]);
  };
  return el(
    "div",
    { className: "goodsbox" },
    bell,
    el(
      "a",
      { className: "goods" + (x.in ? "" : " gone"), href: x.url, target: "_blank", rel: "noopener noreferrer" },
      el(
        "span",
        { className: "shot" },
        x.image
          ? el("img", {
              src: x.image,
              alt: "",
              loading: "lazy",
              onerror() {
                this.replaceWith(icon("set"));
              },
            })
          : icon("set"),
        saleTag(x),
      ),
      x.shop ? el("span", { className: "at" }, x.shop) : null,
      el("strong", { className: x.was ? "down" : "" }, ...worth(x)),
      el("b", {}, x.title),
      x.in && !x.kind ? null : el("span", { className: "kind" }, x.in ? x.kind : "Sold out"),
    ),
  );
};
const TROUBLE = {
  busy: "This store is busy. Its shelf will be back in a few minutes.",
  away: "This store didn't answer just now.",
  closed: "This store's shelf can't be shown here.",
};
const visitLink = (st, t) =>
  el("a", { className: "chip", href: st.page, target: "_blank", rel: "noopener noreferrer", textContent: t || "Open their website" });
function storeBlock(st) {
  const body = el(
      "div",
      {},
      el("div", { className: "strip-row" }, ...Array.from({ length: 3 }, () => el("div", { className: "goods bone" }))),
    ),
    count = el("span", {}, st.where || st.host);
  const load = () =>
    api("store?host=" + enc(st.host))
      .then((r) => {
        const l = r.items.filter((x) => x.in);
        if (r.trouble)
          return body.replaceChildren(
            el("p", {}, TROUBLE[r.trouble] || TROUBLE.away),
            el("div", { className: "chips", style: "margin-top:10px" }, visitLink(st)),
          );
        count.textContent = [st.where, l.length ? plural(l.length, "product") + " in stock" : ""].filter(Boolean).join(", ");
        body.replaceChildren(
          l.length
            ? el(
                "div",
                { className: "strip-row" },
                ...l.slice(0, 10).map(goods),
                l.length > 10
                  ? el(
                      "button",
                      { className: "goods all", onclick: () => go("store/" + st.host) },
                      icon("go"),
                      el("b", {}, "See all " + l.length),
                    )
                  : null,
              )
            : el("p", {}, "Nothing sealed in stock right now."),
        );
      })
      .catch(() =>
        body.replaceChildren(el("p", {}, TROUBLE.away), el("div", { className: "chips", style: "margin-top:10px" }, visitLink(st))),
      );
  load();
  return el(
    "section",
    { className: "store" },
    el(
      "button",
      { className: "storehead", onclick: () => go("store/" + st.host) },
      el("span", { className: "grow" }, el("h2", {}, st.name), count),
      icon("go"),
    ),
    body,
  );
}
const sinceThen = (now, t) => {
  const m = Math.round((now - t) / 60);
  return m < 2
    ? "just now"
    : m < 60
      ? m + " min ago"
      : m < 1440
        ? plural(Math.round(m / 60), "hour") + " ago"
        : plural(Math.round(m / 1440), "day") + " ago";
};
async function news() {
  const [n, al, tr] = await Promise.all([api(newsAt()), api("alerts"), api("tracked")]);
  tracked = tr;
  return () => {
    keep("newsSeen", fresh(n));
    dot(n);
    const since = (t) => sinceThen(n.now, t);
    const spot = (e) => {
      const price = el("strong", {}),
        shot = el("span", { className: "shot" }, icon("set")),
        a = el(
          e.url ? "a" : "div",
          { className: "spot", ...(e.url ? { href: e.url, target: "_blank", rel: "noopener noreferrer" } : {}) },
          shot,
          el(
            "span",
            { className: "grow" },
            el("span", { className: "at" }, e.shop),
            el("b", {}, e.title),
            price,
            el("span", {}, "Spotted " + since(e.at)),
          ),
        );
      if (e.host)
        api("spotted?id=" + e.id)
          .then((x) => {
            if (!x.title) return;
            a.href = x.url;
            price.className = x.was ? "down" : "";
            price.replaceChildren(...(x.in ? worth(x) : [(cash(x.price) || "") + " (sold out)"]));
            shot.replaceChildren(x.image ? el("img", { src: x.image, alt: "" }) : icon("set"), saleTag(x) || "");
          })
          .catch(() => {});
      return a;
    };
    const stores = () => {
      const spots = n.restocks.filter((e) => n.now - e.at < 3 * 86400),
        box = el("div"),
        draw = (k) =>
          box.replaceChildren(
            ...spots.slice(0, k).map(spot),
            ...(spots.length > k
              ? [el("button", { className: "text", textContent: "Show all " + spots.length, onclick: () => draw(60) })]
              : []),
          );
      draw(3);
      return el(
        "div",
        {},
        mineBlock(),
        ...(spots.length ? [el("h2", {}, "Just restocked"), box] : []),
        ...n.stores.map(storeBlock),
        n.stores.length ? null : note("No stores on your list yet."),
        el(
          "div",
          { className: "acts", style: "margin-top:26px" },
          el("button", { className: "btn", textContent: "Add a store", onclick: () => go("addstore") }),
        ),
        n.stores.length ? el("p", { className: "sum" }, "Prices and stock come straight from each store when you open this page.") : null,
      );
    };
    const soon = (x) => {
      const t = { name: x.name, lang: x.lang, set: x.set, kind: "set" },
        body = [
          el(
            "span",
            { className: "cal", "aria-hidden": "true" },
            el("b", {}, String(day(x.date).getDate())),
            el("span", {}, day(x.date).toLocaleDateString("en-CA", { month: "short" })),
          ),
          el(
            "span",
            { className: "grow" },
            el("b", {}, x.name),
            el("span", {}, flag(x.lang) + ", " + away(days(n.today, x.date)).toLowerCase()),
          ),
        ];
      return el(
        "div",
        { className: "item" },
        x.set
          ? el("button", { className: "inner", onclick: () => go("set/" + enc(x.set)) }, ...body)
          : el("div", { className: "inner" }, ...body),
        trackBtn(t),
      );
    };
    const releases = () =>
      el(
        "div",
        {},
        el("h2", {}, "Coming up"),
        n.coming.length ? list(...n.coming.map(soon)) : el("p", {}, "No release dates announced right now."),
        n.out.length ? el("h2", {}, "Just out") : null,
        n.out.length ? tiles(n.out, (x) => flag(x.lang) + ", " + ago(days(x.date, n.today)).toLowerCase()) : null,
      );
    const buzzes = al.on ? "phone alerts on" : "phone alerts off",
      holder = el("div");
    show(
      el("h1", {}, "News"),
      segments(
        [
          ["Stores", stores],
          ["Releases", releases],
        ],
        holder,
        "news",
      ),
      el(
        "button",
        { className: "nudge", onclick: () => go("alerts") },
        icon("bell"),
        el(
          "span",
          { className: "grow" },
          el("b", {}, "Manage alerts"),
          el("span", {}, (tracked.length ? tracked.length + " tracked" : "Nothing tracked yet") + ", " + buzzes),
        ),
        icon("go"),
      ),
      holder,
    );
  };
}

/* ---- The admin pages. Every change saves by itself and can be undone in the same place. ---- */
const tell = async (body, said) => {
  try {
    const o = await api("admin", body);
    if (said) toast(said);
    return o;
  } catch (e) {
    toast(e.say || "That didn't save. Try again.");
    return null;
  }
};
const box1 = (ph, v, more) =>
  el("input", { type: "text", placeholder: ph, "aria-label": ph, value: v || "", autocomplete: "off", ...more });
const LANG3 = { en: "English", jp: "Japanese", cn: "Chinese" };
const OFFICE = {
  async gifts() {
    const gs = await api("gifts");
    return () =>
      show(
        "back",
        el("h1", {}, "Surprise cards"),
        el(
          "p",
          {},
          "On this phone, every card has a “Pick this one as a surprise” link under it. The card and your note come up first, next time the gallery is opened.",
        ),
        el("h2", {}, gs.length ? "Waiting" : "Nothing waiting"),
        ...gs.map((g) =>
          el(
            "div",
            { className: "row" },
            el("div", { className: "grow" }, el("b", {}, g.name), el("p", {}, g.note || "No note")),
            el("button", {
              className: "chip",
              textContent: "Take back",
              onclick: async () => {
                await api("gift", { id: g.id, on: false });
                route();
              },
            }),
          ),
        ),
        el(
          "div",
          { className: "acts", style: "margin-top:20px" },
          el("button", { className: "btn", textContent: "Go find one", onclick: () => go("discover") }),
        ),
      );
  },
  async buzz() {
    const o = await api("admin");
    return () => {
      const t = el("textarea", { rows: 3, maxLength: 200, placeholder: "A few words", "aria-label": "Message" }),
        b = el("button", {
          className: "btn main",
          textContent: "Send",
          onclick: async () => {
            b.disabled = true;
            if (await tell({ buzz: t.value }, "Sent")) t.value = "";
            b.disabled = false;
          },
        });
      show(
        "back",
        el("h1", {}, "Send a buzz"),
        o.health.alerts
          ? el(
              "p",
              {},
              "It arrives right away, even during quiet hours. It travels through ntfy's public service, so treat it like a postcard.",
            )
          : el("p", {}, "Phone alerts are off. Once they're set up in Manage alerts, you can send one here."),
        o.health.alerts ? t : null,
        o.health.alerts ? el("div", { className: "acts", style: "margin-top:12px" }, b) : null,
      );
    };
  },
  async mix() {
    const o = await api("admin");
    return () => {
      const mix = { ...o.mix },
        say = {},
        slide = (label, v, max, on) => {
          const n = el("b", {}, ""),
            r = el("input", { type: "range", min: 0, max, step: 5, value: v, "aria-label": label });
          r.oninput = () => on(+r.value, n);
          on(v, n, true);
          const send = () => r.commit();
          r.onchange = send;
          return [el("label", { className: "slide" }, el("span", {}, el("span", {}, label), n), r), r];
        };
      const share = () => {
        const t = mix.en + mix.jp + mix.cn;
        for (const k in say) say[k].textContent = t ? Math.round((mix[k] / t) * 100) + "%" : "0%";
      };
      const three = Object.keys(LANG3).map((k) => {
        const [w, r] = slide(LANG3[k], mix[k], 100, (v, n) => {
          mix[k] = v;
          say[k] = n;
          share();
        });
        r.commit = () => tell({ mix }, "Saved");
        return w;
      });
      const [ab, abr] = slide("Japanese and Chinese cards", o.abroad, 100, (v, n) => {
        n.textContent = v + "%";
      });
      abr.commit = () => tell({ abroad: +abr.value }, "Saved");
      show(
        "back",
        el("h1", {}, "Card mix"),
        el("h2", {}, "Packs"),
        el("p", {}, "How often a surprise pack comes from each language."),
        ...three,
        el("h2", {}, "Discover"),
        el("p", {}, "How often one turns up, when Japanese and Chinese art is switched on in Options."),
        ab,
        el("button", {
          className: "quiet",
          textContent: "Back to how it was built",
          onclick: async () => {
            if (await tell({ mix: { en: 65, jp: 20, cn: 15 }, abroad: 30 }, "Back to normal")) route();
          },
        }),
      );
    };
  },
  async releases() {
    const [n, o] = await Promise.all([api(newsAt()), api("admin")]);
    return () => {
      const again = async (b, t) => {
          if (await tell({ release: b }, t)) route();
        },
        mine = Object.values(o.releases),
        names = el(
          "select",
          { "aria-label": "Language" },
          ...Object.entries(LANG3).map(([v, t]) => el("option", { value: v, textContent: t })),
        ),
        nm = box1("Set name", "", { maxLength: 80 }),
        dt = el("input", { type: "date", "aria-label": "Release date" });
      const row = (x) => {
        const d = el("input", { type: "date", value: x.date, "aria-label": "Date for " + x.name });
        d.onchange = () => d.value && again({ name: x.name, lang: x.lang, date: d.value }, "Date changed");
        return el(
          "div",
          { className: "ledger" },
          el("div", { className: "grow" }, el("b", {}, x.name), el("span", {}, LANG3[x.lang] + (x.changed ? ", changed by you" : ""))),
          d,
          el(
            "div",
            { className: "chips" },
            x.changed
              ? el("button", {
                  className: "chip",
                  textContent: "Undo my change",
                  onclick: () => again({ name: x.name, lang: x.lang, undo: true }, "Undone"),
                })
              : null,
            el("button", {
              className: "chip",
              textContent: "Hide",
              onclick: () => again({ name: x.name, lang: x.lang, hide: true }, "Hidden from News"),
            }),
          ),
        );
      };
      const gone = mine.filter((x) => x.hide);
      show(
        "back",
        el("h1", {}, "Release dates"),
        el("p", {}, "Your dates win over the catalogue's, in News and in phone alerts."),
        el("h2", {}, "Coming up"),
        ...(n.coming.length ? n.coming.map(row) : [el("p", {}, "Nothing announced right now.")]),
        el("h2", {}, "Add one"),
        el(
          "div",
          { className: "plate" },
          nm,
          el("div", { className: "pair" }, names, dt),
          el("button", {
            className: "btn main",
            textContent: "Add it",
            onclick: () => again({ name: nm.value, lang: names.value, date: dt.value, new: true }, "Added to News"),
          }),
        ),
        n.out.length ? el("h2", {}, "Just out") : null,
        ...n.out.map(row),
        gone.length ? el("h2", {}, "Hidden") : null,
        ...gone.map((x) =>
          el(
            "div",
            { className: "row" },
            el("div", { className: "grow" }, el("b", {}, x.name), el("p", {}, LANG3[x.lang])),
            el("button", {
              className: "chip",
              textContent: "Show again",
              onclick: () => again({ name: x.name, lang: x.lang, undo: true }, "Back in News"),
            }),
          ),
        ),
      );
    };
  },
  async stores() {
    const [o, r] = await Promise.all([api("admin"), api("relay")]);
    return () => {
      const prof = box1("https://…", r.profile, { inputMode: "url", "aria-label": "Profile address" });
      const row = (s, i) => {
        const st = el("span", {}, s.host),
          n = box1("Name", s.name, { maxLength: 50 }),
          w = box1("Where it is", s.where, { maxLength: 60 }),
          save = () => tell({ store: { host: s.host, name: n.value, where: w.value } }, "Saved");
        n.onchange = w.onchange = save;
        return el(
          "div",
          { className: "ledger" },
          el("div", { className: "grow" }, el("b", {}, s.name), st),
          n,
          w,
          el(
            "div",
            { className: "chips" },
            el("button", {
              className: "chip",
              textContent: "Test",
              onclick() {
                this.disabled = true;
                st.textContent = "Asking…";
                api("store?host=" + enc(s.host))
                  .then((x) => {
                    const l = x.items.filter((y) => y.in);
                    st.textContent = x.trouble
                      ? TROUBLE[x.trouble] || TROUBLE.away
                      : plural(l.length, "product") + " in stock, " + l.filter((y) => y.was).length + " on sale";
                  })
                  .catch(() => {
                    st.textContent = TROUBLE.away;
                  })
                  .finally(() => {
                    this.disabled = false;
                  });
              },
            }),
            i
              ? el("button", {
                  className: "chip",
                  textContent: "Move up",
                  onclick: async () => {
                    if (await tell({ store: { host: s.host, up: true } })) route();
                  },
                })
              : null,
            el("button", {
              className: "chip",
              textContent: "Remove",
              onclick: () =>
                ask(
                  "Take " + s.name + " off the list?",
                  ["It can be added again any time with its web address."],
                  "Keep it",
                  "Take it off",
                  async () => {
                    await api("stores", { host: s.host, on: false });
                    route();
                  },
                ),
            }),
          ),
        );
      };
      show(
        "back",
        el("h1", {}, "Stores"),
        el("p", {}, "Shown in this order."),
        ...o.stores.map(row),
        el(
          "div",
          { className: "acts", style: "margin-top:20px" },
          el("button", { className: "btn", textContent: "Add a store", onclick: () => go("addstore") }),
        ),
        el("h2", {}, "Shopping profile"),
        el(
          "p",
          {},
          r.profile
            ? "Using your own profile."
            : "Using Shopify's example profile, which is meant for trying things out. Put your own public profile address here.",
        ),
        el(
          "div",
          { className: "plate" },
          prof,
          el("button", {
            className: "btn",
            textContent: "Save profile",
            onclick: async () => {
              try {
                await api("stores", { profile: prof.value.trim() });
                toast("Saved");
              } catch (e) {
                toast(e.say || "That didn't save.");
              }
            },
          }),
        ),
      );
    };
  },
  async hidden() {
    const o = await api("admin");
    return () =>
      show(
        "back",
        el("h1", {}, "Hidden cards"),
        el(
          "p",
          {},
          "These never come up in Discover or Browse. They still show in their set, in search and in packs. Hide one with the link under any card on this phone.",
        ),
        ...(o.hidden.length
          ? o.hidden.map((c) =>
              el(
                "div",
                { className: "row" },
                pic(el("span", { className: "thumb mini" }), c, "low"),
                el("div", { className: "grow" }, el("b", {}, c.name), el("p", {}, c.code || "")),
                el("button", {
                  className: "chip",
                  textContent: "Show again",
                  onclick: async () => {
                    if (await tell({ hide: { id: c.id, on: false } }, c.name + " is back")) route();
                  },
                }),
              ),
            )
          : [el("p", { className: "sum" }, "None hidden.")]),
      );
  },
  async restocks() {
    const [o, r] = await Promise.all([api("admin"), api("relay")]);
    return () => {
      const link = location.origin + "/api/heard?key=" + r.key,
        when = r.heard ? new Date(r.heard * 1000).toLocaleString("en-CA", { dateStyle: "medium", timeStyle: "short" }) : "",
        b = el(
          "button",
          {
            className: "item",
            role: "switch",
            onclick: () => {
              const v = b.getAttribute("aria-checked") !== "true";
              b.setAttribute("aria-checked", v);
              tell({ restocks: v ? "soon" : "hidden" }, v ? "Shown as “Coming soon”" : "Not mentioned any more");
            },
          },
          el(
            "span",
            { className: "grow" },
            el("b", {}, "Show “Coming soon”"),
            el("span", {}, "In Manage alerts and phone setup. It goes away by itself once alerts arrive."),
          ),
          el("span", { className: "sw", "aria-hidden": "true" }),
        );
      b.setAttribute("aria-checked", o.restocks === "soon");
      show(
        "back",
        el("h1", {}, "Restock alerts"),
        list(b),
        el("h2", {}, "From Discord"),
        el(
          "p",
          {},
          r.heard
            ? "Last heard from your phone: " +
                when.replace(/\.$/, "") +
                ". " +
                plural(r.found, "product") +
                " spotted in the last two weeks."
            : "Not connected yet. An Android phone that gets the Discord alerts can pass them on to this address.",
        ),
        r.last ? el("p", { className: "sum" }, "Last one: “" + r.last + "”") : null,
        el(
          "div",
          { className: "code", style: "margin-top:12px" },
          el(
            "button",
            { "aria-label": "Copy the address", onclick: () => toast(copy(link) ? "Copied" : "Couldn't copy") },
            el("b", {}, link),
            icon("copy"),
          ),
        ),
      );
    };
  },
  async health() {
    const [o, v] = await Promise.all([api("admin"), api("coverage")]);
    return () => {
      const h = o.health,
        gb = (n) => (n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.round(n / 1e6) + " MB"),
        when = (t) => (t ? sinceThen(h.clock, t) : "never"),
        facts = [
          ["Doing now", h.now === "done" ? "Nothing, up to date" : h.now],
          ["Running since", when(h.since)],
          ["Card list checked", when(h.fresh)],
          ["Cards", h.cards.toLocaleString() + " English, " + h.abroad.toLocaleString() + " Japanese and Chinese"],
          [
            "Sets with art",
            "English " + v.covers.en.join(" of ") + ", Japanese " + v.covers.jp.join(" of ") + ", Chinese " + v.covers.cn.join(" of "),
          ],
          ["Space", gb(h.size) + " used by this app, " + gb(h.free) + " free on the server's SSD"],
          [
            "Edge finder",
            {
              ready: "Ready" + (h.edge.awake ? ", awake" : ", resting until it's needed"),
              off: "Not running, so Paint this uses the drawn loop as the outline",
            }[h.edge.state] || h.edge.state.charAt(0).toUpperCase() + h.edge.state.slice(1) + (h.edge.detail ? ": " + h.edge.detail : ""),
          ],
          [
            "In use",
            plural(h.loved, "loved card") +
              ", " +
              plural(h.tracked, "thing") +
              " tracked, phone alerts " +
              (h.alerts ? "on" : "off") +
              (h.bad ? " (" + h.bad + ")" : ""),
          ],
        ],
        lines = h.log.map(
          (l) =>
            new Date(l.at * 1000).toLocaleString("en-CA", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) +
            "  " +
            l.text,
        );
      show(
        "back",
        el("h1", {}, "Health and log"),
        el("dl", { className: "vitals" }, ...facts.flatMap(([a, b]) => [el("dt", {}, a), el("dd", {}, b)])),
        el(
          "div",
          { className: "acts", style: "margin-top:18px" },
          el("button", {
            className: "btn",
            textContent: "Look for new cards now",
            onclick: () => tell({ run: "cards" }, "Looking. It takes a few minutes."),
          }),
          el("button", {
            className: "btn",
            textContent: "Copy a report",
            onclick: () =>
              toast(
                copy(["Card Gallery report", ...facts.map((f) => f.join(": ")), "", ...lines].join("\n"))
                  ? "Copied. Paste it to Claude if something's off."
                  : "Couldn't copy",
              ),
          }),
        ),
        el("h2", {}, "Saved things"),
        el("p", {}, "Loved and wanted cards, binder pages, packs, tracked items, stores and your settings, in one file."),
        el(
          "div",
          { className: "chips", style: "margin-top:12px" },
          el("a", { className: "chip", href: "/api/backup", download: "", textContent: "Download a copy" }),
        ),
        el("h2", {}, "Log"),
        lines.length ? el("pre", { className: "loglines" }, lines.join("\n")) : el("p", {}, "Nothing has gone wrong since it started."),
      );
    };
  },
};
/* The painting tools are separate files (see paint.js), fetched the first time they need them. */
let painting;
function paintTools() {
  if (!painting) {
    painting = import("/paint.js");
    painting.catch(() => (painting = null)); // so the next tap tries again
  }
  return painting;
}
/* Binder pages are a separate file too (binder-pages.js). */
const planner = () => import("/binder-pages.js");
const pages = {
  discover,
  async pages() {
    return (await planner()).pages();
  },
  async page(id) {
    return (await planner()).page(id);
  },
  packs,
  wall,
  news,
  async paint(id) {
    return (await paintTools()).page(id);
  },
  async papersizes() {
    return (await paintTools()).papersizes();
  },
  async instock() {
    const r = await inStock();
    return () => {
      const l = r.items,
        sale = el("div"),
        holder = el("div");
      const draw = (only) =>
        holder.replaceChildren(
          ...tracked
            .map((t) => [t, l.filter((x) => x.for[0] === t.id && (!only || x.was))])
            .filter(([, g]) => g.length)
            .map(([t, g]) =>
              el("section", { className: "store" }, el("h2", {}, t.name), el("div", { className: "shelf" }, ...g.map(goods))),
            ),
        );
      const cuts = l.filter((x) => x.was).length;
      if (cuts && cuts < l.length) {
        const b = el(
          "button",
          {
            className: "item",
            role: "switch",
            onclick: () => {
              const v = b.getAttribute("aria-checked") !== "true";
              b.setAttribute("aria-checked", v);
              buzz(8);
              draw(v);
            },
          },
          el("span", { className: "grow" }, el("b", {}, "Only what's on sale"), el("span", {}, plural(cuts, "product"))),
          el("span", { className: "sw", "aria-hidden": "true" }),
        );
        b.setAttribute("aria-checked", false);
        sale.append(list(b));
      }
      draw(false);
      stockSeen(r);
      show(
        back(),
        el("h1", {}, "In stock from your list"),
        el(
          "p",
          {},
          l.length
            ? plural(l.length, "product") + " in your stores right now"
            : tracked.length
              ? "Nothing you track is in stock right now."
              : "You aren't tracking anything yet.",
        ),
        sale,
        holder,
        ...missed(r, () => route()),
        l.length
          ? null
          : el(
              "div",
              { className: "chips", style: "margin-top:16px" },
              el("button", { className: "chip", textContent: "Manage alerts", onclick: () => go("alerts") }),
            ),
      );
    };
  },
  async store(host) {
    const r = await api("store?host=" + enc(host)),
      st = r.store;
    return () => {
      const out = el("div"),
        box = el("input", {
          type: "search",
          placeholder: "Search this store",
          enterKeyHint: "search",
          autocapitalize: "off",
          autocomplete: "off",
          spellcheck: false,
          "aria-label": "Search this store",
        });
      let t2,
        n = 0,
        all = false,
        now = r;
      const draw = () => {
        if (now.trouble) return out.replaceChildren(note(TROUBLE[now.trouble] || TROUBLE.away));
        const l = now.items.filter((x) => all || x.in);
        out.replaceChildren(
          l.length
            ? el("div", { className: "shelf" }, ...l.map(goods))
            : el(
                "p",
                { className: "sum" },
                now.items.length
                  ? "Nothing in stock that matches. Turn on sold out products to see the rest."
                  : "Nothing here matches that.",
              ),
        );
      };
      const run = async () => {
        const v = box.value.trim(),
          k = ++n;
        out.replaceChildren(el("div", { className: "shelf" }, ...Array.from({ length: 4 }, () => el("div", { className: "goods bone" }))));
        try {
          const x = v.length > 1 ? await api("store?host=" + enc(host) + "&q=" + enc(v)) : r;
          if (k !== n) return;
          now = x;
          draw();
        } catch {
          if (k === n) out.replaceChildren(note(TROUBLE.away, "Try again", run));
        }
      };
      box.onkeydown = (e) => {
        if (e.key === "Enter") {
          box.blur();
          run();
        }
      };
      box.oninput = () => {
        clearTimeout(t2);
        t2 = setTimeout(run, 700);
      };
      const sw = el(
        "button",
        {
          className: "item",
          role: "switch",
          onclick: () => {
            all = !all;
            sw.setAttribute("aria-checked", all);
            buzz(8);
            draw();
          },
        },
        el("span", { className: "grow" }, el("b", {}, "Show sold out products")),
        el("span", { className: "sw", "aria-hidden": "true" }),
      );
      sw.setAttribute("aria-checked", false);
      show(
        back(),
        el("h1", {}, st.name),
        st.where ? el("p", {}, st.where) : null,
        el("div", { className: "chips", style: "margin-top:14px" }, visitLink(st)),
        r.trouble ? null : el("div", { className: "field", style: "position:relative;top:0" }, icon("search"), box),
        r.trouble ? null : list(sw),
        out,
        el("button", {
          className: "quiet",
          textContent: "Take this store off my list",
          onclick: () =>
            ask(
              "Take " + st.name + " off your list?",
              ["You can add it again any time with its web address."],
              "Keep it",
              "Take it off",
              async () => {
                await api("stores", { host, on: false });
                toast(st.name + " is off your list");
                location.replace("#news");
              },
            ),
        }),
      );
      draw();
    };
  },
  async addstore() {
    return () => {
      const link = el("input", {
          type: "search",
          inputMode: "url",
          placeholder: "Store link",
          autocapitalize: "off",
          autocomplete: "off",
          spellcheck: false,
          "aria-label": "Store link",
          enterKeyHint: "next",
        }),
        name = el("input", {
          type: "search",
          placeholder: "What to call it (optional)",
          autocomplete: "off",
          "aria-label": "What to call it",
          enterKeyHint: "done",
          maxLength: 50,
        }),
        say = el("p", { role: "status", className: "sum" }),
        ok = el("button", { className: "btn main", textContent: "Add this store" });
      const send = async () => {
        if (!link.value.trim()) return link.focus();
        ok.disabled = true;
        say.textContent = "Having a look at the store…";
        try {
          const l = await api("stores", { host: link.value.trim(), name: name.value.trim() });
          buzz(20);
          toast(l.at(-1).name + " added");
          location.replace("#news");
        } catch (e) {
          say.textContent = e.say || "That didn't work. Try again.";
        }
        ok.disabled = false;
      };
      ok.onclick = send;
      link.onkeydown = name.onkeydown = (e) => {
        if (e.key === "Enter") e.target === link && !name.value ? name.focus() : send();
      };
      show(
        back(),
        el("h1", {}, "Add a store"),
        el("p", {}, "Paste a link to the store, or to anything in it. Most card stores with an online shop will work."),
        el("div", { className: "field", style: "position:relative;top:0" }, icon("search"), link),
        el("div", { className: "field plainfield", style: "position:relative;top:0" }, name),
        el("div", { className: "acts", style: "margin-top:16px" }, ok),
        say,
      );
    };
  },
  async card(id) {
    const c = await api("card?id=" + enc(id));
    return () => {
      const d = el(
        "div",
        {
          className: "deck",
          tabIndex: 0,
          role: "button",
          "aria-label": "See " + c.name + " full screen",
          onclick: () => zoom(c, d),
          onkeydown: (e) => {
            if (e.key === "Enter") zoom(c, d);
          },
        },
        pic(el("div", { className: "frame shine" }), c, "high"),
      );
      d.style.touchAction = "auto";
      main.className = "";
      const p = el(
        "div",
        { className: "piece", style: "--top:52px" },
        el("header", { className: "head" }, el("button", { className: "round", "aria-label": "Back", onclick: goBack }, icon("back"))),
        d,
        info(c),
      );
      main.replaceChildren(p);
    };
  },
  async binder() {
    const b = await api("binder");
    return () => {
      if (!b.packs)
        return show(
          back(),
          el("h1", {}, "Pack collection"),
          note("Every card you pull from a pack is kept here.", "Go to packs", () => go("packs")),
        );
      show(
        back(),
        el("h1", {}, el("span", { className: "count" }, b.cards.toLocaleString()), " cards collected"),
        el(
          "p",
          {},
          "From " +
            plural(b.packs, "pack") +
            ", out of " +
            b.total.toLocaleString() +
            " cards in the catalogue. " +
            (b.copies > b.cards ? plural(b.copies - b.cards, "double") + " so far." : ""),
        ),
        el("h2", {}, plural(b.sets.length, "set") + " started"),
        list(...b.sets.map((s) => setRow(s, "pulled/"))),
        el("h2", {}, "Latest pulls"),
        grid(b.recent, { small: true }),
      );
    };
  },
  pulled: (id) => setPage(id, "binderset"),
  set: (id) => setPage(id, "set"),
  async artist(name) {
    const [p, cs] = await Promise.all([api("person?name=" + enc(name)), api("artist?name=" + enc(name))]);
    return () => {
      const links = el("div", { className: "chips links" }),
        about = el(
          "div",
          { className: "about" },
          el("div", { className: "line bone" }),
          el("div", { className: "line bone" }),
          el("div", { className: "line short bone" }),
        );
      const fact = (t, c) =>
        c
          ? el(
              "button",
              { className: "fact", onclick: () => go("card/" + enc(c.id)) },
              pic(el("div", { className: "mini" }), c, "low"),
              el("div", {}, el("span", {}, t), el("b", {}, c.name), el("span", {}, [c.set, c.year].filter(Boolean).join(", "))),
            )
          : null;
      show(
        back(),
        el("h1", {}, p.name),
        el("p", {}, "Card illustrator" + (p.from ? ", " + (p.from === p.to ? p.from : p.from + " to " + p.to) : "")),
        links,
        about,
        el(
          "div",
          { className: "stats" },
          ...[
            [p.cards, p.cards === 1 ? "card" : "cards"],
            [p.sets, p.sets === 1 ? "set" : "sets"],
            [p.chase, "chase cards"],
          ]
            .filter((x) => x[0])
            .map(([n, t]) => el("div", {}, el("b", {}, n.toLocaleString()), el("span", {}, t))),
        ),
        p.known.length > 2 ? el("h2", {}, "Known for") : null,
        p.known.length > 2
          ? el(
              "div",
              { className: "strip-row" },
              ...p.known.map((c) =>
                pic(
                  el("button", { className: "thumb", "aria-label": c.name + ", " + c.set, onclick: () => go("card/" + enc(c.id)) }),
                  c,
                  "low",
                ),
              ),
            )
          : null,
        p.first && p.latest && p.first.id !== p.latest.id
          ? el("div", { className: "facts" }, fact("First card", p.first), fact("Newest card", p.latest))
          : null,
        p.subjects.length ? el("h2", {}, "Draws most often") : null,
        p.subjects.length
          ? el(
              "div",
              { className: "chips" },
              ...p.subjects.map(([n, k]) =>
                el("button", { className: "chip", textContent: n + " ×" + k, onclick: () => go("find/" + enc(n)) }),
              ),
            )
          : null,
        el("h2", {}, cs.length ? "All " + plural(cs.length, "card") + ", newest first" : "Their cards"),
        ...(p.more && (p.more.jp.length || p.more.cn.length) ? tongues(cs, p.more, null, "by") : [grid(cs)]),
      );
      api("bio?name=" + enc(name))
        .then((b) => {
          links.replaceChildren(
            ...b.links.map((l) =>
              el("a", { className: "chip", href: l.url, target: "_blank", rel: "noopener noreferrer", textContent: l.name }),
            ),
          );
          if (!b.text.length) return about.replaceChildren(el("p", {}, "Nobody has written a biography for this artist yet."));
          const words = el(
              "div",
              { className: "words" },
              ...b.text.map((t) => el("p", {}, t)),
              ...(b.trivia.length ? [el("p", {}, el("b", {}, "Did you know?")), ...b.trivia.map((t) => el("p", {}, t))] : []),
            ),
            more = el("button", { className: "text", textContent: "Read more" });
          more.onclick = () => {
            words.classList.toggle("open");
            more.textContent = words.classList.contains("open") ? "Show less" : "Read more";
          };
          about.replaceChildren(
            words,
            more,
            el(
              "p",
              { className: "credit" },
              "From ",
              el("a", { href: b.url, target: "_blank", rel: "noopener noreferrer" }, "Bulbapedia"),
              ", CC BY-NC-SA 2.5",
            ),
          );
          if (words.scrollHeight <= words.clientHeight + 2) {
            more.remove();
            words.classList.add("open");
          }
        })
        .catch(() =>
          about.replaceChildren(
            el(
              "p",
              {},
              "The biography didn't load. ",
              el(
                "a",
                {
                  href: "https://bulbapedia.bulbagarden.net/wiki/" + enc(name.replaceAll(" ", "_")),
                  target: "_blank",
                  rel: "noopener noreferrer",
                },
                "Look on Bulbapedia",
              ),
            ),
          ),
        );
    };
  },
  async type(name) {
    const cs = await api("type?name=" + enc(name));
    return () => {
      tint(name);
      show(back(), el("h1", {}, name), el("p", {}, plural(cs.length, "illustration rare") + ", newest first"), grid(cs));
    };
  },
  async loved(part) {
    const asked = ["cards", "wanted", "artists", "painting"].indexOf(part);
    if (asked >= 0 && came !== "back") segs.lovedPart = asked;
    if (came !== "back") lookingFor = {};
    const [l, ns, pd, tools, saved] = await Promise.all([
      api("loved"),
      api("notes"),
      api("paint").catch(() => ({ works: [] })),
      paintTools(),
      api("plans").catch(() => ({ wanted, pages: [] })),
    ]);
    loved = l;
    wanted = saved.wanted;
    return () => {
      const easel = () => tools.easel(pd),
        pagesRow = () =>
          list(
            tile(
              "plan",
              "Binder pages",
              saved.pages.length ? plural(saved.pages.length, "page") + " planned" : "Plan how cards look together",
              "pages",
            ),
          ),
        wantedPart = () =>
          el(
            "div",
            {},
            pagesRow(),
            wanted.length ? savedCards(wanted, "wanted") : note("Tap Want it on a card you're looking for, and it waits for you here."),
          );
      const artists = {};
      for (const c of loved) if (c.artist) (artists[c.artist] = artists[c.artist] || []).push(c);
      const names = Object.keys(artists).sort((a, b) => artists[b].length - artists[a].length || a.localeCompare(b)),
        holder = el("div"),
        parts = [
          ["Cards", () => (loved.length ? savedCards(loved, "loved") : note("Tap the heart on any card to keep it here."))],
          ["Wanted", wantedPart],
          [
            "Artists",
            () =>
              list(
                ...names.map((n) =>
                  el(
                    "button",
                    { className: "item", onclick: () => go("artist/" + enc(n)) },
                    el(
                      "span",
                      { className: "trio" },
                      ...artists[n].slice(0, 3).map((c) => pic(el("span", { className: "mini" }), c, "low")),
                    ),
                    el("span", { className: "grow" }, el("b", {}, n), el("span", {}, plural(artists[n].length, "loved card"))),
                    icon("go"),
                  ),
                ),
              ),
          ],
        ];
      if (ns.length)
        parts.push([
          "Picked for you",
          () =>
            el(
              "div",
              {},
              ...ns.map((c) =>
                el(
                  "button",
                  { className: "best", onclick: () => go("card/" + enc(c.id)) },
                  pic(el("span", { className: "thumb" }), c, "low"),
                  el(
                    "div",
                    {},
                    el("b", {}, c.name),
                    c.note ? el("span", { className: "quote" }, "“" + c.note + "”") : null,
                    el("span", {}, c.day),
                  ),
                ),
              ),
            ),
        ]);
      parts.splice(3, 0, ["Painting", easel]);
      if (!loved.length && !wanted.length)
        return show(
          el("h1", {}, "Loved"),
          el(
            "div",
            { className: "empty" },
            icon("love"),
            el("p", {}, "Tap the heart on any card to keep it here. You'll start seeing more from those artists, too."),
            el("button", { className: "btn main", textContent: "Find something to love", onclick: () => jump("#discover") }),
          ),
          saved.pages.length ? pagesRow() : null,
          el("h2", {}, "Painting"),
          easel(),
          ...(ns.length ? [el("h2", {}, "Picked for you"), parts.at(-1)[1]()] : []),
        );
      const tabs = segments(parts, holder, "lovedPart");
      show(
        el("h1", {}, "Loved"),
        el("p", {}, plural(loved.length, "card") + (names.length ? " by " + plural(names.length, "artist") : "")),
        tabs,
        holder,
      );
    };
  },
  async sets() {
    const ss = await api("sets");
    return () =>
      show(
        back(),
        el("h1", {}, "Your sets"),
        el("p", {}, "Your real cards, closest to finished first"),
        list(...ss.map((s) => setRow(s, "set/"))),
        el("button", { className: "quiet", textContent: "Browse every set", onclick: () => go("allsets") }),
      );
  },
  async allsets() {
    const holder = el("div"),
      got = {};
    const sub = (t) => [t.year, plural(t.count, "card")].filter(Boolean).join(", "),
      page = (l) => {
        const a = got[l];
        return l === "cn"
          ? el(
              "div",
              {},
              el("h2", {}, "Mainland China"),
              tiles(
                a.filter((s) => s.lang === "cn"),
                sub,
              ),
              el("h2", {}, "Taiwan and Hong Kong"),
              el("p", {}, "The same art as the Japanese sets."),
              el("div", { style: "height:12px" }),
              tiles(
                a.filter((s) => s.lang === "tw"),
                sub,
              ),
            )
          : el("div", {}, el("p", { className: "sum" }, plural(a.length, "set") + ", newest first"), tiles(a, sub));
      };
    const part = (l) => () => {
      if (got[l]) return page(l);
      const box = el(
        "div",
        {},
        el("div", { className: "tiles" }, ...Array.from({ length: 9 }, () => el("div", { className: "tilebox bone" }))),
      );
      api("allsets?lang=" + l)
        .then((a) => {
          got[l] = a;
          box.replaceChildren(page(l));
        })
        .catch(() => box.replaceChildren(note("These didn't load.", "Try again", () => box.replaceWith(part(l)()))));
      return box;
    };
    const first = LANGS[segs.setLang || 0][0];
    got[first] = await api("allsets?lang=" + first);
    return () =>
      show(
        back(),
        el("h1", {}, "Every set"),
        segments(
          LANGS.map(([l, t]) => [t, part(l)]),
          holder,
          "setLang",
        ),
        holder,
      );
  },
  async joined() {
    const ss = await api("scenes");
    return () => {
      if (!ss.length)
        return show(
          back(),
          el("h1", {}, "Art that joins up"),
          note("Still matching these to real cards. Check back in a minute.", "Try again", route),
        );
      const part = (k, t) => {
        const g = ss.filter((s) => s.kind === k);
        return g.length
          ? [
              el("h2", {}, t),
              el(
                "div",
                { className: "joins " + k },
                ...g.map((s) => {
                  const n = s.cards.filter((c) => c.have).length;
                  return el(
                    "button",
                    { className: "join " + k, onclick: () => go("scene/" + s.id) },
                    pics(s, "low"),
                    el("b", {}, s.title),
                    el("span", {}, s.artist + (n ? ", " + n + " of " + s.cards.length + " owned" : "")),
                  );
                }),
              ),
            ]
          : [];
      };
      show(
        back(),
        el("h1", {}, "Art that joins up"),
        el("p", {}, "These cards make one bigger picture when you put them side by side."),
        ...part("big", "Big scenes"),
        ...part("trio", "Threes"),
        ...part("pair", "Pairs"),
        ...part("story", "Stories told over three cards"),
      );
    };
  },
  async scene(id) {
    const s = (await api("scenes")).find((x) => String(x.id) === id);
    if (!s) throw Error();
    return () => {
      const rows = el("div"),
        draw = () => {
          const n = s.cards.filter((c) => c.have).length;
          rows.replaceChildren(
            el("h2", {}, n === s.cards.length ? "You have the whole picture!" : n + " of " + s.cards.length + " in your real collection"),
            list(
              ...s.cards.map((c) => {
                const b = el("button", { className: "chip", textContent: c.have ? "✓ Have it" : "Need it" });
                b.setAttribute("aria-pressed", !!c.have);
                b.onclick = async () => {
                  b.disabled = true;
                  try {
                    c.have = (await api("have", { id: c.id, on: !c.have })).have ? 1 : 0;
                    draw();
                  } catch {
                    b.disabled = false;
                  }
                };
                return el(
                  "div",
                  { className: "item" },
                  el(
                    "button",
                    { className: "grow", onclick: () => go("card/" + enc(c.id)) },
                    el("b", {}, c.name),
                    el("span", {}, (c.code || c.number) + ", " + c.set),
                  ),
                  b,
                );
              }),
            ),
          );
        };
      draw();
      show(
        back(),
        el("h1", {}, s.title),
        el("button", {
          className: "text",
          textContent: "Art by " + s.artist,
          onclick: () => go("artist/" + enc(s.cards.artist || s.artist)),
        }),
        pics(s, "high"),
        rows,
      );
    };
  },
  async colours() {
    return () => {
      show(
        back(),
        el("h1", {}, "Colours"),
        el("p", {}, "Find art in the colour you're after. The rainbow square lets you match any marker."),
        swatches(),
      );
    };
  },
  async colour(hex) {
    const r = await api("colour?hex=" + enc(hex));
    return () => {
      const [a, b] = r.ready,
        n = COLOURS.find((c) => c[1] === hex);
      show(
        back(),
        el(
          "div",
          { style: "display:flex;gap:14px;align-items:center" },
          el("div", { style: "width:52px;height:52px;border-radius:16px;box-shadow:inset 0 0 0 1px var(--line);background:#" + hex }),
          el("h1", {}, n ? n[0] : "Your colour"),
        ),
        a < b ? el("p", { style: "margin-top:10px" }, "Still learning the colours: " + a + " of " + b + " cards so far.") : null,
        r.cards.length ? grid(r.cards) : note("Nothing close to that one. Try a nearby colour."),
      );
    };
  },
  /* Similar: the card's own colours on top, matching art below. Tap one colour to narrow it down. */
  async similar(id) {
    const r = await api("similar?id=" + enc(id)),
      c = r.card;
    return () => {
      tint(c.type);
      const out = el("div"),
        row = el("div", { className: "paints" }),
        what = el("p", { role: "status" }),
        [a, b] = r.ready;
      const mark = (n) => [...row.children].forEach((x, i) => x.setAttribute("aria-pressed", i === n));
      const fill = (cs, t) => {
        what.textContent = t;
        out.replaceChildren(cs.length ? grid(cs) : note("Nothing close to that one. Try another colour."));
      };
      row.append(
        el("button", {
          className: "all",
          textContent: "All",
          onclick: () => {
            mark(0);
            fill(r.cards, "Art with the same mix of colours");
          },
        }),
        ...r.palette.map(([h], i) =>
          el("button", {
            "aria-label": "Only this colour, " + h,
            style: "background:" + h,
            onclick: async () => {
              mark(i + 1);
              const t = turn;
              try {
                const x = await api("colour?hex=" + h.slice(1));
                if (t === turn)
                  fill(
                    x.cards.filter((y) => y.id !== c.id),
                    "Art with a lot of this colour",
                  );
              } catch {
                what.textContent = "That didn't load. Try again.";
              }
            },
          }),
        ),
      );
      const d = el("button", { className: "mini", "aria-label": c.name, onclick: () => go("card/" + enc(c.id)) });
      pic(d, c, "low");
      show(
        back(),
        el(
          "div",
          { className: "like" },
          d,
          el(
            "div",
            {},
            el("h1", {}, "Like " + c.name),
            el(
              "div",
              { className: "chips", style: "margin-top:12px" },
              c.artist
                ? el("button", { className: "chip", textContent: "More by " + c.artist, onclick: () => go("artist/" + enc(c.artist)) })
                : null,
              el("button", { className: "chip", textContent: "Every " + c.name, onclick: () => go("find/" + enc(c.name)) }),
            ),
          ),
        ),
        r.palette.length ? row : note("This card's colours couldn't be read, but you can still explore its artist."),
        what,
        a < b * 0.95 ? el("p", {}, "Still learning the colours: " + a + " of " + b + " cards so far.") : null,
        out,
      );
      if (r.palette.length) {
        mark(0);
        fill(r.cards, "Art with the same mix of colours");
      }
    };
  },
  async alerts() {
    let [a, n, tr] = await Promise.all([api("alerts"), api(newsAt()), api("tracked")]);
    tracked = tr;
    return () => {
      const rows = el("div"),
        count = el("h2", {}),
        bottom = el("div"),
        results = el("div"),
        field = el("input", {
          type: "search",
          placeholder: "Add a set",
          enterKeyHint: "search",
          autocapitalize: "off",
          autocomplete: "off",
          spellcheck: false,
          "aria-label": "Search for a set to track",
        });
      const put = async (x) => {
        try {
          a = await api("alerts", { tz: new Date().getTimezoneOffset(), home: location.origin, ...x });
        } catch (e) {
          toast(e.say || "That didn't save. Try again.");
        }
        settings();
      };
      const status = (t) =>
        t.spot
          ? "Spotted at " + t.spot.shop + " " + sinceThen(n.now, t.spot.at)
          : t.date
            ? t.date >= n.today
              ? "Comes out " + away(days(n.today, t.date)).toLowerCase()
              : "Came out " + ago(days(t.date, n.today)).toLowerCase()
            : t.kind === "set"
              ? flag(t.lang) + " set"
              : "Product";
      const row = (t) => {
        const r2 = el("span", { className: "tilebox" }, t.kind === "set" ? setArt(t) : icon("bell")),
          found = el("div"),
          look = el("button", { className: "text", textContent: "Look in stores" }),
          st = el("span", {}, status(t)),
          b = trackBtn({ name: t.name, lang: t.lang, set: t.set, kind: t.kind }, true);
        look.onclick = async () => {
          look.disabled = true;
          look.textContent = "Looking…";
          let lost = 0;
          const rs = await Promise.all(
              n.stores.map((x) =>
                api("store?host=" + enc(x.host) + "&q=" + enc(t.name) + "&for=" + enc(t.id))
                  .then((r) => {
                    if (r.trouble) lost++;
                    return { x, r };
                  })
                  .catch(() => {
                    lost++;
                    return { x, r: { items: [] } };
                  }),
              ),
            ),
            hits = rs.map(({ x, r }) => ({ x, l: r.items || [] })).filter((h) => h.l.length);
          found.replaceChildren(
            ...hits.map((h) =>
              el(
                "div",
                { className: "store" },
                el("b", {}, h.x.name),
                el("div", { className: "strip-row" }, ...h.l.slice(0, 8).map(goods)),
              ),
            ),
            ...(!n.stores.length
              ? [el("p", { className: "sum" }, "Add a store in News first, then this can look there.")]
              : lost
                ? [
                    el(
                      "p",
                      { className: "sum" },
                      lost === n.stores.length
                        ? "Your stores didn't answer just now. Try again in a few minutes."
                        : plural(lost, "store") + " didn't answer, so this may not be everything.",
                    ),
                  ]
                : hits.length
                  ? []
                  : [el("p", { className: "sum" }, "None of your stores have it listed right now.")]),
          );
          look.disabled = false;
          look.textContent = "Look again";
        };
        const r = el(
          "div",
          { className: "trow" },
          el(
            "div",
            { className: "thead" },
            r2,
            el(
              "div",
              { className: "grow" },
              t.set ? el("button", { onclick: () => go("set/" + enc(t.set)) }, el("b", {}, t.name)) : el("b", {}, t.name),
              st,
              look,
            ),
            b,
          ),
          found,
        );
        t.id &&
          inStock()
            .then((r) => {
              const l = r.items.filter((x) => x.for.includes(t.id));
              if (!l.length) return;
              const where = [...new Set(l.map((x) => x.shop))],
                low = l.filter((x) => x.price).sort((a, b) => a.price.cents - b.price.cents)[0];
              st.className = "now";
              if (t.kind !== "set" && l[0].image) r2.replaceChildren(el("img", { src: l[0].image, alt: "" }));
              st.textContent =
                "In stock at " +
                (where.length > 2 ? where.length + " stores" : names(where)) +
                (low ? ", " + (l.length > 1 ? "from " : "") + cash(low.price) : "") +
                (l.some((x) => x.was) ? ", on sale" : "");
            })
            .catch(() => {});
        b.after = () => {
          r.classList.toggle("off", !isTracked(t));
          tally();
        };
        return r;
      };
      const tally = () => {
        count.textContent = tracked.length ? "Tracking " + tracked.length : "Tracking";
        all.hidden = tracked.length < 2;
      };
      const all = el("button", {
        className: "quiet",
        textContent: "Stop tracking everything",
        onclick: () =>
          ask(
            "Stop tracking everything?",
            ["All " + tracked.length + " come off this list. Your phone won't buzz about them any more."],
            "Keep them",
            "Stop all",
            async () => {
              tracked = await api("track", { clear: true });
              stock = null;
              why.stock = false;
              showDot();
              draw();
              toast("Nothing is tracked now");
            },
          ),
      });
      const draw = () => {
        rows.replaceChildren(
          ...(tracked.length
            ? tracked.map(row)
            : [el("p", { className: "sum" }, "Nothing yet. Search for a set above, or tap the bell on any set or product in News.")]),
        );
        tally();
      };
      const refresh = async () => {
        try {
          tracked = await api("tracked");
        } catch {}
        draw();
      };
      let sets = null,
        k = 0;
      const seek = async () => {
        const q = plainName(field.value),
          m = ++k;
        if (!q.length) return results.replaceChildren();
        if (!sets) {
          results.replaceChildren(el("p", { className: "sum" }, "Looking…"));
          try {
            const l = (await Promise.all(["en", "jp", "cn"].map((x) => api("allsets?lang=" + x)))).flat();
            sets = [
              ...n.coming.map((x) => ({ name: x.name, lang: x.lang, id: x.set || "", sub: away(days(n.today, x.date)) })),
              ...l.map((x) => ({ ...x, sub: x.year })),
            ].filter((x, i, z) => z.findIndex((y) => trackId(y) === trackId(x)) === i);
          } catch {
            if (m === k) results.replaceChildren(note("The list of sets didn't load.", "Try again", seek));
            return;
          }
          if (m !== k) return;
        }
        const hit = sets.filter((x) => {
          const w = plainName(x.name);
          return q.every((p) => w.some((y) => y.startsWith(p)));
        });
        results.replaceChildren(
          hit.length
            ? list(
                ...hit.slice(0, 8).map((x) => {
                  const b = trackBtn({ name: x.name, lang: x.lang, set: x.id, kind: "set" });
                  b.after = refresh;
                  return el(
                    "div",
                    { className: "item" },
                    el(
                      "span",
                      { className: "grow" },
                      el("b", {}, x.name),
                      el("span", {}, [flag(x.lang), x.sub].filter(Boolean).join(", ")),
                    ),
                    b,
                  );
                }),
              )
            : "",
          el(
            "p",
            { className: "sum" },
            hit.length > 8
              ? plural(hit.length - 8, "more set") + ". Type a little more to narrow it down."
              : hit.length
                ? ""
                : "No set has that name.",
          ),
        );
      };
      field.oninput = seek;
      field.onkeydown = (e) => {
        if (e.key === "Enter") field.blur();
      };
      const flick = (t, d, on, x) => {
        const b = el(
          "button",
          {
            className: "item",
            role: "switch",
            onclick: () => {
              const v = b.getAttribute("aria-checked") !== "true";
              b.setAttribute("aria-checked", v);
              buzz(8);
              put(x(v));
            },
          },
          el("span", { className: "grow" }, el("b", {}, t), d ? el("span", {}, d) : null),
          el("span", { className: "sw", "aria-hidden": "true" }),
        );
        b.setAttribute("aria-checked", on);
        return b;
      };
      const settings = () =>
        bottom.replaceChildren(
          el("h2", {}, "On your phone"),
          list(
            tile(
              "bell",
              "Phone alerts",
              a.on ? (a.bad ? "Not getting through right now" : "On") : "Off. Setting up takes a minute.",
              "phone",
            ),
          ),
          ...(a.on
            ? [
                el("h2", {}, "Buzz me about"),
                list(
                  a.restocks
                    ? flick("Restocks", "When something is spotted back in stock", a.what.restock, (v) => ({ what: { restock: v } }))
                    : !a.soon
                      ? null
                      : el(
                          "div",
                          { className: "item soon" },
                          el(
                            "span",
                            { className: "grow" },
                            el("b", {}, "Restocks"),
                            el("span", {}, "When something you track is back in stock"),
                          ),
                          el("span", { className: "pill" }, "Coming soon"),
                        ),
                  flick("New sets", "A week before, and on the day", a.what.release, (v) => ({ what: { release: v } })),
                  flick(
                    "Only what I track",
                    a.only ? "Turn this off to hear about everything" : "Off, so you hear about everything",
                    a.only,
                    (v) => ({ only: v }),
                  ),
                  a.gifted
                    ? flick("Surprise cards", "When there's one waiting in your gallery", a.what.gift, (v) => ({ what: { gift: v } }))
                    : null,
                ),
                el("h2", {}, "Quiet hours"),
                list(flick("Quiet from 10 pm to 9 am", "Anything that comes in is saved for the morning", a.quiet, (v) => ({ quiet: v }))),
              ].filter(Boolean)
            : []),
        );
      draw();
      settings();
      show(
        "back",
        el("h1", {}, "Manage alerts"),
        el("div", { className: "field", style: "position:relative;top:0" }, icon("search"), field),
        results,
        count,
        a.restocks || !a.soon
          ? null
          : el(
              "div",
              { className: "soonnote" },
              el("span", { className: "pill" }, "Coming soon"),
              el(
                "p",
                {},
                el("b", {}, "Restock alerts on your phone. "),
                "Until then, your stores are checked each time you open the gallery, and anything you track that's in stock shows at the top of News.",
              ),
            ),
        rows,
        all,
        bottom,
      );
    };
  },
  async phone() {
    let a = await api("alerts");
    return () => {
      const body = el("div"),
        say = el("p", { role: "status", className: "sum" });
      const put = async (x) => {
          a = await api("alerts", { tz: new Date().getTimezoneOffset(), home: location.origin, ...x });
        },
        safe = async (x, after) => {
          try {
            await put(x);
            if (after) after();
          } catch (e) {
            toast(e.say || "That didn't save. Try again.");
            draw();
          }
        };
      const test = async (b) => {
        b.disabled = true;
        say.textContent = "Sending…";
        try {
          await put({ test: true });
          say.textContent = "Sent. It should arrive within a few seconds.";
        } catch (e) {
          say.textContent = e.say || "That didn't send. Try again.";
        }
        b.disabled = false;
      };
      const step = (n, t, d, ...k) =>
        el(
          "div",
          { className: "step" },
          el("span", { className: "nth", "aria-hidden": "true" }, String(n)),
          el("div", {}, el("b", {}, t), d ? el("p", {}, d) : null, ...k),
        );
      const name = () =>
        el(
          "div",
          { className: "code" },
          el(
            "button",
            {
              "aria-label": "Copy your private name",
              onclick: () => {
                buzz(8);
                toast(copy(a.topic) ? "Copied" : "Couldn't copy. Type it in instead.");
              },
            },
            el("b", {}, a.topic),
            icon("copy"),
          ),
        );
      const draw = () => {
        say.textContent = "";
        if (!a.on)
          return body.replaceChildren(
            el(
              "p",
              { className: "sum" },
              "Get a buzz when " +
                (a.restocks ? "something you track is back in stock, or when " : "") +
                "a set you track comes out. No account needed." +
                (a.restocks || !a.soon ? "" : " Restock alerts are coming soon."),
            ),
            el(
              "div",
              { className: "steps" },
              step(
                1,
                "Get the free ntfy app",
                "",
                el("a", {
                  className: "chip",
                  href: "https://apps.apple.com/app/id1625396347",
                  target: "_blank",
                  rel: "noopener noreferrer",
                  textContent: "Open the App Store",
                }),
              ),
              step(2, "Copy your private name", "It's what connects this gallery to your phone, so keep it to yourself.", name()),
              step(3, "Add it in ntfy", "Tap +, paste the name as the topic, and subscribe. Say yes if it asks to send notifications."),
              step(
                4,
                "Try it",
                "",
                el("button", {
                  className: "chip",
                  textContent: "Send a test buzz",
                  onclick() {
                    test(this);
                  },
                }),
              ),
            ),
            say,
            el(
              "div",
              { className: "acts wide" },
              el("button", {
                className: "btn main",
                textContent: "It buzzed, turn on alerts",
                onclick: () =>
                  safe({ on: true }, () => {
                    buzz(20);
                    toast("Phone alerts are on");
                    draw();
                    scrollTo(0, 0);
                  }),
              }),
            ),
            el(
              "details",
              {},
              el("summary", {}, "It didn't buzz"),
              el(
                "ul",
                {},
                el("li", {}, "Check that the name in ntfy matches exactly."),
                el("li", {}, "In your phone's settings, open Notifications, then ntfy, and allow them."),
                el("li", {}, "Check that a Focus or silent mode isn't on."),
              ),
            ),
          );
        body.replaceChildren(
          a.bad ? el("p", { className: "sum why" }, a.bad + " It keeps trying.") : el("p", { className: "sum" }, "Phone alerts are on."),
          el("h2", {}, "Your private name"),
          name(),
          el(
            "div",
            { className: "acts", style: "margin-top:20px" },
            el("button", {
              className: "btn",
              textContent: "Send a test",
              onclick() {
                test(this);
              },
            }),
            el("button", {
              className: "btn",
              textContent: "Turn off",
              onclick: () =>
                safe({ on: false }, () => {
                  toast("Phone alerts are off");
                  draw();
                  scrollTo(0, 0);
                }),
            }),
          ),
          say,
        );
      };
      draw();
      show("back", el("h1", {}, "Phone alerts"), body);
    };
  },
  async options() {
    const world = () => {
      const b = el(
        "button",
        {
          className: "item",
          role: "switch",
          onclick: () => {
            const on = !abroad();
            keep("abroad", on);
            b.setAttribute("aria-checked", on);
            disc = null;
            buzz(8);
          },
        },
        icon("globe"),
        el("span", { className: "grow" }, el("b", {}, "Japanese and Chinese art"), el("span", {}, "Mix it into Discover")),
        el("span", { className: "sw", "aria-hidden": "true" }),
      );
      b.setAttribute("aria-checked", abroad());
      return b;
    };
    const [b, l, al] = await Promise.all([api("binder"), api("loved"), api("alerts")]);
    loved = l;
    return () => {
      const wipe = (t, d, off, fn) =>
        el(
          "button",
          { className: "item danger-row", disabled: off, onclick: fn },
          el("span", { className: "grow" }, el("b", {}, t), el("span", {}, d)),
        );
      show(
        "back",
        el("h1", {}, "Options"),
        list(
          tile(
            "bell",
            "Manage alerts",
            (tracked.length ? tracked.length + " tracked" : "Nothing tracked yet") + ", phone alerts " + (al.on ? "on" : "off"),
            "alerts",
          ),
          world(),
          tile(
            "down",
            "Collectr import",
            setsTab.hidden ? "Bring in your real cards (needs Collectr Pro)" : "Update or undo your imported cards",
            "import",
          ),
          el(
            "button",
            {
              className: "item",
              onclick: () => {
                keep("tips", []);
                disc = null;
                toast("Tips are back on Discover");
              },
            },
            icon("bulb"),
            el("span", { className: "grow" }, el("b", {}, "Show the tips again"), el("span", {}, "How to swipe and look closer")),
          ),
          el(
            "button",
            { className: "item", onclick: async () => (await import("/whats-new.js")).again() },
            icon("new"),
            el("span", { className: "grow" }, el("b", {}, "What's new"), el("span", {}, "What changed in the last update")),
          ),
        ),
        el("h2", {}, "Erase"),
        list(
          wipe(
            "Erase pack collection",
            b.packs ? plural(b.cards, "card") + " from " + plural(b.packs, "pack") : "Nothing to erase",
            !b.packs,
            () =>
              ask(
                "Erase your pack collection?",
                [
                  "This clears all " + plural(b.cards, "card") + " from " + plural(b.packs, "pack") + ", and your progress on every set.",
                  "Your loved cards and real collection stay.",
                ],
                "Keep them",
                "Erase",
                async () => {
                  await api("resetpacks", { sure: true });
                  pack = null;
                  toast("Pack collection erased");
                  route();
                },
              ),
          ),
          wipe("Erase loved cards", l.length ? plural(l.length, "loved card") : "Nothing to erase", !l.length, () =>
            ask(
              "Erase your loved cards?",
              [
                "This clears " +
                  (l.length === 1 ? "your 1 loved card" : "all " + plural(l.length, "loved card")) +
                  ". New cards will stop following those artists.",
                "Your pack collection, real collection and notes sent to you stay.",
              ],
              "Keep them",
              "Erase",
              async () => {
                loved = await api("resetloved", { sure: true });
                toast("Loved cards erased");
                route();
              },
            ),
          ),
        ),
      );
    };
  },
  async import() {
    const now = await api("collection");
    return () => drawImport(now);
  },
  async admin(part) {
    admin = true;
    try {
      localStorage.admin = "1";
    } catch {}
    if (Object.hasOwn(OFFICE, part)) return OFFICE[part]();
    const [o, gs, r] = await Promise.all([api("admin"), api("gifts"), api("relay")]),
      h = o.health,
      row = (i, t, d, p) => tile(i, t, d, "admin/" + p);
    return () =>
      show(
        el("h1", {}, "Admin"),
        el("p", {}, "Only people who know this address see it. There's no password, so anyone on your network who finds it can use it."),
        el("h2", {}, "Surprises"),
        list(
          row("love", "Surprise cards", gs.length ? plural(gs.length, "card") + " waiting" : "Nothing waiting", "gifts"),
          row(
            "bell",
            "Send a buzz",
            h.alerts ? "A few words, straight to the phone with alerts on" : "Needs phone alerts, which are off",
            "buzz",
          ),
        ),
        el("h2", {}, "What's shown"),
        list(
          row("mix", "Card mix", "English " + o.mix.en + ", Japanese " + o.mix.jp + ", Chinese " + o.mix.cn, "mix"),
          row(
            "set",
            "Release dates",
            Object.keys(o.releases).length ? plural(Object.keys(o.releases).length, "change") + " of yours" : "Fix, hide or add one",
            "releases",
          ),
          row("search", "Stores", plural(o.stores.length, "store") + " on the list", "stores"),
          row("x", "Hidden cards", o.hidden.length ? plural(o.hidden.length, "card") : "None", "hidden"),
        ),
        el("h2", {}, "Behind the scenes"),
        list(
          row(
            "bell",
            "Restock alerts",
            r.heard ? "Connected" : o.restocks === "soon" ? "Shown as coming soon" : "Not mentioned",
            "restocks",
          ),
          row(
            "gear",
            "Health and log",
            (h.now === "done" ? "Up to date" : "Working on: " + h.now) +
              (h.log.length ? ", " + plural(h.log.length, "note") + " in the log" : ""),
            "health",
          ),
        ),
        el("button", {
          className: "quiet",
          textContent: "Turn off the links on this phone",
          onclick: () => {
            admin = false;
            try {
              delete localStorage.admin;
            } catch {}
            go("discover");
          },
        }),
      );
  },
  async find(q) {
    return () => {
      const box = el("input", {
          type: "search",
          placeholder: "Pokémon, artist or set",
          value: q || "",
          enterKeyHint: "search",
          autocapitalize: "off",
          autocomplete: "off",
          spellcheck: false,
          "aria-label": "Pokémon, artist or set",
        }),
        out = el("div"),
        clear = el(
          "button",
          {
            className: "clear",
            "aria-label": "Clear search",
            hidden: !q,
            onclick: () => {
              box.value = "";
              clearTimeout(timer);
              run();
              box.focus();
            },
          },
          icon("x"),
        ),
        field = el("div", { className: "field" }, icon("search"), box, clear);
      box.setAttribute("autocorrect", "off");
      let n = 0;
      const remember = () => {
        const v = box.value.trim();
        if (v.length > 1) keep("recent", [v, ...(keep("recent") || []).filter((x) => x.toLowerCase() !== v.toLowerCase())].slice(0, 6));
      };
      out.onclick = (e) => {
        if (e.target.closest(".thumb,.chip")) remember();
      };
      const start = () => {
        const rec = keep("recent") || [];
        return [
          ...(rec.length
            ? [
                el(
                  "div",
                  { className: "split" },
                  el("h2", {}, "Recent"),
                  el("button", {
                    className: "text",
                    textContent: "Clear",
                    onclick: () => {
                      keep("recent", []);
                      run();
                    },
                  }),
                ),
                el(
                  "div",
                  { className: "chips" },
                  ...rec.map((t) =>
                    el("button", {
                      className: "chip",
                      textContent: t,
                      onclick: () => {
                        box.value = t;
                        run();
                      },
                    }),
                  ),
                ),
              ]
            : []),
          el("h2", {}, "By colour"),
          swatches(),
          list(
            setsTab.hidden ? null : tile("set", "Your sets", "Your real cards, closest to finished first", "sets"),
            tile("wall", "Browse lots at once", "A shuffled wall of cards", "wall"),
            tile("join", "Art that joins up", "Cards that make one bigger picture", "joined"),
            tile("plan", "Binder pages", "Plan how cards look together", "pages"),
            tile("all", "Every set", "English, Japanese and Chinese", "allsets"),
          ),
          el("h2", {}, "Illustration rares by type"),
          el(
            "div",
            { className: "types" },
            ...TYPES.map((t) => el("button", { "data-type": t, textContent: t, onclick: () => go("type/" + t) })),
          ),
        ];
      };
      const run = async () => {
        const v = box.value.trim(),
          k = ++n;
        clear.hidden = !box.value;
        history.replaceState({ n: depth }, "", "#find" + (v ? "/" + enc(v) : ""));
        here = location.hash.slice(1);
        if (v.length < 2) {
          out.replaceChildren(...start());
          return;
        }
        if (!out.querySelector(".grid"))
          out.replaceChildren(el("div", { className: "grid" }, ...Array.from({ length: 4 }, () => el("div", { className: "thumb bone" }))));
        try {
          const r = await api("search?q=" + enc(v));
          if (k !== n) return;
          const far = ["jp", "cn", "tw"].filter((k) => (r.counts || {})[k]);
          if (!r.cards.length && !r.artists.length && !r.sets.length && !far.length)
            return out.replaceChildren(note("Nothing matches “" + v + "”. Try part of the name."));
          // Sets wait behind a button when there are cards to show, unless this is a set's whole name
          const tucked = (r.cards.length || far.length) && !r.sets.some((s) => plain(s.name) === plain(v)),
            toArtist = (n) => el("button", { className: "chip", textContent: n, onclick: () => go("artist/" + enc(n)) }),
            toSet = (s) =>
              el("button", {
                className: "chip",
                textContent: s.name + (s.lang ? " (" + flag(s.lang) + ")" : ""),
                onclick: () => go("set/" + enc(s.id)),
              });
          out.replaceChildren(
            ...(r.artists.length ? [el("h2", {}, "Artists"), firstFew("artists", r.artists, toArtist, v)] : []),
            ...(r.sets.length
              ? tucked && r.sets.length > 1
                ? [el("div", { className: "tucked" }, firstFew("matching sets", r.sets, toSet, v, true))]
                : [el("h2", {}, "Sets"), firstFew("sets", r.sets, toSet, v)]
              : []),
            ...tongues(r.cards, r.more, r.counts, "found"),
          );
          if (q && k === 1) scrollTo(0, spots[here] || 0);
        } catch {
          if (k === n) out.replaceChildren(note("The card catalogue isn't answering.", "Try again", run));
        }
      };
      box.oninput = () => {
        clearTimeout(timer);
        timer = setTimeout(run, 300);
      };
      box.onkeydown = (e) => {
        if (e.key === "Enter") {
          remember();
          box.blur();
        }
      };
      show(el("h1", {}, "Find"), field, out);
      run();
    };
  },
};
/* One tile for a set, wherever it is from: the pack, box or deck it came in, or its best card if it was never sold on its own. */
const setArt = (s) =>
  s.cover
    ? el("img", {
        src: s.cover.src,
        alt: "",
        loading: "lazy",
        width: s.cover.w,
        height: s.cover.h,
        className: "wait",
        onload() {
          this.classList.remove("wait");
        },
        onerror() {
          this.replaceWith(icon("set"));
        },
      })
    : s.card
      ? pic(el("span", { className: "thumb" }), s.card, "low")
      : icon("set");
const tiles = (l, sub) =>
  el(
    "div",
    { className: "tiles" },
    ...l.map((s) =>
      el(
        s.id || s.set ? "button" : "div",
        { className: "tile", ...(s.id || s.set ? { onclick: () => go("set/" + enc(s.id || s.set)) } : {}) },
        el("span", { className: "tilebox" }, setArt(s)),
        el("b", {}, s.name),
        el("span", {}, sub(s)),
      ),
    ),
  );
const pics = (s, size) => {
  const d = el(
    size === "high" ? "div" : "span",
    {
      className: "scene",
      style: `grid-template-columns:repeat(${s.cols},1fr);${size === "high" && s.cols === 1 ? "max-width:300px" : ""}`,
    },
    ...s.cards.map((c) =>
      pic(
        el(size === "high" ? "button" : "span", {
          className: "thumb",
          ...(size === "high" ? { "aria-label": c.name, onclick: () => go("card/" + enc(c.id)) } : {}),
        }),
        c,
        size,
      ),
    ),
  );
  return d;
};
function drawImport(now, fresh) {
  setsTab.hidden = !now.cards;
  const file = el("input", { type: "file", accept: ".csv,text/csv", hidden: true, "aria-label": "Collectr file" }),
    msg = el("p", { role: "status" }),
    pick = el("button", {
      className: "btn",
      textContent: now.cards ? "Import a newer file" : "Choose the file",
      onclick: () => file.click(),
    });
  file.onchange = async () => {
    const f = file.files[0];
    file.value = "";
    if (!f) return;
    pick.disabled = true;
    msg.textContent = "Matching your cards. This can take a minute the first time.";
    try {
      const r = await api("import", f);
      if (location.hash === "#import") {
        drawImport(r, true);
        scrollTo(0, 0);
      } else setsTab.hidden = !r.cards;
    } catch (e) {
      msg.textContent = e.say || "That didn't work, and nothing was changed. Check your connection and try again.";
    }
    pick.disabled = false;
  };
  const s = now.skipped || {},
    left = [
      s.sealed && plural(s.sealed, "item") + " without a card number, such as sealed boxes",
      s.japanese && plural(s.japanese, "Japanese card"),
      s.watchlist && plural(s.watchlist, "watchlist or empty row"),
      s.other && plural(s.other, "item") + " from other games",
    ].filter(Boolean);
  const undo = el("button", {
    className: "quiet",
    textContent: "Undo this import",
    onclick: async () => {
      undo.disabled = true;
      try {
        drawImport(await api("undo", {}));
      } catch {
        undo.disabled = false;
        undo.textContent = "Didn't work, try again";
      }
    },
  });
  show(
    back(),
    el("h1", {}, fresh ? "Your cards are in" : "Import from Collectr"),
    now.cards
      ? el(
          "p",
          { style: "margin-top:8px" },
          plural(now.cards, "different card") +
            " matched" +
            (now.copies > now.cards ? ", " + now.copies.toLocaleString() + " counting doubles" : "") +
            ". Imported " +
            now.when +
            ".",
        )
      : el("p", { style: "margin-top:8px" }, "See which cards you own and what's missing from each set. This needs Collectr Pro."),
    now.cards && fresh
      ? el(
          "div",
          { className: "acts", style: "margin:20px 0" },
          el("button", { className: "btn main", textContent: "See my sets", onclick: () => go("sets") }),
        )
      : null,
    now.unsure.length
      ? el(
          "details",
          {},
          el("summary", {}, plural(now.unsure.length, "card") + " couldn't be matched for certain"),
          el("ul", {}, ...now.unsure.slice(0, 300).map((u) => el("li", {}, u))),
        )
      : null,
    left.length && now.cards
      ? el("details", {}, el("summary", {}, "Left out on purpose"), el("ul", {}, ...left.map((u) => el("li", {}, u))))
      : null,
    fresh
      ? null
      : el(
          "ol",
          {},
          el("li", {}, "In Collectr, open Portfolio, tap the three dots, then Export."),
          el("li", {}, "Open the email on this phone. Touch and hold the attached file, then tap Save to Files."),
          el("li", {}, "Come back here and choose that file."),
        ),
    fresh ? null : el("div", { className: "acts" }, pick),
    msg,
    file,
    now.undo ? undo : null,
  );
}
addEventListener(
  "scroll",
  () => {
    spots[here] = scrollY;
  },
  { passive: true },
);
const HOME = {
  discover: "discover",
  packs: "packs",
  binder: "packs",
  pulled: "packs",
  find: "find",
  type: "find",
  joined: "find",
  scene: "find",
  colours: "find",
  colour: "find",
  allsets: "find",
  loved: "loved",
  sets: "find",
  wall: "discover",
  news: "news",
  store: "news",
  addstore: "news",
  options: "",
  alerts: "news",
  phone: "news",
  instock: "news",
  paint: "loved",
  papersizes: "loved",
  pages: "loved",
  page: "loved",
};
let home = "discover",
  depth = 0,
  way = "none",
  tabbing = false,
  native = false;
/* Forward pages slide in, back pages slide out, tabs fade, and a tapped card grows into its own page. */
function swap(draw, how) {
  if (!document.startViewTransition || calm.matches || how === "none" || document.hidden || native) {
    native = false;
    draw();
    return;
  }
  document.documentElement.dataset.way = how;
  const id = (here.startsWith("card/") ? here : nextHash).replace(/^card\//, ""),
    find = () => {
      let t = "";
      try {
        t = decodeURIComponent(id);
      } catch {}
      return here.startsWith("card/") || nextHash.startsWith("card/")
        ? [...document.querySelectorAll("main [data-card]")].find(
            (x) => x.dataset.card === t && x.getBoundingClientRect().bottom > 0 && x.getBoundingClientRect().top < innerHeight,
          )
        : null;
    };
  const a = find();
  if (a) a.style.viewTransitionName = "card";
  let b;
  const v = document.startViewTransition(() => {
    if (a) a.style.viewTransitionName = "";
    draw();
    b = a && find();
    if (b) b.style.viewTransitionName = "card";
  });
  v.ready.catch(() => {});
  v.finished.finally(() => {
    if (b) b.style.viewTransitionName = "";
  });
}
let nextHash = "";
async function route() {
  clearTimeout(timer);
  if (full.open) full.close();
  if ($("ask").open) $("ask").close();
  const t = ++turn,
    hash = location.hash.slice(1) || "discover",
    i = hash.indexOf("/"),
    name = i < 0 ? hash : hash.slice(0, i);
  let arg = "";
  try {
    arg = i < 0 ? "" : decodeURIComponent(hash.slice(i + 1));
  } catch {}
  const page = Object.hasOwn(pages, name) ? name : "discover",
    how = way;
  way = "fade";
  came = how;
  home = HOME[page] || home;
  document
    .querySelectorAll("nav a")
    .forEach((a) => (a.hash === "#" + home ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  let slow = setTimeout(
    () => {
      if (t === turn) {
        slow = 0;
        skeleton(page);
        scrollTo(0, 0);
      }
    },
    main.childElementCount ? 260 : 0,
  );
  try {
    const draw = await pages[page](arg);
    if (t !== turn) return;
    clearTimeout(slow);
    const y = how === "fwd" ? 0 : spots[hash] || 0;
    nextHash = hash;
    swap(
      () => {
        here = hash;
        if (home === "news" || page === "admin") {
          $("banner").classList.remove("on");
          $("banner").inert = true;
        }
        draw();
        scrollTo(0, ["discover", "card"].includes(page) ? 0 : y);
      },
      slow ? how : "none",
    );
  } catch (e) {
    clearTimeout(slow);
    if (t === turn) {
      here = hash;
      show(
        HOME[page] === page ? null : "back",
        el("h1", {}, "No answer"),
        note(e.say || "The card catalogue isn't answering. Everything you've saved is safe.", "Try again", route),
      );
    }
    if (!e.code) console.warn(e);
  }
}
history.replaceState({ n: 0 }, "");
addEventListener("popstate", (e) => {
  native = !!e.hasUAVisualTransition;
  if (tabbing) {
    tabbing = false;
    way = "fade";
    history.replaceState({ n: depth }, "");
  } else if (e.state && typeof e.state.n === "number") {
    way = e.state.n < depth ? "back" : "fwd";
    depth = e.state.n;
  } else {
    way = "fwd";
    depth++;
    history.replaceState({ n: depth }, "");
  }
});
const jump = (h) => {
  if (h === (location.hash || "#discover")) return;
  tabbing = true;
  location.replace(h);
};
addEventListener("hashchange", route);
/* Tabs replace the page instead of piling up history, so an edge swipe on iPhone doesn't jump around. */
document.querySelectorAll("nav a").forEach((a) =>
  a.addEventListener("click", (e) => {
    e.preventDefault();
    spots[a.hash.slice(1)] = 0;
    if (a.hash === "#packs" && pack && pack.done) {
      pack = null;
      if (location.hash === "#packs") route();
      else jump(a.hash);
    } else if (a.hash === (location.hash || "#discover") || (a.hash === "#discover" && !location.hash))
      scrollTo({ top: 0, behavior: "smooth" });
    else jump(a.hash);
  }),
);
/* Coming back after a couple of minutes counts as opening the app again: a new card. */
let left = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) left = Date.now();
  else if (left && Date.now() - left > 120000) {
    disc = null;
    const h = location.hash || "#discover";
    if (h === "#discover") route();
    else if (h === "#wall" && Date.now() - left > 18e5) {
      walls = null;
      spots.wall = 0;
      route();
    }
    api(newsAt())
      .then(dot)
      .catch(() => {});
    lookOnOpen();
  }
});
Promise.allSettled([
  api("loved").then((l) => {
    loved = l;
  }),
  api("plans").then((s) => {
    wanted = s.wanted;
  }),
  api("tracked").then((l) => {
    tracked = l;
  }),
  api("collection").then((c) => {
    setsTab.hidden = !c.cards;
  }),
])
  .then(route)
  .then(announce)
  .then(() => setTimeout(lookOnOpen, 900));
api(newsAt())
  .then(dot)
  .catch(() => {});
