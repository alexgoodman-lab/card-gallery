// Checks the maths behind Paint this. Run with Node 22 or newer:  node tests/test_lines.mjs
import * as L from "../app/paint-lines.js";
import * as C from "../app/paint-colour.js";
let bad = 0;
const ok = (c, t, x = "") => {
  bad += !c;
  console.log(c ? "PASS" : "FAIL", t, x);
};
// distance against brute force
{
  const w = 37,
    h = 23,
    m = new Uint8Array(w * h);
  for (let i = 0; i < 9; i++) m[(Math.random() * w * h) | 0] = 1;
  const d = L.distanceTo(m, w, h);
  let worst = 0;
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      let b = 1e9;
      for (let p = 0; p < m.length; p++) if (m[p]) b = Math.min(b, Math.hypot(x - (p % w), y - ((p / w) | 0)));
      worst = Math.max(worst, Math.abs(b - d[y * w + x]));
    }
  ok(worst < 1e-3, "distance matches brute force", worst);
}
{
  const w = 40,
    h = 30,
    d = L.distanceTo(new Uint8Array(w * h).fill(1), w, h);
  ok(
    d.every((v) => v === 0),
    "distance all marked",
  );
}
// a circle's contour
{
  const w = 120,
    h = 120,
    g = new Float32Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) g[y * w + x] = 40 - Math.hypot(x - 60, y - 60);
  const c = L.contour(g, w, h, 0);
  ok(c.length === 1 && L.isClosed(c[0]), "one closed circle");
  let e = 0;
  for (let i = 0; i < c[0].length; i += 2) e = Math.max(e, Math.abs(Math.hypot(c[0][i] - 60, c[0][i + 1] - 60) - 40));
  ok(e < 0.05, "circle within .05 px", e);
  ok(Math.abs(L.area(c[0]) - Math.PI * 1600) < 12, "area");
  const s = L.simplify(c[0], 0.3);
  ok(L.isClosed(s) && s.length < c[0].length / 3, "simplify keeps it closed", s.length);
  ok(L.isClosed(L.smooth(c[0], 3)), "smooth keeps it closed");
  const k = L.keepWhere(c[0], (x, y) => x > 40, 3);
  ok(k.length === 1 && !L.isClosed(k[0]), "cutting a ring leaves one open piece", k.length);
}
// saddles and random noise always close
{
  let all = true,
    n = 0;
  for (let t = 0; t < 40; t++) {
    const w = 30,
      h = 30,
      g = new Float32Array(w * h);
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) g[y * w + x] = Math.random();
    for (const c of L.contour(g, w, h, 0.5)) {
      n++;
      all = all && L.isClosed(c) && c.every(Number.isFinite);
    }
  }
  ok(all, "noise: every contour closes", n);
}
{
  const p = [0, 0, 10, 0, 10, 10, 0, 10, 0, 0];
  ok(L.keepWhere(p, () => false, 3).length === 0, "nothing kept");
  ok(L.keepWhere(p, () => true, 3)[0] === p, "all kept");
}
{
  const w = 60,
    h = 60,
    on = new Uint8Array(w * h);
  for (let i = 10; i < 50; i++) on[30 * w + i] = 1;
  for (let i = 10; i < 50; i++) on[i * w + 30] = 1;
  const f = L.followLines(on, w, h);
  ok(f.length >= 4, "a cross is four arms", f.length);
  const r = new Uint8Array(w * h);
  for (let i = 20; i < 40; i++) r[20 * w + i] = r[40 * w + i] = r[i * w + 20] = r[(i + 1) * w + 40] = 1;
  r[40 * w + 20] = 1;
  const q = L.followLines(r, w, h);
  ok(q.some(L.isClosed), "a ring is closed", q.length);
}
ok(L.simplify([0, 0, 1, 1], 1).length === 4 && L.smooth([0, 0, 1, 1], 3).length === 4, "two-point lines survive");
ok(L.blobs(new Float32Array(100).fill(1), 10, 10, 1).found[0].size === 100, "blobs");
ok(
  C.MARKER_SETS[0].markers.length === 119 &&
    C.MARKER_SETS[0].markers.every((m) => C.closestMarkers(m.hex, C.MARKER_SETS[0].markers)[0].code === m.code),
  "119 markers, each its own closest",
);
ok(C.nameOf("#f3af5b") === "Light orange", "names");
console.log("problems:", bad);
// real-looking test: draw random smooth curves, thin them, follow them: total length must survive and pieces stay few
{
  const w = 400,
    h = 400,
    g = new Float32Array(w * h);
  let len = 0;
  for (let k = 0; k < 6; k++) {
    const r = 30 + k * 22;
    for (let a = 0; a < 6.283; a += 0.002) {
      const x = Math.round(200 + r * Math.cos(a)),
        y = Math.round(200 + r * Math.sin(a));
      g[y * w + x] = 1;
    }
    len += 6.283 * r;
  }
  const f = L.followLines(L.chooseLines(g, w, h, 50), w, h);
  let t = 0;
  for (const p of f) for (let i = 2; i < p.length; i += 2) t += Math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1]);
  ok(f.length <= 12, "six circles stay whole", f.length);
  ok(t / len > 0.97 && t / len < 1.3, "length survives", (t / len).toFixed(3));
}
console.log("problems:", bad);
