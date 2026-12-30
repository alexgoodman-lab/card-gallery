import json, re, struct, zlib, colorsys, urllib.parse as U
from http.server import *

sys_sc = [l.strip().split("|") for l in open("app/scenes.txt", encoding="utf-8") if l.strip() and l[0] != "#"]
A = ["Mira Oakes", "Tomo Hale", "R. Vasquez", "Studio Fenn & Co", "Élodie Ash"]
N = ["Eeveeish", "Emberkit", "Tidewren", "Voltmoth", "Duskowl", "Pebblor", "Frostfawn"]
T = ["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Dragon", "Colorless"]
S = {
    "sv01": ("Test Violet", 60, 80),
    "sv02": ("Test Tides", 50, 70),
    "ex9": ("Old Meadow", 45, 45),
    "svpx": ("Tiny Promo", 0, 12),
    "A1": ("Pocket One", 20, 60),
}
C = []
BK = {}
k = 0


def add(sid, loc, name=None, art=None, img=True):
    global k
    k += 1
    o = S[sid][1]
    n = int(re.sub(r"\D", "", loc))
    r = (
        "Illustration rare"
        if o and n > o
        else "Common"
        if n % 10 < 5
        else "Uncommon"
        if n % 10 < 8
        else "Rare"
        if n % 10 == 8
        else "Double rare"
    )
    c = dict(
        id=sid + "-" + loc,
        localId=loc,
        name=name or N[k % 7] + (" ex" if k % 9 == 0 else ""),
        image="http://127.0.0.1:9911/%s/%d" % (("tcgp/" if sid == "A1" else "a/") + sid, k) if img else None,
        illustrator=art or A[k % 5],
        rarity=r,
        types=[T[k % 10]],
        set={"id": sid, "name": S[sid][0]},
    )
    C.append(c)
    if not img and k % 2:
        BK[(sid, loc)] = c


for sid in list(S):
    for j in range(1, S[sid][2] + 1):
        add(sid, "%03d" % j, img=j % 19 != 0)
seen = {}
for kind, title, art, cols, cards in sys_sc:
    for x in cards.split(","):
        st, num = x.strip().rsplit(":", 1)
        sid = seen.setdefault(st, "z%d" % len(seen))
        if sid not in S:
            S[sid] = (st, 5, 9)
        if not any(c["id"] == sid + "-" + num for c in C):
            add(sid, num, art=art if title != "Fireflies" else "Wrong Person")
DEAD = {c["id"] for n, c in enumerate(C) if c["image"] and n % 13 == 5}
for c in C:
    if c["id"] in DEAD:
        c["image"] = c["image"].replace("9911/a/", "9911/dead/")
PROD = {c["id"]: 5000 + n for n, c in enumerate(C)}


def shopnum(c):
    o = S[c["set"]["id"]][1]
    return c["localId"] + "/%03d" % o if c["localId"].isdigit() and o else c["localId"]


def products(sid):
    out = [
        {
            "productId": PROD[c["id"]],
            "name": c["name"] + " - " + shopnum(c),
            "imageUrl": "http://127.0.0.1:9911/product/%d_200w.jpg" % PROD[c["id"]],
            "extendedData": [{"name": "Rarity", "value": "x"}, {"name": "Number", "value": shopnum(c)}],
        }
        for c in C
        if c["set"]["id"] == sid
    ]
    nm = S[sid][0]
    g = list(S).index(sid)
    for k, (t, i) in enumerate(
        [
            ("Booster Box", 8000),
            ("Booster Pack Case", 8100),
            ("Sleeved Booster Pack", 8200),
            ("Booster Pack", 8300 if sid != "ex9" else 8900),
        ]
    ):
        out.append(
            {
                "productId": i + g,
                "name": nm + " " + t,
                "imageUrl": "http://127.0.0.1:9911/product/%d_200w.jpg" % (i + g),
                "extendedData": [],
            }
        )
    out.append(
        {
            "productId": 1,
            "name": "Code Card - " + nm + " Booster Pack",
            "imageUrl": "http://127.0.0.1:9911/product/1_200w.jpg",
            "extendedData": [],
        }
    )
    return out


