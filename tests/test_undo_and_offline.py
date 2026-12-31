"""Undo on every tab, sizes that go away, a slow or missing edge finder, and Discover without the internet.

It starts its own copy of the app with stand-ins for every outside site. Run it from the folder above tests.
"""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time

import test_painting as T
from playwright.sync_api import sync_playwright
from test_painting import CARD, Screen, get, helper, ok, post

DATA = "un"


def state(s):
    return s.work("JSON.parse(JSON.stringify(w.state))")


def undo(s):
    s.page.locator(".deskhistory button").first.click()
    s.page.wait_for_timeout(250)


def redo(s):
    s.page.locator(".deskhistory button").last.click()
    s.page.wait_for_timeout(250)


def there_and_back(s, what, change, *keys):
    """Makes a change, takes it back, and puts it back again. One change must be exactly one step."""
    before, steps = state(s), s.work("w.past.length")
    change()
    s.page.wait_for_timeout(300)
    after = state(s)
    ok(any(after[k] != before[k] for k in keys), what + ": changes something", keys)
    ok(s.work("w.past.length") == steps + 1, what + ": is one step", s.work("w.past.length") - steps)
    undo(s)
    ok(state(s) == before, what + ": Undo puts everything back", {k: (before[k], state(s)[k]) for k in before if before[k] != state(s)[k]})
    redo(s)
    ok(state(s) == after, what + ": Redo", {k: (after[k], state(s)[k]) for k in after if after[k] != state(s)[k]})


def slide(s, name, share):
    """Drags a slider along in several small moves, like a finger."""
    box = s.page.locator(f'.deskpanel input[aria-label="{name}"]').bounding_box()
    y, mouse = box["y"] + box["height"] / 2, s.page.mouse
    mouse.move(box["x"] + box["width"] * 0.5, y)
    mouse.down()
    for k in range(1, 6):
        mouse.move(box["x"] + box["width"] * (0.5 + (share - 0.5) * k / 5), y)
        s.page.wait_for_timeout(30)
    mouse.up()


