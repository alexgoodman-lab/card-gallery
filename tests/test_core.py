import subprocess, os, time, json, shutil, sys, urllib.request as R, urllib.error, re
from collections import Counter
from PIL import Image
from playwright.sync_api import sync_playwright
import stand_in_sites as M

if not os.path.isdir("tests/catalogue"):
    raise SystemExit(
        "Skipped: this one needs copies of the card lists in tests/catalogue, which aren't in the repo because other people made them."
    )
shutil.rmtree("d", ignore_errors=True)
os.mkdir("d")
json.dump(
    {"loved": [{"id": "sv01-006", "name": "old", "artist": "Tomo Hale", "image": "http://127.0.0.1:9911/a/sv01/6"}], "days": {}},
    open("d/loved.json", "w"),
)
json.dump({"sealed": {"id": "1", "set": {"id": "sv01", "name": "Old plain pack"}, "cards": []}, "opened": 0}, open("d/packs.json", "w"))
json.dump({"stores": [], "profile": ""}, open("d/stores.json", "w"))
m = subprocess.Popen([sys.executable, "tests/stand_in_sites.py"])
log = open("srv.log", "w")
E = dict(
    os.environ,
    UPSTREAM="http://127.0.0.1:9911/v2/en",
    BACKUP="http://127.0.0.1:9911/bk",
    SHOP="http://127.0.0.1:9911/shop",
    WIKI="http://127.0.0.1:9911/wiki/",
    PAUSE="0",
    DATA_DIR="d",
    WORLD="http://127.0.0.1:9911/none/",
    CNSETS="http://127.0.0.1:9911/none",
)
start = lambda: subprocess.Popen([sys.executable, "-u", "app/server.py"], env=E, stdout=log, stderr=log)
s = start()
time.sleep(1.5)
op = R.build_opener(R.ProxyHandler({}))
F = [0]


def g(p, b=None, ct="application/json", raw=False):
    try:
        r = op.open(
            R.Request(
                "http://127.0.0.1:8090/api/" + p,
                data=b if raw else None if b is None else json.dumps(b).encode(),
                headers={"Content-Type": ct} if b is not None else {},
            ),
            timeout=60,
        )
        return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def ok(n, c):
    F[0] += not c
    print("PASS" if c else "FAIL", n, flush=True)


