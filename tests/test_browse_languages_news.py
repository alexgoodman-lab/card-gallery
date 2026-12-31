import subprocess, os, time, json, shutil, sys, urllib.request as R, urllib.error, re, random
from playwright.sync_api import sync_playwright
import stand_in_sites as M

shutil.rmtree("e", ignore_errors=True)
os.makedirs("e/world")
if not os.path.isdir("tests/catalogue"):
    raise SystemExit(
        "Skipped: this one needs copies of the card lists in tests/catalogue, which aren't in the repo because other people made them."
    )
for f in os.listdir("tests/catalogue"):
    if f != "artists.json":
        shutil.copy("tests/catalogue/" + f, "e/world/" + f)
json.dump({"stores": [], "profile": ""}, open("e/stores.json", "w"))
m = subprocess.Popen([sys.executable, "tests/stand_in_sites.py"])
log = open("srv8.log", "w")
E = dict(
    os.environ,
    UPSTREAM="http://127.0.0.1:9911/v2/en",
    BACKUP="http://127.0.0.1:9911/bk",
    SHOP="http://127.0.0.1:9911/shop/3".replace("/shop/3", "/3"),
    WIKI="http://127.0.0.1:9911/wiki/",
    PAUSE="0",
    DATA_DIR="e",
)
E["SHOP"] = "http://127.0.0.1:9911/shop"
E.update(PHOTOS="http://127.0.0.1:9911/jpic/")
s = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=E, stdout=log, stderr=log)
time.sleep(4)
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
            timeout=90,
        )
        return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def ok(n, c):
    F[0] += not c
    print("PASS" if c else "FAIL", n, flush=True)