def undo_everywhere(s):
    s.open("paint/" + CARD)
    ok(s.page.locator(".deskhistory button:disabled").count() == 2, "nothing to undo on a new painting")
    s.circle()
    s.page.locator(".deskhistory button").first.wait_for()
    spots = [s.page.locator(name).bounding_box() for name in (".deskhistory", ".easel", ".savedraft")]
    ok(spots[0]["y"] + spots[0]["height"] <= spots[1]["y"], "Undo and Redo never cover the picture", spots)
    ok(spots[0]["x"] + spots[0]["width"] <= spots[2]["x"], "or the Save draft button", spots)
    border = lambda: s.page.locator(".deskpanel [role=switch]", has_text="Sticker border").click()
    there_and_back(s, "sticker border", border, "border")
    there_and_back(s, "border width", lambda: slide(s, "Border width", 0.8), "border", "borderWidth")
    there_and_back(s, "which lines", lambda: s.press("Outline and details"), "lines")
    s.page.wait_for_timeout(1500)
    there_and_back(s, "detail", lambda: slide(s, "Detail", 0.9), "detail")
    ok(len(state(s)["characters"]) == 1, "the character is still there after all that")

    s.tab("Size")
    there_and_back(s, "one full page", lambda: s.press("One full page"), "surface")
    there_and_back(s, "fill it", lambda: s.press("Fill the space"), "scale")
    there_and_back(s, "flip", lambda: s.press("Flip"), "flip")
    there_and_back(s, "size slider", lambda: slide(s, "Size", 0.4), "scale")

    def drag():
        box = s.page.locator(".easel").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        s.page.mouse.move(x, y)
        s.page.mouse.down()
        s.page.mouse.move(x + 30, y + 20, steps=8)
        s.page.mouse.up()

    there_and_back(s, "dragging it", drag, "x", "y")

    def keys():
        s.page.locator(".easel").focus()
        for _ in range(4):
            s.page.keyboard.press("ArrowLeft")
        s.page.wait_for_timeout(1100)

    there_and_back(s, "arrow keys", keys, "x")
    there_and_back(s, "arrow keys again, after a pause", keys, "x")

    def wheel():
        box = s.page.locator(".easel").bounding_box()
        s.page.mouse.move(box["x"] + 80, box["y"] + 80)
        for _ in range(5):
            s.page.mouse.wheel(0, -60)
            s.page.wait_for_timeout(40)
        s.page.wait_for_timeout(1100)

    if not s.phone:
        there_and_back(s, "scrolling", wheel, "scale")

    s.tab("Colours")
    there_and_back(s, "main colours", lambda: s.press("Find the main colours"), "picks")
    s.page.locator(".pots button").first.click()
    there_and_back(s, "a marker", lambda: s.page.locator(".try").first.click(), "picks")
    there_and_back(s, "a typed marker", lambda: s.page.locator(".markernote").press_sequentially("abc"), "picks")
    s.page.locator(".markernote").press("Tab")
    there_and_back(s, "taking a colour off", lambda: s.press("Take it off the list"), "picks")

    s.tab("Print")
    there_and_back(s, "line colour", lambda: s.press("Black"), "ink")
    there_and_back(s, "thickness", lambda: s.press("Bold"), "thickness")
    there_and_back(s, "picture page", lambda: s.page.locator(".deskpanel [role=switch]", has_text="Picture page").click(), "picturePage")

    final = state(s)
    s.tab("Size")
    undo(s)
    ok("Print" in s.toast(), "it says when the change was on another tab", s.toast())
    redo(s)
    steps = s.work("w.past.length")
    for _ in range(steps):
        undo(s)
    empty = state(s)
    ok(not empty["characters"] and not empty["picks"] and not empty["border"], "Undo goes all the way back to the start")
    ok(s.page.locator(".deskhistory button").first.is_disabled(), "and then has nothing left")
    for _ in range(steps):
        redo(s)
    ok(state(s) == final, "Redo goes all the way forward again")
    s.is_saved()
    ok(T.saved()["ink"] == "black" and T.saved()["scale"] == final["scale"], "what's saved matches the screen")
    s.tab("Size")
    s.press("Show it all")
    n = s.work("w.past.length")
    s.press("One full page")
    ok(s.work("w.past.length") == n, "choosing what's already chosen isn't a step")


def shortcuts(s):
    s.open("paint/" + CARD)
    s.tab("Size")
    s.press("Flip")
    was = state(s)["flip"]
    s.page.keyboard.press("Control+z")
    s.page.wait_for_timeout(200)
    ok(state(s)["flip"] != was, "Control and Z work on the Size tab")
    s.page.keyboard.press("Control+Shift+z")
    s.page.wait_for_timeout(200)
    ok(state(s)["flip"] == was, "and with Shift it comes back")


def sizes(s):
    size = json.loads(post("/api/paint", {"size": {"name": "My binder", "w": 210, "h": 270}}) and get("/api/paint"))["sizes"][0]
    q = s.page
    # One painting is open, one is only saved, and one was saved before sizes were copied into paintings.
    old = dict(T.saved(), surface=size["id"])
    old.pop("space", None)
    post("/api/paint", {"work": {"id": "sv02-005", "card": {"id": "sv02-005", "name": "Old one"}, "state": old}})
    s.open("loved", ".segs")
    s.open("paint/" + CARD)
    s.tab("Size")
    s.press("My binder")
    s.press("Fill the space")
    s.is_saved()
    before = state(s)
    q.goto(T.APP + "/#papersizes")
    q.locator(".row button", has_text="Remove").click()
    q.wait_for_selector("#toast.on button")
    ok("stay the same" in s.toast() and q.locator(".row").count() == 0, "removing a size says what it means for paintings", s.toast())
    s.open("paint/" + CARD)
    s.tab("Size")
    ok(state(s) == before, "a painting on that size doesn't change")
    ok(q.locator(".deskpanel [aria-pressed=true]").first.inner_text() == "My binder", "and still shows its name")
    ok("21 × 27 cm" in q.inner_text(".deskpanel"), "and its real measurements")
    ok(T.saved("sv02-005")["space"] == {"name": "My binder", "w": 210.0, "h": 270.0}, "a painting saved earlier gets a copy too")
    s.open("paint/sv02-005")
    s.tab("Size")
    ok("21 × 27 cm" in q.inner_text(".deskpanel"), "and opens at the right size")
    s.tab("Print")
    q.wait_for_function("/sheet/.test(document.querySelector('.deskpanel .sum').textContent)")
    ok("My binder" in q.locator(".deskpanel .sum").first.inner_text(), "and prints at it", q.locator(".deskpanel .sum").first.inner_text())

    post("/api/paint", {"size": size})
    s.open("papersizes", ".row")
    q.locator(".row button", has_text="Remove").click()
    q.locator("#toast.on button").click()
    q.wait_for_selector(".row")
    ok(json.loads(get("/api/paint"))["sizes"] == [size], "Undo brings the size back, exactly as it was")

    lost = dict(old, surface="nosuchsize")
    post("/api/paint", {"work": {"id": "sv02-006", "card": {"id": "sv02-006", "name": "Lost one"}, "state": lost}})
    s.open("paint/sv02-006")
    ok("energy card now" in s.toast(), "a painting whose size can't be found says so", s.toast())
    box = s.work("[w.subject.w * w.state.scale, w.subject.h * w.state.scale, w.surface.w, w.surface.h]")
    ok(box[0] <= box[2] and box[1] <= box[3], "and is fitted to the card", box)


