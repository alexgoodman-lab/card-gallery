"""The Wanted list, binder pages, straightening a photo, removed paintings, and What's new.

It starts its own copy of the app with stand-ins for every outside site. Run it from the folder above tests.
"""

import io
import json
import math
import os
import shutil
import subprocess
import sys
import time

import test_painting as T
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from test_painting import Screen, get, ok, post

DATA = "wp"
plans = lambda: json.loads(get("/api/plans"))
wanted = lambda: [c["id"] for c in plans()["wanted"]]
paintings = lambda: json.loads(get("/api/paint"))


def the_server():
    code, answer = post("/api/plans", {"want": {"id": "sv01-001", "on": True}})
    ok(code == 200 and answer["wanted"][0]["name"], "wanting a card", answer)
    post("/api/plans", {"want": {"id": "sv01-002", "on": True}})
    post("/api/plans", {"want": {"id": "sv01-001", "on": True}})
    ok(wanted() == ["sv01-001", "sv01-002"], "newest first, and never twice", wanted())
    ok(post("/api/plans", {"want": {"id": "nonsense!", "on": True}})[0] == 404, "a card that doesn't exist is refused")
    post("/api/have", {"id": "sv01-002", "on": True})
    ok([c["have"] for c in plans()["wanted"]] == [0, 1], "a wanted card says when it's been collected", plans()["wanted"])
    page = {"name": " Two   by two ", "across": 2, "down": 2, "slots": ["sv01-001", "", "sv01-003", None]}
    code, answer = post("/api/plans", {"page": page})
    saved = answer["pages"][0]
    ok(
        code == 200 and saved["name"] == "Two by two" and [c and c["id"] for c in saved["slots"]] == ["sv01-001", None, "sv01-003", None],
        "a page",
        saved,
    )
    bad = (
        dict(page, across=9),
        dict(page, down=0),
        dict(page, across=2.0),
        dict(page, across=True),
        dict(page, across="2"),
        dict(page, slots=[""] * 5),
        dict(page, slots="abcd"),
        dict(page, id="gone"),
        {},
        7,
    )
    codes = [post("/api/plans", {"page": b})[0] for b in bad]
    ok(set(codes) <= {400, 404}, "pages that make no sense are refused", codes)
    ok(post("/api/plans", {"page": dict(page, slots=["nope!", "", "", ""])})[0] == 404, "and so are cards that don't exist")
    ok(post("/api/plans", {})[0] == 400 and post("/api/plans", [])[0] in (400, 502), "and changes that change nothing")
    ok(len(plans()["pages"]) == 1, "none of that was saved")
    first = saved["id"]
    others = [post("/api/plans", {"page": dict(page, name=n)})[1]["id"] for n in ("B", "C")]
    order = [p["id"] for p in plans()["pages"]]
    ok(order == [others[1], others[0], first], "new pages come first")
    post("/api/plans", {"remove": others[0]})
    ok([p["id"] for p in plans()["pages"]] == [others[1], first], "removing one")
    post("/api/plans", {"undo": others[0]})
    ok([p["id"] for p in plans()["pages"]] == order, "Undo puts it back in the same place")
    post("/api/plans", {"undo": others[0]}), post("/api/plans", {"remove": "nothing"})
    ok([p["id"] for p in plans()["pages"]] == order, "doing it twice changes nothing")
    backup = json.loads(get("/api/backup"))["wanted and binder pages"]
    ok(len(backup["pages"]) == 3 and len(backup["wanted"]) == 2, "the downloaded copy has them")
    for p in order:
        post("/api/plans", {"remove": p})
    for c in wanted():
        post("/api/plans", {"want": {"id": c, "on": False}})
    ok(plans() == {"wanted": [], "pages": []}, "and all of it can be taken away")


def removed_twice():
    """The same card painted and removed twice: both must still be there to put back."""
    card = {"id": "sv02-020", "name": "Twice"}
    for border in (1, 2):
        post("/api/paint", {"work": {"id": "sv02-020", "card": card, "state": {"characters": [], "border": border}}})
        post("/api/paint", {"remove": ["sv02-020"]})
    gone = [g["id"] for g in paintings()["gone"]]
    ok(sorted(gone) == ["sv02-020", "sv02-020~2"], "both removed paintings are kept", gone)
    ok(all(g["days"] == 30 for g in paintings()["gone"]), "for 30 days")
    post("/api/paint", {"work": {"id": "sv02-020", "card": card, "state": {"characters": [], "border": 3}}})
    post("/api/paint", {"undo": gone})
    data = json.load(open(os.path.join(DATA, "paint.json")))
    borders = sorted(w["state"]["border"] for w in data["works"].values())
    ok(borders == [1, 2, 3] and not data["gone"], "all three can be there at once", borders)
    post("/api/paint", {"remove": list(data["works"])})
    data = json.load(open(os.path.join(DATA, "paint.json")))
    for work in data["gone"].values():
        work["left"] -= 31 * 86400
    json.dump(data, open(os.path.join(DATA, "paint.json"), "w"))
    ok(paintings()["gone"] == [], "after 30 days they're gone")


