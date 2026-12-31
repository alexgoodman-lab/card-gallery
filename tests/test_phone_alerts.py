import sys, os, json, time, threading, shutil, subprocess, datetime, urllib.request as R, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

got = []
down = [False]


class N(BaseHTTPRequestHandler):
    def log_message(s, *a):
        pass

    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        if down[0]:
            s.send_response(503)
            s.send_header("Content-Length", "0")
            s.end_headers()
            return
        got.append(b)
        s.send_response(200)
        s.send_header("Content-Length", "2")
        s.end_headers()
        s.wfile.write(b"{}")


threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 9922), N).serve_forever, daemon=True).start()
os.environ["NTFY"] = "http://127.0.0.1:9922"
sys.path.insert(0, "app")
sys.dont_write_bytecode = True
import alerts as A

shutil.rmtree("f", ignore_errors=True)
os.mkdir("f")
A.start("f")
F = [0]


def ok(n, c):
    F[0] += not c
    print("PASS" if c else "FAIL", n, flush=True)


now = time.time()


def tz_for(hour):  # an offset that makes it this hour right now
    u = datetime.datetime.now(datetime.timezone.utc)
    return int((u.hour - hour) * 60) % 1440 if (u.hour - hour) % 24 <= 14 else int((u.hour - hour) % 24 * 60 - 1440)


ev = lambda n, price="19.99", new=False: {
    "title": n,
    "kind": "",
    "price": price,
    "shop": "Test Shop",
    "host": "x",
    "id": "x/" + n,
    "new": new,
    "url": "https://shop.example/" + n,
}
A.restocks([ev("a")])
ok("off: nothing is ever sent", got == [])
t1 = A.change({})["topic"]
ok("private name is long and stays the same", len(t1) == 29 and A.change({})["topic"] == t1)
A.change({"on": True, "only": False, "tz": tz_for(14), "home": "http://192.168.1.50:8090"})
A.restocks([ev("etb")])
ok("restock: " + str(got[-1]), len(got) == 1 and got[0]["click"] == "https://shop.example/etb" and got[0]["topic"] == t1)
A.restocks([ev("p%d" % i) for i in range(7)])
ok(
    "seven at once = one buzz: " + got[-1]["title"],
    len(got) == 2 and "7 spotted" in got[-1]["title"] and "and 3 more" in got[-1]["message"],
)
down[0] = True
A.restocks([ev("retry")])
v = A.view()
ok("service down: kept, and said so: " + v["bad"], len(got) == 2 and v["bad"] != "")
down[0] = False
A.flush()
ok("sent once it's back", len(got) == 3 and A.view()["bad"] == "")
A.change({"tz": tz_for(23)})
A.restocks([ev("night1"), ev("night2")])
A.gift()
A.tick(lambda: [])
ok("quiet hours: silent", len(got) == 3)
A.change({"tz": tz_for(10)})
A.tick(lambda: [])
time.sleep(0.2)
T = [g["message"] + g["title"] for g in got[3:]]
ok(
    "morning: what came in overnight, and the picked card",
    len(T) == 3 and any("night2" in x for x in T) and any("night1" in x for x in T) and any("picked for you" in x for x in T),
)
n = len(got)
A.tick(lambda: [])
ok("said once", len(got) == n)
ok("no note text leaves the house", not any("note" in json.dumps(g).lower() for g in got))
day = A.local(A.load()).date()
D = lambda k: (day + datetime.timedelta(k)).isoformat()
d = A.load()
d["asked"] = ""
A.save(d)
A.tick(
    lambda: [
        {"name": "Flowing Fists", "date": D(0), "lang": "en"},
        {"name": "Parade", "date": D(7), "lang": "jp"},
        {"name": "Later", "date": D(8), "lang": "en"},
    ]
)
ok(
    "release day and a week before: " + str([(g["title"], g["message"]) for g in got[n:]]),
    [g["message"] for g in got[n:]] == ["Flowing Fists", "Parade (Japanese)"],
)
n = len(got)
A.tick(lambda: [{"name": "Flowing Fists", "date": D(0), "lang": "en"}])
ok("not repeated", len(got) == n)
d = A.load()
d["day"] = ["", 0]  # changing the time zone above can move it to another day, so count from here
A.save(d)
n = len(got)
for i in range(60):
    A.restocks([ev("s%d" % i)])
