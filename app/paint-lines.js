/*
 * Paint this: image and line maths.
 *
 * Nothing in here touches the page, so it can run in a background worker (see paint-worker.js) and be tested alone.
 *
 * Words used throughout
 *   grid   a flat array holding one number per pixel, row by row: value at (x, y) is grid[y * width + x]
 *   path   a line as a flat list of points: [x0, y0, x1, y1, ...]. A closed path ends where it starts.
 */

export const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
export const mix = (a, b, amount) => a + (b - a) * amount;

/* ---------- colour ---------- */

const toLinear = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

/** Oklab: a colour space where equal distances look equally different to people. Returns [lightness, a, b]. */
export function toOklab(red, green, blue) {
  const r = toLinear(red);
  const g = toLinear(green);
  const b = toLinear(blue);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

/* ---------- grids ---------- */

/** Gaussian blur, done in two passes (sideways, then down) because that is many times faster than one. */
export function blur(grid, width, height, sigma) {
  const radius = Math.max(1, Math.ceil(sigma * 2.6));
  const weights = new Float32Array(radius + 1);
  let total = 0;
  for (let i = 0; i <= radius; i++) {
    weights[i] = Math.exp((-i * i) / (2 * sigma * sigma));
    total += i ? 2 * weights[i] : weights[i];
  }
  for (let i = 0; i <= radius; i++) weights[i] /= total;

  const across = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    const row = y * width;
    for (let x = 0; x < width; x++) {
      let sum = grid[row + x] * weights[0];
      for (let i = 1; i <= radius; i++) {
        const left = x - i < 0 ? 0 : x - i;
        const right = x + i >= width ? width - 1 : x + i;
        sum += weights[i] * (grid[row + left] + grid[row + right]);
      }
      across[row + x] = sum;
    }
  }

  const result = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    const row = y * width;
    for (let x = 0; x < width; x++) result[row + x] = across[row + x] * weights[0];
    for (let i = 1; i <= radius; i++) {
      const above = (y - i < 0 ? 0 : y - i) * width;
      const below = (y + i >= height ? height - 1 : y + i) * width;
      const weight = weights[i];
      for (let x = 0; x < width; x++) result[row + x] += weight * (across[above + x] + across[below + x]);
    }
  }
  return result;
}

/**
 * The exact distance from every pixel to the nearest marked one (Felzenszwalb and Huttenlocher's method).
 * Its running time doesn't depend on the distances, so wide sticker borders cost no more than thin ones.
 */
export function distanceTo(marked, width, height) {
  const FAR = 1e12;
  const longest = Math.max(width, height);
  const squared = new Float64Array(width * height);
  for (let i = 0; i < squared.length; i++) squared[i] = marked[i] ? 0 : FAR;

  const input = new Float64Array(longest);
  const output = new Float64Array(longest);
  const parabola = new Int32Array(longest); // which pixels currently own a stretch of the line
  const border = new Float64Array(longest + 1); // where each stretch begins

  const pass = (length) => {
    let last = 0;
    parabola[0] = 0;
    border[0] = -FAR;
    border[1] = FAR;
    for (let q = 1; q < length; q++) {
      let start;
      for (;;) {
        const p = parabola[last];
        start = (input[q] + q * q - input[p] - p * p) / (2 * (q - p));
        if (start > border[last] || last === 0) break;
        last--;
      }
      if (start > border[last]) last++;
      parabola[last] = q;
      border[last] = last === 0 ? -FAR : start;
      border[last + 1] = FAR;
    }
    last = 0;
    for (let q = 0; q < length; q++) {
      while (border[last + 1] < q) last++;
      output[q] = (q - parabola[last]) ** 2 + input[parabola[last]];
    }
  };

  for (let x = 0; x < width; x++) {
    for (let y = 0; y < height; y++) input[y] = squared[y * width + x];
    pass(height);
    for (let y = 0; y < height; y++) squared[y * width + x] = output[y];
  }
  const result = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) input[x] = squared[y * width + x];
    pass(width);
    for (let x = 0; x < width; x++) result[y * width + x] = Math.sqrt(output[x]);
  }
  return result;
}

