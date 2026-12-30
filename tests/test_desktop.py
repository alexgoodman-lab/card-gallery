import subprocess, os, sys, time
from playwright.sync_api import sync_playwright
from PIL import Image

E = dict(
    os.environ,
    UPSTREAM="http://127.0.0.1:9911/v2/en",
    BACKUP="http://127.0.0.1:9911/bk",
    SHOP="http://127.0.0.1:9911/shop",
    WIKI="http://127.0.0.1:9911/wiki/",
    PHOTOS="http://127.0.0.1:9911/jpic/",
    PAUSE="0",
    DATA_DIR="e",
    WARM="0",
)
m = subprocess.Popen([sys.executable, "tests/stand_in_sites.py"])
s = subprocess.Popen([sys.executable, "-u", "app/server.py"], env=E, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(5)
bad = 0
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        jp = "card/jp_" + "609006"
        for w, h in ((1626, 1392), (1920, 1080), (1280, 800), (1000, 700), (900, 1200), (768, 1024), (852, 393)):
            c = b.new_context(viewport={"width": w, "height": h}, color_scheme="dark" if w == 1626 else "light")
            q = c.new_page()
            errs = []
            q.on("pageerror", lambda e: errs.append(str(e)))
            for pg in ("discover", "card/sv01-020"):
                q.goto("http://127.0.0.1:8090/#" + pg)
                q.wait_for_selector(".info .code")
                q.wait_for_timeout(600)
                d = q.locator(".deck").bounding_box()
                i = q.locator(".info").bounding_box()
                n = q.locator("nav").bounding_box()
                over = not (d["x"] + d["width"] <= i["x"] + 1 or i["x"] + i["width"] <= d["x"] or d["y"] + d["height"] <= i["y"] + 1)
                side = q.evaluate("document.documentElement.scrollWidth<=innerWidth")
                fits = d["y"] + d["height"] <= n["y"] + 1
                ok = not over and side and fits and not errs
                bad += not ok
                print(
                    "PASS" if ok else "FAIL",
                    "%dx%d %s card %dx%d, words at %d-%d" % (w, h, pg, d["width"], d["height"], i["x"], i["x"] + i["width"]),
                    errs[:1],
                )
            if w == 1626:
                q.goto("http://127.0.0.1:8090/#discover")
                q.wait_for_selector(".info .code")
                q.wait_for_timeout(700)
                q.screenshot(path="z0.png")
            if w == 1280:
                for k, pg in enumerate(
                    (
                        "discover",
                        "wall",
                        "packs",
                        "find",
                        "loved",
                        "news",
                        "options",
                        "allsets",
                        "binder",
                        "artist/Tomo%20Hale",
                        "alerts",
                        "phone",
                        "similar/sv01-065",
                    )
                ):
                    q.goto("http://127.0.0.1:8090/#" + pg)
                    q.wait_for_timeout(1300)
                    q.screenshot(path=f"y{k}.png")
                    x = q.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    bad += not x
                    if not x:
                        print("FAIL sideways", pg)
            c.close()
finally:
    s.kill()
    m.kill()
print("problems:", bad)
O = Image.new("RGB", (1280 * 4 + 60, 800 * 3 + 40), "#777")
for k in range(12):
    O.paste(Image.open(f"y{k}.png").convert("RGB"), ((k % 4) * 1300, (k // 4) * 820))
O.thumbnail((2000, 1400))
O.save("y.png")
Image.open("z0.png").convert("RGB").resize((813, 696)).save("z.png")
