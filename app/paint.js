/*
 * Paint this: turns a card, or any picture, into clean lines to print and transfer, with matching marker colours.
 *
 * This is the front door. app.js loads it the first time it's needed, and uses only what's exported here.
 *
 *   paint-desk.js       the painting screen: the big picture, fingers and mouse, tabs, saving a draft
 *   paint-panels.js     the Outline, Size and Colours tabs
 *   paint-print.js      the Print tab, the printed pages and the Photoshop files
 *   paint-easel.js      the Painting list in Loved, and sizes to paint on
 *   paint-pictures.js   bringing in pictures of their own
 *   paint-straighten.js  straightening a photo taken at an angle
 *   paint-work.js       one painting: its characters, lines, placement, undo and saving
 *   paint-lines.js      the maths that turns pictures into lines
 *   paint-worker.js     runs the slow part of that maths in the background
 *   paint-colour.js     colour names and marker charts (add new marker sets here)
 *   paint-parts.js      small building blocks: chips, switches, sliders, the pop-up sheet
 */
export { page } from "./paint-desk.js";
export { easel, papersizes } from "./paint-easel.js";