/** Splits a grid into connected blobs of one value. Returns each pixel's blob number (from 1) and facts about each. */
export function blobs(grid, width, height, value) {
  const labels = new Int32Array(width * height);
  const stack = new Int32Array(width * height);
  const found = [];
  let top = 0;
  const visit = (p, id) => {
    if (grid[p] !== value || labels[p]) return;
    labels[p] = id;
    stack[top++] = p;
  };
  for (let start = 0; start < grid.length; start++) {
    if (grid[start] !== value || labels[start]) continue;
    const id = found.length + 1;
    let size = 0;
    let touchesEdge = false;
    visit(start, id);
    while (top) {
      const p = stack[--top];
      const x = p % width;
      size++;
      if (x === 0 || x === width - 1 || p < width || p >= width * (height - 1)) touchesEdge = true;
      if (x > 0) visit(p - 1, id);
      if (x < width - 1) visit(p + 1, id);
      if (p >= width) visit(p - width, id);
      if (p + width < grid.length) visit(p + width, id);
    }
    found.push({ size, touchesEdge });
  }
  return { labels, found };
}

/* ---------- paths ---------- */

export const isClosed = (path) => path.length > 7 && path[0] === path.at(-2) && path[1] === path.at(-1);

/** The area inside a closed path. */
export function area(path) {
  let twice = 0;
  for (let i = 0; i < path.length - 2; i += 2) twice += path[i] * path[i + 3] - path[i + 2] * path[i + 1];
  return Math.abs(twice) / 2;
}

/*
 * Marching squares. Each 2 by 2 block of pixels has 16 possible patterns of "above the level" corners, counted as
 * top left 1, top right 2, bottom right 4, bottom left 8. The table says which sides the line enters and leaves by
 * (0 top, 1 right, 2 bottom, 3 left), always keeping the inside on the same hand so the pieces join up.
 */
const CROSSINGS = {
  1: [[3, 0]],
  2: [[0, 1]],
  3: [[3, 1]],
  4: [[1, 2]],
  5: [
    [3, 0],
    [1, 2],
  ],
  6: [[0, 2]],
  7: [[3, 2]],
  8: [[2, 3]],
  9: [[2, 0]],
  10: [
    [0, 1],
    [2, 3],
  ],
  11: [[2, 1]],
  12: [[1, 3]],
  13: [[1, 0]],
  14: [[0, 3]],
};

/**
 * Closed paths around everything above a level, placed more finely than one pixel.
 * The outermost rows and columns must be below the level.
 */
export function contour(grid, width, height, level) {
  // Every crossing sits on a side shared by two blocks. Sides get a number each: top sides are even, left sides odd.
  const sideNumber = (x, y, side) => {
    if (side === 0) return 2 * (y * width + x);
    if (side === 1) return 2 * (y * width + x + 1) + 1;
    if (side === 2) return 2 * ((y + 1) * width + x);
    return 2 * (y * width + x) + 1;
  };
  const next = new Int32Array(2 * width * height).fill(-1);
  for (let y = 0; y < height - 1; y++) {
    for (let x = 0; x < width - 1; x++) {
      const p = y * width + x;
      const pattern =
        (grid[p] > level ? 1 : 0) |
        (grid[p + 1] > level ? 2 : 0) |
        (grid[p + width + 1] > level ? 4 : 0) |
        (grid[p + width] > level ? 8 : 0);
      const crossings = CROSSINGS[pattern];
      if (crossings) for (const [from, to] of crossings) next[sideNumber(x, y, from)] = sideNumber(x, y, to);
    }
  }

  const paths = [];
  for (let start = 0; start < next.length; start++) {
    if (next[start] < 0) continue;
    const path = [];
    let at = start;
    while (next[at] >= 0) {
      const p = at >> 1;
      const goesDown = at & 1;
      const here = grid[p];
      const there = grid[goesDown ? p + width : p + 1];
      const along = (level - here) / (there - here);
      const x = p % width;
      const y = (p / width) | 0;
      if (goesDown) path.push(x, y + along);
      else path.push(x + along, y);
      const following = next[at];
      next[at] = -1;
      at = following;
    }
    if (path.length >= 6) {
      path.push(path[0], path[1]);
      paths.push(path);
    }
  }
  return paths;
}

/** Averages each point with its neighbours, so a line found on a grid flows. The ends of an open path stay put. */
export function smooth(path, times) {
  const closed = isClosed(path);
  const count = path.length / 2;
  let from = path;
  for (let t = 0; t < times; t++) {
    const to = new Array(from.length);
    for (let i = 0; i < count; i++) {
      if (!closed && (i === 0 || i === count - 1)) {
        to[2 * i] = from[2 * i];
        to[2 * i + 1] = from[2 * i + 1];
        continue;
      }
      const before = closed ? (i + count - 2) % (count - 1) : i - 1;
      const after = closed ? (i + 1) % (count - 1) : i + 1;
      to[2 * i] = (from[2 * before] + 2 * from[2 * i] + from[2 * after]) / 4;
      to[2 * i + 1] = (from[2 * before + 1] + 2 * from[2 * i + 1] + from[2 * after + 1]) / 4;
    }
    if (closed) {
      to[2 * count - 2] = to[0];
      to[2 * count - 1] = to[1];
    }
    from = to;
  }
  return from;
}