def slow_finder(s):
    q = s.page
    s.open("paint/sv02-011")
    s.circle()
    helper("crash")
    steps, shape = s.work("w.past.length"), state(s)["characters"]
    s.press("Add")
    s.tap(0.8, 0.8)
    q.wait_for_timeout(300)
    ok("Brush over that part" in s.toast(), "Add says so when the edge finder is gone", s.toast())
    ok(s.work("w.past.length") == steps and state(s)["characters"] == shape, "and leaves no trace")
    helper("ok")
    held = []
    q.route("**/api/edge", lambda route: held.append(route))  # never answered
    s.tab("Outline")
    s.press("Add another character")
    s.circle(0.3, 0.7, 0.15, settle=False)
    q.wait_for_timeout(400)
    ok(q.evaluate("document.querySelector('.deskpanel').inert"), "nothing else can change while it looks")
    q.keyboard.press("Control+z")
    ok(s.work("w.state.characters.length") == 2, "not even with the keyboard")
    q.wait_for_selector(".easelsay button", timeout=12000)
    q.screenshot(path="un-cancel.png")
    q.locator(".easelsay button").click()
    s.settled()
    ok(s.work("[w.state.characters.length, w.past.length].join()") == "1,%d" % steps, "Cancel takes back the loop, and only that")
    ok(not q.evaluate("document.querySelector('.deskpanel').inert") and "Stopped" in s.toast(), "and everything works again", s.toast())
    [route.abort() for route in held]
    q.unroute("**/api/edge")


def without_internet(servers, settings, log):
    post("/api/gift", {"id": "sv02-010", "note": "for later"})
    for _ in range(200):
        post("/api/next", {})
    cached = os.path.join(DATA, "cache")
    servers[0].kill()
    servers[2].kill()
    time.sleep(0.5)
    gift = hashlib.sha256(b"/cards/sv02-010").hexdigest() + ".json"
    os.rename(os.path.join(cached, gift), "un-gift.json")  # as if its details had been cleared out
    kept = 0
    for name in sorted(os.listdir(cached)):  # half of the cards haven't been looked at yet
        path = os.path.join(cached, name)
        with open(path, "rb") as f:
            body = f.read()
        if b'"localId"' in body and b'"illustrator"' in body and body.lstrip()[:1] == b"{":
            kept += 1
            if kept % 2:
                os.remove(path)
    print("cards stored:", kept // 2, "of", kept)
    servers[2] = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=settings, stdout=log, stderr=log)
    time.sleep(4)
    answers = [post("/api/next", {"first": k == 0, "abroad": k % 2 == 0}) for k in range(300)]
    ok(all(code == 200 for code, _ in answers), "300 cards in a row without the internet", sum(code != 200 for code, _ in answers))
    ok(len({c["id"] for _, c in answers}) > 40, "and plenty of different ones", len({c["id"] for _, c in answers}))
    loved = json.loads(get("/api/gifts"))
    ok([g["id"] for g in loved] == ["sv02-010"] and not json.loads(get("/api/notes")), "a picked card that can't load keeps waiting", loved)
    os.rename("un-gift.json", os.path.join(cached, gift))
    servers[2].kill()  # the internet is back, and five minutes have passed
    servers[2] = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=settings, stdout=log, stderr=log)
    time.sleep(4)
    code, first = post("/api/next", {"first": True})
    ok(code == 200 and first.get("note") == "for later", "and comes up once it can", first)
    ok(not json.loads(get("/api/gifts")) and len(json.loads(get("/api/notes"))) == 1, "exactly once")


