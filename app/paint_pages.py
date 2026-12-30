"""Paint this: the pages they print, as PDF files at true size.

Lengths are in millimetres. Positions on what they're painting are measured from its top left corner, going down, the
way the screen does it. Positions on paper are measured from the bottom left corner, going up, the way PDF does it.
"""

import re
import secrets
import threading
import time
import zlib

from paint import JPEG, PNG, jpeg_size, numbers, picture_bytes, size, words

MM = 72 / 25.4  # PDF's own unit is the point, 72 to an inch
PAGE = (215.9, 279.4)  # Letter
EDGE = 9  # the strip most printers can't reach
FOOT = 15  # room for the ruler at the bottom
SEAM = 12  # how much neighbouring sheets overlap
MOST_SHEETS = 30
MOST_POINTS = 900_000

KEEP_FILES = 3600  # seconds a finished file can be opened for
MOST_FILES = 8

files = {}  # token: (name, kind, bytes, when)
lock = threading.Lock()


def make(body):
    """What the Print tab asks for: a picture, a page count, or the pages themselves."""
    name = words(body.get("name"), 60) or "Painting"
    if body.get("kind") == "png":
        return keep(name + ".png", "image/png", picture_bytes(body.get("image"), PNG))

    wide, high = size(body.get("w")), size(body.get("h"))
    lines = read_lines(body)
    faded = picture_bytes(body["image"], JPEG) if body.get("image") else None
    if not lines and not faded:
        raise ValueError("There's nothing to print yet. Circle a character first.")
    sheets = Sheets(wide, high, lines, bool(faded))
    if body.get("kind") == "count":
        return {"sheets": len(sheets.used), "blank": sheets.columns * sheets.rows - len(sheets.used)}
    if len(sheets.used) > MOST_SHEETS:
        raise ValueError("That would take %d sheets. Try a smaller size." % len(sheets.used))

    paper = Paper()
    tracing_pages(paper, sheets, name, lines, faded)
    if body.get("page"):
        picture_page(paper, name, picture_bytes(body["page"], JPEG))
    if body.get("swatches") and body.get("colours"):
        colour_page(paper, name, body["colours"][:24])
    return keep(name + ".pdf", "application/pdf", paper.finish())


def keep(name, kind, data):
    """Holds a finished file in memory for an hour and returns where to get it."""
    token = secrets.token_urlsafe(9)
    name = re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip()[:70] or "painting"
    with lock:
        for old in [key for key, file in files.items() if time.time() - file[3] > KEEP_FILES]:
            del files[old]
        while len(files) >= MOST_FILES:
            del files[min(files, key=lambda key: files[key][3])]
        files[token] = (name, kind, data, time.time())
    return {"url": "/paint/file/" + token, "name": name}


def read_lines(body):
    """Their lines as [(colour, thickness, paths)], where a path is [x, y, x, y, ...]."""
    groups, count = [], 0
    for group in (body.get("lines") or [])[:12]:
        colour = [value / 255 for value in numbers(group.get("rgb"), 3, 0, 255)]
        if len(colour) != 3:
            raise ValueError("That didn't make sense.")
        paths = []
        for path in group.get("d") or []:
            count += len(path)
            if count > MOST_POINTS:
                raise ValueError("That's too many lines for one print. Turn Detail down a little.")
            if len(path) >= 4 and len(path) % 2 == 0:
                paths.append(numbers(path, MOST_POINTS, -5000, 5000))
        if paths:
            groups.append((colour, min(6.0, max(0.05, float(group.get("w") or 0.5))), paths))
    return groups


# ---------- which sheets ----------