/** Drops points that a straight line would pass within "tolerance" of anyway (Douglas and Peucker's method). */
export function simplify(path, tolerance) {
  const count = path.length / 2;
  if (count < 4) return path;
  const keep = new Uint8Array(count);
  const spans = [];
  keep[0] = keep[count - 1] = 1;
  if (isClosed(path)) {
    // A closed path starts and ends at one spot, so split it at the point furthest away first.
    let furthest = 0;
    let split = 1;
    for (let i = 1; i < count - 1; i++) {
      const d = (path[2 * i] - path[0]) ** 2 + (path[2 * i + 1] - path[1]) ** 2;
      if (d > furthest) {
        furthest = d;
        split = i;
      }
    }
    keep[split] = 1;
    spans.push([0, split], [split, count - 1]);
  } else spans.push([0, count - 1]);

  while (spans.length) {
    const [a, b] = spans.pop();
    const ax = path[2 * a];
    const ay = path[2 * a + 1];
    const dx = path[2 * b] - ax;
    const dy = path[2 * b + 1] - ay;
    const length = dx * dx + dy * dy || 1e-9;
    let worst = 0;
    let split = 0;
    for (let i = a + 1; i < b; i++) {
      const px = path[2 * i] - ax;
      const py = path[2 * i + 1] - ay;
      const t = clamp((px * dx + py * dy) / length, 0, 1);
      const d = (px - t * dx) ** 2 + (py - t * dy) ** 2;
      if (d > worst) {
        worst = d;
        split = i;
      }
    }
    if (worst > tolerance * tolerance) {
      keep[split] = 1;
      spans.push([a, split], [split, b]);
    }
  }
  const result = [];
  for (let i = 0; i < count; i++) if (keep[i]) result.push(path[2 * i], path[2 * i + 1]);
  return result;
}

/** Adds points so no gap is longer than "step". */
export function densify(path, step) {
  const result = [path[0], path[1]];
  for (let i = 2; i < path.length; i += 2) {
    const x = path[i - 2];
    const y = path[i - 1];
    const pieces = Math.ceil(Math.hypot(path[i] - x, path[i + 1] - y) / step);
    for (let k = 1; k <= pieces; k++) result.push(x + ((path[i] - x) * k) / pieces, y + ((path[i + 1] - y) * k) / pieces);
  }
  return result;
}

/** Keeps only the stretches of a path where test(x, y) is true. Stretches of fewer than "least" points are dropped. */
export function keepWhere(path, test, least) {
  const points = densify(path, 1.5);
  const closed = isClosed(path);
  const count = closed ? points.length / 2 - 1 : points.length / 2;
  const good = new Uint8Array(count);
  let all = true;
  for (let i = 0; i < count; i++) {
    good[i] = test(points[2 * i], points[2 * i + 1]) ? 1 : 0;
    if (!good[i]) all = false;
  }
  if (all) return [path];

  // Start a closed path at a gap, so a stretch that crosses the join stays in one piece.
  let first = 0;
  if (closed) while (first < count && good[first]) first++;
  const pieces = [];
  let piece = [];
  for (let i = 0; i < count; i++) {
    const at = (first + i) % count;
    if (good[at]) piece.push(points[2 * at], points[2 * at + 1]);
    else {
      if (piece.length >= least * 2) pieces.push(piece);
      piece = [];
    }
  }
  if (piece.length >= least * 2) pieces.push(piece);
  return pieces.map((p) => simplify(p, 0.25));
}

/* ---------- finding lines in a picture ---------- */

