import subprocess, os, time, json, shutil, sys, urllib.request as R, urllib.error, urllib.parse
from playwright.sync_api import sync_playwright

sys.path.insert(0, "app")
import track as K, stores as S

F = [0]


def ok(n, c):
    F[0] += not c
    print("PASS" if c else "FAIL", n, flush=True)


# the matcher, on real product names
T = lambda n, k="product", l="en": {"id": n, "name": n, "kind": k, "lang": l}
hit = lambda a, b, **k: bool(K.matches(b, [T(a, **k)]))
Y = [
    ("Pokemon Delta Reign Elite Trainer Box", "Delta Reign Elite Trainer Box [DLR]"),
    ("Delta Reign Elite Trainer Box [DLR]", "Pokemon Delta Reign Elite Trainer Box/Case"),
    ("Pokémon Delta Reign ETB", "Pokemon Delta Reign Elite Trainer Box"),
    ("Pokemon Scarlet & Violet Destined Rivals Booster Bundle", "Destined Rivals Booster Bundle"),
    ("Pokemon Unova Mini Tin [Random]", "Pokemon TCG: Unova Mini Tin"),
]
N = [
    ("Pokemon Mega Evolution Chaos Rising Booster Box", "Pokemon Mega Evolution Chaos Rising Booster Bundle"),
    ("Pokemon Delta Reign Elite Trainer Box", "Pitch Black Elite Trainer Box"),
    ("Pokemon Delta Reign Booster Box", "Pokemon Delta Reign Japanese Booster Box"),
    ("Pokemon Chaos Rising Booster Box", "Pokemon Chaos Rising Booster Pack"),
]
for a, b in Y:
    ok(f"same: {a} = {b}", hit(a, b))
for a, b in N:
    ok(f"different: {a} / {b}", not hit(a, b))
ok(
    "set finds its products",
    hit("Delta Reign", "Pokemon Delta Reign Booster Box", k="set") and not hit("Delta Reign", "Pitch Black Booster Box", k="set"),
)
ok(
    "era sets still mean themselves",
    hit("Scarlet & Violet", "Pokemon Scarlet & Violet Booster Box", k="set")
    and not hit("Scarlet & Violet", "Pitch Black Booster Box", k="set"),
)
v = {
    "title": "Pokemon X Booster Box",
    "url": "https://a.ca/p",
    "id": "gid://shopify/Product/5",
    "variants": [{"id": "1", "title": "Default Title", "price": {"amount": 5000, "currency": "CAD"}, "availability": {"available": True}}],
}


def sale(l, av=True):
    w = json.loads(json.dumps(v))
    w["variants"][0]["availability"]["available"] = av
    if l:
        w["variants"][0]["list_price"] = l
    return S.item(w, "a.ca")["was"]


ok(
    "on sale only when really cheaper",
    sale({"amount": 6000, "currency": "CAD"}) == {"cents": 6000, "in": "CAD"}
    and sale({"amount": 5000, "currency": "CAD"}) is None
    and sale({"amount": 4000, "currency": "CAD"}) is None
    and sale({"amount": 6000, "currency": "USD"}) is None
    and sale(None) is None
    and sale({"amount": 6000, "currency": "CAD"}, False) is None,
)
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
    WARM="0",
)
m = subprocess.Popen([sys.executable, "tests/stand_in_sites.py"])
s = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=E, stdout=open("srv11.log", "w"), stderr=subprocess.STDOUT)
time.sleep(5)
op = R.build_opener(R.ProxyHandler({}))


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


log = lambda: json.load(op.open(f"http://{A}/log"))
u = "http://127.0.0.1:8090/"


def restart():
    global s
    s.kill()
    s.wait()
    s = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=E, stdout=open("srv11.log", "a"), stderr=subprocess.STDOUT)
    time.sleep(4)