class Sheets:
    """How the art is split over sheets of paper: upright or sideways, whichever uses fewer. Blank ones are left out."""

    def __init__(self, wide, high, lines, has_picture):
        self.wide, self.high = wide, high
        points = [(path[i], path[i + 1]) for _, _, paths in lines for path in paths for i in range(0, len(path), 2)]
        points = [(x, y) for x, y in points if 0 <= x <= wide and 0 <= y <= high]
        options = [self.try_paper(paper, points, has_picture, bool(lines)) for paper in (PAGE, PAGE[::-1])]
        best = min(options, key=lambda option: (len(option["used"]), option["columns"] * option["rows"]))
        self.paper, self.room = best["paper"], best["room"]
        self.columns, self.rows, self.used = best["columns"], best["rows"], best["used"]
        self.many = self.columns * self.rows > 1

    def try_paper(self, paper, points, has_picture, has_lines):
        room = paper[0] - 2 * EDGE, paper[1] - 2 * EDGE - FOOT
        columns, rows = how_many(self.wide, room[0]), how_many(self.high, room[1])
        every = [(row, column) for row in range(rows) for column in range(columns)]
        used = every
        if has_lines and len(every) > 1:

            def sheet_at(x, y):
                """Each spot belongs to one sheet, split down the middle of the overlaps."""
                column, row = ((v - SEAM / 2) // (r - SEAM) for v, r in zip((x, y), room, strict=True))
                return min(rows - 1, max(0, int(row))), min(columns - 1, max(0, int(column)))

            needed = {sheet_at(x, y) for x, y in points}
            if has_picture and needed:  # the picture fills the space between the lines too
                needed_rows, needed_columns = zip(*needed, strict=True)
                needed = {
                    (row, column)
                    for row in range(min(needed_rows), max(needed_rows) + 1)
                    for column in range(min(needed_columns), max(needed_columns) + 1)
                }
            used = [sheet for sheet in every if sheet in needed] or every[:1]
        return {"paper": paper, "room": room, "columns": columns, "rows": rows, "used": used}

    def seams(self):
        """Where to cut: the middle of every overlap, across and down."""
        across = [i * (self.room[0] - SEAM) + SEAM / 2 for i in range(1, self.columns)]
        down = [i * (self.room[1] - SEAM) + SEAM / 2 for i in range(1, self.rows)]
        return across, down

    def crosses(self):
        """Marks along the seams that appear on both sheets, so they can be lined up exactly."""
        across, down = self.seams()
        on_across = [(x, self.high * k / (self.rows * 3)) for x in across for k in range(1, self.rows * 3)]
        on_down = [(self.wide * k / (self.columns * 3), y) for y in down for k in range(1, self.columns * 3)]
        return on_across + on_down


def how_many(length, room):
    """Sheets needed to cover a length, given that each one after the first overlaps the last."""
    return 1 if length <= room else int(-(-(length - SEAM) // (room - SEAM)))


# ---------- the PDF format ----------


class Paper:
    """Just enough of the PDF format for lines, words, boxes and pictures."""

    def __init__(self):
        font = b"<</Type/Font/Subtype/Type1/BaseFont/%s/Encoding/WinAnsiEncoding>>"
        # The first two are the catalogue and the page list, filled in at the end.
        self.objects = [b"", b"", font % b"Helvetica", font % b"Helvetica-Bold"]
        self.pages = []

    def add(self, head, data=None):
        """Adds an object and returns its number. "head" ends in ">>", and the data's length is put inside it."""
        if data is not None:
            head = head[:-2] + b"/Length %d>>\nstream\n" % len(data) + data + b"\nendstream"
        self.objects.append(head)
        return len(self.objects)

    def add_picture(self, jpeg):
        wide, high, channels = jpeg_size(jpeg)
        space = b"DeviceGray" if channels == 1 else b"DeviceRGB"
        head = b"<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/%s/BitsPerComponent 8/Filter/DCTDecode>>"
        return self.add(head % (wide, high, space), jpeg)

    def add_page(self, paper, drawing, picture=0):
        content = self.add(b"<</Filter/FlateDecode>>", zlib.compress("\n".join(drawing).encode("cp1252", "replace")))
        extra = b"/XObject<</P %d 0 R>>" % picture if picture else b""
        head = b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %.3f %.3f]/Contents %d 0 R/Resources<</Font<</F 3 0 R/B 4 0 R>>%s>>>>"
        self.pages.append(self.add(head % (paper[0] * MM, paper[1] * MM, content, extra)))

    def finish(self):
        # "PrintScaling None" asks for 100% rather than "Fit to page".
        self.objects[0] = b"<</Type/Catalog/Pages 2 0 R/ViewerPreferences<</PrintScaling/None>>>>"
        kids = b" ".join(b"%d 0 R" % page for page in self.pages)
        self.objects[1] = b"<</Type/Pages/Count %d/Kids[%s]>>" % (len(self.pages), kids)
        out, places = bytearray(b"%PDF-1.6\n%\xe2\xe3\xcf\xd3\n"), []
        for number, item in enumerate(self.objects, 1):
            places.append(len(out))
            out += b"%d 0 obj\n" % number + item + b"\nendobj\n"
        table = len(out)
        count = len(places) + 1
        out += b"xref\n0 %d\n0000000000 65535 f \n" % count
        out += b"".join(b"%010d 00000 n \n" % place for place in places)
        out += b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (count, table)
        return bytes(out)


def text(x, y, say, points=9, bold=False, grey=0.25):
    safe = str(say).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return "BT %.2f g /%s %.1f Tf %.2f %.2f Td (%s) Tj ET" % (grey, "B" if bold else "F", points, x * MM, y * MM, safe)


def line(x, y, x2, y2, grey=0.35, thick=0.4, dash=""):
    return "%.2f G %.2f w [%s] 0 d %.2f %.2f m %.2f %.2f l S" % (grey, thick, dash, x * MM, y * MM, x2 * MM, y2 * MM)


def box(x, y, wide, high, grey=0.7, thick=0.6):
    return "%.2f G %.2f w [] 0 d %.2f %.2f %.2f %.2f re S" % (grey, thick, x * MM, y * MM, wide * MM, high * MM)


def fill(x, y, wide, high, rgb):
    return "%.3f %.3f %.3f rg %.2f %.2f %.2f %.2f re f" % (*rgb, x * MM, y * MM, wide * MM, high * MM)


def place_picture(x, y, wide, high):
    return "q %.3f 0 0 %.3f %.3f %.3f cm /P Do Q" % (wide * MM, high * MM, x * MM, y * MM)


# ---------- the pages they trace ----------


def tracing_pages(paper, sheets, name, lines, faded):
    picture = paper.add_picture(faded) if faded else 0
    for number, sheet in enumerate(sheets.used, 1):
        drawing = art_on_sheet(sheets, sheet, lines, picture) + foot_of_sheet(sheets, sheet, name, number)
        paper.add_page(sheets.paper, drawing, picture)


def art_on_sheet(sheets, sheet, lines, picture):
    """This sheet's part of the art, with everything needed to line it up."""
    row, column = sheet
    room_wide, room_high = sheets.room
    paper_wide, paper_high = sheets.paper
    # The part of the art this sheet shows
    part_x, part_y = column * (room_wide - SEAM), row * (room_high - SEAM)
    wide, high = min(room_wide, sheets.wide - part_x), min(room_high, sheets.high - part_y)
    # and where that goes on the paper: in the corner if it joins others, or centred if it's alone.
    left = EDGE if sheets.many else (paper_wide - wide) / 2
    top = paper_high - EDGE - (0 if sheets.many else (room_high - high) / 2)

    def across(x):
        return left + x - part_x

    def up(y):
        return top - (y - part_y)

    def is_near(x, y, x2, y2, margin):
        """Does this box touch the part on this sheet?"""
        return x2 >= part_x - margin and x <= part_x + wide + margin and y2 >= part_y - margin and y <= part_y + high + margin

    drawing = ["q %.3f %.3f %.3f %.3f re W n" % (left * MM, (top - high) * MM, wide * MM, high * MM)]  # nothing outside this
    if picture:
        drawing.append(place_picture(across(0), up(sheets.high), sheets.wide, sheets.high))
    for colour, thickness, paths in lines:
        drawing.append("%.3f %.3f %.3f RG %.3f w 1 J 1 j [] 0 d" % (*colour, thickness * MM))
        for path in paths:
            xs, ys = path[::2], path[1::2]
            if not is_near(min(xs), min(ys), max(xs), max(ys), 5):
                continue
            points = ["%.2f %.2f" % (across(x) * MM, up(y) * MM) for x, y in zip(xs, ys, strict=True)]
            is_closed = path[:2] == path[-2:]
            drawing.append(points[0] + " m " + " ".join(p + " l" for p in points[1:]) + (" h S" if is_closed else " S"))
    drawing.append("0 J 0 j")

    for x, y in sheets.crosses():
        if is_near(x, y, x, y, 4):
            drawing.append(line(across(x) - 3, up(y), across(x) + 3, up(y), 0.45, 0.5))
            drawing.append(line(across(x), up(y) - 3, across(x), up(y) + 3, 0.45, 0.5))
    seams_across, seams_down = sheets.seams()
    drawing += [line(across(x), top, across(x), top - high, 0.7, 0.3, "3 3") for x in seams_across if part_x < x < part_x + wide]
    drawing += [line(left, up(y), left + wide, up(y), 0.7, 0.3, "3 3") for y in seams_down if part_y < y < part_y + high]

    # The edge of the thing being painted, with a mark at the middle of each side for placing it.
    drawing.append(box(across(0) + 0.1, up(sheets.high) + 0.1, sheets.wide - 0.2, sheets.high - 0.2, 0.8, 0.4))
    middle_x, middle_y, mark = sheets.wide / 2, sheets.high / 2, 5
    for x, y, x2, y2 in (
        (middle_x, 0, middle_x, mark),
        (middle_x, sheets.high - mark, middle_x, sheets.high),
        (0, middle_y, mark, middle_y),
        (sheets.wide - mark, middle_y, sheets.wide, middle_y),
    ):
        drawing.append(line(across(x), up(y), across(x2), up(y2), 0.45, 0.6))
    drawing.append("Q")
    return drawing


def foot_of_sheet(sheets, sheet, name, number):
    """A ruler to check the size, which sheet this is, and a little map of how they fit together."""
    y = EDGE + 3
    drawing = [line(EDGE, y, EDGE + 50, y, 0, 0.8)]
    for cm in range(6):
        tall = 2 if cm in (0, 5) else 1.2
        drawing.append(line(EDGE + cm * 10, y - tall, EDGE + cm * 10, y + tall, 0, 0.6))
    drawing.append(text(EDGE, y + 3.6, "This line should measure 5 cm. If it doesn't, print again at 100%."))
    count = len(sheets.used)
    title = "%s, sheet %d of %d" % (name, number, count) if count > 1 else name
    drawing.append(text(EDGE + 55, y - 1.2, title, bold=True))
    if not sheets.many:
        return drawing

    alone = "The rest of the space is empty, so this is the only sheet."
    together = "Cut along a dotted line, then line up the crosses."
    drawing.append(text(EDGE + 55, y - 5, together if count > 1 else alone, 8, grey=0.4))
    step, square = 5, 4.4
    for row in range(sheets.rows):
        for column in range(sheets.columns):
            x = sheets.paper[0] - EDGE - (sheets.columns - column) * step
            bottom = EDGE - 2 + (sheets.rows - 1 - row) * step
            if (row, column) == sheet:
                drawing.append(fill(x, bottom, square, square, (0.3, 0.3, 0.3)))
            drawing.append(box(x, bottom, square, square, 0.55 if (row, column) in sheets.used else 0.85, 0.5))
    return drawing


# ---------- extra pages ----------


def picture_page(paper, name, jpeg):
    """The art in full colour, to check against while they paint."""
    wide, high, _ = jpeg_size(jpeg)
    scale = min((PAGE[0] - 30) / wide, (PAGE[1] - 50) / high)
    wide, high = wide * scale, high * scale
    title = text(15, PAGE[1] - 18, name + ": the picture", 14, True, 0.1)
    paper.add_page(PAGE, [title, place_picture((PAGE[0] - wide) / 2, PAGE[1] - 26 - high, wide, high)], paper.add_picture(jpeg))


def colour_page(paper, name, colours):
    """Every colour they kept, with its marker and a line to write on."""
    wide, high = PAGE
    drawing = [
        text(15, high - 20, name + ": colours", 16, True, 0.1),
        text(15, high - 27, "Printers fade colours, so trust the app over this page. Write the marker you used on each line."),
    ]
    for i, colour in enumerate(colours):
        row, column = divmod(i, 2)
        x, y = 15 + column * 95, high - 52 - row * 19
        code = str(colour.get("hex", ""))
        if not re.match(r"^#[0-9a-fA-F]{6}$", code):
            continue
        rgb = [int(code[k : k + 2], 16) / 255 for k in (1, 3, 5)]
        drawing += [
            fill(x, y, 15, 13, rgb),
            box(x, y, 15, 13),
            text(x + 19, y + 8.5, "%d. %s" % (i + 1, words(colour.get("name"), 26)), bold=True),
            text(x + 19, y + 4, words(colour.get("marker"), 30)),
            line(x + 19, y + 1.5, x + 88, y + 1.5, 0.7),
        ]
    paper.add_page(PAGE, drawing)