/** Evens out print dots and paper grain but keeps edges sharp: near neighbours count, very different ones don't. */
function calm(channels, width, height) {
  const REACH = 3;
  const neighbours = [];
  for (let dy = -REACH; dy <= REACH; dy++) {
    for (let dx = -REACH; dx <= REACH; dx++) {
      if (dx * dx + dy * dy <= REACH * REACH + 1) neighbours.push([dx, dy, Math.exp(-(dx * dx + dy * dy) / 8)]);
    }
  }
  const [light, a, b] = channels;
  const result = channels.map(() => new Float32Array(width * height));
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const p = y * width + x;
      const l0 = light[p];
      const a0 = a[p];
      const b0 = b[p];
      let total = 0;
      let l = 0;
      let m = 0;
      let n = 0;
      for (let k = 0; k < neighbours.length; k++) {
        const near = neighbours[k];
        const nx = x + near[0];
        const ny = y + near[1];
        if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
        const q = ny * width + nx;
        const dl = light[q] - l0;
        const da = a[q] - a0;
        const db = b[q] - b0;
        const difference = dl * dl + 2 * (da * da + db * db);
        const weight = near[2] / (1 + difference * 900 + difference * difference * 60000);
        total += weight;
        l += weight * light[q];
        m += weight * a[q];
        n += weight * b[q];
      }
      result[0][p] = l / total;
      result[1][p] = m / total;
      result[2][p] = n / total;
    }
  }
  return result;
}

/** Thins a grid of strengths to the crest of each ridge, looking along the direction given for each pixel. */
function crests(strength, directionX, directionY, width, height) {
  const at = (x, y) => {
    const x0 = x | 0;
    const y0 = y | 0;
    const fx = x - x0;
    const fy = y - y0;
    const p = y0 * width + x0;
    return (
      (strength[p] * (1 - fx) + strength[p + 1] * fx) * (1 - fy) + (strength[p + width] * (1 - fx) + strength[p + width + 1] * fx) * fy
    );
  };
  const result = new Float32Array(width * height);
  for (let y = 2; y < height - 3; y++) {
    for (let x = 2; x < width - 3; x++) {
      const p = y * width + x;
      const here = strength[p];
      if (here > 1e-5 && here >= at(x + directionX[p], y + directionY[p]) && here > at(x - directionX[p], y - directionY[p]))
        result[p] = here;
    }
  }
  return result;
}

/** The value that 97% of a grid's real entries are below, used to put different pictures on the same scale. */
function usualPeak(grid) {
  const sample = [];
  for (let p = 0; p < grid.length; p += 3) if (grid[p] > 0.0008) sample.push(grid[p]);
  sample.sort((x, y) => x - y);
  return sample[Math.floor(sample.length * 0.97)] || 1;
}

/**
 * How strongly each pixel looks like part of a line, from 0 to 1.
 * Finds two kinds: lines the artist drew (dark and thin), and edges where two colours meet.
 */
export function findStrengths(pixels, width, height) {
  const size = width * height;
  let channels = [new Float32Array(size), new Float32Array(size), new Float32Array(size)];
  for (let p = 0; p < size; p++) {
    const colour = toOklab(pixels[p * 4], pixels[p * 4 + 1], pixels[p * 4 + 2]);
    channels[0][p] = colour[0];
    channels[1][p] = colour[1];
    channels[2][p] = colour[2];
  }
  channels = calm(calm(channels, width, height), width, height);

  // Drawn lines: places where lightness dips and rises again, at two line widths.
  const drawn = new Float32Array(size);
  const drawnX = new Float32Array(size);
  const drawnY = new Float32Array(size);
  for (const sigma of [1.3, 2.2]) {
    const g = blur(channels[0], width, height, sigma);
    for (let y = 2; y < height - 2; y++) {
      for (let x = 2; x < width - 2; x++) {
        const p = y * width + x;
        const xx = g[p + 1] + g[p - 1] - 2 * g[p];
        const yy = g[p + width] + g[p - width] - 2 * g[p];
        const xy = (g[p + width + 1] + g[p - width - 1] - g[p + width - 1] - g[p - width + 1]) / 4;
        const middle = (xx + yy) / 2;
        const spread = Math.hypot((xx - yy) / 2, xy);
        const strength = (middle + spread - Math.abs(middle - spread) * 0.7) * sigma * sigma;
        if (strength > drawn[p]) {
          const angle = 0.5 * Math.atan2(2 * xy, xx - yy);
          drawn[p] = strength;
          drawnX[p] = Math.cos(angle);
          drawnY[p] = Math.sin(angle);
        }
      }
    }
  }

  // Edges: the steepest change in lightness or colour.
  const edge = new Float32Array(size);
  const edgeX = new Float32Array(size);
  const edgeY = new Float32Array(size);
  const soft = channels.map((c) => blur(c, width, height, 1.35));
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      const p = y * width + x;
      for (let k = 0; k < 3; k++) {
        const g = soft[k];
        const dx = (g[p + 1] - g[p - 1]) / 2;
        const dy = (g[p + width] - g[p - width]) / 2;
        const strength = Math.hypot(dx, dy) * (k ? 1.5 : 1);
        if (strength > edge[p]) {
          edge[p] = strength;
          edgeX[p] = dx;
          edgeY[p] = dy;
        }
      }
      const length = Math.hypot(edgeX[p], edgeY[p]) || 1;
      edgeX[p] /= length;
      edgeY[p] /= length;
    }
  }

  const lines = crests(drawn, drawnX, drawnY, width, height);
  const edges = crests(edge, edgeX, edgeY, width, height);
  const lineScale = Math.max(usualPeak(lines), 0.012);
  const edgeScale = Math.max(usualPeak(edges), 0.02);

  // A drawn line also has an edge down each side. Keep the line and drop those two shadows.
  const shadowed = new Uint8Array(size);
  for (let p = 0; p < size; p++) lines[p] = Math.min(1, lines[p] / lineScale);
  for (let y = 5; y < height - 5; y++) {
    for (let x = 5; x < width - 5; x++) {
      const p = y * width + x;
      if (lines[p] <= 0.3) continue;
      for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) if (dx * dx + dy * dy < 20) shadowed[p + dy * width + dx] = 1;
    }
  }
  const result = new Float32Array(size);
  for (let p = 0; p < size; p++) result[p] = Math.max(lines[p], shadowed[p] ? 0 : Math.min(1, edges[p] / edgeScale));
  return result;
}