def want_it(q):
    q.goto(T.APP + "/#card/sv01-010")
    q.wait_for_selector(".want")
    button = q.locator(".want")
    ok(button.inner_text() == "Want it" and button.get_attribute("aria-pressed") == "false", "a card starts out not wanted")
    button.click()
    q.wait_for_function("document.querySelector('.want').textContent == 'Wanted' && !document.querySelector('.want').disabled")
    ok("Wanted list is in Loved" in q.inner_text("#toast"), "the first time, it says where the list is")
    ok(wanted() == ["sv01-010"], "and it's saved")
    button.click()
    q.wait_for_function("!document.querySelector('.want').disabled")
    ok(wanted() == [], "tapping again takes it off")
    q.locator("#toast button").click()
    q.wait_for_function("document.querySelector('.want').textContent == 'Wanted' && !document.querySelector('.want').disabled")
    ok(wanted() == ["sv01-010"], "and Undo brings it back")
    q.route("**/api/plans", lambda route: route.abort())
    button.click()
    q.wait_for_timeout(400)
    ok(button.inner_text() == "Wanted" and "didn't save" in q.inner_text("#toast"), "if it can't save, it says so and stays as it was")
    q.unroute("**/api/plans")
    q.reload()
    q.wait_for_selector(".want")
    ok(q.locator(".want").inner_text() == "Wanted", "it's remembered")
    q.goto(T.APP + "/#loved/wanted")
    q.wait_for_selector(".segs")
    ok(
        q.locator(".segs [aria-selected=true]").first.inner_text() == "Wanted" and q.locator(".grid .thumb").count() == 1,
        "Loved has a Wanted tab",
    )
    ok(q.evaluate("document.documentElement.scrollWidth <= innerWidth"), "and it fits")


def drag(q, a, b):
    (x, y), (u, v) = [(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2) for r in (a.bounding_box(), b.bounding_box())]
    q.mouse.move(x, y)
    q.mouse.down()
    q.mouse.move(x + 3, y - 12)
    q.mouse.move((x + u) / 2, (y + v) / 2, steps=3)
    q.mouse.move(u, v, steps=3)
    q.mouse.up()
    q.wait_for_timeout(200)