def photo(i):
    if i >= 7000000:
        i = 8200 + i % 600
    import io
    from PIL import Image as I, ImageDraw as D

    im = I.new("RGB", (1000, 1000) if i >= 8000 else (400, 560), "white")
    d = D.Draw(im)
    if i >= 8900 or 8000 <= i < 8100:
        d.rectangle((60, 250, 940, 750), fill=(90, 90, 200))
    elif i >= 8000:
        d.rectangle((240, 30, 760, 970), fill=(200, 60 + i % 150, 90))
        d.rectangle((240, 30, 760, 90), fill=(225, 225, 230))
        d.rectangle((240, 910, 760, 970), fill=(225, 225, 230))
        d.ellipse((330, 300, 670, 640), fill=(255, 250, 240))
        d.text((420, 700), "PACK PHOTO", fill="white")
    else:
        d.rectangle((0, 0, 400, 560), fill=(40, 150, 120))
        d.text((150, 270), "SHOP PHOTO", fill="white")
    f = io.BytesIO()
    im.save(f, "JPEG")
    return f.getvalue()


WIKIP = {
    "Tomo_Hale": """<html><body><div id="x"><p>nav junk</p></div><div class="mw-content-ltr mw-parser-output" lang="en"><table class="roundy"><tr><td><p>infobox junk</p></td></tr></table>
<p><b>Tomo Hale</b> (Japanese: <span>x</span>) is a freelance illustrator who has drawn cards since 2019.<sup class="reference"><a href="#c">[1]</a></sup></p><p>Before that, Hale painted signs. """
    + "Long career sentence here. " * 14
    + """</p><div class="toc"><ul><li>1 Work</li></ul></div>
<div class="mw-heading"><h2 id="Trivia">Trivia</h2></div><ul><li>Hale's favorite color is teal.</li></ul><h2><span id="External_links">External links</span></h2><ul><li><a class="external text" href="https://twitter.com/tomohale">Tomo Hale's Twitter</a></li><li><a class="external text" href="https://www.instagram.com/tomo.hale/">Instagram</a></li><li><a class="external text" href="http://tomohale.example/">Tomo Hale's personal website</a></li><li><a class="external text" href="javascript:alert(1)">bad</a></li><li><a class="external text" href="https://web.archive.org/x">old</a></li></ul></div></body></html>""",
    "Mira_Oakes": '<div class="mw-parser-output"><p>Mira Oakes is a route in a video game.</p></div>',
}
brief = lambda c: {x: c[x] for x in ("id", "localId", "name", "image") if c[x]}


def col(i, y):
    h = (i * 47 % 360) / 360
    return tuple(int(v * 255) for v in (colorsys.hls_to_rgb(h, 0.8, 0.6) if y < 0.5 else colorsys.hls_to_rgb((h + 0.42) % 1, 0.4, 0.5)))


def png(i, w=63, h=88):
    raw = b"".join(
        b"\1" + bytes(sum(([*(col(i, y / h) if x == 0 else (0, 0, 0)), 255 if x == 0 else 0] for x in range(w)), [])) for y in range(h)
    )
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (
        b"\x89PNG\r\n\x1a\n"
        + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + ch(b"IDAT", zlib.compress(raw))
        + ch(b"IEND", b"")
    )


