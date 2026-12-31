import subprocess, os, time, json, shutil, sys, urllib.request as R, urllib.error
from playwright.sync_api import sync_playwright

shutil.rmtree("n", ignore_errors=True)
os.makedirs("n/world")
if not os.path.isdir("tests/catalogue"):
    raise SystemExit(
        "Skipped: this one needs copies of the card lists in tests/catalogue, which aren't in the repo because other people made them."
    )
for f in os.listdir("tests/catalogue"):
    shutil.copy("tests/catalogue/" + f, "n/world/" + f)
A = "127.0.0.1:9911"
json.dump(
    {
        "stores": [
            {"name": "Corner! Cards", "host": A, "where": "Main Street", "page": "/x"},
            {"name": "Busy Store", "host": "localhost:9911", "where": "Second Street", "page": "/x"},
            {"name": "Dead Store", "host": "127.0.0.1:9", "where": "", "page": "/x"},
        ],
        "profile": "",
    },
    open("n/stores.json", "w"),
)
E = dict(
    os.environ,
    UPSTREAM=f"http://{A}/v2/en",
    BACKUP=f"http://{A}/bk",
    SHOP=f"http://{A}/shop",
    WIKI=f"http://{A}/wiki/",
    PHOTOS=f"http://{A}/jpic/",
    PAUSE="0",
    DATA_DIR="n",
    STORE_SCHEME="http://",
)
m = subprocess.Popen([sys.executable, "tests/stand_in_sites.py"])
s = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=E, stdout=open("srv10.log", "w"), stderr=subprocess.STDOUT)
time.sleep(5)
op = R.build_opener(R.ProxyHandler({}))
F = [0]


def g(p, b=None):
    try:
        r = op.open(
            R.Request(
                "http://127.0.0.1:8090/api/" + p,
                data=None if b is None else json.dumps(b).encode(),
                headers={"Content-Type": "application/json"} if b is not None else {},
            ),
            timeout=60,
        )
        return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def ok(n, c):
    F[0] += not c
    print("PASS" if c else "FAIL", n, flush=True)