ok("never more than 40 in a day: %d" % (len(got) - n), 38 <= len(got) - n <= 41)
import track as K

d = A.load()
d["day"] = ["", 0]
d["only"] = True
d["asked"] = ""
d["told"] = []
A.save(d)
K.start("f")
n = len(got)
A.restocks([ev("Pokemon Delta Reign Booster Box")])
ok("only tracked, nothing tracked: silent", len(got) == n)
K.change({"name": "Delta Reign", "lang": "en"})
K.change({"name": "Pokemon Prismatic Evolutions Booster Bundle", "kind": "product"})
K.change({"name": "Aura Seeker", "lang": "jp"})
A.restocks([ev("Pokemon Delta Reign Booster Box"), ev("Pitch Black Booster Box"), ev("Pokémon Prismatic Evolutions Booster Bundle")])
ok(
    "buzzes for tracked ones only: " + str([g["message"] for g in got[n:]]),
    [g["message"] for g in got[n:]] == ["Pokemon Delta Reign Booster Box", "Pokémon Prismatic Evolutions Booster Bundle"],
)
n = len(got)
A.tick(lambda: [{"name": "Aura Seeker", "date": D(0), "lang": "jp"}, {"name": "Flowing Fists", "date": D(0), "lang": "en"}])
ok("release days for tracked sets only", [g["message"] for g in got[n:]] == ["Aura Seeker (Japanese)"])
K.change({"name": "Delta Reign", "lang": "en", "on": False})
n = len(got)
A.restocks([ev("Pokemon Delta Reign Tin")])
ok("untracked = quiet again", len(got) == n)
A.change({"on": False})
n = len(got)
A.restocks([ev("z")])
ok("turned off = silent", len(got) == n)
# the page
from playwright.sync_api import sync_playwright

shutil.rmtree("h", ignore_errors=True)
os.mkdir("h")
json.dump({"stores": [], "profile": ""}, open("h/stores.json", "w"))
m = subprocess.Popen([sys.executable, "tests/stand_in_sites.py"])
s = subprocess.Popen(
    [sys.executable, "-u", "app/server.py"],
    env=dict(
        os.environ,
        UPSTREAM="http://127.0.0.1:9911/v2/en",
        BACKUP="http://127.0.0.1:9911/bk",
        SHOP="http://127.0.0.1:9911/shop",
        WIKI="http://127.0.0.1:9911/wiki/",
        WORLD="http://127.0.0.1:9911/none/",
        CNSETS="http://127.0.0.1:9911/none",
        PAUSE="0",
        DATA_DIR="h",
        WATCH_SCHEME="http://",
        WARM="0",
    ),
    stdout=open("srv9.log", "w"),
    stderr=subprocess.STDOUT,
)
time.sleep(3)
got.clear()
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