class H(BaseHTTPRequestHandler):
    def log_message(s, *a):
        pass

    def out(s, b, t="application/json", code=200):
        s.send_response(code)
        s.send_header("Content-Type", t)
        s.send_header("Content-Length", str(len(b)))
        s.end_headers()
        try:
            s.wfile.write(b)
        except OSError:
            pass

    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        a = b["params"]["arguments"]
        q = a["catalog"]["query"].lower()
        LOG.append(q)
        if s.headers["Host"].startswith("localhost"):
            s.send_response(429)
            s.send_header("Retry-After", "60")
            s.send_header("Content-Length", "0")
            s.end_headers()
            return
        if not a["meta"]["ucp-agent"]["profile"].startswith("https://"):
            return s.out(b"{}", code=422)
        T = [
            ("Pokemon Delta Reign Elite Trainer Box", [("Default Title", 9999, 1)]),
            ("Pitch Black Booster Box", [("Default Title", 25999, 1)]),
            (
                "Pokemon Chaos Rising Checklane Blister Pack/Case",
                [("Pack", 1099, 1), ("Inner (16 Packs)", 16999, 1), ("Sealed Case", 304999, 1)],
            ),
            ("Pokemon 30th Celebration Elite Trainer Box", [("Default Title", 14500, 0)]),
            ("Gem Pack Vol. 3 Simplified Chinese Booster Pack", [("Default Title", 850, 1)]),
            ("Pokemon 30th Celebration Binder Collection", [("Default Title", 4500, 1)]),
            ("Pokemon Deck Box: Charizard", [("Default Title", 599, 1)]),
            ("Umbreon VMAX PSA 10 Graded Box Topper", [("Default Title", 90000, 1)]),
            ("Yu-Gi-Oh! Booster Box", [("Default Title", 9000, 1)]),
            ("Pokemon Prismatic Evolutions Booster Bundle", [("Default Title", 6999, 1)]),
            ("Pokemon Unova Mini Tin [Random]", [("Meowth", 1499, 1), ("Snivy", 1599, 1)]),
            ("Pokemon 151 Ultra Premium Collection", [("Default Title", 110900, 1)]),
            ("Pokemon Flowing Fists Booster Box PRE ORDER", [("Default Title", 23999, 1)]),
            ("Pokemon Perfect Order Booster Box", [("Default Title", 24999, 1)]),
            ("Pokemon Ascended Heroes Tin", [("Default Title", 3499, 1)]),
        ]
        ID = {t: i for i, (t, v) in enumerate(T)}
        T = [t for t in T if t[0] not in GONE]
        WAS = {"Pokemon Prismatic Evolutions Booster Bundle": 8999, "Pokemon 30th Celebration Binder Collection": 4500}
        if "delta" in q or "tin" in q.split() and "collection" not in q:
            T = [t for t in T if any(w in t[0].lower() for w in q.split() if w not in ("pokemon", "elite", "box"))]
        P = [
            {
                "id": "gid://shopify/Product/%d" % i,
                "title": t,
                "url": "http://127.0.0.1:9911/products/p%d?shcgid=keep" % i,
                "price_range": {"min": {"amount": v[0][1], "currency": "CAD"}, "max": {"amount": v[-1][1], "currency": "CAD"}},
                "media": [{"type": "image", "url": "http://127.0.0.1:9911/product/70000%02d_200w.jpg" % i}],
                "variants": [
                    {
                        "id": "gid://shopify/ProductVariant/%d%d" % (i, j),
                        "title": n,
                        "price": {"amount": p, "currency": "CAD"},
                        "availability": {"available": bool(k)},
                    }
                    for j, (n, p, k) in enumerate(v)
                ],
            }
            for i, (t, v) in ((ID[t[0]], t) for t in T)
        ]
        for p in P:
            if p["title"] in WAS:
                p["variants"][0]["list_price"] = {"amount": WAS[p["title"]], "currency": "CAD"}
        r = {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {"structuredContent": {"ucp": {}, "products": P, "pagination": {"has_next_page": False}}, "content": []},
        }
        s.out(json.dumps(r).encode())

    def do_GET(s):
        u = U.urlsplit(s.path)
        q = {a: v[0] for a, v in U.parse_qs(u.query).items()}
        path = U.unquote(u.path)
        if path.startswith("/dead/"):
            return s.out(b"", code=404)
        if path.startswith("/jpic/"):
            import io, colorsys
            from PIL import Image as I

            n = int(re.findall(r"\d+", path)[0])
            h = lambda x, l: tuple(int(255 * v) for v in colorsys.hls_to_rgb(x % 360 / 360, l, 0.55))
            im = I.new("RGB", (200, 280), h(n, 0.75))
            im.paste(h(n * 7, 0.4), (0, 150 + n % 40, 200, 280))
            f = io.BytesIO()
            im.save(f, "JPEG")
            return s.out(f.getvalue(), "image/jpeg")
        if path.startswith("/product/"):
            return s.out(photo(int(re.findall(r"\d+", path)[0])), "image/jpeg")
        if path == "/robots.txt":
            return s.out(b"User-agent: *\nDisallow: /checkout\n", "text/plain")
        if path == "/collections.json":
            return s.out(
                json.dumps(
                    {
                        "collections": [
                            {"handle": "pokemon-cards", "title": "Pokemon Cards"},
                            {"handle": "pk-singles", "title": "Pokemon Singles"},
                        ]
                    }
                ).encode()
            )
        if path.startswith("/collections/"):
            f = "tests/catalogue/shopstock.json"
            return s.out(open(f, "rb").read() if q.get("page") == "1" and __import__("os").path.exists(f) else b'{"products":[]}')
        if path == "/gone":
            t = q["t"]
            (GONE.discard if t in GONE else GONE.add)(t)
            return s.out(b"{}")
        if path == "/log":
            return s.out(json.dumps(LOG).encode())
        if path.startswith("/85/"):
            import gzip, os

            J = globals().setdefault("JP", json.load(gzip.open("tests/catalogue/pokemon-japan.json.gz")))
            if path.endswith("/groups"):
                r = [{"groupId": x["setId"], "name": x["name"], "publishedOn": (x["releaseDate"] or "2000-01-01")} for x in J["sets"]] + [
                    {"groupId": 99991, "name": "M8: MEGA x MEGA Parade", "publishedOn": "2027-01-23T00:00:00"}
                ]
            else:
                r = (
                    [
                        {
                            "productId": 7000000 + int(path.split("/")[2]),
                            "name": "Some Set Booster Pack",
                            "imageUrl": "http://127.0.0.1:9911/product/%d_200w.jpg" % (7000000 + int(path.split("/")[2])),
                            "extendedData": [],
                        }
                    ]
                    if int(path.split("/")[2]) % 3 == 0
                    else [
                        {
                            "productId": 1,
                            "name": "Some Starter Deck",
                            "imageUrl": "http://127.0.0.1:9911/product/8950_200w.jpg",
                            "extendedData": [],
                        }
                    ]
                )
            return s.out(json.dumps({"results": r}).encode())
        if path.startswith("/v2/ja/"):
            A = globals().setdefault("JA", json.load(open("tests/catalogue/ja_artists.json")))
            r = (
                list(A)[:60]
                if path.endswith("/illustrators")
                else [dict(c, localId=c["id"].split("-")[-1]) for c in A[q["illustrator"][3:]]]
            )
            return s.out(json.dumps(r).encode())
        if path.startswith("/shop/"):
            sid = path.split("/")[2]
            r = (
                [{"groupId": n, "name": "XX: " + v[0], "publishedOn": "2020-01-01"} for n, (i, v) in enumerate(S.items()) if i != "A1"]
                + [
                    *[
                        {
                            "groupId": 9000 + k,
                            "name": "Placeholder Series %d" % k,
                            "publishedOn": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                        }
                        for k in range(12)
                    ],
                    {"groupId": 99, "name": "ME07: Flowing Fists", "publishedOn": "2027-02-05T00:00:00"},
                    {"groupId": 98, "name": "ME06: Delta Reign", "publishedOn": "2026-11-06T00:00:00"},
                ]
                if sid == "groups"
                else (products(list(S)[int(sid)]) if int(sid) < 98 else [])
            )
            return s.out(json.dumps({"results": r}).encode())
        if path.startswith("/wiki/"):
            n = path[6:]
            return s.out(WIKIP[n].encode(), "text/html") if n in WIKIP else s.out(b"no", code=403 if "lodie" in n else 404)
        if path.endswith("low.webp"):
            import io
            from PIL import Image as I

            i = int(path.split("/")[-2])
            im = I.new("RGBA", (245, 337), col(i, 0) + (255,))
            im.paste(col(i, 1) + (255,), (0, 168, 245, 337))
            f = io.BytesIO()
            im.save(f, "WEBP")
            return s.out(f.getvalue(), "image/webp")
        if path.endswith("low.png"):
            return s.out(b"RIFFxxxxWEBP", "image/png")
        if "/a/sv01/20/" in path and "high.png" in path:
            return s.out(open("tests/test_card.png", "rb").read(), "image/png")
        if path.endswith(".png"):
            return s.out(png(int(re.findall(r"\d+", path)[-1])), "image/png")
        if path.endswith("logo.webp"):
            return s.out(b"", code=404)
        if path.endswith(".webp"):
            i = int(path.split("/")[-2])
            a, b = ("rgb(%d,%d,%d)" % col(i, y) for y in (0, 1))
            return s.out(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 63 88"><rect width="63" height="88" fill="{a}"/><circle cx="{15 + i % 30}" cy="22" r="9" fill="#fff8"/><path d="M0 {60 - i % 9}Q20 {30 + i % 20} 38 58T63 50V88H0Z" fill="{b}"/><text x="31" y="80" font-size="9" fill="#fff" text-anchor="middle">{i}</text></svg>'.encode(),
                "image/svg+xml",
            )
        if path.startswith("/bk/"):
            if path == "/bk/sets":
                d = [{"id": i.replace("sv0", "sv"), "name": v[0]} for i, v in S.items()]
            else:
                sid = q["q"].split(":")[1].replace("sv", "sv0")
                d = [
                    {
                        "id": "x",
                        "name": c["name"],
                        "number": l.lstrip("0"),
                        "images": {"small": "http://127.0.0.1:9911/s/900.png", "large": "http://127.0.0.1:9911/l/900.png"},
                    }
                    for (x, l), c in BK.items()
                    if x == sid
                ]
            return s.out(json.dumps({"data": d}).encode())
        p = path.replace("/v2/en", "")
        cc = lambda i: {"official": S[i][1], "total": S[i][2]}
        if p == "/illustrators":
            r = sorted({c["illustrator"] for c in C})
        elif p == "/rarities":
            r = sorted({c["rarity"] for c in C})
        elif p == "/sets":
            r = [{"id": i, "name": v[0], "cardCount": cc(i), "logo": "http://127.0.0.1:9911/" + i + "/logo"} for i, v in S.items()]
        elif p.startswith("/sets/"):
            i = p[6:]
            r = (
                {
                    "id": i,
                    "name": S[i][0],
                    "releaseDate": "2024-03-01",
                    "cardCount": cc(i),
                    "cards": [brief(c) for c in C if c["set"]["id"] == i],
                }
                if i in S
                else None
            )
        elif p.startswith("/types/"):
            r = {"name": p[7:], "cards": []}
        elif p == "/cards":
            r = C
            for x, v in q.items():
                r = [
                    c
                    for c in r
                    if (
                        v.replace("eq:", "") in c[x]
                        if x == "types"
                        else c[x] == v[3:]
                        if v.startswith("eq:")
                        else v.removeprefix("like:").lower() in c[x].lower()
                    )
                ]
            r = [brief(c) for c in r]
        else:
            r = next((c for c in C if "/cards/" + c["id"] == p), None)
        s.out(json.dumps(r if r is not None else {"error": "x"}).encode(), code=200 if r is not None else 404)


LOG = []
GONE = set()


class V(ThreadingHTTPServer):
    request_queue_size = 128


if __name__ == "__main__":
    V(("127.0.0.1", 9911), H).serve_forever()
