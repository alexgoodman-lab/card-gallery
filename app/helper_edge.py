"""The edge finder's thinking part: a card picture and a rough loop in, the exact shape of the character out.

It uses two ready-made models, both free for any use (Apache-2.0):

    SAM 2.1 small   finds the edge of whatever is pointed at. "look" studies a picture once, which takes a few
                    seconds. "cut" then answers questions about it in a fraction of a second.
    PP-OCRv3        finds printed words, so lettering never ends up in their tracing.

helper.py starts serve() in a process of its own. Everything here is measured as a fraction of the picture, from 0 at
the left or top to 1 at the right or bottom, so the picture's real size never matters.
"""

import collections
import io
import os

GRID = 256  # the models answer on a grid this many cells across and down
LOOK_SIZE = 1024  # and look at pictures this many pixels square
WORDS_WIDE, WORDS_HIGH = 184, 256  # cells in the lettering map, the same shape as a card
REMEMBER = 6  # pictures kept ready, at about 20 MB each
BICUBIC = 3  # the picture library's number for its smoothest way of resizing


class EdgeFinder:
    def __init__(self, models):
        import numpy as np
        import onnxruntime as ort

        ort.set_default_logger_severity(3)

        options = ort.SessionOptions()
        # Left to itself it counts every core in the machine, including ones this container isn't allowed to use.
        options.intra_op_num_threads = min(6, os.process_cpu_count() or 1)

        def load(name):
            return ort.InferenceSession(os.path.join(models, name), options, providers=["CPUExecutionProvider"])

        self.np = np
        self.look_model, self.cut_model, self.words_model = load("look.onnx"), load("cut.onnx"), load("words.onnx")
        self.seen = collections.OrderedDict()  # picture's key: (what the model saw, where the words are)

    # ---------- studying a picture ----------

    def look(self, key, data):
        picture = open_flat(data)
        self.seen[key] = (self.study(picture), self.find_words(picture))
        while len(self.seen) > REMEMBER:
            self.seen.popitem(last=False)

    def study(self, picture):
        np = self.np
        usual, spread = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)
        pixels = np.asarray(picture.resize((LOOK_SIZE, LOOK_SIZE), BICUBIC), np.float32) / 255
        pixels = (pixels - usual) / spread
        return self.look_model.run(None, {"image": pixels.transpose(2, 0, 1)[None]})

    def find_words(self, picture):
        """A map of printed lettering, one bit for each cell, with a little room around every word."""
        np = self.np
        cell = 4
        pixels = np.asarray(picture.resize((WORDS_WIDE * cell, WORDS_HIGH * cell), BICUBIC), np.float32)
        pixels = pixels[..., ::-1] / 127.5 - 1  # this model wants blue first
        name = self.words_model.get_inputs()[0].name
        likely = self.words_model.run(None, {name: pixels.transpose(2, 0, 1)[None].copy()})[0][0, 0] > 0.3
        cells = likely.reshape(WORDS_HIGH, cell, WORDS_WIDE, cell).any(axis=(1, 3))
        return np.packbits(spread_out(np, cells, 2)).tobytes()

    # ---------- cutting out a character ----------

    def cut(self, key, loop, taps):
        """The character inside a loop, as a soft grid of bytes. Over 128 is inside.

        taps are places they marked afterwards: (x, y, 1) for "this belongs", (x, y, 0) for "leave this out".
        """
        np = self.np
        self.seen.move_to_end(key)
        features = self.seen[key][0]
        points = np.clip(np.array(loop, np.float32).reshape(-1, 2), 0, 1)
        low, high = points.min(0), points.max(0)
        area, low, high = self.search_area(points, low, high, taps)
        wanted = [tap for tap in taps if tap[2]]

        # People circle a little outside the thing they mean, so start with a slightly smaller box.
        span = high - low
        inset = np.minimum((0.048, 0.034), span * 0.12)
        box = low + inset, high - inset
        shape = self.ask(features, area, box, [], None)
        shape = self.ask(features, area, box, [], shape)

        # Now that it roughly knows the shape, ask again with a box that fits it. This forgives very loose loops.
        found = self.box_around(shape, area)
        if found:
            most = np.minimum((0.095, 0.068), span * 0.25)  # but don't let one bad guess shrink it far
            box = np.clip(found[0], low, low + most), np.clip(found[1], high - most, high)
            for x, y, _ in wanted:
                box = np.minimum(box[0], (x, y)), np.maximum(box[1], (x, y))
            shape = self.ask(features, area, box, [], shape)

        for count in range(1, len(taps) + 1):
            shape = self.ask(features, area, box, taps[:count], shape)

        shape = np.where(spread_out(np, area, 1), shape, np.minimum(shape, -6))  # nothing beyond their loop
        return np.clip(np.rint(shape * 16 + 128), 0, 255).astype(np.uint8).tobytes()

    def search_area(self, points, low, high, taps):
        """Where the character may be: inside their loop, plus a patch around anything they added outside it."""
        from PIL import Image, ImageDraw

        np = self.np
        area = Image.new("1", (GRID, GRID))
        draw = ImageDraw.Draw(area)
        draw.polygon([(float(x) * GRID, float(y) * GRID) for x, y in points], fill=1, outline=1)
        reach = max(10 / GRID, 0.16 * float(max(high - low)))
        for x, y, belongs in taps:
            if belongs and not area.getpixel(cell_at(x, y)):
                patch = [(x - reach) * GRID, (y - reach) * GRID, (x + reach) * GRID, (y + reach) * GRID]
                draw.ellipse(patch, fill=1)
                low = np.minimum(low, (x - reach / 2, y - reach / 2))
                high = np.maximum(high, (x + reach / 2, y + reach / 2))
        return np.asarray(area), np.clip(low, 0, 1), np.clip(high, 0, 1)

    def ask(self, features, area, box, taps, before):
        """One question for the model. It gives three answers; this keeps the one that best fits their loop and taps."""
        np = self.np
        places = [box[0], box[1], *((x, y) for x, y, _ in taps)]
        kinds = [2, 3, *(int(bool(belongs)) for *_, belongs in taps)]  # 2 and 3 are the box's corners
        nothing = np.zeros((1, 1, GRID, GRID), np.float32)
        shapes, scores = self.cut_model.run(
            None,
            {
                "image_embed": features[2],
                "high_res_feats_0": features[0],
                "high_res_feats_1": features[1],
                "point_coords": np.array([places], np.float32) * LOOK_SIZE,
                "point_labels": np.array([kinds], np.float32),
                "mask_input": nothing if before is None else before[None, None],
                "has_mask_input": np.array([before is not None], np.float32),
            },
        )
        good_size = max(1, 0.62 * area.sum())

        def fit(shape, score):
            on = shape > 0
            fills = min(1, (on & area).sum() / good_size)
            spills = (on & ~area).sum() / max(1, on.sum())
            agrees = sum(bool(on[cell_at(x, y)[::-1]]) == bool(belongs) for x, y, belongs in taps)
            return float(score) + 0.6 * fills - spills + 0.5 * agrees

        return max(zip(shapes[0], scores[0], strict=True), key=lambda answer: fit(*answer))[0].astype(np.float32)

    def box_around(self, shape, area):
        """The box that holds the main parts of a shape, ignoring stray specks. None if there's hardly anything."""
        np = self.np
        rows, columns = np.nonzero(main_parts(np, (shape > 0) & area))
        if len(rows) < 30:
            return None
        margin = np.array((0.003, 0.002))
        return (
            np.array((columns.min(), rows.min())) / GRID - margin,
            np.array((columns.max() + 1, rows.max() + 1)) / GRID + margin,
        )