/**
 * Picks which lines to keep for a detail level from 0 to 100: strong ones, plus anything joined to them, minus short
 * scraps. Returns a grid of ones and zeros where every line is exactly one pixel wide.
 */
export function chooseLines(strengths, width, height, detail) {
  const amount = detail / 100;
  const strong = mix(0.8, 0.13, amount ** 0.8);
  const weak = strong * 0.42;
  const shortest = mix(46, 9, amount);
  const size = width * height;
  const seen = new Uint8Array(size);
  const chosen = new Uint8Array(size);
  const stack = new Int32Array(size);
  const member = new Int32Array(size);
  for (let start = 0; start < size; start++) {
    if (seen[start] || strengths[start] < weak) continue;
    let top = 0;
    let count = 0;
    let peak = 0;
    let left = width;
    let right = 0;
    let up = height;
    let down = 0;
    stack[top++] = start;
    seen[start] = 1;
    while (top) {
      const p = stack[--top];
      const x = p % width;
      const y = (p / width) | 0;
      member[count++] = p;
      if (strengths[p] > peak) peak = strengths[p];
      if (x < left) left = x;
      if (x > right) right = x;
      if (y < up) up = y;
      if (y > down) down = y;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          if (x + dx < 0 || y + dy < 0 || x + dx >= width || y + dy >= height) continue;
          const q = p + dy * width + dx;
          if (!seen[q] && strengths[q] >= weak) {
            seen[q] = 1;
            stack[top++] = q;
          }
        }
      }
    }
    if (peak >= strong && Math.max(right - left, down - up, count * 0.55) >= shortest)
      for (let i = 0; i < count; i++) chosen[member[i]] = 1;
  }
  return thin(chosen, width, height);
}

/** Thickens every line by a pixel, which joins ones that almost touch, and fills the pinholes that leaves. */
function join(chosen, width, height) {
  const w = width;
  const on = new Uint8Array(width * height);
  const nearby = [0, -1, 1, -w, w, -w - 1, 1 - w, w - 1, w + 1];
  for (let y = 2; y < height - 2; y++) {
    for (let x = 2; x < width - 2; x++) {
      const p = y * w + x;
      for (let i = 0; i < 9 && !on[p]; i++) on[p] = chosen[p + nearby[i]];
    }
  }
  // Left alone, pinholes would come out as tiny ladders.
  for (let y = 2; y < height - 2; y++) {
    for (let x = 2; x < width - 2; x++) {
      const p = y * w + x;
      if (!on[p] && on[p - 1] && on[p - w] && (on[p + 1] || on[p + 2]) && (on[p + w] || on[p + 2 * w])) on[p] = 1;
    }
  }
  return on;
}