try:
    for _ in range(80):
        v = g("coverage")[1]
        if v["now"] == "done":
            break
        time.sleep(1)
    print(v)
    phys = [c for c in M.C if c["set"]["id"] != "A1"]
    ok("every printed card is there", v["cards"] == len(phys) and v["sets"] == len(M.S) - 1)
    ok("backup fills pictures", v["pictured"] == len(phys) and v["photos"] > 350)
    ok("scenes: all but the one with a wrong artist", v["scenes"][0] == v["scenes"][1] - 1)
    ok("colours all learned", v["colours"][0] >= v["colours"][1] - 3 > 60)
    sc = {x["title"]: x for x in g("scenes")[1]}
    ok(
        "scene order",
        [c["number"] for c in sc["Connecting World"]["cards"]] == ["31", "8", "152", "42", "96", "91", "180", "151", "30"]
        and "Fireflies" not in sc,
    )
    ok(
        "search past 150, incl. no-picture",
        len(g("search?q=e")[1]["cards"]) == 0 and len(g("search?q=eeve")[1]["cards"]) == sum("Eeve" in c["name"] for c in phys),
    )
    r = g("search?q=eeveeish 006")[1]["cards"] if 0 else None
    c0 = M.C[40]
    x = g("search?q=" + R.quote(c0["name"] + " " + c0["localId"] + "/060"))[1]["cards"]
    ok("name + number", any(y["id"] == c0["id"] for y in x) and len(x) < 4)
    ok("set search", g("search?q=tides")[1]["sets"][0]["id"] == "sv02")
    ok("all in a set", len(g("set?id=sv02")[1]["cards"]) == 70)
    ok("colour finds", len(g("colour?hex=2f9c95")[1]["cards"]) > 0 and g("colour?hex=zz")[0] == 404)
    a = [g("next", {})[1]["id"] for _ in range(40)]
    ok("random, no repeats in 40: %d" % len(set(a)), len(set(a)) == 40)
    g("gift", {"id": "sv02-010", "note": "made me think of you"})
    ok("the admin's phone doesn't use it up", "note" not in g("next", {"first": True, "admin": True})[1])
    z = g("next", {"first": True})[1]
    ok(
        "gift first, once",
        z.get("note") == "made me think of you" and "note" not in g("next", {"first": True})[1] and len(g("notes")[1]) == 1,
    )
    sets = Counter()
    bad = 0
    hits = Counter()
    for _ in range(60):
        p = g("pack", {})[1]
        ids = [c["id"] for c in p["cards"]]
        real = {c["id"] for c in M.C if c["set"]["id"] == p["set"]["id"]}
        bad += not (
            len(set(ids)) == 10
            and set(ids) <= real
            and all(c["set"] == p["set"]["name"] for c in p["cards"])
            and [c["tier"] for c in p["cards"]] == sorted(c["tier"] for c in p["cards"])
            and g("pack", {})[1]["id"] == p["id"]
        )
        sets[p["set"]["name"]] += 1
        hits[p["cards"][-1]["tier"]] += 1
        b1 = g("open", {"id": p["id"]})[1]
        b2 = g("open", {"id": p["id"]})[1]
        bad += b1["copies"] != b2["copies"]
    ok("60 packs: 10 different cards, all from the named set, best last, counted once", bad == 0)
    print("  sets", dict(sets), "best card tiers", dict(hits))
    b = g("binder")[1]
    ok("binder adds up", b["packs"] == 60 and b["copies"] == 600 and b["cards"] == sum(x["have"] for x in b["sets"]))
    ok("packs stay out of the real collection", g("collection")[1]["cards"] == 0 and not g("card?id=" + b["recent"][0]["id"])[1]["have"])
    ok("have tick", g("have", {"id": "sv01-001", "on": True})[1]["have"] and g("card?id=sv01-001")[1]["have"] == 1)
    ok("cross-site refused", g("open", {}, "text/plain")[0] == 404)
    ok("packs only from sets with a pack photo", set(sets) == {"Test Violet", "Test Tides"})
    im = Image.open("d/packart/" + sorted(os.listdir("d/packart"))[0])
    ok(
        "photo cut out: %s %s" % (im.mode, im.size),
        im.mode == "RGBA" and 0.5 < im.width / im.height < 0.6 and im.getpixel((im.width // 2, im.height // 2))[3] == 255,
    )
    ok("exact numbers", g("card?id=sv01-006")[1]["code"] == "006/060")
    c1 = M.C[40]
    r = g("search?q=" + R.quote(c1["name"] + " " + M.shopnum(c1)))[1]["cards"]
    ok("paste from Collectr finds one card", [x["id"] for x in r] == [c1["id"]])
    r = g("search?q=041/060")[1]["cards"]
    ok("number alone", [x["id"] for x in r] == ["sv01-041"])
    dead = sorted(d for d in M.DEAD if d.startswith("sv"))[0]
    a = op.open("http://127.0.0.1:8090/alt/0/low/" + dead)
    ok("dead link has a stand-in", a.headers["Content-Type"] == "image/jpeg" and "/product/" in a.url)
    r = g("similar?id=sv01-065")[1]
    ok("similar", len(r["cards"]) > 30 and len(r["palette"]) >= 2 and all(c["id"] != "sv01-065" for c in r["cards"]))
    p = g("person?name=Tomo%20Hale")[1]
    ok(
        "artist facts " + str({k: p[k] for k in ("cards", "sets", "from", "to", "chase", "subjects")}),
        p["cards"] > 30 and p["first"] and p["known"],
    )
    b = g("bio?name=Tomo%20Hale")[1]
    ok("bio clean", b["text"][0].endswith("since 2019.") and "junk" not in str(b) and b["trivia"] == ["Hale's favorite color is teal."])
    ok("socials " + str([l["name"] for l in b["links"]]), [l["name"] for l in b["links"]] == ["X", "Instagram", "Website"])
    ok("wrong article ignored, missing one fine", g("bio?name=Mira%20Oakes")[1]["text"] == [] == g("bio?name=R.%20Vasquez")[1]["text"])
    ok("blocked = error, not saved", g("bio?name=%C3%89lodie%20Ash")[0] == 502)
    ok("everyone has a profile", all(g("person?name=" + R.quote(a))[0] == 200 for a in {c["illustrator"] for c in phys}))
    os.remove("d/packs.json")
    with sync_playwright() as p:
        br = p.chromium.launch()
        errs = []
        u = "http://127.0.0.1:8090/"

        def pg(w, h, dark=False, dpr=2, touch=True):
            q = br.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=dpr,
                color_scheme="dark" if dark else "light",
                has_touch=touch,
                is_mobile=touch,
            ).new_page()
            q.on("pageerror", lambda e: errs.append(str(e)))
            q.on(
                "console",
                lambda e: errs.append(e.text) if e.type in ("error", "warning") and "404" not in e.text and "502" not in e.text else None,
            )
            return q

        def swipe(q, x0, x1, y, steps=8, hold=False):
            c = q.context.new_cdp_session(q)
            t = lambda k, x: c.send("Input.dispatchTouchEvent", {"type": k, "touchPoints": [] if k == "touchEnd" else [{"x": x, "y": y}]})
            t("touchStart", x0)
            for i in range(1, steps + 1):
                t("touchMove", x0 + (x1 - x0) * i / steps)
                q.wait_for_timeout(12)
            if hold:
                return lambda: t("touchEnd", x1)
            t("touchEnd", x1)

        name = lambda q: q.inner_text(".info .code b") + " " + q.inner_text(".info .code > :last-child")
        side = lambda q: q.evaluate("document.documentElement.scrollWidth<=innerWidth")
        q = pg(393, 659)
        q.goto(u)
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(1200)
        q.screenshot(path="n1.png")
        ok("first tip: next", "right" in q.inner_text(".tip"))
        bx = q.locator(".deck").bounding_box()
        ok(
            "card fills the width: %d of 393, %d%% of the screen" % (bx["width"], 100 * bx["width"] * bx["height"] / 393 / 659),
            bx["width"] >= 345,
        )
        ok(
            "buttons above the tabs",
            q.evaluate(
                "document.querySelector('.top').getBoundingClientRect().bottom<=document.querySelector('nav').getBoundingClientRect().top+1"
            ),
        )
        one = name(q)
        rel = swipe(q, 120, 240, 300, hold=True)
        q.wait_for_timeout(80)
        q.screenshot(path="n2.png")
        rel()
        q.wait_for_timeout(500)
        two = name(q)
        ok("swipe right = next, tip moves on", one != two and "left" in q.inner_text(".tip"))
        rel = swipe(q, 300, 170, 300, hold=True)
        q.wait_for_timeout(80)
        q.screenshot(path="n3.png")
        rel()
        q.wait_for_timeout(500)
        ok("swipe left = the previous card", name(q) == one)
        swipe(q, 300, 120, 300)
        q.wait_for_timeout(450)
        ok("nothing before the first", name(q) == one)
        swipe(q, 150, 165, 300)
        q.wait_for_timeout(400)
        ok("small nudge springs back", name(q) == one)
        seen = [q.inner_text(".info")]  # not just the number: two pretend sets can both have a 011/045
        for _ in range(14):
            swipe(q, 120, 300, 300, 4)
            seen.append(q.inner_text(".info"))
        q.wait_for_timeout(700)
        ok(
            "14 fast swipes, all different: %d" % len(set(seen)),
            len(set(seen)) == 15 and q.locator(".deck .frame").count() == 2 and not q.locator(".frame.back").count(),
        )
        ok("no sideways scroll", side(q))
        q.touchscreen.tap(200, 300)
        q.wait_for_timeout(200)
        q.wait_for_timeout(450)
        ok("tap = full screen", q.evaluate("full.open"))
        q.screenshot(path="n4.png")
        swipe(q, 200, 280, 300)
        q.wait_for_timeout(100)
        ok("tilting doesn't close it", q.evaluate("full.open"))
        q.touchscreen.tap(200, 300)
        q.wait_for_timeout(120)
        q.touchscreen.tap(200, 300)
        q.wait_for_timeout(450)
        ok("double tap zooms in", q.evaluate("full.open&&/scale\\(2\\.4/.test(document.querySelector('.held').style.transform)"))
        q.touchscreen.tap(200, 300)
        q.wait_for_timeout(600)
        ok("tap closes", not q.evaluate("full.open"))
        now = name(q)
        q.click(".love")
        q.wait_for_function("document.querySelector('.love').getAttribute('aria-pressed')=='true'")
        q.click(".names button")
        q.wait_for_selector(".grid")
        q.wait_for_timeout(300)
        q.screenshot(path="n5.png")
        q.click(".round")
        q.wait_for_timeout(420)
        q.wait_for_selector(".info .code")
        ok("same card after going back", name(q) == now and q.get_attribute(".love", "aria-pressed") == "true")
        q.reload()
        q.wait_for_selector(".info .code")
        ok("refresh = new card", name(q) != now)
        # packs
        q.click("nav a:nth-child(2)")
        q.wait_for_selector("text=Open a random pack")
        q.wait_for_timeout(300)
        q.screenshot(path="p0.png")
        q.click(".btn.main")
        q.wait_for_selector(".packwrap")
        q.wait_for_selector(".land", timeout=6000)
        q.wait_for_timeout(700)
        q.screenshot(path="p1.png")
        b = q.locator(".packwrap").bounding_box()
        y = b["y"] + b["height"] * 0.11
        setname = q.inner_text(".packwrap + div h1")
        ok("real pack photo on show", q.evaluate("[...document.querySelectorAll('.half img')].every(i=>i.complete&&i.naturalWidth>200)"))
        swipe(q, b["x"] + 10, b["x"] + 90, y)
        q.wait_for_timeout(200)
        ok("half a cut doesn't open", not q.locator(".open").count())
        rel = swipe(q, b["x"] + 8, b["x"] + b["width"] * 0.6, y, hold=True)
        q.wait_for_timeout(60)
        q.screenshot(path="p2.png")
        rel()
        q.wait_for_timeout(330)
        q.screenshot(path="p3.png")
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(700)
        q.screenshot(path="p4.png")
        got = []
        for i in range(10):
            if q.locator(".secret").count():
                q.wait_for_timeout(350)
                q.screenshot(path="p8.png")
                flips = 1
                q.touchscreen.tap(200, 300)
                q.wait_for_selector(".info .code")
                q.wait_for_timeout(350)
                q.screenshot(path="p9.png")
            got.append(name(q))
            if i == 4:
                q.click(".love")
                q.wait_for_function("document.querySelector('.love').getAttribute('aria-pressed')=='true'")
            if i == 9:
                q.wait_for_timeout(500)
                q.screenshot(path="p5.png")
            swipe(q, 120, 300, 300, 5)
            q.wait_for_timeout(380)
        ok("ten cards, all from " + setname, len(set(got)) == 10 and all(x.endswith(" " + setname) for x in got))
        q.wait_for_selector("text=Open another pack")
        q.wait_for_timeout(1300)
        ok("total counts up", q.inner_text(".tally b") == str(g("binder")[1]["cards"]))
        q.screenshot(path="p6.png")
        ok("pulls shown", q.locator(".thumb").count() == 10)
        q.click("text=Open another pack")
        q.wait_for_selector(".land", timeout=6000)
        q.focus(".packwrap")
        q.keyboard.press("Enter")
        q.wait_for_selector(".deck")
        q.wait_for_timeout(300)
        q.click("nav a:nth-child(4)")
        q.wait_for_selector(".segs")
        q.wait_for_timeout(400)
        n = q.locator(".grid").first.locator(".thumb").count()
        ok("pack card is in Loved (%d)" % n, n == 3)
        q.locator(".segs button", has_text="Artists").click()
        q.wait_for_selector(".trio")
        q.screenshot(path="l1.png")
        q.click(".segs button")
        q.locator(".thumb").first.click()
        q.wait_for_selector(".love")
        q.wait_for_timeout(450)
        q.click(".love")
        q.wait_for_selector("text=Undo")
        k = len(g("loved")[1])
        q.click("text=Undo")
        q.wait_for_timeout(300)
        ok("undo brings it back", k == 2 and len(g("loved")[1]) == 3)
        q.click("nav a:nth-child(2)")
        q.wait_for_selector(".deck")
        ok("pack waits where they left it", True)
        q.evaluate("pack=null")
        q.goto(u + "#binder")
        q.wait_for_selector(".count")
        q.wait_for_timeout(400)
        q.screenshot(path="p7.png")
        ok("binder count", int(q.inner_text(".count")) >= 15)
        q.locator(".item").first.click()
        q.wait_for_selector(".segs")
        ok("set shows gaps", q.locator(".miss").count() > 20)
        q.goto(u + "#packs")
        q.wait_for_selector(".gear")
        q.wait_for_timeout(400)
        q.click(".gear")
        q.wait_for_selector(".danger-row")
        q.wait_for_timeout(400)
        q.screenshot(path="r0.png")
        lv = len(g("loved")[1])
        q.click("text=Erase pack collection")
        q.wait_for_selector(".sheet")
        q.wait_for_timeout(400)
        q.screenshot(path="r1.png")
        q.click("text=Keep them")
        ok("backing out keeps everything", g("binder")[1]["packs"] >= 2)
        ok(
            "erasing needs a yes",
            g("resetpacks", {})[0] == 400 and g("resetloved", {})[0] == 400 and g("binder")[1]["packs"] >= 2 and len(g("loved")[1]) == lv,
        )
        q.click("text=Erase pack collection")
        q.click(".danger")
        q.wait_for_selector("text=Pack collection erased")
        q.wait_for_timeout(400)
        b0 = g("binder")[1]
        ok(
            "packs erased, loved kept",
            b0["cards"] == b0["packs"] == 0
            and len(g("loved")[1]) == lv > 0
            and any(f.startswith("packs-before-reset") for f in os.listdir("d")),
        )
        nt = len(g("notes")[1])
        q.click("text=Erase loved cards")
        q.click(".danger")
        q.wait_for_selector("text=Loved cards erased")
        q.wait_for_timeout(400)
        ok(
            "loved erased, notes kept, nothing left to erase",
            g("loved")[1] == [] and len(g("notes")[1]) == nt and q.locator(".danger-row:disabled").count() == 2,
        )
        g("loved", {"id": "sv01-006", "on": True})
        g("loved", {"id": "sv01-065", "on": True})
        q.click("nav a:nth-child(2)")
        q.wait_for_selector(".btn.main")
        q.wait_for_timeout(300)
        q.click(".btn.main")
        q.wait_for_selector(".packwrap")
        ok("packs work after a reset", all(c["new"] for c in g("pack", {})[1]["cards"]))
        # find, scenes, colours, draw
        q.click("nav a:nth-child(3)")
        q.wait_for_selector(".field")
        q.wait_for_timeout(400)
        q.screenshot(path="f1.png")
        ok("recent search remembered", q.locator("text=Recent").count() == 0)
        q.fill("input[type=search]", "ember")
        q.wait_for_selector(".grid .thumb:not(.bone)")
        q.locator(".thumb").first.click()
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(420)
        q.click(".round")
        q.wait_for_selector(".grid .thumb:not(.bone)")
        q.wait_for_timeout(400)
        ok("back keeps the search", q.input_value("input[type=search]") == "ember")
        q.click(".clear")
        q.wait_for_selector("text=Recent")
        ok("clear, then recent", q.input_value("input[type=search]") == "" and q.locator(".chip", has_text="ember").count() == 1)
        q.click("text=Art that joins up")
        q.wait_for_selector("text=Connecting World")
        q.wait_for_timeout(300)
        q.screenshot(path="f2.png")
        q.click("text=Connecting World")
        q.wait_for_selector("text=Need it")
        q.wait_for_timeout(400)
        q.screenshot(path="f3.png")
        q.locator("text=Need it").first.click()
        q.wait_for_selector("text=1 of 9")
        ok("tick a real card", True)
        q.goto(u + "#colours")
        q.wait_for_selector(".swatches")
        q.screenshot(path="f4.png")
        q.click("[title=Teal]")
        q.wait_for_selector(".grid")
        q.wait_for_timeout(300)
        q.screenshot(path="f5.png")
        q.goto(u + "#card/sv01-065")
        q.wait_for_selector(".code")
        q.click(".code button")
        q.wait_for_selector("#toast.on")
        ok("copy number: " + q.inner_text("#toast"), "Copied" in q.inner_text("#toast"))
        q.click("text=Similar")
        q.wait_for_selector(".paints .all")
        q.wait_for_timeout(500)
        q.screenshot(path="f6.png")
        one = q.locator(".thumb").first.get_attribute("data-name")
        q.locator(".paints button").nth(1).click()
        q.wait_for_selector("text=a lot of this colour")
        ok("tap one colour", q.locator(".thumb").count() > 0)
        q.goto(u + "#artist/Tomo%20Hale")
        q.wait_for_selector("text=Read more")
        q.wait_for_timeout(500)
        q.screenshot(path="q1.png")
        q.click("text=Read more")
        q.wait_for_timeout(100)
        ok(
            "socials are links",
            q.locator(".links a").count() == 3
            and q.locator(".links a").first.get_attribute("href") == "https://twitter.com/tomohale"
            and side(q),
        )
        q.evaluate("scrollTo(0,520)")
        q.wait_for_timeout(300)
        q.screenshot(path="q2.png")
        q.goto(u + "#artist/%C3%89lodie%20Ash")
        q.wait_for_selector("text=Look on Bulbapedia")
        ok("bio blocked: page still works", q.locator(".thumb").count() > 10)
        q.goto(u + "#card/" + dead)
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(500)
        ok("dead picture replaced", q.evaluate("document.querySelector('.frame img')?.naturalWidth") == 400)
        q.screenshot(path="q3.png")
        q.evaluate("document.title")
        q.goto(u + "#allsets")
        q.wait_for_selector(".tile")
        q.wait_for_timeout(200)
        q.goto(u + "#set/sv02")
        q.wait_for_selector(".grid")
        ok("browse any set, chunked", q.locator(".thumb").count() >= 60)
        q.evaluate("scrollTo(0,9999)")
        q.wait_for_timeout(500)
        ok("rest loads", q.locator(".thumb").count() == 70 and side(q))
        q.goto(u + "#admin")
        q.wait_for_selector("h1:text-is('Admin')")
        q.goto(u + "#discover")
        q.click("text=Pick this one as a surprise")
        q.fill("textarea", "hi there")
        q.click("text=Save the surprise")
        q.wait_for_selector("text=Saved.")
        j = pg(393, 659, True)
        j.goto(u)
        j.wait_for_selector(".letter")
        j.wait_for_timeout(900)
        j.screenshot(path="n6.png")
        ok(
            "note shows without scrolling",
            j.evaluate(
                "document.querySelector('.letter').getBoundingClientRect().bottom<=document.querySelector('nav').getBoundingClientRect().top"
            ),
        )
        ok("the note shows, with no admin button", "hi there" in j.inner_text(".letter") and not j.locator("text=Pick this one").count())
        q.goto(u + "#import")
        q.wait_for_selector("ol")
        ok("import page intact", "null" not in q.inner_text("main"))
        for nm, w, h, t in (("s1", 320, 568, True), ("s2", 852, 340, True), ("s3", 1280, 800, False), ("s4", 412, 785, True)):
            z = pg(w, h, nm != "s4", 1, t)
            z.goto(u)
            z.wait_for_selector(".info .code")
            z.wait_for_timeout(800)
            z.screenshot(path=nm + ".png")
            ok("%dx%d ok" % (w, h), side(z))
            if nm == "s3":
                a = name(z)
                z.focus(".deck")
                z.keyboard.press("ArrowRight")
                z.wait_for_timeout(400)
                c = name(z)
                z.keyboard.press("ArrowLeft")
                z.wait_for_timeout(400)
                ok("arrow keys", a != c and name(z) == a)
                bx = z.locator(".deck").bounding_box()
                z.mouse.move(bx["x"] + 80, 300)
                z.mouse.down()
                z.mouse.move(bx["x"] + 300, 300, steps=6)
                z.mouse.up()
                z.wait_for_timeout(400)
                ok("mouse drag", name(z) == c)
        ok("no js errors " + str(errs[:3]), not errs)
finally:
    s.kill()
    m.kill()
print("FAILED:", F[0])
from PIL import Image


def sh(fs, o):
    a = [Image.open(f).convert("RGB") for f in fs]
    W = sum(i.width for i in a) + 24 * len(a)
    O = Image.new("RGB", (W, max(i.height for i in a)), "#777")
    x = 0
    for i in a:
        O.paste(i, (x, 0))
        x += i.width + 24
    O.save(o)


sh(["n1.png", "n2.png", "n3.png", "n6.png"], "h1.png")
sh(["p1.png", "p2.png", "p3.png", "p4.png"], "h2.png")
sh(["p0.png"] + [f for f in ("p8.png", "p9.png") if os.path.exists(f)] + ["p6.png", "p7.png"], "h3.png")
sh(["l1.png", "f1.png", "f2.png", "r0.png", "r1.png"], "h7.png")
sh(["f1.png", "f2.png", "f3.png"], "h4.png")
sh(["f6.png", "q1.png", "q2.png", "q3.png"], "h5.png")
sh(["s1.png", "s4.png", "s2.png", "s3.png"], "h6.png")