try:
    ok("nothing tracked: stores aren't asked", g("instock")[1]["items"] == [] and log() == [])
    BUN, ETB, CEL = (
        "Pokemon Prismatic Evolutions Booster Bundle",
        "Pokemon Delta Reign Elite Trainer Box",
        "Pokemon 30th Celebration Elite Trainer Box",
    )
    g("track", {"name": BUN, "kind": "product"})
    g("track", {"name": "Delta Reign", "lang": "en", "kind": "set"})
    g("track", {"name": ETB, "kind": "product"})
    g("track", {"name": CEL, "kind": "product"})
    r = g("instock")[1]
    ok(
        "finds them, sale first, not the sold out one: " + str([x["title"][8:] for x in r["items"]]),
        [x["title"] for x in r["items"]] == [BUN, ETB]
        and r["items"][0]["was"]["cents"] == 8999
        and r["items"][0]["shop"] == "Corner! Cards",
    )
    ok("says who didn't answer", [t["name"] for t in r["trouble"]] == ["Busy Store"])
    n = len(log())
    ok("few questions: %s" % log(), n <= 6)
    g("instock")
    ok("asked again within 10 minutes: remembered", len(log()) == n)
    for k in range(14):
        g("track", {"name": "Made Up %d" % k, "lang": "en", "kind": "set"})
    restart()
    a = len(log())
    r = g("instock")[1]
    b = len(log())
    ok("at most 6 searches a store at a time, says %d are left" % r["left"], b - a <= 7 and r["left"] > 0 and len(r["items"]) == 2)
    while r["left"]:
        l = r["left"]
        r = g("instock")[1]
        assert r["left"] < l
    ok("the rest on request", r["left"] == 0)
    for k in range(14):
        g("track", {"name": "Made Up %d" % k, "lang": "en", "kind": "set", "on": False})
    errs = []
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        c = br.new_context(
            viewport={"width": 393, "height": 759}, device_scale_factor=2, has_touch=True, is_mobile=True, timezone_id="America/Los_Angeles"
        )
        q = c.new_page()
        q.on("pageerror", lambda e: errs.append(str(e)))
        side = lambda p: p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        q.goto(u)
        q.wait_for_selector("#banner.on")
        q.wait_for_timeout(700)
        q.screenshot(path="s0.png")
        ok(
            "banner on opening: " + q.inner_text("#banner").replace("\n", " / "),
            "2 things you track are in stock" in q.inner_text("#banner") and "1 on sale" in q.inner_text("#banner"),
        )
        ok("dot on News", q.locator("#newsDot").is_visible())
        q.click("#banner .open")
        q.wait_for_selector(".shelf .goods")
        q.wait_for_timeout(700)
        q.screenshot(path="s1.png")
        ok("goes to the list", q.locator(".shelf .goods").count() == 2 and side(q))
        ok(
            "badge, new price and old price",
            q.locator(".sale").count() == 1
            and q.locator("strong.down").evaluate(
                "e=>getComputedStyle(e).position=='static'&&getComputedStyle(e).opacity=='1'&&e.offsetHeight>15"
            )
            and q.locator("#banner .shut svg path").count() > 0
            and q.locator("strong.down").inner_text().replace(" ", "") == "$69.99$89.99",
        )
        q.locator("[role=switch]").click()
        q.wait_for_timeout(200)
        ok("only what's on sale", q.locator(".shelf .goods").count() == 1)
        ok("dot gone once seen", not q.locator("#newsDot").is_visible())
        q.reload()
        q.goto(u + "#discover")
        q.reload()
        q.wait_for_timeout(3500)
        ok("same news isn't told twice", q.locator("#banner.on").count() == 0)
        q.goto(u + "#news")
        q.wait_for_selector(".store .goods:not(.bone)")
        q.wait_for_timeout(1500)
        q.evaluate("scrollTo(0,0)")
        q.screenshot(path="s2.png")
        ok("top of News", q.locator("section.store h2").first.inner_text() == "In stock from your list" and side(q))
        q.goto(u + "#alerts")
        q.wait_for_selector(".thead .now")
        q.wait_for_timeout(500)
        q.screenshot(path="s3.png", full_page=True)
        ok("rows say where: " + q.locator(".thead .now").first.inner_text(), q.locator(".thead .now").count() == 3 and side(q))
        ok("coming soon", q.locator(".soonnote").inner_text().startswith("Coming soon"))
        # one sells out, comes back
        op.open(f"http://{A}/gone?t=" + urllib.parse.quote(ETB))
        restart()
        q.goto(u + "#discover")
        q.reload()
        q.wait_for_timeout(3500)
        ok("sold out: silent", q.locator("#banner.on").count() == 0)
        op.open(f"http://{A}/gone?t=" + urllib.parse.quote(ETB))
        restart()
        q.reload()
        q.wait_for_selector("#banner.on")
        q.wait_for_timeout(600)
        q.screenshot(path="s4.png")
        ok(
            "back in stock: told again: " + q.inner_text("#banner").replace("\n", " / "),
            ETB in q.inner_text("#banner") and "In stock at Corner! Cards, $99.99" in q.inner_text("#banner"),
        )
        q.click("#banner .shut")
        q.wait_for_timeout(600)
        ok("can be closed", q.locator("#banner.on").count() == 0)
        q.goto(u + "#store/" + A)
        q.wait_for_selector(".shelf .goods")
        q.wait_for_timeout(400)
        q.locator(".shelf .bell[aria-pressed=false]").first.click()
        q.wait_for_selector("#toast.on")
        q.wait_for_timeout(300)
        ok("tracking a product doesn't promise a buzz: " + q.inner_text("#toast"), "News" in q.inner_text("#toast"))
        q.screenshot(path="s5.png")
        ok("same price as before = no badge", q.locator(".sale").count() == 1)
        q.goto(u + "#phone")
        q.wait_for_selector("text=coming soon")
        ok("phone page says so too", True)
        g("alerts", {"on": True})
        q.goto(u + "#alerts")
        q.wait_for_selector(".item.soon")
        q.wait_for_timeout(600)
        q.screenshot(path="s6.png", full_page=True)
        k = g("relay")[1]["key"]
        op.open(
            R.Request(
                "http://127.0.0.1:8090/api/heard?key=" + k,
                data="#shop-cornercards\n@LCS: Corner! Cards Pokemon Delta Reign Elite Trainer Box".encode(),
            )
        )
        q.reload()
        q.wait_for_selector("text=Quiet hours")
        ok("connected: coming soon disappears", q.locator(".pill").count() == 0)
        d = br.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
        w = d.new_page()
        w.on("pageerror", lambda e: errs.append(str(e)))
        w.goto(u)
        w.wait_for_selector("#banner.on")
        w.wait_for_timeout(600)
        w.screenshot(path="s7.png")
        w.goto(u + "#news")
        w.wait_for_selector(".sale")
        w.wait_for_timeout(1500)
        w.screenshot(path="s8.png")
        x = br.new_context(viewport={"width": 320, "height": 568})
        w = x.new_page()
        [(w.goto(u + h), w.wait_for_timeout(1500), ok("small phone " + h, side(w))) for h in ("#news", "#instock", "#alerts")]
        # ---- The admin pages
        c2 = br.new_context(
            viewport={"width": 393, "height": 759},
            device_scale_factor=2,
            has_touch=True,
            is_mobile=True,
            timezone_id="America/Los_Angeles",
            accept_downloads=True,
        )
        q = c2.new_page()
        q.on("pageerror", lambda e: errs.append(str(e)))
        shots = []

        def shot(n):
            q.wait_for_timeout(500)
            q.screenshot(path=f"o{n}.png", full_page=True)
            shots.append(f"o{n}.png")
            ok(f"fits {n}", side(q))

        q.goto(u + "#admin")
        q.wait_for_selector("h1:text-is('Admin')")
        shot(0)
        q.click("text=Card mix")
        q.wait_for_selector(".slide")
        shot(1)
        q.locator(".slide input").nth(0).evaluate("e=>{e.value=0;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}")
        q.locator(".slide input").nth(2).evaluate("e=>{e.value=0;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}")
        q.wait_for_timeout(500)
        ok("mix saved", g("admin")[1]["mix"] == {"en": 0, "jp": 20, "cn": 0})
        g("track", {"clear": True})
        ok(
            "bad mix refused",
            g("admin", {"mix": {"en": 0, "jp": 0, "cn": 0}})[0] == 400
            and g("admin", {"mix": {"en": "x"}})[0] == 400
            and g("admin", {"abroad": 400})[0] == 400
            and g("admin", {"hide": 5})[0] == 400
            and g("admin", {"release": {"name": "x", "lang": "en", "date": "soon"}})[0] == 400,
        )
        q.click("text=Back to how it was built")
        q.wait_for_timeout(500)
        ok("back to normal", g("admin")[1]["mix"]["en"] == 65)
        q.goto(u + "#admin/releases")
        q.wait_for_selector(".ledger")
        nm = q.locator(".ledger b").first.inner_text()
        D = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400 * 20))
        q.locator(".ledger input[type=date]").first.fill(D)
        q.locator(".ledger input[type=date]").first.dispatch_event("change")
        q.wait_for_selector("text=changed by you")
        ok("date changed in News", any(x["name"] == nm and x["date"] == D for x in g("news")[1]["coming"]))
        q.fill("input[placeholder='Set name']", "Moonlit Garden")
        q.locator(".plate input[type=date]").fill(D)
        q.click("text=Add it")
        q.wait_for_selector(".ledger b:has-text('Moonlit Garden')")
        shot(2)
        ok("added one", any(x["name"] == "Moonlit Garden" for x in g("news")[1]["coming"]))
        q.locator(".ledger", has_text="Moonlit Garden").locator("text=Undo my change").click()
        q.wait_for_timeout(700)
        ok("undo takes it out", not any(x["name"] == "Moonlit Garden" for x in g("news")[1]["coming"]))
        q.locator(".ledger", has_text=nm).first.locator("text=Hide").click()
        q.wait_for_selector("text=Show again")
        ok("hidden from News", not any(x["name"] == nm for x in g("news")[1]["coming"]))
        q.click("text=Show again")
        q.wait_for_function('!document.body.innerText.includes("Show again")')
        q.wait_for_timeout(300)
        print("   ", nm, D, g("admin")[1]["releases"], [(x["name"], x["date"]) for x in g("news")[1]["coming"]])
        ok("and back", any(x["name"] == nm and x["date"] != D for x in g("news")[1]["coming"] + g("news")[1]["out"]))
        q.goto(u + "#admin/stores")
        q.wait_for_selector(".ledger")
        q.locator("text=Test").first.click()
        q.wait_for_selector("text=on sale")
        q.locator(".ledger input").nth(1).fill("Near the Drive")
        q.locator(".ledger input").nth(1).blur()
        q.wait_for_timeout(500)
        shot(3)
        q.locator("text=Move up").first.click()
        q.wait_for_timeout(700)
        st = g("news")[1]["stores"]
        ok("store edited and moved", [x["name"] for x in st] == ["Busy Store", "Corner! Cards"] and st[1]["where"] == "Near the Drive")
        q.goto(u + "#card/sv02-010")
        q.wait_for_selector("text=Never show this card")
        q.click("text=Never show this card")
        q.wait_for_selector("text=Hidden from Discover")
        q.goto(u + "#admin/hidden")
        q.wait_for_selector("text=Show again")
        shot(4)
        w1 = g("wall?seed=a&kind=all&lang=en")[1]["total"]
        q.click("text=Show again")
        q.wait_for_selector("text=None hidden")
        ok("hidden card leaves Browse, and returns", g("wall?seed=a&kind=all&lang=en")[1]["total"] == w1 + 1)
        q.goto(u + "#admin/restocks")
        q.wait_for_selector("[role=switch]")
        shot(5)
        q.locator("[role=switch]").click()
        q.wait_for_timeout(400)
        ok("coming soon can be switched off", g("alerts")[1]["soon"] is False)
        q.goto(u + "#admin/buzz")
        q.wait_for_selector("textarea")
        shot(6)
        ok("an empty message isn't sent", g("admin", {"buzz": "  "})[0] == 400)
        q.goto(u + "#admin/health")
        q.wait_for_selector(".vitals")
        shot(7)
        ok("facts readable %d" % q.locator(".vitals dt").count(), q.locator(".vitals dt").count() == 8)
        with q.expect_download() as dl:
            q.click("text=Download a copy")
        B = json.load(open(dl.value.path()))
        tx = json.dumps(B)
        ok(
            "backup holds saved things, no secrets: " + dl.value.suggested_filename,
            set(B) == {"loved", "packs", "tracked", "stores", "real cards", "settings", "painting", "wanted and binder pages"}
            and "card-gallery-" not in tx
            and k not in tx,
        )
        ok("look for new cards", g("admin", {"run": "cards"})[0] == 400)
        for h in ("", "mix", "releases", "stores", "health"):
            w.goto(u + "#admin/" + h)
            w.wait_for_timeout(900)
            ok("small phone admin/" + h, side(w))
        ok("no js errors " + str(errs[:2]), not errs)
except Exception as e:
    ok("ran to the end: " + repr(e)[:400], False)
finally:
    s.kill()
    m.kill()
print("FAILED:", F[0])

from PIL import Image


def J(fs, o, H=2300):
    ims = [Image.open(f).convert("RGB") for f in fs]
    O = Image.new("RGB", (sum(i.width + 20 for i in ims), min(H, max(i.height for i in ims))), "gray")
    x = 0
    for i in ims:
        O.paste(i.crop((0, 0, i.width, min(i.height, H))), (x, 0))
        x += i.width + 20
    O.thumbnail((2000, 1600))
    O.save(o)


J(["s0.png", "s1.png", "s2.png", "s4.png", "s3.png"], "S1.png", 1600)
J(["o%d.png" % k for k in range(4)], "S2.png")
J(["o%d.png" % k for k in range(4, 8)], "S3.png")
