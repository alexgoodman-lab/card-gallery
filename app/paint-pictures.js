/*
 * Paint this: bringing in pictures of their own, to paint or as a photo of a finished piece.
 */
import { straighten } from "./paint-straighten.js";
import { makeCanvas } from "./paint-work.js";

const LONGEST_SIDE = 1800;
const LONGEST_TO_STRAIGHTEN = 3000; // more to start with, because only part of the photo is kept
const PICTURE_NAME = /\.(jpe?g|png|webp|heic|gif|avif)$/i;

/** A copy of a picture on a canvas, no bigger than it needs to be. */
function sized(picture, width, height, longest) {
  const ratio = Math.min(1, longest / Math.max(width, height));
  const canvas = makeCanvas(width * ratio, height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingQuality = "high";
  ctx.fillStyle = "#fff"; // JPG has no see-through, which would otherwise turn black
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(picture, 0, 0, canvas.width, canvas.height);
  return canvas;
}

/**
 * Sends one picture to the server, made smaller if it's huge and turned the right way up. Something new to paint can
 * be straightened first.
 *   finishedId   set when it's a photo of that finished painting, rather than something new to paint
 * Resolves to the server's answer, or null if it couldn't be used.
 */
export async function bringPicture(file, finishedId) {
  if (!file || (!/^image\//.test(file.type) && !PICTURE_NAME.test(file.name || ""))) {
    toast("That isn't a picture");
    return null;
  }
  toast("Bringing it in…");
  const address = URL.createObjectURL(file);
  try {
    const image = await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = reject;
      img.src = address;
    });
    const { naturalWidth: width, naturalHeight: height } = image;
    let canvas = sized(image, width, height, finishedId ? LONGEST_SIDE : LONGEST_TO_STRAIGHTEN);
    if (!finishedId) {
      $("toast").classList.remove("on");
      canvas = await straighten(canvas, LONGEST_SIDE);
      if (!canvas) return null;
      toast("Bringing it in…");
      canvas = sized(canvas, canvas.width, canvas.height, LONGEST_SIDE);
    }
    const longest = Math.max(canvas.width, canvas.height);
    const answer = await api("paintpic", { image: canvas.toDataURL("image/jpeg", 0.92), photo: finishedId });
    if (!finishedId && longest < 350) toast("That's a small picture, so the outline may be rough. A bigger copy works better.");
    else $("toast").classList.remove("on");
    return answer;
  } catch (error) {
    toast((error && error.say) || "That picture couldn't be opened. Try a JPG or PNG.");
    return null;
  } finally {
    URL.revokeObjectURL(address);
  }
}

const startPainting = (answer) => answer && go("paint/" + answer.id);

/** Opens their photos. By default the picture they pick goes straight to the desk. */
export function choosePicture(finishedId, then = startPainting) {
  const input = el("input", { type: "file", accept: "image/*", hidden: true });
  input.onchange = async () => {
    input.remove();
    if (!input.files.length) return;
    const answer = await bringPicture(input.files[0], finishedId);
    if (answer) then(answer);
  };
  input.oncancel = () => input.remove();
  document.body.append(input); // Safari ignores a file box that isn't on the page
  input.click();
}

/** On their Mac: copy a picture anywhere and paste it, or drag a file in. Works for as long as "box" is on the page. */
export function acceptPictures(box) {
  const page = document.documentElement;
  const stop = new AbortController();
  const listen = (type, handler) =>
    addEventListener(
      type,
      (event) => {
        if (box.isConnected) return handler(event);
        page.classList.remove("dropping");
        stop.abort();
      },
      { signal: stop.signal },
    );

  listen("paste", (event) => {
    const files = event.clipboardData ? [...event.clipboardData.files] : [];
    const picture = files.find((file) => file.type.startsWith("image/"));
    if (!picture || $("ask").open) return; // one at a time
    event.preventDefault();
    bringPicture(picture).then(startPainting);
  });
  listen("dragover", (event) => {
    if (![...event.dataTransfer.types].some((type) => type === "Files" || type === "text/uri-list")) return;
    event.preventDefault();
    page.classList.add("dropping");
  });
  listen("dragleave", (event) => {
    if (!event.relatedTarget) page.classList.remove("dropping");
  });
  listen("drop", (event) => {
    event.preventDefault();
    page.classList.remove("dropping");
    const [picture] = event.dataTransfer.files;
    if ($("ask").open) return;
    if (picture) bringPicture(picture).then(startPainting);
    else toast("Save that picture first, then drop the file here");
  });
}