try:
    for _ in range(200):
        v = g("coverage")[1]
        if v["now"] in ("colours", "done", "Japanese artists") and v.get("jpacks", 0) > 40:
            break
        time.sleep(1)
    print(v)
    ok("catalogues loaded", v["world"] == {"jp": 30398, "cn": 20713, "tw": 14583})
    for l in ("en", "jp", "cn"):
        for k in ("art", "all"):
            t = time.time()
            a = g(f"wall?seed=q1&kind={k}&lang={l}")[1]
            b = g(f"wall?seed=q1&kind={k}&lang={l}&at=60")[1]
            c = g(f"wall?seed=q2&kind={k}&lang={l}")[1]
            I = lambda x: [y["id"] for y in x["cards"]]
            ok(
                "wall %s %s: %d cards, %.2fs" % (l, k, a["total"], time.time() - t),
                len(I(a)) >= min(60, a["total"])
                and not set(I(a)) & set(I(b))
                and I(a) != I(c)
                and I(a) == I(g(f"wall?seed=q1&kind={k}&lang={l}")[1]),
            )
    ok("bad wall refused", g("wall?kind=x")[0] == 404 and g("wall?lang=../x")[0] == 404)
    n = g("news")[1]
    print(
        "  coming",
        [(x["name"], x["date"], x["lang"], bool(x["set"])) for x in n["coming"]],
        "out",
        [(x["name"], x["date"], x["lang"], bool(x["set"])) for x in n["out"]][:8],
    )
    ok("sets without a date are not news", not any("Placeholder" in x["name"] for x in n["coming"] + n["out"]))
    ok(
        "news has what's coming, both languages",
        {x["lang"] for x in n["coming"]} == {"en", "jp"} and any(x["name"] == "Flowing Fists" for x in n["coming"]),
    )
    x = g("search?q=umbreon%20ex%20217")[1]
    ok("search finds the Japanese one", any(c["code"] == "217/187" for c in x["more"]["jp"]))
    ok("search in Japanese", g("search?q=" + R.quote("ピカチュウ"))[1]["counts"]["jp"] > 200)
    j = next(c for c in x["more"]["jp"] if c["code"] == "217/187")
    c = g("card?id=" + j["id"])[1]
    ok(
        "Japanese card: " + str((c["name"], c["native"], c["set"], c["rarity"], c["printed"])),
        c["setId"].startswith("jp_") and c["rarity"] == "Special Art Rare",
    )
    ok("love a Japanese card", g("loved", {"id": c["id"], "on": True})[1][0]["id"] == c["id"])
    js = g("allsets?lang=jp")[1]
    cs = g("allsets?lang=cn")[1]
    ok("sets: %d Japanese, %d Chinese" % (len(js), len(cs)), len(js) > 400 and len(cs) > 300 and js[0]["year"] >= js[5]["year"])
    st = g("set?id=" + js[0]["id"])[1]
    ok("newest Japanese set opens: %s, %d cards" % (st["name"], len(st["cards"])), len(st["cards"]) > 50)
    seen = set()
    bad = 0
    for _ in range(60):
        p = g("pack", {})[1]
        sid = p["set"]["id"]
        seen.add(sid[:2])
        real = {c["id"] for c in g("set?id=" + sid)[1]["cards"]}
        bad += not (len({c["id"] for c in p["cards"]}) == 10 and {c["id"] for c in p["cards"]} <= real)
        g("open", {"id": p["id"]})
    b = g("binder")[1]
    ok("60 packs, Japanese ones too, every card from its set", bad == 0 and "jp" in seen and "sv" in seen)
    ok("binder counts both", b["cards"] == sum(x["have"] for x in b["sets"]) and b["packs"] == 60)
    fr = [g("next", {"abroad": True})[1] for _ in range(60)]
    ok(
        "discover mixes in %d of 60" % sum("printed" in c for c in fr),
        5 < sum("printed" in c for c in fr) < 35
        and not any("printed" in g("next", {"abroad": False})[1] and "love" not in g("next", {})[1]["why"] for _ in range(10)),
    )
    cn = [c for c in g("wall?seed=z&kind=art&lang=cn")[1]["cards"]][:3]
    t = time.time()
    for c in cn:
        r = op.open("http://127.0.0.1:8090" + c["image"].split("|")[0], timeout=60)
        d = r.read()
        assert d[:4] == b"RIFF"
    ok("real mainland pictures arrive, %.1fs, last one %d KB" % (time.time() - t, len(d) // 1024), True)
    for p in ("/pic/low/cn_99999999.webp", "/pic/low/..%2f..%2fx.webp", "/pic/low/jp_1.webp"):
        try:
            op.open("http://127.0.0.1:8090" + p, timeout=20)
            ok("odd picture address " + p, False)
        except urllib.error.HTTPError as e:
            ok("odd picture address refused", e.code == 404)
    errs = []
    with sync_playwright() as pw:
        br = pw.chromium.launch()

        def pg(w=393, h=759, dark=False):
            c = br.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=2,
                has_touch=True,
                is_mobile=True,
                color_scheme="dark" if dark else "light",
            )

            def fake(rt):
                n = int(re.findall(r"product/(\d+)", rt.request.url)[0])
                rt.fulfill(
                    status=200,
                    content_type="image/svg+xml",
                    body='<svg xmlns="http://www.w3.org/2000/svg" width="400" height="559" viewBox="0 0 63 88"><rect width="63" height="88" fill="hsl(%d 60%% 75%%)"/><path d="M0 60Q20 %d 38 58T63 50V88H0Z" fill="hsl(%d 50%% 40%%)"/></svg>'
                    % (n % 360, 30 + n % 25, (n * 7) % 360),
                )

            c.route("**/tcgplayer-cdn.tcgplayer.com/**", fake)
            q = c.new_page()
            q.on("pageerror", lambda e: errs.append(str(e)))
            return q

        u = "http://127.0.0.1:8090/"
        q = pg()
        q.goto(u)
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(700)
        q.screenshot(path="x0.png")
        was = q.inner_text(".info .code")
        side = lambda: q.evaluate("document.documentElement.scrollWidth<=innerWidth")
        ids = lambda: q.evaluate("walls.cards.map(c=>c.id)")
        tiles = lambda: q.locator(".wall .thumb").count()
        q.click(".many")
        q.wait_for_selector(".wall .thumb img")
        q.wait_for_timeout(1200)
        q.screenshot(path="x1.png")
        ok("wall opens from Discover", side() and q.locator(".sharp").count() > 4)
        first = ids()
        q.click("text=Every card")
        q.wait_for_timeout(900)
        ok("switch to every card", ids()[:9] != first[:9] and q.evaluate("walls.total") > 400)
        q.locator(".segs button", has_text="Japanese").click()
        q.wait_for_function("walls.lang==='jp'")
        q.wait_for_timeout(900)
        q.screenshot(path="x2.png")
        tot = q.evaluate("walls.total")
        ok("Japanese, every card: %d" % tot, tot > 20000)
        for _ in range(60):
            q.evaluate("scrollBy(0,3500)")
            q.wait_for_timeout(110)
        q.wait_for_timeout(900)
        n = q.evaluate("walls.cards.length")
        ok("long scroll: %d loaded, only %d on the page" % (n, tiles()), n > 1200 and tiles() < 240 and len(set(ids())) == n)
        q.screenshot(path="x3.png")
        gap = q.evaluate(
            "(()=>{const b=[...document.querySelectorAll('.sec')].map(s=>s.getBoundingClientRect());let w=0;for(let i=1;i<b.length;i++)w=Math.max(w,Math.abs(b[i].top-b[i-1].bottom-4));return w})()"
        )
        ok("no gaps between blocks (%.2f)" % gap, gap < 1)
        full = q.evaluate(
            "[...document.querySelectorAll('.sec')].filter(s=>s.childElementCount&&!s.classList.contains('part')).every(s=>Math.abs(s.scrollHeight-s.clientHeight)<=1)"
        )
        ok("blocks fit their cards", full)
        y = q.evaluate("scrollY")
        k = q.evaluate(
            "(()=>{const t=[...document.querySelectorAll('.wall .thumb')].find(x=>x.getBoundingClientRect().top>200);const r=t.getBoundingClientRect();window.T=t.dataset.card;return [r.x+30,r.y+40]})()"
        )
        tid = q.evaluate("T")
        q.touchscreen.tap(*k)
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(450)
        q.screenshot(path="x4.png")
        q.click(".love")
        q.wait_for_timeout(250)
        q.click(".round")
        q.wait_for_selector(".wall")
        q.wait_for_timeout(600)
        ok(
            "back to the very same spot",
            abs(q.evaluate("scrollY") - y) < 3
            and q.evaluate(
                "[...document.querySelectorAll('.wall .thumb')].some(x=>x.dataset.card===%r&&x.getBoundingClientRect().top>100&&x.querySelector('.heart'))"
                % tid
            ),
        )
        a = ids()
        q.click(".mix")
        q.wait_for_timeout(1000)
        ok("shuffle: new order, back to the top", ids()[:12] != a[:12] and q.evaluate("scrollY") < 5)
        a = ids()
        q.click(".head .round >> nth=0")
        q.wait_for_selector(".many")
        q.wait_for_timeout(450)
        ok("back to the card they were on", q.inner_text(".info .code") == was)
        q.click(".many")
        q.wait_for_selector(".wall .thumb")
        q.wait_for_timeout(500)
        ok("opened again: new order, same choices", ids()[:12] != a[:12] and q.evaluate("walls.lang+walls.kind") == "jpall")
        q.locator(".segs button", has_text="Chinese").click()
        q.wait_for_function("walls.lang==='cn'")
        q.locator(".segs button", has_text="Special art").click()
        q.wait_for_function("walls.kind==='art'")
        q.wait_for_timeout(3000)
        q.screenshot(path="x5.png")
        for _ in range(40):
            q.evaluate("scrollTo(0,document.body.scrollHeight)")
            q.wait_for_timeout(120)
        ok(
            "reaches the end",
            q.locator(".wallend .btn").count() == 1
            and q.locator("text=picture fills").count() == 0
            and q.evaluate("walls.cards.length===walls.total"),
        )
        q.wait_for_timeout(300)
        q.screenshot(path="x6.png")
        q.set_viewport_size({"width": 759, "height": 393})
        q.wait_for_timeout(500)
        ok("turning the phone", side())
        q.set_viewport_size({"width": 393, "height": 759})
        q.goto(u + "#allsets")
        q.wait_for_selector(".tile")
        q.locator(".segs button").nth(1).click()
        q.wait_for_selector(".tile img")
        q.wait_for_timeout(700)
        q.screenshot(path="x7.png")
        q.locator(".tile").first.click()
        q.wait_for_selector(".grid")
        q.wait_for_timeout(500)
        q.screenshot(path="x8.png")
        q.click(".round")
        q.wait_for_selector(".tile img")
        ok("back to Japanese sets", q.locator(".segs [aria-selected=true]").inner_text() == "Japanese")
        q.locator(".segs button").nth(2).click()
        q.wait_for_selector("text=Mainland China")
        q.wait_for_timeout(5000)
        q.screenshot(path="x9.png")
        q.goto(u + "#find/umbreon")
        q.wait_for_selector(".segs")
        q.wait_for_timeout(500)
        q.screenshot(path="xa.png")
        ok("search tabs", q.locator(".segs button").count() >= 2 and side())
        q.goto(u + "#news")
        q.wait_for_selector("text=Add a store")
        q.locator(".segs button").nth(1).click()
        q.wait_for_selector(".cal")
        q.wait_for_timeout(700)
        q.screenshot(path="xb.png")
        ok("news", q.locator(".item b", has_text="Flowing Fists").count() == 1 and side() and q.locator("#newsDot[hidden]").count() == 1)
        q.goto(u + "#options")
        q.wait_for_selector("[role=switch]")
        q.wait_for_timeout(400)
        q.screenshot(path="xc.png")
        q.click("[role=switch]")
        ok("switch off", q.evaluate("abroad()") == False)
        q.goto(u + "#card/" + j["id"])
        q.wait_for_selector(".info .code")
        q.wait_for_timeout(500)
        q.screenshot(path="xd.png")
        q.goto(u + "#admin/restocks")
        q.wait_for_selector("text=From Discord")
        q.wait_for_timeout(400)
        q.screenshot(path="xh.png", full_page=True)
        ok("admin page", side())
        z = pg(320, 568, True)
        z.goto(u)
        z.wait_for_selector(".many")
        z.wait_for_timeout(600)
        z.screenshot(path="xe.png")
        ok("small phone: button fits", z.evaluate("document.querySelector('.many').getBoundingClientRect().right<=innerWidth"))
        z.click(".many")
        z.wait_for_selector(".wall img")
        z.wait_for_timeout(900)
        z.screenshot(path="xf.png")
        z.goto(u + "#news")
        z.wait_for_selector("text=Add a store")
        z.locator(".segs button").nth(1).click()
        z.wait_for_selector(".cal")
        z.wait_for_timeout(400)
        z.screenshot(path="xg.png")
        ok("no js errors " + str(errs[:3]), not errs)
finally:
    s.kill()
    m.kill()
print("FAILED:", F[0])
from PIL import Image


def sh(fs, o):
    a = [Image.open(f).convert("RGB") for f in fs if os.path.exists(f)]
    W = sum(i.width for i in a) + 24 * len(a)
    O = Image.new("RGB", (W, max(i.height for i in a)), "#777")
    x = 0
    for i in a:
        O.paste(i, (x, 0))
        x += i.width + 24
    O.thumbnail((2000, 1000))
    O.save(o)


sh(["x0.png", "x1.png", "x2.png", "x3.png", "x4.png"], "w1.png")
sh(["x5.png", "x6.png", "x7.png", "x8.png", "x9.png"], "w2.png")
sh(["xa.png", "xb.png", "xc.png", "xd.png"], "w3.png")
sh(["xe.png", "xf.png", "xg.png", "xh.png"], "w4.png")