/** Wears joined lines down to one pixel wide, from both sides evenly (Zhang and Suen's method). */
function thin(chosen, width, height) {
  const w = width;
  const on = join(chosen, width, height);
  let live = [];
  for (let p = 0; p < on.length; p++) if (on[p]) live.push(p);
  const around = [-w, 1 - w, 1, w + 1, w, w - 1, -1, -w - 1]; // clockwise from the top
  for (let changed = true; changed;) {
    changed = false;
    for (let half = 0; half < 2; half++) {
      const remove = [];
      for (const p of live) {
        let neighbours = 0;
        let runs = 0;
        for (let i = 0; i < 8; i++) {
          const here = on[p + around[i]];
          neighbours += here;
          if (!here && on[p + around[(i + 1) & 7]]) runs++;
        }
        if (neighbours < 2 || neighbours > 6 || runs !== 1) continue;
        const up = on[p - w];
        const right = on[p + 1];
        const down = on[p + w];
        const left = on[p - 1];
        if (half ? !(up & right & left) && !(up & down & left) : !(up & right & down) && !(right & down & left)) remove.push(p);
      }
      if (!remove.length) continue;
      changed = true;
      for (const p of remove) on[p] = 0;
      live = live.filter((p) => on[p]);
    }
  }
  return on;
}

/** Turns one-pixel lines into paths by walking each from one end, or one junction, to the next. */
export function followLines(on, width, height) {
  const w = width;
  const around = [1, w, -1, -w, w + 1, w - 1, -w - 1, 1 - w];
  const seen = new Uint8Array(width * height);
  const pixels = [];
  // How many separate lines leave each pixel: 1 at an end, 2 along a line, 3 or more at a junction. Neighbours that
  // touch each other count once, or every corner would look like a junction.
  const degree = new Uint8Array(width * height);
  const clockwise = [-w, 1 - w, 1, w + 1, w, w - 1, -1, -w - 1];
  for (let y = 2; y < height - 2; y++) {
    for (let x = 2; x < width - 2; x++) {
      const p = y * w + x;
      if (!on[p]) continue;
      pixels.push(p);
      for (let i = 0; i < 8; i++) if (!on[p + clockwise[i]] && on[p + clockwise[(i + 1) & 7]]) degree[p]++;
    }
  }
  const walk = (from, first) => {
    const path = [from % w, (from / w) | 0];
    let before = from;
    let at = first;
    for (;;) {
      path.push(at % w, (at / w) | 0);
      if (degree[at] > 2 || seen[at]) break; // reached a junction, or somewhere already walked
      seen[at] = 1;
      let onward = -1;
      for (const step of around) {
        const q = at + step;
        if (on[q] && q !== before && !(seen[q] && degree[q] <= 2)) {
          onward = q;
          break;
        }
      }
      if (onward < 0) break;
      before = at;
      at = onward;
    }
    return path;
  };

  const paths = [];
  for (const p of pixels) {
    if (degree[p] === 2 || (seen[p] && degree[p] < 2)) continue;
    if (degree[p] < 2) seen[p] = 1;
    for (const step of around) {
      const q = p + step;
      if (on[q] && !seen[q] && (degree[q] <= 2 || q > p)) paths.push(walk(p, q));
    }
  }
  // Whatever is left has no ends and no junctions, so it must be a closed ring.
  for (const p of pixels) {
    if (seen[p] || degree[p] !== 2) continue;
    seen[p] = 1;
    const step = around.find((s) => on[p + s]);
    const ring = walk(p, p + step);
    ring.push(ring[0], ring[1]);
    paths.push(ring);
  }
  return paths;
}

/**
 * The lines inside a shape: eyes, mouths and markings.
 *   allowed  a grid of ones where lines may be drawn, so background and printed lettering stay out
 */
export function detailPaths(strengths, allowed, width, height, detail) {
  const inside = new Float32Array(width * height);
  const sample = [];
  for (let p = 0; p < inside.length; p++) {
    if (!allowed[p] || !strengths[p]) continue;
    inside[p] = strengths[p];
    if (p % 3 === 0) sample.push(strengths[p]);
  }
  // Judge lines against the character's own strongest ones, not against the whole card's.
  sample.sort((a, b) => a - b);
  const gain = 1 / clamp(sample[Math.floor(sample.length * 0.96)] || 1, 0.3, 1);
  for (let p = 0; p < inside.length; p++) if (inside[p]) inside[p] = Math.min(1, inside[p] * gain);
  return followLines(chooseLines(inside, width, height, detail), width, height)
    .filter((path) => path.length >= 10)
    .map((path) => simplify(smooth(path, 3), 0.3));
}