try:
    errs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        fs = []
        for dark in (False, True):
            c = b.new_context(
                viewport={"width": 393, "height": 759},
                device_scale_factor=2,
                has_touch=True,
                is_mobile=True,
                timezone_id="America/Los_Angeles",
                color_scheme="dark" if dark else "light",
            )
            q = c.new_page()
            q.on("pageerror", lambda e: errs.append(str(e)))
            side = lambda: q.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if not dark:
                q.goto("http://127.0.0.1:8090/#news")
                q.wait_for_selector("text=Manage alerts")
                q.click("text=Manage alerts")
                q.wait_for_selector("text=Setting up takes a minute")
                ok("no switches before setup", q.locator("[role=switch]").count() == 0)
                q.click("text=Setting up takes a minute")
                q.wait_for_selector(".steps")
                q.wait_for_timeout(500)
                q.screenshot(path="k1.png", full_page=True)
                ok("setup page fits", side())
                q.click(".steps .code button")
                q.wait_for_selector("#toast.on")
                ok("copy the name", q.inner_text("#toast") == "Copied")
                q.click("text=Send a test buzz")
                q.wait_for_selector("text=Sent. It should")
                ok("test buzz arrives: " + got[-1]["message"], len(got) == 1 and got[-1]["click"] == "http://127.0.0.1:8090/#alerts")
                down[0] = True
                q.click("text=Send a test buzz")
                q.wait_for_selector("text=didn't answer")
                ok("says when it can't", True)
                down[0] = False
                q.click("text=It buzzed, turn on alerts")
                q.wait_for_selector("text=Phone alerts are on.")
                q.screenshot(path="k7.png")
                q.goto("http://127.0.0.1:8090/#alerts")
                q.wait_for_selector("text=Quiet hours")
                q.wait_for_timeout(500)
                ok("on", g("alerts")[1]["on"])
                ok("no restock or surprise switch until they mean something", q.locator("[role=switch]").count() == 3)
                q.locator("[role=switch]").nth(0).click()
                q.wait_for_timeout(300)
                v = g("alerts")[1]
                ok("choices are kept", v["what"]["release"] is False)
                ok("only tracked things to begin with", v["only"] is True)
                tz = json.load(open("h/alerts.json"))["tz"]
                ok("the phone's time zone: %d" % tz, tz == q.evaluate("new Date().getTimezoneOffset()"))
                op.open(
                    R.Request(
                        "http://127.0.0.1:8090/api/alerts",
                        data=json.dumps({"quiet": False}).encode(),
                        headers={"Content-Type": "application/json"},
                    )
                )
                n = len(got)
                g("gift", {"id": "sv02-010", "note": "private words"})
                time.sleep(1)
                ok("a surprise card buzzes, without the note", len(got) == n + 1 and "private" not in json.dumps(got[-1]))
                g("gift", {"id": "sv02-010", "on": False})
                time.sleep(0.6)
                ok("taking it back doesn't", len(got) == n + 1)
            if not dark:
                r = g("relay")[1]
                n = len(got)
                post = lambda k, b: op.open(
                    R.Request("http://127.0.0.1:8090/api/heard?key=" + k, data=b.encode(), headers={"Content-Type": "text/plain"}),
                    timeout=20,
                ).read()
                g("track", {"name": "Delta Reign", "lang": "en"})
                post(r["key"], "#shop-cornercards\n@LCS: Corner! Cards Pokemon Delta Reign Elite Trainer Box")
                time.sleep(0.8)
                ok(
                    "Discord message to phone buzz: " + str((got[-1]["title"], got[-1]["message"], got[-1]["click"])),
                    len(got) == n + 1 and "Corner! Cards" in got[-1]["title"],
                )
                try:
                    post("bad", "x")
                    ok("wrong key", False)
                except urllib.error.HTTPError as e:
                    ok("wrong key refused", e.code == 403)
                q.goto("http://127.0.0.1:8090/#news")
                q.reload()
                q.wait_for_selector("text=Just restocked")
                q.wait_for_timeout(400)
                q.screenshot(path="k5.png", full_page=True)
                q.goto("http://127.0.0.1:8090/#admin/restocks")
                q.wait_for_selector("text=From Discord")
                q.wait_for_timeout(400)
                q.screenshot(path="k6.png", full_page=True)
                ok("admin page fits", side())
            q.goto("http://127.0.0.1:8090/#alerts")
            q.reload()
            q.wait_for_selector("text=Quiet hours")
            q.wait_for_timeout(500)
            f = "k%d.png" % (3 if dark else 2)
            q.screenshot(path=f, full_page=True)
            q.goto("http://127.0.0.1:8090/#options")
            q.wait_for_selector("text=phone alerts on")
            q.wait_for_timeout(400)
        q.screenshot(path="k4.png")
        ok(
            "odd settings ignored",
            g("alerts", {"under": -5, "tz": "x", "home": "javascript:1", "what": {"release": "yes"}})[1]["on"] is True
            and json.load(open("h/alerts.json"))["home"] == "http://127.0.0.1:8090",
        )
        ok("no js errors " + str(errs[:2]), not errs)
finally:
    s.kill()
    m.kill()
print("FAILED:", F[0])
from PIL import Image

a = [Image.open(f"k{i}.png").convert("RGB") for i in (1, 2, 3, 5, 6)]
O = Image.new("RGB", (sum(i.width for i in a) + 72, max(i.height for i in a)), "#777")
x = 0
for i in a:
    O.paste(i, (x, 0))
    x += i.width + 24
O.thumbnail((2000, 1200))
O.save("k.png")
