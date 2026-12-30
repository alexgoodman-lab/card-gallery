/*
 * Paint this: naming colours and finding the closest markers.
 */
import { clamp, toOklab } from "./paint-lines.js";

const toRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
export const toHex = (rgb) => "#" + rgb.map((v) => clamp(Math.round(v), 0, 255).toString(16).padStart(2, "0")).join("");

/** A hex colour in Oklab, where distance matches how different two colours look. */
export const look = (hex) => toOklab(...toRgb(hex));

/** How different two colours look. Under about 2 is hard to see; over about 13 is obvious. */
export const difference = (a, b) => Math.hypot((a[0] - b[0]) * 1.05, a[1] - b[1], a[2] - b[2]) * 100;

/** Is this colour light enough that black writing is easier to read on it than white? */
export const isLight = (hex) => look(hex)[0] > 0.65;

/* ---------- everyday names ---------- */

// prettier-ignore
const NAMES = [
  ["White", "#ffffff"], ["Cream", "#fff4d6"], ["Pale grey", "#d5d8dc"], ["Grey", "#9a9ea3"], ["Dark grey", "#55595e"],
  ["Black", "#18181a"], ["Pale pink", "#fbdfe6"], ["Pink", "#f5a8c0"], ["Hot pink", "#ec4f93"], ["Rose", "#d56a80"],
  ["Red", "#d9262e"], ["Dark red", "#8a1c25"], ["Coral", "#f7826b"], ["Peach", "#fbcdaa"], ["Orange", "#f2862a"],
  ["Burnt orange", "#c05a1c"], ["Golden yellow", "#f7c02c"], ["Light orange", "#f5ad5c"], ["Salmon", "#fb9f8f"], ["Yellow", "#fbe02f"],
  ["Pale yellow", "#fbf0a4"], ["Mustard", "#c69a28"], ["Lime green", "#b5dc45"], ["Pale green", "#cbeac2"], ["Leaf green", "#5fb84a"],
  ["Green", "#1f9247"], ["Dark green", "#1d5433"], ["Olive", "#80813a"], ["Sage", "#b4bfa8"], ["Mint", "#a0e4cb"],
  ["Teal", "#168c8c"], ["Turquoise", "#35c3c6"], ["Pale blue", "#cfe6f7"], ["Sky blue", "#7fc4f0"], ["Blue", "#2b7bd1"],
  ["Deep blue", "#1c4aa3"], ["Navy", "#1b2a55"], ["Periwinkle", "#93a4e6"], ["Lavender", "#cdbdec"], ["Purple", "#8157b8"],
  ["Dark purple", "#472869"], ["Mauve", "#b487ab"], ["Beige", "#e3cfb0"], ["Tan", "#c69c6d"], ["Brown", "#855434"],
  ["Dark brown", "#4a2d1e"], ["Dusty brown", "#8b7468"],
].map(([name, hex]) => ({ name, look: look(hex) }));

export function nameOf(hex) {
  const wanted = look(hex);
  return NAMES.reduce((best, next) => (difference(wanted, next.look) < difference(wanted, best.look) ? next : best)).name;
}

/* ---------- markers ---------- */

/*
 * To add a marker set: copy the block below, give it a name, and list its markers as code#colour with spaces between.
 * The Kahuku colours were read from the chart on its Amazon listing, so they are close rather than exact. That chart
 * prints YR09 twice in nearly the same colour, so it is one entry here.
 */
