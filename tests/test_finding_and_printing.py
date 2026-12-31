"""The print button and its warnings, sets in search, sorting and searching Loved, and an expired page.

It starts its own copy of the app with stand-ins for every outside site. Run it from the folder above tests.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

import test_painting as T
from playwright.sync_api import sync_playwright
from test_painting import CARD, Screen, get, ok, post

DATA = "fp"
WARNING = "Part of the art is off the edge and won't print."


def flat(words):
    """Without accents, so É sorts with E."""
    return "".join(c for c in unicodedata.normalize("NFD", words.lower()) if not unicodedata.combining(c))


def warning(s):
    return s.page.locator(".deskpanel .cutoff").inner_text()


def printing(s, height):
    q = s.page
    s.open("paint/" + CARD)
    s.circle()
    q.locator(".desksegs button", has_text="Print").click()
    q.wait_for_function("/sheet/.test(document.querySelector('.deskpanel .sum').textContent)")
    button = q.locator(".deskpanel button", has_text="Make the pages to print")
    box = button.bounding_box()
    ok(box["y"] + box["height"] < height - 60, "the print button is on the screen straight away", box)
    more = q.locator(".deskpanel .more")
    ok(more.get_attribute("open") is None and not q.locator(".chip", has_text="Black").is_visible(), "the settings start folded away")
    ok(more.locator("summary span").inner_text() == "Grey lines, medium", "but say what they are", more.inner_text())
    ok(warning(s) == "", "no warning when everything fits")
    more.locator("summary").click()
    s.press("Black")
    ok(q.locator(".deskpanel .more").get_attribute("open") is not None, "they stay open while choosing")
    q.locator(".deskpanel [role=switch]", has_text="Picture page").click()
    ok("Black lines, medium. With a picture page" in more.locator("summary").inner_text(), "and the words follow along", more.inner_text())
    soft = q.locator(".deskpanel .sum", has_text="look soft")
    ok(not soft.is_visible(), "a card-sized picture is sharp enough")

    s.tab("Size")
    s.press("My binder")
    ok(warning(s) == "", "a fitted painting has no warning")
    s.press("Fill the space")
    ok(warning(s) == WARNING, "filling the space warns", warning(s))
    s.tab("Print")
    ok(warning(s) == WARNING, "on the Print tab too")
    ok(q.locator(".deskpanel .sum", has_text="look soft").is_visible(), "and a stretched picture is called soft")
    q.locator(".deskpanel [role=switch]", has_text="Picture page").click()
    ok(not q.locator(".deskpanel .sum", has_text="look soft").is_visible(), "but not when only lines are printed")
    s.tab("Size")
    s.press("Show it all")
    ok(warning(s) == "", "fitting it again clears the warning")
    for change, _back in (("w.state.x = 300", "w.state.x = 0"), ("w.state.y = -300", "w.state.y = 0")):
        s.work("(%s, 0)" % change)
        s.page.locator(".easel").focus()
        s.page.keyboard.press("ArrowLeft")
        ok(warning(s) == WARNING, "moving it off the edge warns: " + change)
        s.press("Show it all")
    # A border counts as part of the art, and a flipped painting is measured the right way round
    checks = s.work(
        """(() => {
          const out = [], st = w.state, box = w.subject;
          const at = (flip, x) => { st.flip = flip; st.x = x; return w.isCutOff };
          w.fit();
          const room = (w.surface.w - box.w * st.scale) / 2, middle = (box.x + box.w / 2 - w.width / 2) * st.scale;
          for (const flip of [false, true]) {
            const home = middle * (flip ? 1 : -1);
            out.push(at(flip, home), at(flip, home + room + 0.5), at(flip, home + room + 1.5), at(flip, home - room - 0.5), at(flip, home - room - 1.5));
          }
          w.fit(); st.flip = false; w.fit();
          const before = st.border; st.border = 60; const wide = w.isCutOff; st.border = before;
          return [out.join(), wide].join(' ');
        })()"""
    )
    ok(checks == "false,false,true,false,true,false,false,true,false,true true", "the edges are measured to the millimetre", checks)
    s.tab("Outline")
    s.press("Whole picture")
    s.tab("Size")
    s.press("Energy card")
    ok(warning(s) == "", "a whole card on a card has no warning")


def old_page(q):
    post("/api/loved", {"id": "sv02-001", "on": True})
    try:
        urllib.request.urlopen(T.APP + "/paint/file/abcdefgh1234")
        ok(False, "an old page isn't found")
    except urllib.error.HTTPError as e:
        ok(e.code == 404 and "text/html" in e.headers["Content-Type"], "an expired page is a page, not code")
    q.goto(T.APP + "/paint/file/abcdefgh1234")
    ok("This page has expired" in q.inner_text("h1"), "it says so")
    q.locator("a.btn").click()
    q.wait_for_selector(".segs")
    ok(q.locator(".segs [aria-selected=true]").first.inner_text() == "Painting", "and its button leads to the paintings")


def searching(q):
    names = {"cards": [{"id": "sv01-%03d" % n, "name": "Eeveeish"} for n in range(1, 40)]}
    sets = [{"id": "sv0%d" % n, "name": "Set %d" % n} for n in range(1, 10)]
    answer = dict(names, artists=["Artist %d" % n for n in range(9)], sets=sets, more={}, counts={})
    q.route("**/api/search?*", lambda route: route.fulfill(json=answer))
    q.goto(T.APP + "/#find/eevee")
    q.wait_for_selector(".tucked .chip")
    chips = q.locator("#main .chip").all_inner_texts()
    ok(chips == ["Artist 0", "Artist 1", "Artist 2", "More artists", "9 matching sets"], "sets wait behind one button", chips)
    card = q.locator(".grid .thumb").first.bounding_box()
    ok(card["y"] < 500, "so the first card is on the screen", card)
    q.locator(".chip", has_text="matching sets").click()
    ok(q.locator(".tucked .chip").count() == 9 and q.evaluate("document.activeElement.textContent") == "Set 1", "and they all open up")
    q.locator(".chip", has_text="Set 4").click()
    q.wait_for_function("location.hash == '#set/sv04'")
    q.wait_for_timeout(500)
    q.go_back()
    q.wait_for_selector(".tucked .chip")
    ok(q.locator(".tucked .chip").count() == 9, "and stay open on the way back")
    q.fill("input[type=search]", "set 3")
    q.wait_for_selector("h2:text-is('Sets')")
    chips = q.locator("#main .chip").all_inner_texts()
    ok(chips[-4:] == ["Set 1", "Set 2", "Set 3", "More sets"], "a set's whole name puts sets first, three of them", chips)
    answer.update(cards=[], artists=[], sets=sets[:4])
    q.fill("input[type=search]", "nothing but sets")
    q.wait_for_function("document.querySelectorAll('#main .chip').length == 4")
    ok("More sets" not in q.inner_text("#main"), "a button never hides just one")
    q.unroute("**/api/search?*")


def loved(q):
    for n in range(1, 20):
        post("/api/loved", {"id": "sv02-%03d" % n, "on": True})
    q.goto(T.APP + "/#loved")
    q.wait_for_selector(".segs")
    q.reload()
    q.wait_for_selector(".grid .thumb")
    ok(q.locator(".orders").count() == 0, "19 cards need no search box")
    for n in (1, 2, 3, 4, 5, 6):
        post("/api/loved", {"id": "sv01-%03d" % n, "on": True})
    q.reload()
    q.wait_for_selector(".orders")
    cards = {c["id"]: c for c in json.loads(get("/api/loved"))}
    shown = lambda: q.evaluate("[...document.querySelectorAll('#main .grid .thumb')].map((x) => x.dataset.card)")
    newest = list(cards)
    ok(shown() == newest, "Newest is how it starts", shown()[:4])
    for order, key in (("Name", "name"), ("Artist", "artist"), ("Set", "set")):
        q.locator(".orders button", has_text=order).click()
        got = [flat(cards[i][key]) for i in shown()]
        ok(got == sorted(got) and len(got) == 25, "in order of " + key, got[:5])
    q.reload()
    q.wait_for_selector(".orders")
    ok(q.locator(".orders [aria-pressed=true]").inner_text() == "Set", "the order is remembered")
    artist = cards[newest[0]]["artist"]
    box = q.locator("#main input[type=search]")
    box.fill(" " + artist.upper() + " ")
    ok(set(shown()) == {i for i in cards if cards[i]["artist"] == artist}, "finds an artist, whatever the capitals")
    box.fill(cards[newest[0]]["name"][:4] + " " + cards[newest[0]]["number"])
    ok(newest[0] in shown() and len(shown()) < 25, "finds a name and number together", shown())
    q.locator("#main .grid .thumb").first.click()
    q.wait_for_function("location.hash.startsWith('#card/')")
    q.wait_for_timeout(600)
    q.go_back()
    q.wait_for_selector(".orders")
    ok(box.input_value() != "" and len(shown()) < 25, "the search is still there after looking at a card")
    box.fill("zzzz")
    ok("None of your loved cards match" in q.inner_text("#main") and not shown(), "says when nothing matches")
    q.locator("#main .clear").click()
    ok(len(shown()) == 25 and not q.locator("#main .clear").is_visible(), "the cross clears it")
    box.fill("zzzz")
    q.locator("nav a", has_text="News").click()
    q.wait_for_timeout(600)
    q.locator("nav a", has_text="Loved").click()
    q.wait_for_selector(".orders")
    ok(box.input_value() == "" and len(shown()) == 25, "coming back later starts fresh")
    ok(q.evaluate("document.documentElement.scrollWidth <= innerWidth"), "fits the screen")


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA)
    site = T.SITES
    settings = dict(
        os.environ, UPSTREAM=site + "/v2/en", BACKUP=site + "/bk", SHOP=site + "/shop", WIKI=site + "/wiki/", PHOTOS=site + "/jpic/"
    )
    settings.update(PAUSE="0", DATA_DIR=DATA, WARM="0", HELPER=T.HELPER)
    log = open("fp.log", "w")
    servers = [
        subprocess.Popen([sys.executable, "tests/stand_in_sites.py"]),
        subprocess.Popen([sys.executable, "tests/stand_in_edge_finder.py", "8092"]),
        subprocess.Popen([sys.executable, "-u", "app/server.py"], env=settings, stdout=log, stderr=log),
    ]
    time.sleep(5)
    try:
        post("/api/paint", {"size": {"name": "My binder", "w": 210, "h": 270}})
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, options in (
                ("phone", {"viewport": {"width": 390, "height": 760}, "has_touch": True, "is_mobile": True}),
                ("computer", {"viewport": {"width": 1440, "height": 780}}),
            ):
                print("==", name)
                post("/api/paint", {"remove": [CARD]})
                post("/api/resetloved", {"sure": True})
                s = Screen(browser, **options)
                printing(s, options["viewport"]["height"])
                old_page(s.page)
                searching(s.page)
                loved(s.page)
                ok(not s.errors, "no errors on the " + name, s.errors)
                s.context.close()
    finally:
        for server in servers:
            server.kill()
    print("problems:", T.bad)


if __name__ == "__main__":
    main()