def hanging_internet(servers, settings, log):
    """The worst kind of outage: the site picks up and then says nothing."""
    silent = socket.create_server(("127.0.0.1", 9955), backlog=50)
    for n in ("sv02-012", "sv02-013", "sv02-014"):
        for name in [hashlib.sha256(("/cards/" + n).encode()).hexdigest() + ".json"]:
            if os.path.exists(os.path.join(DATA, "cache", name)):
                os.remove(os.path.join(DATA, "cache", name))
    path = os.path.join(DATA, "loved.json")
    with open(path) as f:
        kept = json.load(f)
    kept["gifts"] = [{"id": n, "note": ""} for n in ("sv02-012", "sv02-013", "sv02-014")]
    with open(path, "w") as f:
        json.dump(kept, f)
    servers[2].kill()
    servers[2] = subprocess.Popen(
        [sys.executable, "-u", "app/server.py"], env=dict(settings, UPSTREAM="http://127.0.0.1:9955/v2/en"), stdout=log, stderr=log
    )
    time.sleep(4)
    began = time.time()
    code, _ = post("/api/next", {"first": True})
    first = time.time() - began
    ok(code == 200 and first < 30, "a hanging site means one wait", round(first, 1))
    began = time.time()
    good = sum(post("/api/next", {"first": True})[0] == 200 for _ in range(50))
    ok(good == 50 and time.time() - began < 10, "and then not again", round(time.time() - began, 1))
    ok(len(json.loads(get("/api/gifts"))) == 3, "the picked cards all still wait")
    silent.close()


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA)
    if os.path.isdir("e"):
        shutil.copytree("e", DATA, dirs_exist_ok=True)
    for extra in ("paint.json", "loved.json"):
        if os.path.exists(os.path.join(DATA, extra)):
            os.remove(os.path.join(DATA, extra))
    site = T.SITES
    settings = dict(
        os.environ, UPSTREAM=site + "/v2/en", BACKUP=site + "/bk", SHOP=site + "/shop", WIKI=site + "/wiki/", PHOTOS=site + "/jpic/"
    )
    settings.update(PAUSE="0", DATA_DIR=DATA, WARM="0", HELPER=T.HELPER)
    log = open("un.log", "w")
    servers = [
        subprocess.Popen([sys.executable, "tests/stand_in_sites.py"]),
        subprocess.Popen([sys.executable, "tests/stand_in_edge_finder.py", "8092"]),
        subprocess.Popen([sys.executable, "-u", "app/server.py"], env=settings, stdout=log, stderr=log),
    ]
    time.sleep(5)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            mac = Screen(browser, viewport={"width": 1440, "height": 820})
            mac.phone = False
            undo_everywhere(mac)
            shortcuts(mac)
            sizes(mac)
            slow_finder(mac)
            ok(not mac.errors, "no errors on the MacBook", mac.errors)
            post("/api/paint", {"remove": [CARD]})
            phone = Screen(browser, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
            phone.phone = True
            undo_everywhere(phone)
            ok(phone.page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "fits a phone")
            ok(not phone.errors, "no errors on the phone", phone.errors)
        without_internet(servers, settings, log)
        hanging_internet(servers, settings, log)
    finally:
        for server in servers:
            server.kill()
    print("problems:", T.bad)


if __name__ == "__main__":
    main()
