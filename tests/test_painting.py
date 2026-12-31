"""Paint this, from the painter's side: a phone, a MacBook, and everything that can go wrong. Run it from the folder above tests.

It starts its own copy of the app with stand-ins for every outside site, so nothing real is touched.
"""

import base64
import gzip
import io
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pypdfium2 as pdfium
from PIL import Image
from playwright.sync_api import sync_playwright

APP, HELPER, DATA = "http://127.0.0.1:8090", "http://127.0.0.1:8092", "pt"
SITES = "http://127.0.0.1:9911"
CARD = "sv01-020"
bad = 0


def ok(good, what, detail=""):
    global bad
    bad += not good
    print("PASS" if good else "FAIL", what, "" if good else detail, flush=True)


def get(path, **headers):
    with urllib.request.urlopen(urllib.request.Request(APP + path, headers=headers)) as r:
        return r.read()


def post(path, body, base=APP):
    """Returns (status, answer)."""
    data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data, {"Content-Type": "application/json"})) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def saved(painting_id=CARD):
    return json.loads(get("/api/painting?id=" + painting_id))["state"]


def works():
    return {w["id"]: w for w in json.loads(get("/api/paint"))["works"]}


def helper(mode):
    post("/mode", mode, HELPER)


def picture(width, height, colour=(240, 240, 240)):
    """A plain picture with a red disc and a blue square, as a JPG."""
    from PIL import ImageDraw

    im = Image.new("RGB", (width, height), colour)
    d = ImageDraw.Draw(im)
    d.ellipse([width * 0.2, height * 0.2, width * 0.7, height * 0.6], fill=(200, 40, 40), outline=(20, 20, 20), width=max(1, width // 90))
    d.rectangle([width * 0.6, height * 0.7, width * 0.9, height * 0.9], fill=(40, 70, 200))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()


class Screen:
    """One browser page, with hands."""

    def __init__(self, browser, **options):
        self.context = browser.new_context(accept_downloads=True, **options)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

    def open(self, address, wait=".easel"):
        self.page.goto(APP + "/#" + address)
        self.page.wait_for_selector(wait)
        self.page.wait_for_timeout(500)

    def work(self, script):
        """Runs a script with w as the painting on the desk."""
        return self.page.evaluate("async () => { const w = (await import('/paint-work.js')).current; return " + script + " }")

    def spot(self, u, v):
        """Where a place on the picture (0 to 1 each way) is on the screen."""
        self.page.evaluate("scrollTo(0, 0)")
        box = self.page.locator(".easel").bounding_box()
        w, h = self.work("[w.width, w.height]")
        k = min((box["width"] - 20) / w, (box["height"] - 20) / h)
        return box["x"] + box["width"] / 2 + (u - 0.5) * w * k, box["y"] + box["height"] / 2 + (v - 0.5) * h * k

    def draw(self, *places, steps=5):
        mouse = self.page.mouse
        mouse.move(*self.spot(*places[0]))
        mouse.down()
        for place in places[1:]:
            mouse.move(*self.spot(*place), steps=steps)
        mouse.up()
        self.page.wait_for_timeout(120)

    def circle(self, u=0.5, v=0.35, r=0.25, settle=True):
        self.draw(*[(u + r * math.cos(a / 12 * math.tau), v + r * 0.7 * math.sin(a / 12 * math.tau)) for a in range(13)])
        if settle:
            self.settled()

    def tap(self, u, v):
        self.page.mouse.click(*self.spot(u, v))
        self.settled()

    def settled(self):
        self.page.wait_for_selector(".easel:not(.wait)")
        self.page.wait_for_timeout(120)

    def press(self, words, within=".deskpanel"):
        self.page.locator(within + " button", has_text=words).first.click()
        self.page.wait_for_timeout(150)

    def tab(self, name):
        self.press(name, ".desksegs")
        if name == "Print":  # its settings are folded away, so open them for whatever comes next
            self.page.evaluate("document.querySelector('.deskpanel .more')?.setAttribute('open', '')")

    def is_saved(self):
        self.page.wait_for_function("document.querySelector('.savedraft').textContent.startsWith('Saved')", timeout=9000)

    def toast(self):
        return self.page.locator("#toast").inner_text()

    def shot(self, name):
        self.page.screenshot(path=name)


SHAPE = "w.inside.reduce((a, b) => a + b, 0)"
KINDS = "w.lines.reduce((o, l) => (o[l.kind] = (o[l.kind] || 0) + 1, o), {})"


def phone_outline(s):
    q = s.page
    q.goto(APP + "/#card/" + CARD)
    q.wait_for_selector(".paintrow .chip")
    q.locator(".paintrow .chip", has_text="Paint this").click()
    q.wait_for_selector(".easel")
    q.wait_for_timeout(700)
    s.shot("p1.png")
    ok("rough loop" in q.locator(".lead").inner_text(), "opens ready to circle")
    ok(q.locator(".savedraft").inner_text() == "Save draft", "Save draft is at the top")
    s.tab("Size"), s.tab("Print"), s.tab("Colours"), s.tab("Outline")
    q.wait_for_timeout(1000)
    ok(CARD not in works(), "looking around saves nothing", works())
    s.draw((0.4, 0.4), (0.41, 0.41))
    ok("all the way around" in s.toast() and not s.work("w.state.characters.length"), "a stray touch isn't a loop")

    s.circle()
    s.is_saved()
    ok(s.work("w.outlines.length") == 1 and saved()["characters"], "circle finds an outline and saves it")
    ok(works()[CARD]["tile"].count("M") == 1 and not works()[CARD]["done"], "it's in the list with a drawing")
    s.shot("p2.png")
    whole = s.work(SHAPE)
    s.press("Add")
    s.tap(0.5, 0.62)
    more = s.work(SHAPE)
    ok(more > whole + 500, "Add by tap", (whole, more))
    s.draw((0.5, 0.6), (0.7, 0.7), (0.8, 0.7))
    brushed = s.work(SHAPE)
    ok(brushed > more + 500, "Add by brush", (more, brushed))
    s.press("Remove a part")
    s.tap(0.5, 0.35)
    fewer = s.work(SHAPE)
    ok(fewer < brushed - 500, "Leave out by tap", (brushed, fewer))
    s.draw((0.3, 0.3), (0.4, 0.45))
    least = s.work(SHAPE)
    ok(least < fewer - 200, "Leave out by brush", (fewer, least))
    s.press("Draw a line")
    s.draw((0.1, 0.9), (0.3, 0.8), (0.6, 0.9))
    ok(s.work(KINDS).get("pen") == 1, "Draw adds a line")
    before = s.work("w.lines.length")
    s.press("Erase a line")
    s.draw((0.3, 0.75), (0.3, 0.9))
    ok(s.work("w.lines.length") == before + 1, "Rub out splits a line in two", s.work(KINDS))
    s.shot("p3.png")
    final = s.work("w.snapshot()")
    for _ in range(7):
        s.page.locator(".deskhistory button").first.click()
    ok(s.work("w.state.characters.length") == 0 and q.locator(".lead").count() == 1, "Undo goes all the way back")
    s.shot("p3b.png")
    q.locator(".easel").focus()
    for _ in range(7):
        q.keyboard.press("Control+Shift+z")
    q.wait_for_timeout(300)
    ok(s.work("w.snapshot()") == final and s.work(SHAPE) == least, "Redo brings it all back exactly")
    s.press("Start over")
    ok(s.work("w.state.characters.length") == 0, "Start over clears it")
    q.locator("#toast button").click()
    q.wait_for_timeout(200)
    ok(s.work("w.snapshot()") == final, "and can be undone")
    s.is_saved()
    q.reload()
    q.wait_for_selector(".easel")
    q.wait_for_timeout(700)
    ok(s.work("w.snapshot()") == final and s.work(SHAPE) == least, "the same after closing the app")
    ok(s.page.locator(".savedraft").inner_text().startswith("Saved"), "and it says Saved")


def phone_lines(s):
    q = s.page
    s.press("Outline and details")
    q.wait_for_function("document.querySelector('.easelsay').hidden", timeout=30000)
    q.wait_for_timeout(300)
    middle = s.work(KINDS).get("detail", 0)
    slider = q.get_by_label("Detail", exact=True)

    def detail(value):
        slider.evaluate("(e, v) => { e.value = v; e.oninput(); e.onchange() }", value)
        q.wait_for_timeout(700)
        return s.work("w.lines.filter(l => l.kind === 'detail').reduce((n, l) => n + l.path.length, 0)")

    few, many = detail(2), detail(100)
    ok(middle > 0 and few < many, "Detail goes from fewer lines to more", (few, middle, many))
    detail(50)
    for value in range(0, 100, 4):
        slider.evaluate("(e, v) => { e.value = v; e.oninput() }", value)
    end = detail(50)
    ok(
        end == s.work("(await w.findDetails(), w.lines.filter(l => l.kind === 'detail').reduce((n, l) => n + l.path.length, 0))"),
        "fast sliding ends on the right lines",
    )
    q.locator(".item[role=switch]", has_text="Sticker border").click()
    q.wait_for_timeout(200)
    ok(s.work("w.state.border") == 2 and s.work(KINDS)["border"] >= 1, "sticker border, 2 mm on a card", s.work("w.state.border"))
    gap = s.work(
        """(() => { const o = w.lines.filter(l => l.kind === 'outline'), d = [];
        for (const { path: b } of w.lines.filter(l => l.kind === 'border')) for (let i = 0; i < b.length; i += 2) { let n = 1e9;
            for (const { path: p } of o) for (let k = 0; k < p.length - 2; k += 2) { const x = p[k], y = p[k + 1], dx = p[k + 2] - x, dy = p[k + 3] - y;
                const t = Math.max(0, Math.min(1, ((b[i] - x) * dx + (b[i + 1] - y) * dy) / (dx * dx + dy * dy || 1))); n = Math.min(n, Math.hypot(b[i] - x - t * dx, b[i + 1] - y - t * dy)) }
            d.push(n * w.state.scale) }
        return [Math.min(...d), Math.max(...d)] })()"""
    )
    ok(1.7 < gap[0] and gap[1] < 2.6, "the gap is even all the way round", gap)
    width = q.get_by_label("Border width")
    width.evaluate("e => { e.value = 3.5; e.oninput(); e.onchange() }")
    q.wait_for_timeout(300)
    q.locator(".item[role=switch]", has_text="Sticker border").click()
    q.locator(".item[role=switch]", has_text="Sticker border").click()
    ok(s.work("w.state.border") == 3.5, "off and on again remembers the width")
    s.shot("p4.png")
    s.press("Just the lines")
    s.shot("p5.png")
    s.press("On the picture")
    s.press("Whole picture")
    q.wait_for_timeout(700)
    s.shot("p6.png")
    ok(s.work("w.subject.w === w.width"), "whole picture uses the whole card")
    s.page.locator(".deskhistory button").first.click()
    ok(s.work("w.state.lines") == "details", "Undo covers which lines are shown")
    s.press("Outline only")
    s.press("Add another character")
    first = s.work("JSON.stringify(w.state.characters[0])")
    s.circle(0.5, 0.86, 0.12)
    s.shot("p6b.png")
    ok(s.work("w.state.characters.length") == 2, "a second character", (s.toast(), s.page.locator(".easel").bounding_box()))
    s.press("Remove a part")
    s.tap(0.5, 0.86)
    ok(
        s.work("w.state.characters[1].taps.length") == 1 and s.work("JSON.stringify(w.state.characters[0])") == first,
        "a tap only changes the one it's on",
    )
    s.is_saved()


def phone_size_and_colours(s):
    q = s.page
    s.tab("Size")
    s.press("Add a size")
    q.wait_for_selector(".trio3")
    q.locator(".plate input").first.fill("My binder")
    q.locator(".trio3 input").nth(0).fill("26,5")
    q.locator(".trio3 input").nth(1).fill("34.5")
    s.shot("p7.png")
    q.locator(".btn.main").click()
    q.wait_for_selector(".easel")
    s.is_saved()
    sizes = json.loads(get("/api/paint"))["sizes"]
    ok(sizes and (sizes[0]["w"], sizes[0]["h"]) == (265, 345), "a size in cm, comma or point", sizes)
    ok(
        saved()["surface"] == sizes[0]["id"] and q.locator(".desksegs [aria-selected=true]").inner_text() == "Size",
        "it's picked, back on Size",
    )
    s.shot("p8.png")
    q.wait_for_timeout(600)
    x = s.work("w.state.x")
    q.evaluate("scrollTo(0, 0)")
    q.mouse.move(195, 300)
    q.mouse.down()
    q.mouse.move(235, 300, steps=4)
    q.mouse.up()
    ok(
        s.work("w.state.x") > x + 10 and s.work("w.state.placed"),
        "drag moves it",
        (
            x,
            s.work("w.state.x"),
            q.locator(".easel").bounding_box(),
            q.evaluate("[document.elementFromPoint(195, 300).className, document.querySelector('.easel').dataset.tool]"),
        ),
    )
    s.press("Flip")
    ok(s.work("w.state.flip"), "flip")
    s.press("Flip")
    s.press("Fill the space")
    k = s.work("[w.subject.w * w.state.scale / w.surface.w, w.subject.h * w.state.scale / w.surface.h]")
    ok(min(k) > 0.999, "Fill it covers the space", k)
    s.press("Show it all")
    k = s.work("[w.subject.w * w.state.scale / w.surface.w, w.subject.h * w.state.scale / w.surface.h]")
    ok(max(k) < 1 and "The art is" in q.locator(".deskpanel").inner_text(), "Fit it in stays inside", k)

    s.tab("Colours")
    q.touchscreen.tap(*s.spot(0.5, 0.35))
    q.wait_for_selector(".bigcolour")
    ok(q.locator(".try").count() == 6, "six closest markers")
    code = q.locator(".try b").first.inner_text()
    q.locator(".try").first.click()
    ok(s.work("w.state.picks[0].marker") == "Ohuhu " + code, "tapping one keeps it")
    q.locator(".markernote").fill("ENMY Y3")
    ok(q.locator(".pots span").first.inner_text() == "ENMY Y3", "or type any marker")
    s.shot("p9.png")
    s.press("Find the main colours")
    found = s.work("w.state.picks.length")
    ok(3 <= found <= 14, "finds the main colours", found)
    s.is_saved()
    s.shot("p10.png")


def printed(s):
    q = s.page
    s.tab("Print")
    q.wait_for_function("/sheets?[ .]/.test(document.querySelector('.deskpanel .sum').textContent)")
    say = q.locator(".deskpanel .sum").first.inner_text()
    ok("sheets, with marks" in say, "says how many sheets", say)
    s.shot("p11.png")
    for switch in ("Faded picture", "Picture page"):
        q.locator(".item[role=switch]", has_text=switch).click()
    s.press("Make the pages to print")
    q.wait_for_selector("#ask[open]")
    q.wait_for_timeout(300)
    s.shot("p12.png")
    pdf = pdfium.PdfDocument(get(q.locator("#ask a").get_attribute("href")[0:]))
    sheets = int(say.split("takes ")[1].split()[0])
    ok(len(pdf) == sheets + 2, "that many pages, plus the picture and colours", (len(pdf), sheets))
    for i in range(len(pdf)):
        pdf[i].render(scale=0.6).to_pil().save("pdf%d.png" % i)
    q.locator("#ask .btn", has_text="Close").click()

    # One card, outline only: measure the ink on the page and compare it with what the screen promised.
    s.tab("Size")
    s.press("Energy card")
    s.tab("Outline")
    if s.work("w.state.border"):
        q.locator(".item[role=switch]", has_text="Sticker border").click()
    s.tab("Print")
    q.locator(".item[role=switch]", has_text="Faded picture").click()
    s.press("Black")
    s.press("Make the pages to print")
    q.wait_for_selector("#ask[open]")
    page = pdfium.PdfDocument(get(q.locator("#ask a").get_attribute("href")))[0]
    ok([round(v) for v in page.get_size()] == [612, 792], "Letter paper", page.get_size())
    scale = 4
    ink = page.render(scale=scale).to_pil().convert("L")
    w, h = ink.size
    mm = scale * 72 / 25.4
    left, top = (w - 63 * mm) / 2, 9 * mm + (279.4 - 2 * 9 - 15 - 88) / 2 * mm
    inner = ink.crop([round(left), round(top), round(left + 63 * mm), round(top + 88 * mm)]).point(lambda v: 255 if v < 60 else 0)
    box = [v / mm for v in inner.getbbox()]
    want = s.work(
        "(() => { const p = w.linesInMm().flatMap(g => g.d).flat(), x = p.filter((_, i) => i % 2 === 0), y = p.filter((_, i) => i % 2); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)] })()"
    )
    want = [max(0, want[0]), max(0, want[1]), min(63, want[2]), min(88, want[3])]
    ok(all(abs(a - b) < 0.6 for a, b in zip(box, want)), "printed at true size and in the right place", (box, want))
    q.locator("#ask .btn", has_text="Close").click()

    s.press("Lines, see-through")
    q.wait_for_selector("#ask[open]")
    png = Image.open(io.BytesIO(get(q.locator("#ask a").get_attribute("href"))))
    ok(
        png.size == (744, 1039) and abs(png.info["dpi"][0] - 300) < 1 and png.mode == "RGBA" and png.getpixel((0, 0))[3] == 0,
        "Photoshop lines: 63 × 88 mm at 300 dpi, see-through",
        (png.size, png.info, png.mode),
    )
    q.locator("#ask .btn", has_text="Close").click()


def drafts(s):
    q = s.page
    fresh = "sv01-025"
    s.open("paint/" + fresh)
    q.locator(".savedraft").click()
    s.is_saved()
    q.wait_for_timeout(200)
    ok(fresh in works() and "Drafts" in s.toast(), "Save draft keeps it even with nothing drawn", s.toast())
    s.shot("p13.png")
    s.open("paint/" + CARD)
    first = saved()
    q.locator(".savedraft").click()
    q.wait_for_selector("#toast button")
    q.locator("#toast button").click()
    q.wait_for_function("location.hash.endsWith('~2')")
    q.wait_for_function("document.querySelector('.deskname').textContent.includes('(2)')")
    q.wait_for_timeout(500)
    ok(saved(CARD + "~2") == first, "Make a copy opens a copy")
    s.press("Start over")
    s.is_saved()
    ok(saved() == first and saved(CARD + "~2")["characters"] == [], "changing the copy leaves the first alone")
    status, answer = post("/api/paint", {"copy": CARD + "~2"})
    ok(
        answer["id"] == CARD + "~3" and works()[CARD + "~3"]["card"]["name"].endswith(" (3)"),
        "a copy of a copy",
        works()[CARD + "~3"]["card"],
    )

    s.open("loved", ".segs")
    q.locator(".segs button", has_text="Painting").click()
    q.wait_for_selector(".work")
    q.wait_for_timeout(500)
    ok(
        [h.inner_text() for h in q.locator(".works h2").all()] == ["Drafts"] and q.locator(".work").count() == 4,
        "all of them are under Drafts",
        q.locator(".work").count(),
    )
    s.shot("p14.png")

    def menu(name, choice):
        q.locator(".workbox", has=q.locator(".workname span", has_text=name)).last.locator(".dots").click()
        q.wait_for_selector("#ask[open]")
        q.wait_for_timeout(100)
        if choice:
            q.locator("#ask .item", has_text=choice).click()
            q.wait_for_timeout(350)

    menu("(3)", "")
    s.shot("p15.png")
    q.locator("#ask .item", has_text="Mark as finished").click()
    q.wait_for_timeout(400)
    ok(works()[CARD + "~3"]["done"] and q.locator(".works h2").count() == 2, "Mark as finished moves it to Finished")
    q.locator("#toast button").click()
    q.wait_for_timeout(400)
    ok(not works()[CARD + "~3"]["done"], "and Undo moves it back")
    menu("(3)", "Rename")
    q.locator("#ask input").fill("Blue one")
    q.keyboard.press("Enter")
    q.wait_for_timeout(400)
    ok(works()[CARD + "~3"]["card"]["name"] == "Blue one", "Rename")
    with q.expect_file_chooser() as chooser:
        menu("Blue one", "Add a photo")
    chooser.value.set_files([{"name": "done.jpg", "mimeType": "image/jpeg", "buffer": picture(1200, 900)}])
    q.wait_for_selector(".work.photo img")
    q.wait_for_timeout(300)
    ok(works()[CARD + "~3"]["done"] and works()[CARD + "~3"]["photo"], "a photo of the real thing finishes it")
    s.shot("p16.png")
    q.locator(".work.photo").click()
    q.wait_for_selector("#full[open]")
    q.wait_for_timeout(600)
    q.keyboard.press("Escape")
    q.wait_for_timeout(500)
    menu("Blue one", "Make a copy")
    ok(
        works().get(CARD + "~4", {}).get("done") is False and not works()[CARD + "~4"]["photo"],
        "a copy of a finished one starts as a draft",
        works().get(CARD + "~4"),
    )

    menu("(2)", "Remove")
    ok(CARD + "~2" not in works(), "Remove")
    q.locator("#toast button").click()
    q.wait_for_timeout(400)
    ok(CARD + "~2" in works(), "Undo brings it back")
    s.press("Select", ".works")
    for tile in q.locator(".work").all()[:3]:
        tile.click()
    s.shot("p17.png")
    ok("Remove 3" in q.locator(".workbar").inner_text(), "Select several")
    q.locator(".workbar .danger").click()
    q.wait_for_timeout(500)
    ok(len(works()) == 2, "and remove them together", list(works()))
    q.locator("#toast button").click()
    q.wait_for_timeout(500)
    ok(len(works()) == 5 and saved() == first, "all back, unchanged")

    # Hold a finger on one: the same menu, and letting go must not open the painting.
    box = q.locator(".work").first.bounding_box()
    q.mouse.move(box["x"] + 40, box["y"] + 40)
    q.mouse.down()
    q.wait_for_timeout(650)
    ok(q.locator("#ask[open]").count() == 1, "holding opens the menu")
    q.mouse.up()
    q.locator("#ask .btn").click()
    ok("loved" in q.url, "and doesn't open the painting")

    # Take it off the desk while its last change is still waiting to be saved.
    s.open("paint/" + fresh)
    s.circle()
    q.evaluate("location.hash = 'loved'")
    q.wait_for_selector(".work")
    q.wait_for_timeout(300)
    name = works()[fresh]["card"]["name"]
    menu(name, "Remove")
    q.wait_for_timeout(1500)
    ok(fresh not in works(), "a removed painting stays removed")


def helper_trouble(s):
    q = s.page
    for i, (mode, words) in enumerate((("setup", "still setting up"), ("crash", "isn't answering"), ("garbage", "isn't answering"))):
        helper(mode)
        s.open("paint/sv01-04%d" % (i + 1))
        s.circle()
        q.wait_for_timeout(200)
        ok(
            words in s.toast() and s.work("w.state.characters[0].byHand") and s.work("w.outlines.length") == 1,
            "edge finder: %s. The loop is the outline" % mode,
            s.toast(),
        )
        if mode == "crash":
            s.press("Add")
            s.tap(0.5, 0.35)
            ok("Brush over it" in s.toast(), "taps explain themselves", s.toast())
            size = s.work(SHAPE)
            s.draw((0.5, 0.5), (0.8, 0.8))
            ok(s.work(SHAPE) > size + 500, "and brushing still works")
            s.shot("p18.png")
    helper("nothing")
    s.open("paint/sv01-036")
    s.circle()
    ok(
        "No clear edge" in s.toast() and s.work("[w.state.characters.length, w.past.length, w.future.length].join()") == "0,0,0",
        "nothing found: says so and leaves no trace",
        s.toast(),
    )
    helper("slow")
    s.open("paint/sv01-037")
    s.circle(settle=False)
    ok("wait" in q.locator(".easel").get_attribute("class"), "shows it's working")
    s.draw((0.2, 0.2), (0.3, 0.3))
    q.evaluate("location.hash = 'packs'")
    q.wait_for_timeout(4500)
    ok(len((saved("sv01-037") or {}).get("characters", [])) == 1, "leaving early still saves the outline once it's found")
    helper("ok")

    # A card whose picture is gone everywhere says so, instead of blaming the card list.
    q.route("**/paint/art?id=sv01-032", lambda route: route.fulfill(status=404, body="{}"))
    s.open("paint/sv01-032", ".note")
    ok("couldn't be opened for painting" in q.locator(".note").inner_text(), "a card without a picture explains itself")

    # The network drops, then comes back.
    s.open("paint/sv01-039")
    q.route("**/api/paint", lambda route: route.abort())
    s.circle()
    q.wait_for_function("document.querySelector('.savedraft').textContent.startsWith('Not saved')")
    ok("still here" in s.toast(), "a failed save says so", s.toast())
    s.shot("p19.png")
    q.unroute("**/api/paint")
    q.locator(".savedraft").click()
    s.is_saved()
    ok(saved("sv01-039")["characters"], "and Try again works")


def macbook(s):
    q = s.page
    s.open("paint/sv01-040")
    s.circle()
    q.keyboard.press("Control+z")
    ok(s.work("w.state.characters.length") == 0, "Command Z")
    q.keyboard.press("Control+Shift+z")
    q.wait_for_timeout(300)
    ok(s.work("w.state.characters.length") == 1, "Shift Command Z")
    q.keyboard.press("Control+s")
    s.is_saved()
    q.wait_for_timeout(200)
    ok("Saved in Loved" in s.toast(), "Command S saves")
    s.shot("m1.png")
    q.mouse.move(*s.spot(0.5, 0.35))
    before = s.work("w.state.characters.length")
    q.keyboard.down("Control")
    q.mouse.wheel(0, -120)
    q.keyboard.up("Control")
    q.wait_for_timeout(200)
    q.mouse.wheel(0, 40)
    s.shot("m2.png")
    q.locator(".easel").focus()
    q.keyboard.press("-")
    q.keyboard.press("-")
    q.keyboard.press("-")
    q.keyboard.press("-")
    q.keyboard.press("-")
    q.keyboard.press("-")
    s.press("Add")
    s.tap(0.5, 0.6)
    tap = s.work("w.state.characters[0].taps[0].slice(0, 2).map((v, i) => v / (i ? w.height : w.width))")
    ok(before == 1 and abs(tap[0] - 0.5) < 0.01 and abs(tap[1] - 0.6) < 0.01, "zooming out again lands taps where they should be", tap)
    s.tab("Size")
    q.locator(".easel").focus()
    q.wait_for_timeout(600)
    x = s.work("w.state.x")
    q.keyboard.press("ArrowRight")
    q.keyboard.press("Shift+ArrowRight")
    ok(abs(s.work("w.state.x") - x - 6) < 0.01, "arrow keys nudge it")
    size = s.work("w.state.scale")
    q.mouse.move(*s.spot(0.5, 0.5))
    q.mouse.wheel(0, -200)
    q.wait_for_timeout(100)
    ok(s.work("w.state.scale") > size, "scrolling resizes it")
    s.shot("m3.png")
    s.tab("Print")
    fetched = []
    s.context.on("request", lambda request: fetched.append(request.url))
    with s.context.expect_page() as popup:
        s.press("Make the pages to print")
    q.wait_for_timeout(1200)
    ok(any("/paint/file/" in url for url in fetched), "pages open in a new tab", fetched)
    popup.value.close()
    with q.expect_download() as download:
        s.press("Lines, see-through")
    ok(download.value.suggested_filename.endswith("lines.png"), "Photoshop file downloads", download.value.suggested_filename)
    s.shot("m4.png")

    s.open("loved", ".segs")
    q.locator(".segs button", has_text="Painting").click()
    q.wait_for_selector(".work")
    q.wait_for_timeout(400)
    s.shot("m5.png")
    q.locator(".work").first.click(button="right")
    q.wait_for_timeout(200)
    ok(q.locator("#ask[open]").count() == 1, "right-click opens the menu")
    q.locator("#ask .btn").click()
    count = len(works())
    give = """([data, kind, type]) => { const b = Uint8Array.from(atob(data), c => c.charCodeAt(0)), t = new DataTransfer(); t.items.add(new File([b], 'art.' + type.split('/')[1], { type }));
        dispatchEvent(kind === 'paste' ? new ClipboardEvent('paste', { clipboardData: t, bubbles: true, cancelable: true }) : new DragEvent(kind, { dataTransfer: t, bubbles: true, cancelable: true })) }"""
    art = base64.b64encode(picture(900, 1200)).decode()
    q.evaluate(give, [art, "dragover", "image/jpeg"])
    ok("dropping" in (q.locator("html").get_attribute("class") or ""), "dragging a picture over shows where it goes")
    q.evaluate(give, [art, "drop", "image/jpeg"])
    q.locator(".sheet .btn", has_text="Use as it is").click()
    q.wait_for_selector(".easel")
    q.wait_for_timeout(600)
    mine = q.url.split("paint/")[1]
    ok(mine.startswith("my_") and len(works()) == count + 1, "dropping a picture starts a painting", q.url)
    s.circle(0.45, 0.4, 0.32)
    s.is_saved()
    ok(saved(mine)["characters"], "and it can be circled")
    s.shot("m6.png")
    status, answer = post("/api/paint", {"copy": mine})
    s.open("paint/" + answer["id"])
    ok(s.work("w.state.characters.length") == 1, "an own picture can be copied too")
    s.open("loved", ".works")
    q.evaluate(give, [art, "paste", "image/jpeg"])
    q.locator(".sheet .btn", has_text="Use as it is").click()
    q.wait_for_selector(".easel")
    ok("paint/my_" in q.url, "pasting works")
    s.open("loved", ".works")
    q.evaluate(give, [base64.b64encode(b"not a picture").decode(), "paste", "image/png"])
    q.wait_for_timeout(500)
    ok("couldn't be opened" in s.toast() and "loved" in q.url, "a broken picture is explained", s.toast())
    for w, h in ((60, 40), (6000, 400), (300, 5000)):
        q.evaluate(give, [base64.b64encode(picture(w, h)).decode(), "paste", "image/jpeg"])
        q.locator(".sheet .btn", has_text="Use as it is").click()
        q.wait_for_selector(".easel")
        q.wait_for_timeout(500)
        s.circle(0.5, 0.5, 0.35)
        ok(s.work("w.outlines.length") >= 1, "odd shape %d × %d" % (w, h))
        s.open("loved", ".works")
    ok(len(json.loads(get("/api/paint"))["works"]) > count + 4, "all of them are drafts")


def old_paintings(s):
    """What the first version of Paint this saved must still open."""
    path = os.path.join(DATA, "paint.json")
    data = json.load(open(path))
    card = {"id": "sv01-050", "name": "Old one", "image": data["works"][CARD]["card"]["image"]}
    old = {
        "detail": 55,
        "ops": [{"t": "keep", "p": [1, 2, 3, 4]}],
        "surface": "sheet",
        "scale": 0.4,
        "x": 3,
        "y": 2,
        "flip": True,
        "dark": True,
        "faded": True,
    }
    old.update(swatches=True, picks=[{"x": 300, "y": 300, "hex": "#aa3322", "marker": "Ohuhu R1"}])
    data["works"]["sv01-050"] = {"card": card, "state": old, "tile": "100 100|M1 1L5 5", "at": time.time()}
    data["works"]["sv01-051"] = {"card": dict(card, id="sv01-051"), "state": None, "at": time.time()}
    json.dump(data, open(path, "w"))
    s.open("paint/sv01-050")
    state = s.work("w.state")
    ok(
        state["picks"][0]["marker"] == "Ohuhu R1" and state["ink"] == "black" and state["surface"] == "sheet" and state["flip"],
        "a painting from the first version keeps its colours and choices",
        state,
    )
    s.circle()
    s.is_saved()
    ok(saved("sv01-050")["characters"] and saved("sv01-050")["picks"], "and carries on in the new one")
    s.open("paint/sv01-051")
    ok(s.page.locator(".lead").count() == 1, "one with nothing saved opens fresh")


def opening_changes_nothing(s):
    """Only a change may save, or just looking at a painting would move it to the top of the list."""
    s.open("paint/sv01-040")
    s.press("Outline and details")
    s.page.wait_for_timeout(3000)
    s.is_saved()
    before = works()["sv01-040"]["at"]
    s.open("loved", ".segs")
    s.page.reload()
    s.open("paint/sv01-040")
    s.page.wait_for_timeout(3500)
    for tab in ("Size", "Colours", "Print", "Outline"):
        s.tab(tab)
    s.page.wait_for_timeout(1200)
    ok(s.work(KINDS).get("detail", 0) >= 0 and works()["sv01-040"]["at"] == before, "opening one and looking around doesn't save it again")


def server_checks():
    """Bad input must be turned away politely, and never with a server error."""
    state = {"characters": [], "marks": []}
    bad_bodies = [
        (
            "/api/paint",
            [
                {"work": {"id": "../x", "state": state}},
                {"work": {"id": "", "state": {}}},
                {"work": 5},
                {"size": {"name": "x", "w": "9", "h": 5}},
                {"size": {"w": True, "h": 50}},
                {"mark": {"id": "nope"}},
                {"copy": "nope"},
                {"copy": None},
                {"remove": 5},
                {"undo": {"a": 1}},
                [],
                "x",
                None,
                7,
            ],
        ),
        (
            "/api/edge",
            [
                {"id": CARD, "loop": [1, 2]},
                {"id": CARD, "loop": [0.1] * 7},
                {"id": CARD, "loop": ["a"] * 8},
                {"id": CARD, "loop": [9e9] * 8},
                {"id": CARD, "loop": [0.1, 0.2] * 4, "taps": [[1]]},
                {"id": CARD, "loop": [0.1, 0.2] * 4, "taps": 3},
                [],
            ],
        ),
        (
            "/api/paintpic",
            [
                {},
                {"image": "data:image/jpeg;base64,AAAA"},
                {"image": base64.b64encode(b"\xff\xd8junk").decode()},
                {"image": base64.b64encode(picture(50, 50)).decode(), "photo": "nope"},
            ],
        ),
        (
            "/api/paintmake",
            [
                {},
                {"kind": "png"},
                {"kind": "pdf", "w": 63, "h": 88},
                {"kind": "pdf", "w": 1e9, "h": 88},
                {"kind": "count", "w": 63, "h": 88, "lines": [{"rgb": [0], "d": [[1, 2, 3, 4]]}]},
                {"kind": "pdf", "w": 63, "h": 88, "lines": 4},
            ],
        ),
    ]
    for path, bodies in bad_bodies:
        codes = [post(path, body)[0] for body in bodies]
        ok(set(codes) <= {400, 404}, "%s turns away nonsense" % path, codes)
    ok(post("/api/paint", {"work": {"id": CARD, "state": "x" * 950_000}})[0] == 400, "a huge drawing is refused")
    ok(post("/api/edge", {"id": "x" * 200_000})[0] == 413, "too much at once is refused")
    for path in (
        "/mypic/../paint.json",
        "/mypic/my_0000000000000000.jpg",
        "/paint/art?id=nope",
        "/paint/file/aaaaaaaaaaaa",
        "/paint-nope.js",
        "/server.py",
        "/paint.py",
        "/covers/../../paint.json",
    ):
        try:
            urllib.request.urlopen(APP + path)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        ok(code == 404, "nothing at " + path, code)

    # Many saves at once, from two devices.
    ids = ["sv02-%03d" % i for i in range(1, 25)]
    threads = [
        threading.Thread(target=post, args=("/api/paint", {"work": {"id": i, "card": {"id": i, "name": i}, "state": {"n": i}}}))
        for i in ids
    ]
    [t.start() for t in threads]
    [t.join() for t in threads]
    ok(all(saved(i) == {"n": i} for i in ids), "24 saves at the same moment all land")
    post("/api/paint", {"remove": ids})
    ok(not set(ids) & set(works()), "and are removed together")

    with urllib.request.urlopen(urllib.request.Request(APP + "/app.js", headers={"Accept-Encoding": "gzip"})) as r:
        small, tag = r.read(), r.headers["ETag"]
        ok(
            r.headers["Content-Encoding"] == "gzip" and gzip.decompress(small) == get("/app.js"),
            "files are compressed: %d KB instead of %d" % (len(small) // 1024, len(get("/app.js")) // 1024),
        )
    try:
        urllib.request.urlopen(urllib.request.Request(APP + "/app.js", headers={"If-None-Match": tag}))
        code = 200
    except urllib.error.HTTPError as e:
        code = e.code
    ok(code == 304, "and not sent again until they change", code)


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA)
    if os.path.isdir("e"):
        shutil.copytree("e", DATA, dirs_exist_ok=True)
    for extra in ("paint.json",):
        if os.path.exists(os.path.join(DATA, extra)):
            os.remove(os.path.join(DATA, extra))
    settings = dict(
        os.environ, UPSTREAM=SITES + "/v2/en", BACKUP=SITES + "/bk", SHOP=SITES + "/shop", WIKI=SITES + "/wiki/", PHOTOS=SITES + "/jpic/"
    )
    settings.update(PAUSE="0", DATA_DIR=DATA, WARM="0", HELPER=HELPER)
    log = open("t12.srv", "w")
    running = [
        subprocess.Popen([sys.executable, "tests/stand_in_sites.py"]),
        subprocess.Popen([sys.executable, "tests/stand_in_edge_finder.py", "8092"]),
        subprocess.Popen([sys.executable, "-u", "app/server.py"], env=settings, stdout=log, stderr=log),
    ]
    time.sleep(5)
    for card in (CARD, "sv01-025"):
        post("/api/loved", {"id": card, "on": True})
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            phone = Screen(browser, viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
            phone_outline(phone)
            phone_lines(phone)
            phone_size_and_colours(phone)
            printed(phone)
            drafts(phone)
            helper_trouble(phone)
            ok(not phone.errors, "no errors on the phone", phone.errors)
            mac = Screen(browser, viewport={"width": 1440, "height": 820}, device_scale_factor=2)
            macbook(mac)
            old_paintings(mac)
            opening_changes_nothing(mac)
            ok(not mac.errors, "no errors on the MacBook", mac.errors)
            server_checks()
    finally:
        for process in running:
            process.kill()
    print("problems:", bad)


if __name__ == "__main__":
    main()