def planning(q, screen):
    for n in range(1, 16):
        post("/api/loved", {"id": "sv01-%03d" % n, "on": True})
    q.goto(T.APP + "/#pages")
    q.wait_for_selector("h1:text-is('Binder pages')")
    q.locator(".btn", has_text="New page").click()
    q.wait_for_selector(".tray .thumb")
    names = q.evaluate("Object.fromEntries([...document.querySelectorAll('.tray .thumb')].map((b) => [b.ariaLabel, b.dataset.id]))")
    ok(
        q.locator(".pocket").count() == 9 and len(names) and not plans()["pages"],
        "a new page has nine pockets, and isn't saved while it's empty",
    )
    tray, pocket = q.locator(".tray .thumb"), q.locator(".pocket")
    last = tray.first.bounding_box()
    nav = q.locator("nav").bounding_box()
    ok(last["y"] + last["height"] <= nav["y"], "the page and the cards are on one screen", (last, nav))
    ids = q.evaluate("[...document.querySelectorAll('.tray .thumb')].map((b) => b.dataset.id)")
    slots = lambda: [c and c["id"] for c in plans()["pages"][0]["slots"]]
    settle = lambda: q.wait_for_timeout(350)
    tray.nth(0).click(), tray.nth(1).click()
    settle()
    ok(slots() == ids[:2] + [None] * 7, "tapping fills the next empty pocket", slots())
    ok(q.url.endswith("#page/" + plans()["pages"][0]["id"]) and len(plans()["pages"]) == 1, "it's one page, with its own address", q.url)
    ok(q.locator(".tray .used").count() == 2, "used cards get a tick")
    pocket.nth(8).click()
    tray.nth(2).click()
    settle()
    ok(slots()[8] == ids[2], "or tap a pocket first to choose where")
    drag(q, tray.nth(3), pocket.nth(4))
    settle()
    ok(slots()[4] == ids[3] and slots().count(ids[3]) == 1, "dragging one in", slots())
    drag(q, pocket.nth(4), pocket.nth(0))
    settle()
    ok(slots()[0] == ids[3] and slots()[4] == ids[0], "dragging one card onto another swaps them", slots())
    ok(q.locator(".ghost, .lifted, .over").count() == 0 and q.locator(".pocket[aria-pressed=true]").count() == 0, "nothing is left behind")
    pocket.nth(0).click(), pocket.nth(2).click()
    settle()
    ok(slots()[2] == ids[3] and slots()[0] is None, "two taps move a card too", slots())
    drag(q, tray.nth(4), pocket.nth(2))
    settle()
    ok(slots()[2] == ids[4] and "swapped out" in q.inner_text("#toast"), "dropping on a full pocket says what left")
    q.locator("#toast button").click()
    settle()
    ok(slots()[2] == ids[3], "and it can be undone")
    pocket.nth(2).click()
    q.locator(".planbar .chip", has_text="Take it out").click()
    settle()
    ok(slots()[2] is None, "Take it out")
    drag(q, pocket.nth(8), q.locator(".tray .thumb").nth(1))
    settle()
    ok(slots()[8] is None, "dragging it back to the row takes it out too", slots())
    q.locator("#toast button").click()
    settle()
    pocket.nth(1).focus()
    q.keyboard.press("Enter")
    ok(pocket.nth(1).get_attribute("aria-pressed") == "true", "the keyboard works as well")
    q.keyboard.press("Enter")

    before = slots()
    q.locator(".planbar .chip", has_text="Layout").click()
    q.locator(".layout", has_text="4 × 4").click()
    settle()
    page = plans()["pages"][0]
    grid = [page["slots"][i : i + 4] for i in range(0, 16, 4)]
    ok(
        (page["across"], page["down"]) == (4, 4)
        and [[c and c["id"] for c in row[:3]] for row in grid[:3]] == [before[i : i + 3] for i in (0, 3, 6)],
        "a bigger layout keeps every card in its place",
    )
    q.locator(".planbar .chip", has_text="Layout").click()
    for _ in range(9):
        q.locator(".stepper button").nth(1).click()
    for _ in range(9):
        q.locator(".stepper button").nth(2).click()
    ok(q.locator(".stepper b").all_inner_texts() == ["8", "1"], "a layout of your own stops at sensible sizes")
    q.locator(".sheet .btn", has_text="Use this").click()
    settle()
    ok(
        sorted(filter(None, slots())) == sorted(filter(None, before)) and len(slots()) == 8,
        "cards that fall off the edge move to free pockets",
        slots(),
    )
    ok(q.evaluate("document.documentElement.scrollWidth <= innerWidth"), "a very wide page still fits")
    q.locator(".planbar .chip", has_text="Layout").click()
    q.locator(".stepper button").nth(0).click(click_count=1)
    for _ in range(6):
        q.locator(".stepper button").nth(0).click()
    q.locator(".sheet .btn", has_text="Use this").click()
    settle()
    left = len([c for c in before if c])
    ok(
        len(slots()) == 1 and "didn't fit" in q.inner_text("#toast"),
        "with no room left, it says how many didn't fit",
        (left, q.inner_text("#toast")),
    )
    q.locator("#toast button").click()
    settle()
    ok(len(slots()) == 8 and sorted(filter(None, slots())) == sorted(filter(None, before)), "and Undo brings the layout and the cards back")

    q.locator(".planbar .chip", has_text="Rename").click()
    q.fill(".sheet input", "Water page")
    q.keyboard.press("Enter")
    settle()
    ok(plans()["pages"][0]["name"] == "Water page" and "Water page" in q.inner_text("#main"), "renaming")
    q.locator(".sources button", has_text="Wanted").click()
    ok(q.locator(".tray .thumb").count() == 1, "wanted cards can be used too")
    q.locator(".tray .thumb").first.click()
    settle()
    ok("sv01-010" in slots(), "and placed")
    q.locator(".sources button", has_text="Loved").click()
    q.fill(".sources input", "zzz")
    ok("Nothing here matches" in q.inner_text(".tray"), "searching the row")
    q.fill(".sources input", "")
    q.reload()
    q.wait_for_selector(".pocket")
    ok(q.locator(".pocket:not(.gap)").count() == len([s for s in slots() if s]), "everything is there after opening it again")
    screen("wp-page")
    q.locator(".pocket:not(.gap)").first.click()
    q.locator(".planbar .chip", has_text="See the card").click()
    q.wait_for_function("location.hash.startsWith('#card/')")
    q.wait_for_timeout(500)
    q.go_back()
    q.wait_for_selector(".pocket")
    q.goto(T.APP + "/#pages")
    q.wait_for_selector(".plans .tile")
    screen("wp-pages")
    ok("8 × 1" in q.inner_text(".plans"), "the list says each layout")
    q.locator(".plans .tile").first.click()
    q.wait_for_selector(".pocket")
    q.wait_for_timeout(400)
    q.locator(".planbar .chip", has_text="Remove").click()
    q.wait_for_selector("h1:text-is('Binder pages')")
    q.wait_for_timeout(300)
    ok(plans()["pages"] == [] and q.locator(".plans .tile").count() == 0, "removing a page")
    q.locator("#toast button").click()
    q.wait_for_selector(".plans .tile")
    ok(len(plans()["pages"]) == 1, "and Undo")
    q.locator(".btn", has_text="New page").click()
    q.wait_for_selector(".pocket")
    ok(q.locator(".pocket").count() == 8, "the next page starts with the same layout")
    q.goto(T.APP + "/#page/nothere")
    q.wait_for_selector(".note")
    ok("isn't there any more" in q.inner_text("#main"), "an old link to a removed page is explained")


