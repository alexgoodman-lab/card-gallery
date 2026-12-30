/*
 * Paint this: the slow picture work, kept off the main thread so the screen never freezes while they draw.
 *
 * Messages in:   { job: "strengths", pixels, width, height }                    remembers the picture's lines
 *                { job: "details", allowed, detail, number }                    picks the ones to show
 * Messages out:  { job, ... } with the result, or { job, error }
 */
import { detailPaths, findStrengths } from "./paint-lines.js";

let picture = null;

onmessage = ({ data }) => {
  try {
    if (data.job === "strengths") {
      const { pixels, width, height } = data;
      picture = { width, height, strengths: findStrengths(pixels, width, height) };
      postMessage({ job: data.job });
    } else if (data.job === "details") {
      const paths = detailPaths(picture.strengths, data.allowed, picture.width, picture.height, data.detail);
      postMessage({ job: data.job, number: data.number, paths });
    }
  } catch (error) {
    postMessage({ job: data.job, number: data.number, error: String(error) });
  }
};
