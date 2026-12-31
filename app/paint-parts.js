/*
 * Paint this: the small pieces its screens are built from.
 * They wrap el(), list() and buzz() from app.js, so everything looks like the rest of the app.
 */

/** A pill button. Give "pressed" (true or false) to make it one that stays down. */
export function chip(label, onclick, { pressed, disabled = false } = {}) {
  const button = el("button", { className: "chip", disabled, onclick }, label);
  if (pressed !== undefined) button.setAttribute("aria-pressed", !!pressed);
  return button;
}

export const chipRow = (...chips) => el("div", { className: "chips" }, ...chips);
export const heading = (text) => el("h2", {}, text);
export const hint = (text) => el("p", { className: "sum" }, text);

/** One line that only shows while some of the art is off the edge. */
export function cutOff(painting) {
  const line = el("p", { className: "sum cutoff", role: "status" });
  line.check = () => {
    line.textContent = painting.isCutOff ? "Part of the art is off the edge and won't print." : "";
  };
  line.check();
  return line;
}

/** A row with an on and off switch. */
export function switchRow(title, detail, on, change) {
  const row = el(
    "button",
    { className: "item", role: "switch", "aria-checked": !!on },
    el("span", { className: "grow" }, el("b", {}, title), detail ? el("span", {}, detail) : null),
    el("span", { className: "sw", "aria-hidden": "true" }),
  );
  row.onclick = () => {
    const now = row.getAttribute("aria-checked") !== "true";
    row.setAttribute("aria-checked", now);
    buzz(8);
    change(now);
  };
  return row;
}

/** A labelled slider. "beside" is shown at the right of the label; "done" runs when they let go. */
export function slider(label, beside, { min, max, step = "any", value }, change, done) {
  const input = el("input", { type: "range", min, max, step, value, "aria-label": label });
  input.oninput = () => change(Number(input.value));
  input.onchange = done;
  return el("label", { className: "slide" }, el("span", {}, el("span", {}, label), beside), input);
}

/** Takes turns with whatever else wants the pop-up at the bottom of the screen. */
export function openSheet(title, ...contents) {
  const box = $("ask");
  box.replaceChildren(el("div", { className: "sheet" }, el("h1", { id: "askt" }, title), ...contents.filter(Boolean)));
  if (!box.open) box.showModal();
}
export const closeSheet = () => $("ask").close();

export const centimetres = (mm) => (mm / 10).toFixed(1).replace(/\.0$/, "");