def seen_from_an_angle(shape, width, height, lean, turn, tilt):
    """A photo of a flat sheet, taken by a pretend phone. Returns it, and where its corners are."""
    lens = 0.75 * max(width, height)
    corners = []
    for u, v in ((-shape / 2, -0.5), (shape / 2, -0.5), (shape / 2, 0.5), (-shape / 2, 0.5)):
        x, y = u * math.cos(tilt) - v * math.sin(tilt), u * math.sin(tilt) + v * math.cos(tilt)
        y, z = y * math.cos(lean), y * math.sin(lean)
        x, z = x * math.cos(turn) + z * math.sin(turn), z * math.cos(turn) - x * math.sin(turn)
        corners.append((width / 2 + lens * x / (z + 1.5), height / 2 + lens * y / (z + 1.5)))
    return corners


def straightening(s, screen):
    q = s.page
    shapes = """async ([corners, w, h]) => (await import('/paint-straighten.js')).realShape(corners, w, h)"""
    q.goto(T.APP + "/#loved/painting")
    q.wait_for_selector(".works")
    q.evaluate("import('/paint.js')")
    worst = 0
    for shape in (63 / 88, 1.0, 0.5, 1.6):
        for lean, turn, tilt in ((0, 0, 0), (0.6, 0, 0), (0, 0.5, 0), (0.5, 0.4, 0.2), (-0.5, 0.5, -0.3), (0.3, -0.6, 0.1)):
            got = q.evaluate(shapes, [seen_from_an_angle(shape, 3000, 4000, lean, turn, tilt), 3000, 4000])
            worst = max(worst, abs(got / shape - 1))
    ok(worst < 0.03, "works out the real shape from any angle", round(worst, 4))

    # A card with a different colour in each quarter, photographed at an angle
    corners = seen_from_an_angle(63 / 88, 1200, 1600, 0.5, 0.35, 0.15)
    photo = Image.new("RGB", (1200, 1600), (90, 70, 50))
    flat = Image.new("RGB", (630, 880))
    d = ImageDraw.Draw(flat)
    colours = [(220, 40, 40), (40, 180, 60), (240, 200, 40), (40, 70, 210)]  # going round from the top left
    for box, colour in zip(((0, 0, 315, 440), (315, 0, 630, 440), (315, 440, 630, 880), (0, 440, 315, 880)), colours, strict=False):
        d.rectangle(box, fill=colour)
    rows = []
    for (x, y), (u, v) in zip(corners, ((0, 0), (630, 0), (630, 880), (0, 880)), strict=False):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]]
    for i in range(8):  # solving for the map from the photo to the card
        k = max(range(i, 8), key=lambda r: abs(rows[r][i]))
        rows[i], rows[k] = rows[k], rows[i]
        rows[i] = [a / rows[i][i] for a in rows[i]]
        for r in range(8):
            if r != i:
                rows[r] = [a - rows[r][i] * b for a, b in zip(rows[r], rows[i], strict=False)]
    bent = flat.transform(photo.size, Image.Transform.PERSPECTIVE, [row[8] for row in rows], Image.Resampling.BICUBIC)
    mask = Image.new("L", photo.size)
    ImageDraw.Draw(mask).polygon(corners, fill=255)
    photo.paste(bent, mask=mask)
    out = io.BytesIO()
    photo.save(out, "JPEG", quality=93)

    def choose():
        q.goto(T.APP + "/#loved/painting")
        q.wait_for_selector(".works")
        with q.expect_file_chooser() as chooser:
            q.locator(".works .chip", has_text="Use my own picture").click()
        chooser.value.set_files({"name": "photo.jpg", "mimeType": "image/jpeg", "buffer": out.getvalue()})
        q.wait_for_selector(".flatstage")
        q.wait_for_timeout(500)

    count = len(paintings()["works"])
    choose()
    q.keyboard.press("Escape")
    q.wait_for_timeout(500)
    ok(len(paintings()["works"]) == count and "loved" in q.url, "closing it brings nothing in")
    choose()
    box = q.locator(".flatstage").bounding_box()
    ok(box["y"] > 0 and q.locator(".sheet .acts").bounding_box()["y"] + 54 < q.viewport_size["height"], "it all fits on the screen", box)
    for i, (x, y) in enumerate(corners):
        a = q.locator(".corner").nth(i).bounding_box()
        q.mouse.move(a["x"] + 24, a["y"] + 24)
        q.mouse.down()
        q.mouse.move(box["x"] + x / 1200 * box["width"], box["y"] + y / 1600 * box["height"], steps=4)
        if i == 0:
            ok(q.locator(".flatloupe").is_visible(), "a magnifier shows while a corner moves")
            screen("wp-corner")
        q.mouse.up()
    q.locator(".corner").first.focus()
    a = q.locator(".corner").first.bounding_box()
    q.keyboard.press("ArrowLeft"), q.keyboard.press("ArrowRight"), q.keyboard.press("Shift+ArrowUp")
    ok(q.locator(".corner").first.bounding_box()["y"] < a["y"], "arrow keys move a corner")
    q.keyboard.press("Shift+ArrowDown")
    screen("wp-straighten")
    q.locator(".sheet .btn", has_text="Straighten").click()
    q.wait_for_selector(".easel")
    mine = q.url.split("paint/")[1]
    result = Image.open(io.BytesIO(get("/mypic/%s.jpg" % mine))).convert("RGB")
    w, h = result.size
    ok(abs(w / h - 63 / 88) < 0.005 and max(w, h) <= 1800, "the result is the shape of a card", result.size)
    seen = [result.getpixel((int(w * u), int(h * v))) for u, v in ((0.05, 0.05), (0.95, 0.05), (0.95, 0.95), (0.05, 0.95))]
    ok(
        all(max(abs(a - b) for a, b in zip(p, c, strict=False)) < 30 for p, c in zip(seen, colours, strict=False)),
        "and every corner of the card is in its corner",
        seen,
    )
    middle = [result.getpixel((int(w * u), h // 4)) for u in (0.47, 0.53)]
    ok(middle[0][0] > 150 and middle[1][1] > 120, "with straight lines where they should be", middle)

    choose()
    for i, j in ((0, 2),):  # crossed over
        a, b = q.locator(".corner").nth(i).bounding_box(), q.locator(".corner").nth(j).bounding_box()
        q.mouse.move(a["x"] + 24, a["y"] + 24)
        q.mouse.down()
        q.mouse.move(b["x"] + 40, b["y"] + 40, steps=3)
        q.mouse.up()
    q.locator(".sheet .btn", has_text="Straighten").click()
    q.wait_for_timeout(300)
    ok(q.locator(".flatstage").is_visible() and "each corner" in q.inner_text("#toast"), "corners in the wrong order are explained")
    q.locator(".sheet .btn", has_text="Use as it is").click()
    q.wait_for_selector(".easel")
    size = Image.open(io.BytesIO(get("/mypic/%s.jpg" % q.url.split("paint/")[1]))).size
    ok(size == (1200, 1600), "Use as it is leaves it alone", size)


def recently_removed(q, screen):
    post("/api/paint", {"remove": [w["id"] for w in paintings()["works"]]})
    before = len(paintings()["gone"])
    q.goto(T.APP + "/#loved/painting")
    q.wait_for_selector(".removed")
    ok(q.locator(".removed").get_attribute("open") is None, "removed paintings are folded away")
    q.locator(".removed summary").click()
    ok("30 days left" in q.inner_text(".removed") and q.locator(".removed .workbox").count() == before, "and say how long they have")
    screen("wp-removed")
    q.locator(".removed .chip").first.click()
    q.wait_for_selector(".workbox .dots")
    ok(len(paintings()["works"]) == 1 and len(paintings()["gone"]) == before - 1, "Put back works")
    ok(before == 1 or q.locator(".removed").get_attribute("open") is not None, "and the section stays open")
    q.locator(".workbox .dots").click()
    ok("Kept for 30 days in Recently removed" in q.inner_text("#ask"), "Remove says where it goes")
    q.locator("#ask .item", has_text="Remove").click()
    q.wait_for_function("!document.querySelector('.workbox .dots')")
    ok(len(paintings()["gone"]) == before, "and it goes there")


def news(browser, options):
    """What's new shows once on a device that has used the app before, and never to someone brand new."""
    for known in (False, True):
        c = browser.new_context(**options)
        q = c.new_page()
        q.goto(T.APP + "/icon.png")
        if known:
            q.evaluate("localStorage.setItem('tint', '\"Fire\"')")
        q.goto(T.APP + "/#card/sv01-001")
        q.wait_for_selector(".want")
        q.wait_for_timeout(500)
        ok(not q.locator("#ask[open]").count(), "it never gets in the way of a link")
        q.goto("about:blank")
        q.goto(T.APP)
        q.wait_for_selector(".frame")
        q.wait_for_timeout(900)
        shown = q.locator("#ask[open] .news").count() == 1
        ok(shown == known, "shown to someone who has been here before" if known else "not shown to someone new")
        if known:
            r = q.locator(".news").bounding_box()
            ok(r["y"] >= 0 and r["y"] + r["height"] <= q.viewport_size["height"], "it fits the screen", r)
            q.locator(".news .item", has_text="Binder pages").click()
            q.wait_for_selector("h1:text-is('Binder pages')")
            ok(not q.locator("#ask[open]").count(), "tapping a line goes there")
            q.goto("about:blank")
            q.goto(T.APP)
            q.wait_for_selector(".frame")
            q.wait_for_timeout(900)
            ok(not q.locator("#ask[open]").count(), "and it only shows once")
            q.goto(T.APP + "/#options")
            q.locator(".item", has_text="What's new").click()
            q.locator(".news .btn", has_text="Got it").click()
            ok(not q.locator("#ask[open]").count(), "Options can show it again")
        c.close()


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA)
    site = T.SITES
    settings = dict(
        os.environ, UPSTREAM=site + "/v2/en", BACKUP=site + "/bk", SHOP=site + "/shop", WIKI=site + "/wiki/", PHOTOS=site + "/jpic/"
    )
    settings.update(PAUSE="0", DATA_DIR=DATA, WARM="0", HELPER=T.HELPER)
    log = open("wp.log", "w")
    servers = [
        subprocess.Popen([sys.executable, "tests/stand_in_sites.py"]),
        subprocess.Popen([sys.executable, "tests/stand_in_edge_finder.py", "8092"]),
        subprocess.Popen([sys.executable, "-u", "app/server.py"], env=settings, stdout=log, stderr=log),
    ]
    time.sleep(5)
    try:
        the_server()
        removed_twice()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, options in (
                ("phone", {"viewport": {"width": 390, "height": 760}, "has_touch": True, "is_mobile": True}),
                ("computer", {"viewport": {"width": 1440, "height": 780}}),
            ):
                print("==", name)
                for c in wanted():
                    post("/api/plans", {"want": {"id": c, "on": False}})
                for page in plans()["pages"]:
                    post("/api/plans", {"remove": page["id"]})
                s = Screen(browser, **options)
                shot = lambda f: s.shot("%s-%s.png" % (f, name))
                want_it(s.page)
                planning(s.page, shot)
                straightening(s, shot)
                recently_removed(s.page, shot)
                ok(not s.errors, "no errors on the " + name, s.errors)
                s.context.close()
                news(browser, options)
    finally:
        for server in servers:
            server.kill()
    print("problems:", T.bad)


if __name__ == "__main__":
    main()