const KAHUKU = `
  Y30#f8efde YR10#faf1ef Y02#fdecdc Y46#fee89d Y70#f9f2e0 Y75#f4e668 Y72#ffef9d Y22#ffdb35 Y42#fceebc Y29#f9c636
  YG33#e5eadc YG02#f8f5c1 YG17#d6e27c YG114#c1bc99 YR11#fceeeb YR05#f7e3e3 YR07#fedfd8 YR09#ffb6ae YR013#fc8675 YR111#fe7750
  R12#f6e6e7 R27#fedcde RV03#f9e7f2 RV15#fbe0f2 RV48#fdb2ce RV412#f997c2 YR14#ffe1d5 Y11#fceadb Y04#ffdfb6 Y111#fcc17a
  Y09#ffc567 YR48#feb35f R417#fa6b67 R314#ff6e66 R518#f53d38 R422#e34f51 R315#ec3132 R018#c35267 R021#95475f YG63#dae7de
  YG55#d4e9b9 YG46#d2f09b YG412#9bd950 G43#d0f2e7 G39#8de0ae G112#62da97 G57#ade9e2 YG612#8caea2 YG713#68ab6e BG02#d3f1f0
  BG55#beebed BG211#61e0df BG213#34aebe BG516#3eb8c9 BG815#02b5dd BG613#3ab4c9 BG618#428fa5 YG617#587551 G420#317f77 B37#addcf3
  B46#abdcf1 B210#53c9f3 BG93#c3e9f5 B911#62a9df B714#2ca7e8 BV018#026bc7 B823#317bb9 B922#0056b7 B822#2b5e99 RG64#f3e1f0
  RG67#edbfdd V06#dcd9f1 RV013#ec7fd0 BV25#c5d1ed V112#b199da BV518#7060b7 V122#7c5ba8 B820#1b568e BGY221#0a4c6f BR71#ebe8e5
  BR03#f1e0e1 BR27#f3d6d2 BR64#ecdad3 BR75#e3d7ce BR510#bea49d BR119#96777d BR314#c89989 BR313#b4806d BR617#a55456 BGY00#e7eaf2
  CG06#d5d9e1 YGY61#f3efec YGY33#f3e4d2 YGY46#ebd5b4 BR813#e5af82 BR512#997b6c BR215#b6776d BR011#e38d8c BR322#523d3d GG16#d1d4d1
  GG30#edf1f4 GG36#bcced0 GG46#98c0c7 BV03#b7cce5 GG58#b4dce1 BGY87#a8d5e4 BGY85#c8e2e9 BGY28#97bbce GG418#52a6ab 101#fbfbfb
  CG310#b1c3d1 CG116#b7c3d2 CG417#5a7994 CG211#b4c2cf BGY020#42586d 120#232026 N01#fe9cb9 N03#ffb671 N04#bcf1c0
`;

const readChart = (text) =>
  text
    .trim()
    .split(/\s+/)
    .map((entry) => {
      const [code, colour] = entry.split("#");
      return { code, hex: "#" + colour, look: look("#" + colour) };
    });

/** Every marker set the app knows. "brand" is the short name that goes on their list and on the printed page. */
export const MARKER_SETS = [{ name: "Ohuhu Kahuku", brand: "Ohuhu", markers: readChart(KAHUKU) }];

/** The few closest markers in a set, nearest first. */
export function closestMarkers(hex, markers, count = 6) {
  const wanted = look(hex);
  return markers
    .map((marker) => ({ marker, away: difference(wanted, marker.look) }))
    .sort((a, b) => a.away - b.away)
    .slice(0, count)
    .map(({ marker }) => marker);
}

/** How a marker differs from the colour they want, in a painter's words: "A bit lighter", "Darker, warmer". */
export function compare(wanted, marker) {
  const away = difference(wanted, marker);
  if (away < 2.2) return "Very close";
  const lighter = marker[0] - wanted[0];
  const brighter = Math.hypot(marker[1], marker[2]) - Math.hypot(wanted[1], wanted[2]);
  const warmer = marker[1] + marker[2] - (wanted[1] + wanted[2]);
  // Each entry: how much it matters, and the word for it. Tiny differences aren't worth a word.
  const words = [
    [Math.abs(lighter), 0.018, 1, lighter > 0 ? "lighter" : "darker"],
    [Math.abs(brighter), 0.016, 1.2, brighter > 0 ? "brighter" : "softer"],
    [Math.abs(warmer), 0.022, 0.8, warmer > 0 ? "warmer" : "cooler"],
  ]
    .filter(([amount, least]) => amount > least)
    .sort((a, b) => b[0] * b[2] - a[0] * a[2])
    .slice(0, away < 6 ? 1 : 2)
    .map(([, , , word]) => word)
    .join(", ");
  if (!words) return "Close";
  if (away < 6) return "A bit " + words;
  return away < 13 ? words[0].toUpperCase() + words.slice(1) : "Much " + words;
}