# ---------- small tools ----------


def open_flat(data):
    """Opens a picture, putting white behind anything see-through."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 40_000_000
    picture = Image.open(io.BytesIO(data))
    picture.load()
    if picture.mode in ("RGBA", "LA", "P"):
        picture = picture.convert("RGBA")
        white = Image.new("RGBA", picture.size, "white")
        white.alpha_composite(picture)
        picture = white
    return picture.convert("RGB")


def cell_at(x, y):
    """The (column, row) of a place on the grid."""
    return tuple(min(GRID - 1, max(0, int(v * GRID))) for v in (x, y))


def spread_out(np, cells, reach):
    """Grows every marked cell by "reach" in all directions."""
    high, wide = cells.shape
    padded = np.pad(cells, reach)
    steps = range(2 * reach + 1)
    return np.logical_or.reduce([padded[y : y + high, x : x + wide] for y in steps for x in steps])


def main_parts(np, on):
    """Keeps the biggest connected part, and any others at least 4% of its size."""
    left = set(np.flatnonzero(on).tolist())
    parts = []
    while left:
        part = [left.pop()]
        for cell in part:  # grows while it's being read
            row = cell // GRID
            for near in (cell - GRID, cell + GRID, cell - 1, cell + 1):
                if near in left and (near // GRID == row or abs(near - cell) == GRID):
                    left.remove(near)
                    part.append(near)
        parts.append(part)
    result = np.zeros(GRID * GRID, bool)
    most = max(map(len, parts), default=0)
    for part in parts:
        if len(part) >= 0.04 * most:
            result[part] = True
    return result.reshape(GRID, GRID)


# ---------- answering the gallery ----------


def serve(pipe, models):
    """Runs until the other end of the pipe closes. Each job is {key, picture, loop, taps}; see helper.py."""
    finder = EdgeFinder(models)
    pipe.send("up")
    while True:
        try:
            job = pipe.recv()
        except (EOFError, OSError):
            return
        try:
            pipe.send(answer(finder, job))
        except Exception as e:  # one bad picture mustn't stop the next one
            pipe.send({"error": repr(e)[:300]})


def answer(finder, job):
    key = job["key"]
    if key not in finder.seen:
        if not job.get("picture"):
            return {"need": True}
        finder.look(key, job["picture"])
    if job.get("loop"):
        return {"edge": finder.cut(key, job["loop"], job.get("taps") or [])}
    return {"words": finder.seen[key][1]}