log = lambda: json.load(op.open(f"http://{A}/log"))
try:
    ok("nothing asked of any store until they look", log() == [])
    for _ in range(230):
        v = g("coverage")[1]
        if v["now"] in ("colours", "pictures", "more pack art", "Japanese artists", "done") and v["covers"]["cn"][0] > 50:
            break
        time.sleep(1)
    print("  ", v["covers"], "packs", v["packs"], "jp", v["jpacks"], "cn", v["cpacks"])
    ok(
        "pictures: Chinese %d of %d, Japanese %d of %d" % (*v["covers"]["cn"], *v["covers"]["jp"]),
        v["covers"]["cn"][0] > 200 and v["covers"]["jp"][0] > 400,
    )
    ok("Chinese packs: %d" % v["cpacks"], v["cpacks"] > 30)
    seen = set()
    bad = 0
    for _ in range(70):
        p = g("pack", {})[1]
        sid = p["set"]["id"]
        seen.add(sid[:2])
        real = {c["id"] for c in g("set?id=" + sid)[1]["cards"]}
        bad += not (len({c["id"] for c in p["cards"]}) == 10 and {c["id"] for c in p["cards"]} <= real)
        bad += op.open("http://127.0.0.1:8090" + p["art"]["src"]).status != 200
        g("open", {"id": p["id"]})
    ok(
        "70 packs from three languages, all from their own set, all with a pack photo: " + str(seen),
        bad == 0 and seen == {"sv", "jp", "cn"},
    )
    x = g("store?host=" + A)[1]
    T = [(i["title"], i["price"]["cents"], i["in"], i["more"]) for i in x["items"]]
    ok(
        "shelf: only sealed Pokemon, in stock first",
        len(T) == 12 and all(t[2] for t in T[:11]) and not T[11][2] and not any(w in str(T) for w in ("Deck Box", "PSA", "Yu-Gi")),
    )
    ok(
        "cheapest size, not the case",
        ("Pokemon Chaos Rising Checklane Blister Pack/Case", 1099, True, False) in T
        and ("Pokemon Unova Mini Tin [Random]", 1499, True, True) in T,
    )
    ok(
        "links kept exactly",
        x["items"][0]["url"].endswith("?shcgid=keep")
        and next(i["url"] for i in x["items"] if i["kind"] == "Pack").endswith("?shcgid=keep&variant=20"),
    )
    n = len(log())
    g("store?host=" + A)
    ok("asked once, then remembered", len(log()) == n)
    ok("busy store says so", g("store?host=localhost:9911")[1]["trouble"] == "busy")
    n = len(log())
    g("store?host=localhost:9911")
    ok("and is left alone", len(log()) == n)
    ok("dead store too", g("store?host=127.0.0.1:9")[1]["trouble"] == "away")
    ok("only stores on the list", g("store?host=evil.example")[0] == 404)
    ok(
        "nothing about stock is written down",
        not any(
            "Delta Reign Elite" in open(os.path.join("n", f), encoding="utf-8", errors="ignore").read()
            for f in os.listdir("n")
            if f.endswith(".json")
        ),
    )
    ok(
        "bad addresses refused",
        all(g("stores", {"host": h})[0] == 400 for h in ("192.168.1.1", "http://localhost", "spark.local", "x", "")),
    )
    k = g("relay")[1]["key"]
    op.open(
        R.Request(
            "http://127.0.0.1:8090/api/heard?key=" + k,
            data="#shop-cornercards\n@LCS: Corner! Cards Pokemon Delta Reign Elite Trainer Box".encode(),
        )
    )
    e = g("news")[1]["restocks"][0]
    d = g("spotted?id=" + e["id"])[1]
    ok("restock gets its photo and price: " + str((d["title"], d["price"])), d["price"]["cents"] == 9999 and d["image"])
    errs = []
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        fs = []

        def pg(w, h, dark=False, touch=True):
            q = br.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=2 if touch else 1,
                has_touch=touch,
                is_mobile=touch,
                color_scheme="dark" if dark else "light",
            ).new_page()
            q.on("pageerror", lambda e: errs.append(str(e)))
            return q

        q = pg(393, 800)
        u = "http://127.0.0.1:8090/"
        side = lambda q: q.evaluate("document.documentElement.scrollWidth<=innerWidth")
        q.goto(u + "#news")
        q.wait_for_selector("a.goods img")
        q.wait_for_timeout(1300)
        q.screenshot(path="b0.png")
        ok(
            "stores first, with prices",
            q.locator(".spot strong").first.inner_text() == "$99.99"
            and q.locator("a.goods").count() == 10
            and side(q)
            and q.locator("text=This store is busy").count() == 1,
        )
        q.evaluate("scrollTo(0,9999)")
        q.wait_for_timeout(300)
        q.screenshot(path="b1.png")
        q.locator(".segs button").nth(1).click()
        q.wait_for_selector(".cal")
        q.wait_for_timeout(700)
        q.evaluate("scrollTo(0,0)")
        q.screenshot(path="b2.png")
        ok("releases with pictures", q.locator(".tile img").count() > 3 and side(q))
        q.locator(".segs button").nth(0).click()
        q.locator(".storehead").first.click()
        q.wait_for_selector(".shelf a")
        q.wait_for_timeout(700)
        q.screenshot(path="b3.png")
        ok("store page", q.locator(".shelf a").count() == 11)
        q.click("[role=switch]")
        ok("sold out ones too", q.locator(".shelf a").count() == 12)
        with q.context.expect_page() as np:
            q.locator(".shelf a.goods").first.click()
        ok(
            "tap a product: its own page at the store, in a new tab",
            np.value.url.startswith("http://127.0.0.1:9911/products/p0?shcgid=keep"),
        )
        np.value.close()
        pages = len(q.context.pages)
        q.locator(".shelf .bell").first.click()
        q.wait_for_selector("#toast.on")
        q.wait_for_timeout(300)
        ok(
            "bell tracks it without opening the store",
            len(q.context.pages) == pages
            and g("tracked")[1][0]["name"] == "Pokemon Delta Reign Elite Trainer Box"
            and q.locator(".shelf .bell").first.get_attribute("aria-pressed") == "true",
        )
        q.fill("input", "tin")
        q.keyboard.press("Enter")
        q.wait_for_function("document.querySelectorAll('.shelf a').length===2")
        ok("search the store", True)
        q.click("text=Take this store off")
        q.wait_for_selector(".sheet")
        q.click("text=Keep it")
        ok("removing asks first", len(g("news")[1]["stores"]) == 3)
        q.goto(u + "#news")
        q.wait_for_selector(".segs")
        q.locator(".segs button").nth(1).click()
        q.wait_for_selector(".trk")
        q.locator(".item .trk").nth(1).click()
        q.wait_for_function("document.querySelectorAll('.item .trk')[1].textContent==='Tracking'")
        q.wait_for_timeout(300)
        q.evaluate("scrollTo(0,0)")
        q.screenshot(path="b5.png")
        q.goto(u + "#set/sv02")
        q.wait_for_selector(".trk")
        q.click(".trk")
        q.wait_for_function("document.querySelector('.trk').textContent==='Tracking'")
        q.wait_for_timeout(200)
        q.screenshot(path="b6.png")
        q.goto(u + "#news")
        q.wait_for_selector("text=3 tracked")
        q.click("text=Manage alerts")
        q.wait_for_selector(".trow")
        q.wait_for_timeout(500)
        ok("manage alerts: three things", q.locator(".trow").count() == 3 and side(q))
        q.locator("text=Look in stores").nth(2).click()
        q.wait_for_selector(".trow .goods")
        q.wait_for_timeout(700)
        q.screenshot(path="b7.png")
        ok("finds it in the stores with the price", q.locator(".trow .goods strong").first.inner_text() == "$99.99")
        q.locator(".trow .bell").first.click()
        q.wait_for_selector("text=Undo")
        ok("stop tracking, with undo", len(g("tracked")[1]) == 2)
        q.click("text=Undo")
        q.wait_for_timeout(500)
        ok("undo", len(g("tracked")[1]) == 3)
        q.fill("input", "aura")
        q.wait_for_selector(".item .trk")
        q.wait_for_timeout(300)
        q.screenshot(path="b8.png")
        q.locator(".item .trk").first.click()
        q.wait_for_function("document.querySelectorAll('.trow').length===4")
        ok("search and add a set: " + q.locator(".trow b").first.inner_text(), len(g("tracked")[1]) == 4)
        q.fill("input", "zzzz")
        q.wait_for_selector("text=No set has that name")
        ok("nothing by that name", True)
        q.fill("input", "")
        q.wait_for_timeout(200)
        ok("search clears", q.locator(".item .trk").count() == 0)
        q.click("text=Stop tracking everything")
        q.wait_for_selector("#ask[open]")
        q.wait_for_timeout(300)
        q.screenshot(path="b9.png")
        q.click("text=Keep them")
        ok("keep them", len(g("tracked")[1]) == 4)
        q.click("text=Stop tracking everything")
        q.wait_for_timeout(200)
        q.locator("#ask button", has_text="Stop all").click()
        q.wait_for_selector("text=Nothing yet.")
        q.wait_for_timeout(300)
        ok("all gone, and it says how to start", g("tracked")[1] == [] and side(q))
        q.goto(u + "#addstore")
        q.wait_for_selector("text=Add this store")
        q.wait_for_timeout(300)
        q.screenshot(path="b4.png")
        q.fill("input >> nth=0", "192.168.1.1")
        q.click("text=Add this store")
        q.wait_for_selector("text=doesn't look like")
        ok("says what's wrong", True)
        for k, (l, sel) in enumerate((("English", 0), ("Japanese", 1), ("Chinese", 2))):
            q.goto(u + "#allsets")
            q.wait_for_selector(".segs")
            q.locator(".segs button").nth(sel).click()
            q.wait_for_selector(".tile img")
            q.wait_for_timeout(2500)
            q.evaluate("scrollTo(0,0)")
            q.wait_for_timeout(200)
            q.screenshot(path=f"c{k}.png")
            ok(l + " sets, one style", q.locator(".tile .tilebox").count() == q.locator(".tile").count() > 20 and side(q))
        q.goto(u + "#binder")
        q.wait_for_selector(".crest img")
        q.wait_for_timeout(500)
        q.screenshot(path="c3.png")
        z = pg(1280, 900, True, False)
        z.goto(u + "#allsets")
        z.wait_for_selector(".tile img")
        z.wait_for_timeout(1500)
        z.locator(".segs button").nth(2).click()
        z.wait_for_timeout(2500)
        z.screenshot(path="d0.png")
        z.goto(u + "#news")
        z.wait_for_selector("a.goods img")
        z.wait_for_timeout(900)
        z.screenshot(path="d1.png")
        ok("desktop fits", side(z))
        w = pg(320, 600)
        w.goto(u + "#news")
        w.wait_for_selector("a.goods img")
        w.wait_for_timeout(500)
        ok("small phone fits", side(w))
        [w.locator(".segs button").nth(k).click() or w.wait_for_timeout(400) for k in (1,)] + [
            w.goto(u + "#alerts"),
            w.wait_for_timeout(700),
        ]
        ok("small phone, other tabs", side(w))
        ok("no js errors " + str(errs[:3]), not errs)
finally:
    s.kill()
    m.kill()
print("FAILED:", F[0])
from PIL import Image


def sh(fs, o):
    a = [Image.open(f).convert("RGB") for f in fs if os.path.exists(f)]
    O = Image.new("RGB", (sum(i.width for i in a) + 24 * len(a), max(i.height for i in a)), "#777")
    x = 0
    for i in a:
        O.paste(i, (x, 0))
        x += i.width + 24
    O.thumbnail((2000, 1100))
    O.save(o)


sh([f"b{k}.png" for k in range(4)] + ["b5.png", "b6.png", "b7.png", "b8.png", "b9.png"], "B.png")
sh([f"c{k}.png" for k in range(4)], "C.png")
sh(["d0.png", "d1.png"], "D.png")
